from __future__ import annotations

"""Seedance media memory/preflight regression for v0.6.46 local testing."""

import base64
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import wave
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs


install_clean_ci_griptape_stubs()


ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "HMBSeedanceGeneration.py"
SPEC = importlib.util.spec_from_file_location(
    "hmb_seedance_media_preflight_regression",
    TARGET,
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Could not load regression target: {TARGET}")
seedance = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = seedance
SPEC.loader.exec_module(seedance)


def expected_proof(content: bytes) -> str:
    return f"#hmb-v1={hashlib.sha256(content).hexdigest()}:{len(content)}"


def check_saved_manual_reference_slots():
    node = object.__new__(seedance.HMBSeedanceGeneration)
    videos = {f"reference_video_{i}": f"saved-{i}.mp4" for i in range(1, 4)}
    values = {
        "model_id": seedance.SEEDANCE_2_5_MODEL_ID,
        seedance.TASK_PARAMETER: seedance.TASK_REFERENCE_TO_VIDEO,
        "first_frame": "old-first.png", "last_frame": "old-last.png", **videos,
    }
    lists = {"reference_images": [], seedance.VIDEO_REFERENCES_PARAMETER: [], "reference_audio": []}
    node.get_parameter_value = values.get
    node._draft_only_mode = lambda: True
    node._get_list_input = lists.__getitem__
    node._list_input_is_authoritative = lambda name: False
    paths = node._selected_manual_reference_paths()
    labels = node._selected_manual_reference_paths(slot_labels=True)
    assert {labels[key]: path for key, path in paths.items()} == videos
    values["reference_video_1"] = None
    assert list(node._selected_manual_reference_paths(slot_labels=True).values()) == [
        "reference_video_2", "reference_video_3",
    ]
    node._list_input_is_authoritative = lambda name: True
    assert not node._selected_manual_reference_paths()
    lists[seedance.VIDEO_REFERENCES_PARAMETER] = ["current.mp4"]
    assert list(node._selected_manual_reference_paths().values()) == ["current.mp4"]
    values[seedance.TASK_PARAMETER] = seedance.TASK_FIRST_LAST_FRAME
    assert list(node._selected_manual_reference_paths().values()) == ["old-first.png", "old-last.png"]
    values[seedance.TASK_PARAMETER] = seedance.TASK_TEXT_ONLY
    assert not node._selected_manual_reference_paths()


check_saved_manual_reference_slots()


def check_only_kling_ignores_saved_seedance_service():
    node = object.__new__(seedance.HMBSeedanceGeneration)
    service = "local_video_upload_service"
    values = {
        seedance.TASK_PARAMETER: seedance.TASK_TEXT_ONLY, "prompt": "Only route fixture",
        "resolution": "1080p", "duration": 5, "kling_audio_source": "stock",
    }
    node.get_parameter_value = values.get
    node.set_parameter_value = mock.Mock(side_effect=AssertionError("Validation edited the saved node"))
    node._synchronize_model_resolution = lambda: seedance.MODEL_ID_ALIASES[values["model_id"]]
    node._active_draft_final_context = lambda: None
    node._draft_source_record = lambda: {}
    node._get_list_input = lambda name: []
    node._list_input_is_authoritative = lambda name: True
    node._hmb_seedance_execution_mode = lambda: "only"
    node._hmb_shot_channel_subscription = lambda: {"enabled": False}
    node._shot_identity = lambda: {}
    node._manual_agent_prompt_source = lambda: None
    node._resolve_exact_shot_sound = lambda *args: ({}, [], {})
    node._private_destination_selected = lambda: False
    node._require_production_shot_code = lambda **kwargs: "e201s001c001__"
    node._only_browsed_shot_project = lambda: "superwings12"
    selection = {"project": {"project_id": "superwings12"}}
    capture = node._capture_imageasset_project_selection = mock.Mock(return_value=selection)

    for saved in seedance.LOCAL_VIDEO_UPLOAD_SERVICES:
        values.update(model_id=seedance.MODEL_NAME_KLING_4, local_video_upload_service=saved)
        preview = node._hmb_preflight_parameters(bound=False)
        runtime = node._get_parameters()
        assert preview[service] == runtime[service] == seedance.LOCAL_VIDEO_UPLOAD_GRIPTAPE, saved
        # Also cover an already prepared copy from before the model switch.
        for params in (preview, runtime, {**runtime, service: saved}):
            capture.reset_mock()
            resolved = node._resolve_exact_shot_generation_inputs(params)
            capture.assert_called_once_with()
            assert resolved["_hmb_imageasset_project_selection"] == selection
            assert node._require_local_kling_shot(resolved) == ("e201s001c001__", {})

        # Switch the same node back. Only managed Seedance may skip project selection.
        assert values[service] == saved
        values["model_id"] = seedance.MODEL_NAME_SEEDANCE_2_5
        runtime = node._get_parameters()
        assert node._hmb_preflight_parameters(bound=False)[service] == runtime[service] == saved
        capture.reset_mock()
        resolved = node._resolve_exact_shot_generation_inputs(runtime)
        if saved == seedance._managed_seedance.BYTEPLUS_USE_TOKEN:
            capture.assert_not_called()
            assert "project_id" not in resolved
        else:
            capture.assert_called_once_with()
            assert resolved["project_id"] == "superwings12"
        assert values[service] == saved


check_only_kling_ignores_saved_seedance_service()


def check_seedance_reference_video_originals():
    from _hmb_video_tools import _find_ffmpeg, probe_video

    def generate_video(path, source, *options):
        subprocess.run(
            [_find_ffmpeg(), "-nostdin", "-v", "error", "-f", "lavfi", "-i", source, *options, str(path)],
            check=True, timeout=30,
        )

    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        small = folder / "too-small.mp4"
        generate_video(small, "color=c=blue:s=640x360:r=24:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p")
        small_bytes = small.read_bytes()
        upload_path = seedance.HMBSeedanceGeneration._reference_video_upload_path
        model_25 = seedance.SEEDANCE_2_5_MODEL_ID
        normal_task = seedance.TASK_REFERENCE_TO_VIDEO

        node = object.__new__(seedance.HMBSeedanceGeneration)
        node.name = "Reference video byte parity"
        node._temporary_video_uploads = []

        uploaded = []

        def upload_file(*, path, file_content, timeout):
            uploaded.append((path, file_content))
            return "https://storage.example/reference.mov?b=%2f&a=2&a=1"

        cloud = SimpleNamespace(upload_file=upload_file)
        common = {"model_id": model_25, "_hmb_cloud_reference_proof_v1": True}

        try:
            node._prepare_video_references_for_run(
                {**common, "task": normal_task, "video_references": [str(small)]}, cloud_driver=cloud,
            )
        except ValueError as exc:
            message = str(exc)
            assert "참조 영상 1번" in message and small.name in message and "640×360" in message
        else:
            raise AssertionError("Out-of-bounds Seedance 2.5 video reached the upload path")
        assert not uploaded and small.read_bytes() == small_bytes

        heavy = folder / "Picker-original.mov"
        generate_video(
            heavy, "testsrc2=s=854x480:r=24:d=4",
            "-vf", "noise=alls=50:allf=t+u", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "0",
        )
        source_bytes = heavy.read_bytes()
        assert len(source_bytes) * 8 / 4 > 8_000_000  # Exceeds the former automatic transcode threshold.
        drafts_and_tasks = (
            (normal_task, seedance.DRAFT_ACTION_OFF, False),
            (normal_task, seedance.DRAFT_ACTION_PREVIEW, False),
            (seedance.TASK_VIDEO_EDITING, seedance.DRAFT_ACTION_OFF, False),
            (seedance.TASK_VIDEO_EXTENSION, seedance.DRAFT_ACTION_OFF, False),
            (normal_task, seedance.DRAFT_ACTION_OFF, True),
        )
        for task, draft_action, private_preview in drafts_and_tasks:
            ready = node._prepare_video_references_for_run({
                **common, "task": task, "draft_action": draft_action, "_private_draft_preview": private_preview,
                "video_references": [str(heavy)],
            }, cloud_driver=cloud)
            assert ready["video_references"] == [
                "https://storage.example/reference.mov?b=%2f&a=2&a=1" + expected_proof(source_bytes),
            ], (task, draft_action, private_preview)
        assert len(uploaded) == len(drafts_and_tasks)
        assert all(path.name == heavy.name and content == source_bytes for path, content in uploaded)
        assert heavy.read_bytes() == source_bytes
        with upload_path(heavy, model_25) as prepared:
            assert prepared == (heavy, 4_000_000)

        # Keep the same source bytes at every FPS boundary; only its probe metadata varies.
        metadata = probe_video(heavy)
        for frame_rate, allowed in ((23.79, False), (23.8, True), (24000 / 1001, True),
                                    (24, True), (24.2, True), (24.21, True),
                                    (60, True), (60.01, False)):
            prior_uploads = len(uploaded)
            with mock.patch("_hmb_video_tools.probe_video", return_value={**metadata, "frame_rate": frame_rate}):
                try:
                    result = node._prepare_video_references_for_run({
                        **common, "task": normal_task, "video_references": [str(heavy)],
                    }, cloud_driver=cloud)
                except ValueError as exc:
                    assert not allowed
                    assert "참조 영상 1번" in str(exc) and heavy.name in str(exc) and f"{frame_rate:g}fps" in str(exc)
                    assert len(uploaded) == prior_uploads
                else:
                    assert allowed and result["video_references"][0].endswith(expected_proof(source_bytes))
                    assert len(uploaded) == prior_uploads + 1
            assert heavy.read_bytes() == source_bytes

        for task, duration, allowed in (
            (normal_task, "1.999999", False),
            (normal_task, "2", True),
            (normal_task, "30", True),
            (normal_task, "30.000001", False),
            (seedance.TASK_VIDEO_EDITING, "3.999999", False),
            (seedance.TASK_VIDEO_EDITING, "4", True),
        ):
            prior_uploads = len(uploaded)
            with mock.patch("_hmb_video_tools.probe_video", return_value={**metadata, "duration_text": duration}):
                try:
                    result = node._prepare_video_references_for_run({
                        **common, "task": task, "video_references": [str(heavy)],
                    }, cloud_driver=cloud)
                except ValueError as exc:
                    assert not allowed
                    assert "참조 영상 1번" in str(exc) and heavy.name in str(exc) and "길이" in str(exc)
                    assert len(uploaded) == prior_uploads
                else:
                    assert allowed and result["video_references"][0].endswith(expected_proof(source_bytes))
                    assert len(uploaded) == prior_uploads + 1

        repeated = {**common, "task":normal_task, "video_references": [str(heavy)] * 3}
        with mock.patch("_hmb_video_tools.probe_video", return_value={**metadata, "duration_text": "10"}) as inspect:
            prior_uploads = len(uploaded)
            result = node._prepare_video_references_for_run(repeated, cloud_driver=cloud)
            assert inspect.call_count == 1 and len(uploaded) == prior_uploads + 1 and len(result["video_references"]) == 3
        with mock.patch("_hmb_video_tools.probe_video", return_value={**metadata, "duration_text": "10.000001"}) as inspect:
            prior_uploads = len(uploaded)
            try:
                node._prepare_video_references_for_run(repeated, cloud_driver=cloud)
            except ValueError as exc:
                assert "참조 영상 3번" in str(exc) and heavy.name in str(exc) and "합계" in str(exc)
                assert "30.000003초" in str(exc)
            else:
                raise AssertionError("Overlong aggregate reached the upload path")
            assert inspect.call_count == 1 and len(uploaded) == prior_uploads

        remote_video = "https://media.invalid/first-reference.mp4"

        async def read_remote_video(url, *, destination, **_):
            assert url == remote_video
            destination.write(small_bytes)
            return b""

        def mixed_video_metadata(path, **_):
            return {**metadata, "duration_text": "10" if path == heavy else "11"}

        # Local sources are opened first, but the failure must identify the
        # reference slot that crosses the limit in the Broker's wire order.
        with (
            mock.patch.object(node, "_download_external_media", side_effect=read_remote_video) as download,
            mock.patch("_hmb_video_tools.probe_video", side_effect=mixed_video_metadata) as inspect,
        ):
            prior_uploads = len(uploaded)
            try:
                node._prepare_video_references_for_run({
                    **common, "task": normal_task,
                    "video_references": [remote_video, str(heavy), str(heavy)],
                }, cloud_driver=cloud)
            except ValueError as exc:
                assert "참조 영상 3번" in str(exc) and heavy.name in str(exc) and "합계" in str(exc), str(exc)
            else:
                raise AssertionError("Overlong mixed references reached the upload path")
            assert download.await_count == 1 and inspect.call_count == 2 and len(uploaded) == prior_uploads
        assert heavy.read_bytes() == source_bytes

        for legacy_model in (seedance.SEEDANCE_2_0_MODEL_ID, seedance.SEEDANCE_2_0_FAST_MODEL_ID):
            try:
                with upload_path(small, legacy_model):
                    raise AssertionError("Retired model opened a new reference preparation")
            except ValueError as exc:
                assert "Only Seedance 2.5" in str(exc)
        assert small.read_bytes() == small_bytes


check_seedance_reference_video_originals()


def check_original_image_after_overwrite():
    generator = object.__new__(seedance.HMBSeedanceGeneration)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "same-reference.png"
        for color in ("red", "blue"):
            # Uncompressed PNGs of the same dimensions have the same byte length.
            Image.new("RGB", (1024, 768), color).save(path, compress_level=0)
            info = path.stat()
            if color == "blue":
                assert info.st_size == old_stat.st_size
                os.utime(path, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
            original = path.read_bytes()
            assert len(original) > 2 * 1024 * 1024
            with mock.patch.object(Image.Image, "save", side_effect=AssertionError("source PNG re-encoded")):
                data, mime, filename = generator._read_image_for_cloud_upload(str(path))
            assert (data, mime, filename) == (original, "image/png", path.name)
            with Image.open(BytesIO(data)) as decoded:
                assert decoded.size == (1024, 768)
                assert decoded.getpixel((100, 100)) == ((255, 0, 0) if color == "red" else (0, 0, 255))
            if color == "red":
                old_stat, previous = info, data
            else:
                assert data != previous


check_original_image_after_overwrite()


def check_original_image_cloud_wire():
    node = object.__new__(seedance.HMBSeedanceGeneration)
    node.name = "Original Image Cloud Wire Regression"
    node._temporary_video_uploads = []
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        png, webp = folder / "source.png", folder / "source.webp"
        with Image.new("RGB", (1024, 768), (24, 105, 188)) as image:
            image.save(png, compress_level=0)
            image.save(webp, lossless=True)
        originals = {png.name: png.read_bytes(), webp.name: webp.read_bytes()}
        assert len(originals[png.name]) > 2 * 1024 * 1024

        def sign_upload(path):
            assert path.parent.parent == Path("artifact_url_storage")
            mime_headers = {"content-TYPE": "application/octet-stream", "X-MS-BLOB-Content-Type": "image/jpeg"}
            if path.suffix == ".png":
                return {"method": "PUT", "url": f"https://storage.example/{path.name}?proof=opaque",
                        "headers": {**mime_headers, "X-MS-Blob-Type": "BlockBlob"}}
            return {"method": "PUT", "url": f"https://fixture.blob.core.windows.net/{path.name}?proof=opaque",
                    "headers": mime_headers}

        def sign_download(path):
            return f"https://storage.example/{path.parent.name}/{path.name}?signed=opaque"

        driver = SimpleNamespace(
            create_signed_upload_url=mock.Mock(side_effect=sign_upload),
            create_signed_download_url=mock.Mock(side_effect=sign_download),
        )
        params = {
            "model_id": seedance.SEEDANCE_2_5_MODEL_ID, "_hmb_cloud_reference_proof_v1": True,
            "first_frame": str(png), "last_frame": str(webp),
            "reference_images": [str(webp), str(png), str(webp)],
        }
        def signed_put(client, method, url, **options):
            assert method == "PUT" and url.startswith("https://")
            assert not client.trust_env and not client.cookies and not options["follow_redirects"]
            client.cookies.set("unexpected", "test-value")
            return mock.Mock()

        with (
            mock.patch.object(seedance, "MAX_IMAGE_BYTES", len(originals[png.name]) + 1),
            mock.patch.object(seedance, "TemporaryDirectory", wraps=tempfile.TemporaryDirectory) as scratch,
            mock.patch.object(seedance.httpx.Client, "request", autospec=True, side_effect=signed_put) as put,
        ):
            ready = node._prepare_video_references_for_run(params, cloud_driver=driver)
        clients = [call.args[0] for call in put.call_args_list]
        assert len(clients) == 2 and clients[0] is clients[1] and clients[0].is_closed
        assert sum(call.kwargs.get("prefix") == "hmb-render-inputs-" for call in scratch.call_args_list) == 1
        keys = [call.args[0] for call in driver.create_signed_upload_url.call_args_list]
        assert [key.name for key in keys] == [png.name, webp.name]
        assert [call.args[0] for call in driver.create_signed_download_url.call_args_list] == keys
        cases = (("first_frame", "image/png"), ("last_frame", "image/webp"))
        for (slot, mime), key, call in zip(cases, keys, put.call_args_list, strict=True):
            source = originals[key.name]
            assert call.args[1] == "PUT" and call.kwargs["content"] == source
            headers = {name.lower(): value for name, value in call.kwargs["headers"].items()}
            assert len(headers) == len(call.kwargs["headers"])
            assert headers["content-type"] == headers["x-ms-blob-content-type"] == mime
            assert headers["content-length"] == str(len(source))
            assert ready[slot] == sign_download(key) + expected_proof(source)
        assert ready["reference_images"] == [ready["last_frame"], ready["first_frame"], ready["last_frame"]]
        assert params["reference_images"] == [str(webp), str(png), str(webp)]


check_original_image_cloud_wire()

assert callable(
    getattr(seedance.GriptapeCloudStorageDriver, "create_signed_upload_url", None)
)
assert callable(
    getattr(seedance.GriptapeCloudStorageDriver, "create_signed_download_url", None)
)


with tempfile.TemporaryDirectory() as temporary:
    folder = Path(temporary)

    # Chunk boundaries must remain Base64-canonical even when the final block
    # is not divisible by three.
    media = (bytes(range(256)) * 5000) + b"tail!"
    media_path = folder / "reference.wav"
    media_path.write_bytes(media)
    data_uri = seedance.HMBSeedanceGeneration._encode_local_media_data_uri(
        media_path,
        "audio/wav",
    )
    assert data_uri.startswith("data:audio/wav;base64,")
    assert base64.b64decode(data_uri.split(",", 1)[1], validate=True) == media

    # A saved filename can have the wrong extension without invalidating the image.
    mislabeled = folder / "saved.jpg"
    Image.new("RGB", (64, 48)).save(mislabeled, format="PNG")
    original = mislabeled.read_bytes()
    generator = seedance.HMBSeedanceGeneration
    assert generator._read_image_for_cloud_upload(str(mislabeled)) == (original, "image/png", "saved.png")
    prepared = generator._prepare_media_reference("image", str(mislabeled))
    assert prepared.startswith("data:image/png;base64,")
    assert base64.b64decode(prepared.partition(",")[2], validate=True) == original == mislabeled.read_bytes()
    try:
        generator._prepare_media_reference("image", prepared.replace("image/png", "image/jpeg", 1))
    except ValueError as exc:
        assert "different from its declared MIME type" in str(exc)
    else:
        raise AssertionError("A mismatched data URI must still be rejected")

    # Two individually valid images exceed the request envelope together. The
    # projection rejects them from stat data before either file is read/Base64'd.
    image_a = folder / "large-a.png"
    image_b = folder / "large-b.png"
    with image_a.open("wb") as stream:
        stream.truncate(seedance.MAX_IMAGE_BYTES - 1)
    with image_b.open("wb") as stream:
        stream.truncate(20 * 1024 * 1024)
    try:
        seedance.HMBSeedanceGeneration._preflight_broker_media_size(
            {"prompt": "bounded preflight"},
            (("image_urls", "image", [str(image_a), str(image_b)]),),
        )
    except ValueError as exc:
        assert "64 MB" in str(exc)
    else:
        raise AssertionError("Oversized cumulative media passed the early preflight")

    # Current Griptape hosts expose signed URL methods. Verify that the upload
    # consumes bounded chunks and never asks the compatibility bytes API.
    upload_media = (b"0123456789abcdef" * 140_000) + b"end"
    upload_path = folder / "streamed-reference.mp4"
    upload_path.write_bytes(upload_media)

    class SignedDriver:
        def __init__(self) -> None:
            self.upload_file_called = False

        def create_signed_upload_url(self, path: Path):
            assert path == Path("artifact_url_storage/probe/reference.mp4")
            return {
                "method": "PUT",
                "url": "https://storage.example/signed-upload",
                "headers": {"x-upload-token": "opaque"},
            }

        def create_signed_download_url(self, path: Path):
            assert path == Path("artifact_url_storage/probe/reference.mp4")
            return "https://storage.example/signed-download"

        def upload_file(self, **_kwargs):
            self.upload_file_called = True
            raise AssertionError("Streaming host fell back to whole-file upload")

    captured: dict = {}
    original_request = seedance.httpx.request

    def fake_request(
        method,
        url,
        *,
        content,
        headers,
        timeout,
        follow_redirects,
        trust_env,
    ):
        chunks = list(content)
        captured.update(
            method=method,
            url=url,
            chunks=chunks,
            headers=dict(headers),
            timeout=timeout,
            follow_redirects=follow_redirects,
            trust_env=trust_env,
        )
        return SimpleNamespace(raise_for_status=lambda: None)

    driver = SignedDriver()
    node = object.__new__(seedance.HMBSeedanceGeneration)
    remote_path = Path("artifact_url_storage/probe/reference.mp4")
    seedance.httpx.request = fake_request
    try:
        public_url = node._upload_local_video_to_griptape_cloud(
            driver,
            upload_path,
            remote_path,
        )
    finally:
        seedance.httpx.request = original_request

    assert public_url == "https://storage.example/signed-download"
    assert driver.upload_file_called is False
    assert b"".join(captured["chunks"]) == upload_media
    assert max(map(len, captured["chunks"])) <= seedance.CLOUD_UPLOAD_READ_CHUNK_BYTES
    assert captured["headers"]["Content-Length"] == str(len(upload_media))
    assert captured["timeout"] == 120.0
    assert captured["follow_redirects"] is False
    assert captured["trust_env"] is False

    download_url = "https://storage.example/reference.mp4?b=%2f%2B&a=2&a=1&sig=a%2Fb%3D"
    with (
        mock.patch.object(seedance.httpx, "request", side_effect=fake_request),
        mock.patch.object(driver, "create_signed_download_url", return_value=download_url) as sign,
        mock.patch.object(node, "_iter_local_video_upload_chunks", wraps=node._iter_local_video_upload_chunks) as reads,
    ):
        proven = node._upload_local_video_to_griptape_cloud(driver, upload_path, remote_path, cloud_proof_v1=True)
        reads.assert_called_once_with(upload_path)
        sign.assert_called_once_with(remote_path)
    assert proven == download_url + expected_proof(b"".join(captured["chunks"]))
    assert len(captured["chunks"]) > 1

    def partial_request(*_args, content, **_opts):
        next(iter(content))
        return SimpleNamespace(raise_for_status=lambda: None)
    interrupted_chunks = node._iter_local_video_upload_chunks(upload_path)
    with (
        mock.patch.object(seedance.httpx, "request", side_effect=partial_request),
        mock.patch.object(driver, "create_signed_download_url") as sign,
        mock.patch.object(node, "_iter_local_video_upload_chunks", return_value=interrupted_chunks),
    ):
        try:
            node._upload_local_video_to_griptape_cloud(driver, upload_path, remote_path, cloud_proof_v1=True)
        except RuntimeError as exc:
            assert "complete video reference upload body" in str(exc)
        else:
            raise AssertionError("A short signed upload received an evidence fragment")
        sign.assert_not_called()
    assert interrupted_chunks.gi_frame is None

    # httpx includes a full request URL in status exceptions. Signed Cloud/TOS
    # query credentials must never reach the node's public error/status output.
    signed_query_url = (
        "https://storage.example/private-upload.png?"
        "X-Amz-Credential=TEST_CREDENTIAL_MARKER&"
        "X-Amz-Signature=TEST_SIGNATURE_MARKER"
    )
    signed_request = seedance.httpx.Request("PUT", signed_query_url)
    signed_response = seedance.httpx.Response(
        403,
        request=signed_request,
    )
    try:
        signed_response.raise_for_status()
    except seedance.httpx.HTTPStatusError as exc:
        safe_error = seedance.HMBSeedanceGeneration._safe_exception_message(exc)
    else:
        raise AssertionError("Expected signed-upload HTTP status failure")
    assert "TEST_CREDENTIAL_MARKER" not in safe_error
    assert "TEST_SIGNATURE_MARKER" not in safe_error
    assert "https://storage.example/private-upload.png?[REDACTED]" in safe_error

    # One verified Cloud driver is shared by image and video preparation. Local
    # and remote inputs are staged by the same driver. Repeating a source
    # retains each slot but creates only one upload and cleanup lease.
    image_path = folder / "cloud-reference.png"
    image_stream = BytesIO()
    with Image.new("RGB", (32, 16), (24, 105, 188)) as image:
        image.save(image_stream, format="PNG")
    image_bytes = image_stream.getvalue()
    image_path.write_bytes(image_bytes)
    image_data_uri = (
        "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
    )

    class LegacyCloudDriver:
        def __init__(self) -> None:
            self.uploads: list[dict] = []
            self.deletes: list[Path] = []

        def upload_file(self, *, path: Path, file_content: bytes, timeout: float):
            self.uploads.append(
                {
                    "path": path,
                    "file_content": bytes(file_content),
                    "timeout": timeout,
                }
            )
            return f"https://storage.example/{path.parent.name}/{path.name}?signed=opaque"

        def delete_file(self, path: Path) -> None:
            self.deletes.append(path)

    cloud_driver = LegacyCloudDriver()
    cloud_node = object.__new__(seedance.HMBSeedanceGeneration)
    cloud_node.name = "Cloud Media Transport Regression"
    cloud_node._temporary_video_uploads = []
    cloud_node._temporary_tos_video_uploads = []
    cloud_node._create_gt_cloud_storage_driver = lambda: cloud_driver
    remote_image = "https://cdn.example/already-public.png"
    downloads = []
    async def read_remote(url, *, destination, **_kwargs):
        assert url == remote_image
        downloads.append(url)
        destination.write(image_bytes)
        return b""
    cloud_node._download_external_media = read_remote
    audio_stream = BytesIO()
    with wave.open(audio_stream, "wb") as track:
        track.setparams((1, 2, 16000, 1600, "NONE", "not compressed"))
        track.writeframes(bytes(1600 * 2))
    audio = audio_stream.getvalue()
    audio_uri = "data:audio/wav;base64," + base64.b64encode(audio).decode("ascii")
    cloud_params = {
        "model_id": seedance.SEEDANCE_2_5_MODEL_ID,
        "first_frame": str(image_path), "last_frame": str(image_path),
        "reference_images": [image_data_uri, remote_image, {"url":remote_image}, {"path":str(image_path)}],
        "reference_audio": [audio_uri, audio_uri], "video_reference_slots": [str(upload_path), str(upload_path)],
        "auto_publish_local_videos": False, "local_video_upload_service": seedance.LOCAL_VIDEO_UPLOAD_GRIPTAPE,
    }
    with (
        mock.patch.object(cloud_node, "_reference_video_upload_path", side_effect=lambda path, model, **kwargs: nullcontext((path, 4_000_000))) as staged_video,
        mock.patch.object(cloud_node, "_read_image_for_cloud_upload", wraps=cloud_node._read_image_for_cloud_upload) as read_image,
        mock.patch.object(seedance, "MAX_IMAGE_BYTES", len(image_bytes) + 1),
        mock.patch.object(seedance, "TemporaryDirectory", wraps=tempfile.TemporaryDirectory) as scratch,
    ):
        ready = cloud_node._prepare_video_references_for_run(cloud_params)
    urls = [ready["first_frame"], ready["last_frame"], *ready["reference_images"],
            *ready["video_references"], *ready["reference_audio"]]
    assert len(urls) == 10
    assert all(url.startswith("https://storage.example/") for url in urls)
    assert ready["first_frame"] == ready["last_frame"] == ready["reference_images"][3]
    assert ready["reference_images"][1] == ready["reference_images"][2]
    assert ready["reference_images"][1] != ready["reference_images"][0]
    assert ready["video_references"][0] == ready["video_references"][1]
    assert ready["reference_audio"][0] == ready["reference_audio"][1]
    assert downloads == [remote_image] and staged_video.call_count == 1
    assert read_image.call_count == 3  # Path, distinct inline source, downloaded URL.
    assert sum(call.args[0] == str(image_path) for call in read_image.call_args_list) == 1
    assert len(cloud_driver.uploads) == len(cloud_node._temporary_video_uploads) == 5
    assert sum(call.kwargs.get("prefix") == "hmb-render-inputs-" for call in scratch.call_args_list) == 1
    assert cloud_params["first_frame"] == str(image_path) and cloud_params["reference_images"][2] == {"url":remote_image}
    assert [upload["file_content"] for upload in cloud_driver.uploads[:3]] == [image_bytes] * 3
    assert cloud_driver.uploads[3]["file_content"] == upload_media
    assert cloud_driver.uploads[-1]["file_content"] == audio
    assert all("#" not in url for url in urls)

    # Proofs for each slot use the original image bytes that this driver received.
    proof_driver = LegacyCloudDriver()
    with mock.patch.object(
        cloud_node, "_reference_video_upload_path", side_effect=lambda path, model, **kwargs: nullcontext((path, 4_000_000)),
    ):
        tested = cloud_node._prepare_video_references_for_run(
            dict(cloud_params, _hmb_cloud_reference_proof_v1=True), cloud_driver=proof_driver,
        )
    assert len(proof_driver.uploads) == 5
    proofs = []
    for entry in proof_driver.uploads:
        path, body = entry["path"], entry["file_content"]
        url = f"https://storage.example/{path.parent.name}/{path.name}?signed=opaque"
        proofs.append(url + expected_proof(body))
    assert tested["first_frame"] == tested["last_frame"] == proofs[0]
    assert tested["reference_images"] == [proofs[1], proofs[2], proofs[2], proofs[0]]
    assert tested["video_references"] == [proofs[3], proofs[3]]
    assert tested["reference_audio"] == [proofs[4], proofs[4]] and proof_driver.uploads[4]["file_content"] == audio
    # Only references on the final wire are in the journal. An object may occupy multiple slots.
    wire_payload = {field: tested[key] for field, key in (("image_urls", "reference_images"),
                    ("video_urls", "video_references"), ("audio_urls", "reference_audio"))}
    old_handles = cloud_node._hmb_cloud_proof_handles.copy()
    with mock.patch.dict("os.environ", {"APPDATA": str(folder)}):
        lease = cloud_node._bind_temporary_reference_lease(None, "https://broker.example", "hmb-fixture-upload", wire_payload)
        text = seedance._reference_leases._journal_path(lease).read_text(encoding="utf8")
    rows = json.loads(text)["upload_manifest"]
    assert "signed=opaque" not in text and "https://storage.example" not in text and str(folder) not in text
    assert not cloud_node._hmb_cloud_proof_handles
    expected = []
    for field, values in wire_payload.items():
        for slot, value in enumerate(values, 1):
            p = Path(old_handles[value])
            upload = next(entry for entry in proof_driver.uploads if entry["path"] == p)
            body = upload["file_content"]
            expected.append(dict(field=field, slot=slot, object_uid=p.parent.name,
                                 filename=p.name, sha256=hashlib.sha256(body).hexdigest(), bytes=len(body)))
    assert expected == rows
    # An invalid final image must fail the whole preparation before any render payload exists.
    # In particular, losing @image7 must never turn a seven-slot request into a six-slot render.
    empty_image = folder / "empty-final-reference.png"
    empty_image.write_bytes(b"")
    for invalid in (folder / "missing-final-reference.png", empty_image):
        staged = LegacyCloudDriver()
        try:
            cloud_node._prepare_video_references_for_run({
                "model_id": seedance.SEEDANCE_2_5_MODEL_ID, "_hmb_cloud_reference_proof_v1": True,
                "reference_images": [str(image_path)] * 6 + [str(invalid)],
            }, cloud_driver=staged)
        except (ValueError, RuntimeError, FileNotFoundError, OSError):
            assert not staged.uploads
        else:
            raise AssertionError("The last missing or empty reference allowed a shortened render request")
    for entry in proof_driver.uploads[:3]:
        assert entry["path"].suffix == ".png" and entry["file_content"] == image_bytes

    signed_bytes_driver = SimpleNamespace(
        create_signed_upload_url=lambda _path: {"method": "PUT", "url": "https://storage.example/upload"},
        create_signed_download_url=mock.Mock(return_value=download_url),
    )
    with mock.patch.object(seedance.httpx, "request") as put:
        for entry in (proof_driver.uploads[0], proof_driver.uploads[-1]):
            body = entry["file_content"]
            result = cloud_node._upload_cloud_reference_bytes(
                signed_bytes_driver, body, entry["path"].name, cloud_proof_v1=True,
            )
            assert put.call_args.kwargs["content"] is body
            assert put.call_args.kwargs["headers"]["Content-Length"] == str(len(body))
            assert result == download_url + expected_proof(body)
        signed_bytes_driver.create_signed_download_url.reset_mock()
        put.return_value.raise_for_status.side_effect = RuntimeError("simulated HTTP failure")
        try:
            cloud_node._upload_cloud_reference_bytes(signed_bytes_driver, audio, "clip.wav", cloud_proof_v1=True)
        except RuntimeError as exc:
            assert str(exc) == "simulated HTTP failure"
        else:
            raise AssertionError("Failed upload received a signed download URL")
        signed_bytes_driver.create_signed_download_url.assert_not_called()
    assert cloud_params["reference_images"] == [image_data_uri, remote_image, {"url":remote_image}, {"path":str(image_path)}]
    try:
        cloud_node._prepare_video_references_for_run(dict(cloud_params, video_reference_slots=[]), cloud_driver=None)
    except RuntimeError as exc:
        assert "Griptape Cloud" in str(exc)
    else:
        raise AssertionError("Missing Cloud driver allowed a render transport fallback")
    try:
        cloud_node._prepare_video_references_for_run(dict(cloud_params, first_frame="asset://opaque"))
    except ValueError as exc:
        assert "asset://" in str(exc)
    else:
        raise AssertionError("Opaque provider asset passed through without a source file")

    # Cloud readiness is one atomic credential+accessible-bucket contract.
    # A blank explicit bucket may resolve the account default. Missing auth or
    # an inaccessible configured bucket blocks preparation of render references.
    class ReadinessSecrets:
        def __init__(self, values: dict[str, str]) -> None:
            self.values = dict(values)

        def get_secret(self, name: str, *, should_error_on_not_found: bool = False):
            del should_error_on_not_found
            return self.values.get(name)

    class ReadinessStorageDriver:
        explicit_accessible = True
        default_bucket = "default-bucket"
        bucket_checks: list[str] = []
        default_calls = 0

        @classmethod
        def bucket_exists(cls, bucket_id: str, **_kwargs):
            cls.bucket_checks.append(bucket_id)
            return cls.explicit_accessible

        @classmethod
        def get_default_bucket_id(cls, **_kwargs):
            cls.default_calls += 1
            return cls.default_bucket

        def __init__(
            self,
            config_manager,
            *,
            bucket_id: str,
            api_key: str | None = None,
            **kwargs,
        ) -> None:
            self.config_manager = config_manager
            self.kwargs = {
                "bucket_id": bucket_id,
                "api_key": api_key,
                **kwargs,
            }

    class LegacyReadinessStorageDriver(ReadinessStorageDriver):
        def __init__(
            self,
            *,
            workspace_directory,
            bucket_id: str,
            api_key: str | None = None,
            **kwargs,
        ) -> None:
            self.workspace_directory = workspace_directory
            self.kwargs = dict(kwargs)
            self.kwargs.update(
                {
                    "bucket_id": bucket_id,
                    "api_key": api_key,
                }
            )

    original_nodes = seedance.GriptapeNodes
    original_driver_class = seedance.GriptapeCloudStorageDriver
    original_resolver = seedance.resolve_cloud_credential
    original_base_url = seedance.os.environ.get("GT_CLOUD_BASE_URL")
    readiness_values = {
        seedance.GT_CLOUD_API_KEY_SECRET: "credential-value",
        seedance.GT_CLOUD_BUCKET_ID_SECRET: "explicit-bucket",
    }
    readiness_secrets = ReadinessSecrets(readiness_values)
    readiness_config_manager = SimpleNamespace(workspace_path=folder)
    seedance.GriptapeNodes = SimpleNamespace(
        SecretsManager=lambda: readiness_secrets,
        ConfigManager=lambda: readiness_config_manager,
    )
    seedance.GriptapeCloudStorageDriver = ReadinessStorageDriver
    seedance.resolve_cloud_credential = (
        lambda manager, *, secret_name: manager.get_secret(
            secret_name,
            should_error_on_not_found=False,
        )
    )
    readiness_node = object.__new__(seedance.HMBSeedanceGeneration)
    readiness_node.name = "Cloud Readiness Regression"
    try:
        seedance.os.environ["GT_CLOUD_BASE_URL"] = "https://cloud.griptape.ai"
        explicit_driver = readiness_node._create_gt_cloud_storage_driver()
        assert explicit_driver.config_manager is readiness_config_manager
        assert explicit_driver.kwargs["bucket_id"] == "explicit-bucket"
        assert explicit_driver.kwargs["api_key"] == "credential-value"
        assert explicit_driver.kwargs["base_url"] == "https://cloud.griptape.ai"
        assert explicit_driver.kwargs["request_timeout"] == 30.0
        assert ReadinessStorageDriver.bucket_checks == ["explicit-bucket"]

        seedance.GriptapeCloudStorageDriver = LegacyReadinessStorageDriver
        legacy_driver = readiness_node._create_gt_cloud_storage_driver()
        assert legacy_driver.workspace_directory == folder
        assert legacy_driver.kwargs["bucket_id"] == "explicit-bucket"
        seedance.GriptapeCloudStorageDriver = ReadinessStorageDriver

        readiness_values.pop(seedance.GT_CLOUD_BUCKET_ID_SECRET)
        readiness_secrets.values = dict(readiness_values)
        default_driver = readiness_node._create_gt_cloud_storage_driver()
        assert default_driver.kwargs["bucket_id"] == "default-bucket"
        assert ReadinessStorageDriver.default_calls == 1

        readiness_values.pop(seedance.GT_CLOUD_API_KEY_SECRET)
        readiness_secrets.values = dict(readiness_values)
        assert readiness_node._try_create_gt_cloud_storage_driver() is None

        readiness_values.update(
            {
                seedance.GT_CLOUD_API_KEY_SECRET: "credential-value",
                seedance.GT_CLOUD_BUCKET_ID_SECRET: "inaccessible-bucket",
            }
        )
        readiness_secrets.values = dict(readiness_values)
        ReadinessStorageDriver.explicit_accessible = False
        assert readiness_node._try_create_gt_cloud_storage_driver() is None

        for invalid_url in (
            "http://storage.example/object",
            "https://localhost/object",
            "https://user:password@storage.example/object",
            "https://storage.example/object#fragment",
        ):
            try:
                readiness_node._require_cloud_https_url(
                    invalid_url,
                    label="download",
                )
            except RuntimeError:
                pass
            else:
                raise AssertionError(
                    f"Unsafe Cloud media URL was accepted: {invalid_url}"
                )

        seedance.os.environ["GT_CLOUD_BASE_URL"] = "http://cloud.griptape.ai"
        assert readiness_node._try_create_gt_cloud_storage_driver() is None
    finally:
        seedance.GriptapeNodes = original_nodes
        seedance.GriptapeCloudStorageDriver = original_driver_class
        seedance.resolve_cloud_credential = original_resolver
        if original_base_url is None:
            seedance.os.environ.pop("GT_CLOUD_BASE_URL", None)
        else:
            seedance.os.environ["GT_CLOUD_BASE_URL"] = original_base_url


# The Broker transport is the single exact JSON serialization/size boundary.
# A request exactly at the limit is sent byte-for-byte, while the next smaller
# limit rejects the same body before the opener (and therefore the network) is
# touched.  This keeps the early media projection without materializing and
# serializing the final Base64 request a second time in the node builder.
transport_payload = {
    "prompt": "single serialization boundary",
    "image_urls": ["data:image/png;base64,QUJDRA=="],
}
expected_transport_body = json.dumps(
    transport_payload,
    ensure_ascii=False,
    separators=(",", ":"),
).encode("utf-8")


class BrokerResponse:
    status = 200

    def __init__(self, url: str) -> None:
        self._url = url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self) -> str:
        return self._url

    def read(self, _limit: int) -> bytes:
        return b'{"status":"accepted"}'


class CapturingOpener:
    def __init__(self) -> None:
        self.requests = []

    def open(self, request, *, timeout: float):
        self.requests.append((request, timeout))
        return BrokerResponse(request.full_url)


original_request_limit = seedance.MAX_REQUEST_BYTES
original_load_token = seedance._broker_load_token
capturing_opener = CapturingOpener()
transport_broker = "https://media-preflight.example/GripTapeServer"
token_endpoints = []


def load_fixture_token(*, server_url: str) -> str:
    assert server_url == transport_broker, (
        "Media submission must request credentials for its frozen Broker gateway."
    )
    token_endpoints.append(server_url)
    return "regression-token"


seedance._broker_transport.MAX_REQUEST_BYTES = len(expected_transport_body)
seedance._broker_transport._broker_load_token = load_fixture_token
try:
    bridge = seedance._HMBAIBrokerBridge(opener=capturing_opener, server_url=transport_broker)
    response = bridge._request_json(
        "POST",
        "/api/v1/generate/video",
        payload=transport_payload,
        timeout=3.0,
        submission=True,
    )
    assert response == {"status": "accepted", "_http_status": 200}
    assert len(capturing_opener.requests) == 1
    sent_request, sent_timeout = capturing_opener.requests[0]
    assert sent_request.full_url == transport_broker + "/api/v1/generate/video"
    assert sent_request.get_header("Authorization") == "Bearer regression-token"
    assert sent_request.data == expected_transport_body
    assert sent_timeout == 3.0
    assert token_endpoints == [transport_broker]

    seedance._broker_transport.MAX_REQUEST_BYTES = len(expected_transport_body) - 1
    try:
        bridge._request_json(
            "POST",
            "/api/v1/generate/video",
            payload=transport_payload,
            timeout=3.0,
            submission=True,
        )
    except ValueError as exc:
        assert "64 MB" in str(exc)
    else:
        raise AssertionError("Oversized exact Broker body reached the opener")
    assert len(capturing_opener.requests) == 1
    assert token_endpoints and set(token_endpoints) == {transport_broker}, (
        "Every credential lookup, including rejected media, must keep its explicit Broker gateway."
    )
finally:
    seedance._broker_transport.MAX_REQUEST_BYTES = original_request_limit
    seedance._broker_transport._broker_load_token = original_load_token

print("HMB Seedance media preflight/streaming regression: PASS")
