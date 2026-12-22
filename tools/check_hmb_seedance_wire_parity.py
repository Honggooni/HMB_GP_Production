"""Offline Seedance Broker compatibility check, outside the shipped library.

Run with python -B tools/run_hmb_task.py python -B tools/check_hmb_seedance_wire_parity.py.
The pinned LocalSave adapter calls the real Standard builder. Each version and
the independent candidate run in fresh interpreters with synthetic inputs.
"""
from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import copy
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILE = "_hmb_seedance_stock_request.py"
ARCHIVE = ROOT / "output/HMB-Local-1.0.92-LocalSave-eb6410f07ce6.zip"
PACKAGE_SHA = "40d4ac7c54090a315ecd2de66dcafd84c4976dcaa9ab7e3b32a02bb1340bfac7"
COMMITS = {
    "0.92.1": "fcd9f94f2a0c2f2825d17562509abfa4e02505e8",
    "0.93.0": "d7215d8058bdd5572dd4de0d795ed7d5bde97cfb",
}
HOST = "gtcazureservicesaprod.blob.core.windows.net"
PARENT = "cgt-20261218000000-fixture"
MODEL = "dreamina-seedance-2-5-260628"


def reference(index, suffix="png"):
    return (f"https://{HOST}/fixtures/{index}.{suffix}?sig=fixture%2F%2B&se=2099"
            f"#hmb-v1={index:064x}:{100 + index}")


def cases():
    base = dict(project_id="superwings12", project_name="Synthetic", hmb_generation_mode="shot",
                project_selection_schema="project-fixture", hmb_shot={"name": "fixture", "number": 1},
                client_request_id="hmb-" + "a" * 32, model=MODEL, provider="volcengine_ark",
                prompt="  {{TITLE}}   한글 OFF 0\nImage 1  ", task="Text Only")
    private = dict(my_box_selection={"schema": "hmb-only-my-box-selection-v1", "version": 1,
                   "scope": "personal_my_box", "selection_source": "only_my_box",
                   "workspace_id": "mbx_" + "2" * 32, "explicit_selection": True},
                   my_box_title="Private fixture", hmb_generation_mode="only", provider="volcengine_ark",
                   type="video", model=MODEL, client_request_id="hmb-" + "c" * 32,
                   prompt=base["prompt"], hmb_generation_task="Text to Video")
    image, video, audio = reference(1), reference(2, "mp4"), reference(3, "wav")
    frames = dict(task="First/Last Frame", first_frame=[image], last_frame=[reference(4)])
    refs = dict(task="Reference to Video", image_urls=[image], video_urls=[video], audio_urls=[audio])
    edit = dict(task="Video Editing", prompt="  REPLACE the sky. ", video_urls=[video])
    extend = dict(task="Video Extension", prompt="Continue the scene.", video_urls=[video])
    for name, spec in (("text", {}), ("alias", dict(task="Text to Video")), ("frames", frames),
                       ("first", dict(frames, last_frame=[])), ("last", dict(frames, first_frame=[])),
                       ("empty-frames", dict(task="First/Last Frame")), ("mixed-media", refs),
                       ("images", dict(task=refs["task"], image_urls=[image])),
                       ("audio", dict(task=refs["task"], audio_urls=[audio])),
                       ("edit", edit), ("extend", extend)):
        for draft in (False, True):
            normal = {**base, **spec, "draft": draft, "duration_seconds": -1, "quality": "720p"}
            yield f"{name}-{draft}", normal, {}
            yield f"{name}-mov-{draft}", dict(normal, output_format="mov", watermark=False,
                generate_audio=False, execution_expires_after=172800, return_last_frame=True), {}
            yield f"{name}-mp4-{draft}", dict(normal, output_format="mp4", watermark=True,
                generate_audio=True, return_last_frame=False), {}
            yield f"private-{name}-{draft}", {**private, **spec, "draft": draft}, {"private": True}
    for name, spec in (("text", {}), ("frame", frames), ("ref", refs), ("edit", edit), ("extend", extend)):
        for field, values in {
            "aspect_ratio": ["adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "2:1", ""],
            "duration_seconds": [None, -2, -1, 0, 3, 4, 5.0, 5.5, 30, 31, "4", False],
            "resolution": [None, "", "480p", "720p", "1080p", "4k", "4K", "8k"],
        }.items():
            for value in values:
                yield f"{name}-{field}-{value!r}", {**base, **spec, field: value}, {}
    for name, spec in (("edit", edit), ("extend", extend)):
        for word in ("edit", "add", "delete", "remove", "modify", "replace", "change", "extend",
                     "continue", "address", "unedited", "수정", "none", ""):
            yield f"trigger-{name}-{word}", {**base, **spec, "prompt": word.upper()}, {}
        yield f"{name}-missing-video", {**base, **spec, "video_urls": [], "audio_urls": [audio]}, {}
    for key, maximum, ext in (("image_urls", 30, "png"), ("video_urls", 10, "mp4"), ("audio_urls", 10, "wav")):
        for count in (0, maximum, maximum + 1):
            yield f"{key}-{count}", dict(base, task=refs["task"], **{key: [
                reference(i, ext) for i in range(1, count + 1)]}), {}
    yield "all-50", dict(base, task=refs["task"], image_urls=[image] * 30,
                         video_urls=[video] * 10, audio_urls=[audio] * 10), {}
    for name, override in {
        "bad-task": {"task": "not-a-task"}, "text-with-frame": {"first_frame": [image]},
        "text-with-reference": {"audio_urls": [audio]}, "ref-with-frame": {**refs, "last_frame": [image]},
        "frame-with-reference": {**frames, "video_urls": [video]}, "frame-list": {**frames, "first_frame": [image, image]},
        "frame-bad-shape": {**frames, "first_frame": image}, "reference-bad-shape": {**refs, "audio_urls": None},
        "blank": {"prompt": "    "}, "zero": {"prompt": 0}, "duration-none": {"duration_seconds": None},
        "draft-resolution": {"draft": True, "resolution": "8k"}, "bad-draft": {"draft": 1},
        "nondefault-expiry": {"execution_expires_after": 42}, "scope": {"my_box_title": "invalid"},
        "custom-output": {"output_format": "custom"}, "blank-output": {"output_format": ""},
        "explicit-null": {"watermark": None, "generate_audio": None, "return_last_frame": None},
    }.items():
        yield name, {**base, **override}, {}
    tos = f"https://test-bucket.tos-cn-beijing.volces.com/griptape-references/{'a'*32}.png?sig=test#hmb-v1={'b'*64}:123"
    public = "https://fixtures.example.com/i.png"
    asset = "asset://asset_314"
    for name, url in {"tos": tos, "public": public, "asset": asset, "bad-asset": "asset://a?#",
                      "no-proof": image.split("#")[0], "bad-proof": image[:-3] + "000",
                      "http": image.replace("https:", "http:"), "not-url": 3,
                      "no-signature": image.replace("?sig=fixture%2F%2B&se=2099", "")}.items():
        for allowed in (True, False):
            yield f"{name}-{allowed}", {**base, **refs, "image_urls": [url]}, {"allow_mixed": allowed}
        yield f"private-{name}", {**private, **refs, "image_urls": [url]}, {"allow_mixed": True, "private": True}
    for subtype in ("wav", "mp3", "mpeg"):
        yield f"data-{subtype}", {**base, **refs, "audio_urls": [f"data:audio/{subtype};base64,QUJD"]}, {"allow_mixed": True}
    for field, ext in (("video_urls", "mp4"), ("audio_urls", "wav")):
        for name, url in (("public", f"https://fixtures.example.com/x.{ext}"),
                          ("tos", tos.replace(".png?", f".{ext}?")),
                          ("asset", asset), ("data", "data:audio/wav;base64,QUJD ")):
            yield f"{field}-{name}", {**base, **refs, field: [url]}, {"allow_mixed": True}
    yield "mixed-proofs", dict(base, task=refs["task"], image_urls=[asset, image, public, tos],
        video_urls=[video, asset], audio_urls=[asset, audio]), {"allow_mixed": True}
    yield "bad-host", base, {"cloud_host": "other.invalid"}
    yield "unbound-parent", base, {"provider_draft_id": PARENT}
    for key, value in (("project_id", "company"), ("hmb_shot", {}), ("hmb_generation_mode", "shot"),
                       ("my_box_selection", {})):
        yield f"private-forbidden-{key}", {**private, key: value}, {"private": True}
    for personal in (False, True):
        final = dict(private if personal else base, draft_job_id=("job-mybox-" if personal else "job-") + "a"*32)
        options = {"provider_draft_id": PARENT, "private": personal}
        for resolution in (None, "480p", "720p", "1080p", "4k", "4K"):
            yield f"final-{personal}-{resolution}", dict(final, resolution=resolution), options
        yield f"final-flags-{personal}", dict(final, return_last_frame=True, watermark=True, output_format="mov"), options
        yield f"final-wrong-scope-{personal}", dict(final, draft_job_id=("job-" if personal else "job-mybox-") + "b"*32), options
        yield f"final-with-ref-{personal}", dict(final, video_urls=[video]), options
        yield f"final-bad-parent-{personal}", final, {**options, "provider_draft_id": "bogus"}


def encode(value):
    # Dict equality silently treats False, 0 and 0.0 as equivalent.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


async def worker(adapter, standard, dependencies, output):
    attempts = []

    def no_network(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "http.client.connect", "urllib.Request"}:
            attempts.append(event)
            raise AssertionError("Network access forbidden in wire comparison")

    sys.addaudithook(no_network)
    sys.path[:0] = [str(adapter), str(ROOT)]
    if standard is not None:
        sys.path.insert(0, str(standard))
        sys.path.append(str(dependencies))
    else:
        class BlockStandard:
            def find_spec(self, fullname, path, target=None):
                if fullname.partition(".")[0] == "griptape_nodes_library":
                    attempts.append("Standard import")
                    raise ImportError("The independent adapter may not import Standard")
        sys.meta_path.insert(0, BlockStandard())

    import _hmb_seedance_stock_request as wire
    assert Path(wire.__file__).resolve() == adapter / FILE
    if standard is not None:
        from griptape_nodes_library.video import seedance_2_5_video_generation as stock
        assert Path(stock.__file__).resolve().is_relative_to(standard)
        assert issubclass(wire.PreparedStockSeedance, stock.Seedance25VideoGeneration)
    expected_tasks = {key: key for key in ("Text to Video", "Reference to Video", "First/Last Frame",
                                          "Video Editing", "Video Extension")}
    expected_tasks["Text Only"] = "Text to Video"
    assert encode(wire._INPUT_TASKS) == encode(expected_tasks)
    assert wire.STOCK_REQUEST_FIELD == "seedance_stock_request"
    results = {}
    for name, flat, options in cases():
        assert name not in results, name
        original = copy.deepcopy(flat)
        try:
            envelope = await wire.build_stock_request(flat, **{"cloud_host": HOST, **options})
        except ValueError:
            results[name] = None
        else:
            legacy = None
            if not options.get("private") and "draft_job_id" not in flat:
                legacy = wire.legacy_project_request(flat, envelope)
            results[name] = encode([envelope, legacy])
        assert encode(flat) == encode(original), f"{name} mutated the input"
    assert not attempts, attempts
    assert results["text-False"] and results["all-50"] and results["mixed-proofs"]
    assert results["bad-task"] is None and results["bad-host"] is None and results["final-bad-parent-True"] is None
    output.write_text(encode(results), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true", help="Compare the pinned adapter across Standard versions only")
    parser.add_argument("--standard", type=Path, default=Path.home() /
                        "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard")
    parser.add_argument("--sdk-python", type=Path, default=Path(os.environ["LOCALAPPDATA"]) /
                        "ai.griptape.nodes.desktop/current/resources/engine-bundle/python/python.exe")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if not os.environ.get("HMB_RUN_TEMP"):
        parser.error("Use python -B tools/run_hmb_task.py")
    target = Path(os.environ["HMB_RUN_TEMP"]).resolve() / "wire"
    target.mkdir()
    reference_root = target / "baseline"
    reference_root.mkdir()
    archive = args.archive.read_bytes()
    if sha256(archive).hexdigest() != PACKAGE_SHA:
        raise ValueError("Unexpected LocalSave archive")
    with ZipFile(BytesIO(archive)) as zf:
        for name in (FILE, "_hmb_seedance_managed.py", "_hmb_native_video_transport.py", "_hmb_my_box.py"):
            (reference_root / name).write_bytes(zf.read("HMB_GP_Production/" + name))
    del archive
    source_hash = sha256((ROOT / FILE).read_bytes()).hexdigest()
    standard = args.standard.resolve(strict=True)
    paths = {"installed": standard}
    for version, commit in COMMITS.items():
        stage = target / version
        bundle = stage.with_suffix(".zip")
        git = ["git", "--no-optional-locks", "-c", "protocol.allow=never",
               "-c", "safe.directory=" + standard.as_posix(), "-C", str(standard)]
        actual = subprocess.check_output([*git, "rev-parse", "--verify", f"v{version}^{{commit}}"], text=True)
        if actual.strip() != commit:
            raise ValueError(f"Unexpected Standard tag v{version}")
        subprocess.run([*git, "archive", "--format=zip", "--output=" + str(bundle), commit, "--",
                        "griptape_nodes_library", "griptape_nodes_library.json", "pyproject.toml"], check=True)
        with ZipFile(bundle) as zf:
            zf.extractall(stage)
        paths[version] = stage
    for label, folder in paths.items():
        manifest = json.loads((folder / "griptape_nodes_library.json").read_text(encoding="utf-8-sig"))
        version = manifest["metadata"]["library_version"]
        if label != "installed" and label != version:
            raise ValueError(f"Unexpected Standard version {version!r}")
        stock = folder / "griptape_nodes_library/video/seedance_2_5_video_generation.py"
        print(label, version, "Stock SHA256", sha256(stock.read_bytes()).hexdigest(), flush=True)
    if not args.baseline:
        paths = {"candidate": None, **paths}
    dependencies = standard / ".venv/Lib/site-packages"

    def evaluate(label):
        work = target / ("run-" + label)
        work.mkdir()
        env = {k: v for k, v in os.environ.items() if k.upper() in (
            "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")}
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                    "XDG_DATA_HOME", "XDG_STATE_HOME", "GTN_CONFIG_WORKSPACE_DIRECTORY", "GTN_ENGINE_CONFIG_DIR",
                    "GTN_ENGINE_STATE_DIR", "GTN_ENGINE_DATA_DIR", "TEMP", "TMP", "TMPDIR", "HMB_RUN_TEMP"):
            (work / key).mkdir()
            env[key] = str(work / key)
        staged = paths[label]
        adapter = ROOT if staged is None else reference_root
        filename = work / "responses.json"
        subprocess.run([str(args.sdk_python), "-I", "-X", "utf8", "-B", str(Path(__file__).resolve()),
                        "--worker", str(adapter), str(staged or ""), str(dependencies), str(filename)],
                       cwd=work, env=env, check=True, timeout=150)
        return json.loads(filename.read_text(encoding="utf-8"))

    with ThreadPoolExecutor(max_workers=2) as pool:
        matrix = dict(zip(paths, pool.map(evaluate, paths), strict=True))
    if source_hash != sha256((ROOT / FILE).read_bytes()).hexdigest():
        raise RuntimeError("Adapter changed during comparison. Run again.")
    expected = matrix["installed"]
    failed = False
    for label, result in matrix.items():
        assert result.keys() == expected.keys()
        changed = [k for k in expected if expected[k] != result[k]]
        if changed:
            failed = True
            for k in changed[:20]:
                cause = "accepted extra" if expected[k] is None else "rejected extra" if result[k] is None else "wire mismatch"
                print(label, k, cause)
        print(label, "cases", len(result), "rejected", sum(v is None for v in result.values()), "mismatches", len(changed))
    if failed:
        raise SystemExit(1)
    print("Seedance wire parity PASS", "baseline only" if args.baseline else "candidate " + source_hash,
          "network attempts 0")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        adapter, standard, dependencies, output = sys.argv[2:]
        asyncio.run(worker(Path(adapter), Path(standard) if standard else None, Path(dependencies), Path(output)))
    else:
        main()
