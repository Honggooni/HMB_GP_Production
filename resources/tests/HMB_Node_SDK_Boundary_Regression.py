"""Check the image/video module boundary in a fresh Python process.

Run with -I -B -S for stdlib and incomplete, -I -B for pillow or sdk.
Pass --workspace pointing to a disposable directory and --library for a package.
This fixture constructs throwaway SDK nodes only. It never starts a server or
submits a job. All media is generated in memory or under the supplied workspace.
"""
from __future__ import annotations

import argparse
import base64
from copy import deepcopy
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import platform
import sys
from types import ModuleType


NODES = ("HMBImageBash", "HMBImageGeneration", "HMBSeedanceGeneration", "HMBImageLoader")


def rejects(error, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except error as exc:
        if error is RuntimeError:
            assert "Griptape Nodes SDK" in str(exc), str(exc)
        return
    raise AssertionError(f"Expected {error.__name__} from {function}")


def test_offline(modules):
    import _hmb_common as common
    import _hmb_native_video_transport as native

    assert not common.griptape_nodes_installed()
    assert not any(name.split(".")[0] in {"griptape", "griptape_nodes", "httpx"} for name in sys.modules)
    for name, module in zip(NODES, modules):
        node = getattr(module, name)
        assert node.__bases__[0] is common.GriptapeNodeUnavailable
        assert not issubclass(node, common.DataNode)
        rejects(RuntimeError, node, name="offline")
        if hasattr(node, "process"):
            rejects(RuntimeError, node.process, None)
        if hasattr(node, "aprocess"):
            rejects(RuntimeError, node.aprocess(None).send, None)
    bash, image, video, loader = modules
    assert not hasattr(image, "ImageGenerationBroker")
    rejects(RuntimeError, native.detached_node, None, {}, class_name="unused", route="unused", initialize_scalars=False)
    rejects(RuntimeError, native.run_stock(None, None, route="unused").send, None)
    rejects(RuntimeError, video._HMBWebRerenderExecution.read_view, None)
    rejects(RuntimeError, video._generation_file, "unresolved", None)
    rejects(RuntimeError, video._write_generation_sidecar, Path("unresolved"), {})
    rejects(RuntimeError, video.HMBSeedanceGeneration._resolve_gt_cloud_credential)
    for source in ("relative.png", "{project}/a.png", "https://example.invalid/a.png", "//invalid/share/a.png"):
        assert loader.read_local_original(source) is None
        rejects(ValueError, video._generation_reference_path, source)
        rejects(ValueError, bash._read_bytes, source)


def test_image_request(image):
    model = dict(provider="fixture", model_id="offline", display_name="Offline fixture",
                 tasks=["text-to-image"], aspect_ratios=["1:1"], image_sizes=["1K"],
                 output_formats=["png"], max_reference_images=0, max_reference_bytes=0,
                 enabled=True, credential_ready=True)

    def prepare(*, enabled=True, **overrides):
        capabilities = image.parse_capabilities(dict(
            schema=image.CAPABILITIES_SCHEMA, version=1, enabled=enabled,
            persistence_scope="personal_local", models=[{**model, **overrides}]))
        return image.prepare_invocation(capabilities, model_id="offline", task="text-to-image",
            prompt="로컬 검증", ratio="1:1", image_size="1K", output_format="png",
            client_request_id="img-boundary").payload()

    payload = prepare()
    assert payload["publish_to_reviews"] is False and payload["persistence_scope"] == "personal_local"
    assert payload["client_request_id"] == "img-boundary" and payload["reference_images"] == []
    rejects(image.ImageGenerationError, prepare, enabled=False)
    rejects(image.ImageGenerationError, prepare, credential_ready=False)
    rejects(image.ImageGenerationError, prepare, model_id="unadvertised")
    return payload


def video_inputs(video):
    return dict(poll_interval_seconds=5, generation_timeout_seconds=600, model_id=video.SEEDANCE_2_5_MODEL_ID,
                task=video.TASK_TEXT_ONLY, resolution="720p", ratio="16:9", duration=5, reference_images=[],
                video_references=[], reference_audio=[], first_frame=None, last_frame=None, prompt="테스트",
                generate_audio=False, watermark=False, execution_expires_after=3600, priority=0,
                project_id="superwings12")


def test_video_requests(video, node=None):
    params = video_inputs(video)
    original = deepcopy(params)
    seedance = video.prepare_seedance_request(params)
    assert params == original
    assert seedance["duration_seconds"] == 5 and seedance["model"] == video.SEEDANCE_2_5_MODEL_ID
    assert seedance["web_search"] is False and seedance["content_filter"] is True
    rejects(ValueError, video.prepare_seedance_request, dict(params, duration=3))
    rejects(ValueError, video.prepare_seedance_request, dict(params, resume_generation_id="existing"))
    if node is not None:
        assert seedance == node._build_broker_payload(dict(params))
    reference = "https://example.invalid/reference.png"
    params.update(task=video.TASK_REFERENCE_TO_VIDEO, prompt='@image1 이동 "@image1"', reference_images=[reference])
    media = video.prepare_seedance_request(params)
    assert media["image_urls"] == [reference] and media["prompt"] == params["prompt"]
    if node is not None:
        assert media == node._build_broker_payload(dict(params))
    rejects(ValueError, video.prepare_kling_request, params, private_destination=False)
    params.update(model_id=video.KLING_4_MODEL_ID)
    rejects(ValueError, video.prepare_seedance_request, params)
    rejects(ValueError, video.prepare_kling_request, params, private_destination=True)
    rejects(ValueError, video.prepare_kling_request, dict(params, reference_audio=["blocked"]), private_destination=False)
    rejects(ValueError, video.prepare_kling_request, dict(params, prompt="@image2"), private_destination=False)
    kling = []
    for duration in (3, 4, 5, 30):
        params["duration"] = duration
        original = deepcopy(params)
        values = video.prepare_kling_request(params, private_destination=False)
        assert params == original
        assert values["duration"] == duration and values["model_name"] == video.KLING_4_MODEL_ID
        assert values["prompt"] == '@image_1 이동 "@image1"' and values["reference_images"] == [reference]
        if node is not None:
            assert values == node._local_kling_stock_values(dict(params))
        kling.append(values)
    assert video.prepare_seedance_request(video_inputs(video)) == seedance
    return [seedance, media, *kling]


def test_pillow(modules, path):
    from PIL import Image
    from _hmb_image_generation import validate_image_bytes

    bash, image, video, loader = modules
    scene = {"images": [{"src": "red", "order": 3}, {"src": "blue", "order": 1},
                        {"src": "blue", "order": 5, "visible": False}]}
    result = bash.render_scene(scene, 640, 640, background_color="transparent",
        load_image=lambda color: Image.new("RGBA", (16, 16), color))
    assert result.getpixel((320, 320)) == (255, 0, 0, 255) and result.getpixel((0, 0))[3] == 0
    result.save(path, format="PNG")
    original = path.read_bytes()
    assert loader.read_local_original(str(path)) == (path.resolve(), path.stat())
    assert not loader.read_local_original(str(path.with_suffix(".txt")))
    valid = validate_image_bytes(original, advertised_mime="image/png")
    assert (valid.width, valid.height) == (640, 640)
    rejects(image.ImageGenerationError, validate_image_bytes, original, advertised_sha256="0" * 64)
    uri = "data:image/png;base64," + base64.b64encode(original).decode()
    assert bash._read_bytes(uri) == original
    inputs = dict(video_inputs(video), task=video.TASK_REFERENCE_TO_VIDEO, reference_images=[uri])
    media = video.prepare_seedance_request(inputs)
    assert media["image_urls"] == [uri]
    if not video._HAS_GRIPTAPE:
        assert bash._read_bytes(str(path)) == original
        assert video.prepare_seedance_request(dict(inputs, reference_images=[str(path)])) == media
    assert path.read_bytes() == original
    return valid.sha256


def test_sdk(modules):
    from griptape_nodes.exe_types.node_types import DataNode, SuccessFailureNode
    from griptape_nodes.files.file import File
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from griptape_nodes.retained_mode.engine import engine_scope

    counts = {}
    with engine_scope(), LibraryRegistry.constructing_node(throwaway=True):
        for name, module in zip(NODES, modules):
            cls = getattr(module, name)
            assert module._HAS_GRIPTAPE and module.File is File
            assert cls.__bases__[0] is (DataNode if name in {"HMBImageBash", "HMBImageLoader"} else SuccessFailureNode)
            node = cls(name=name)
            counts[name] = len(node.parameters)
            assert counts[name] > 0
            if name == "HMBSeedanceGeneration":
                test_video_requests(module, node)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("stdlib", "pillow", "sdk", "incomplete"), required=True)
    parser.add_argument("--library", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    root = args.library.resolve()
    workspace = args.workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    os.chdir(workspace)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root))
    for key in ("APPDATA", "LOCALAPPDATA", "USERPROFILE", "HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                "XDG_STATE_HOME", "XDG_CACHE_HOME", "GTN_CONFIG_WORKSPACE_DIRECTORY", "GTN_ENGINE_CONFIG_DIR",
                "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "TEMP", "TMP", "TMPDIR"):
        (workspace / key).mkdir(exist_ok=True)
        os.environ[key] = str(workspace / key)
    os.environ.update(OTEL_SDK_DISABLED="true", DO_NOT_TRACK="1")
    if args.mode == "sdk" and os.name == "nt":
        # Cache Python's local Windows version probe before denying SDK subprocesses.
        platform.uname()
    blocked = []

    def audit(event, args):
        if event == "subprocess.Popen" and "nvidia-smi" in str(args[:2]).lower():
            # engine_scope's optional GPU detection handles a missing utility.
            raise PermissionError("GPU inspection is outside this test")
        if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto", "subprocess.Popen"}:
            blocked.append(event)
            raise RuntimeError(event)
        if event == "open" and isinstance(args[0], str) and args[2] & (os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_RDWR):
            if args[0].lower() not in {"nul", "/dev/null"} and not Path(args[0]).resolve().is_relative_to(workspace):
                blocked.append("write")
                raise PermissionError(args[0])

    sys.addaudithook(audit)
    if args.mode == "incomplete":
        sys.modules["griptape_nodes"] = ModuleType("griptape_nodes")
        for name in NODES:
            rejects(ModuleNotFoundError, importlib.import_module, name)
        assert not blocked
        print(json.dumps({"mode": args.mode, "broken_sdk_rejected": len(NODES)}))
        return
    modules = [importlib.import_module(n) for n in NODES]
    assert all(Path(m.__file__).resolve() == root / (n + ".py") for n, m in zip(NODES, modules))
    results = {"mode": args.mode}
    if args.mode == "sdk":
        results["real_node_parameters"] = test_sdk(modules)
    else:
        test_offline(modules)
        results["refused_nodes"] = len(NODES)
    payloads = [test_image_request(modules[1]), *test_video_requests(modules[2])]
    results["request_digest"] = sha256(json.dumps(payloads, sort_keys=True).encode()).hexdigest()
    if args.mode in ("pillow", "sdk"):
        results["image_digest"] = test_pillow(modules, workspace / "composite.png")
    else:
        assert "PIL" not in sys.modules and sys.flags.no_site
    assert not blocked, blocked
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
