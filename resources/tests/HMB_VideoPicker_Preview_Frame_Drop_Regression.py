"""Real FFmpeg, synthetic frames, isolated Shots. No host, DCC or network."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
from urllib.parse import quote

ROOT = Path(os.environ.get("HMB_PICKER_TEST_ROOT", Path(__file__).resolve().parents[2])).resolve(strict=True)
sys.path.insert(0, str(ROOT))
import HMBVideoPickerLibrary as picker


def ffmpeg(*args):
    binary = picker._find_ffmpeg()
    assert binary, "This media fixture needs the packaged FFmpeg or FFMPEG_PATH"
    return subprocess.run([str(binary), "-nostdin", "-v", "error", *args], check=True,
                          stdout=subprocess.PIPE, timeout=20, creationflags=picker._creation_flags()).stdout


def render(path, variable=False):
    ffmpeg("-f", "lavfi", "-i", "testsrc2=d=1.2:r=10:s=320x200",
           *(["-vf", r"select=eq(n\,0)+eq(n\,1)+eq(n\,7)+eq(n\,11)", "-fps_mode", "vfr"] if variable else []),
           "-c:v", "libx264", "-bf", "0", str(path))


def expected(path, index):
    return ffmpeg("-i", str(path), "-vf", rf"select=eq(n\,{index})", "-frames:v", "1",
                  "-c:v", "png", "-f", "image2pipe", "pipe:1")


def url(path):
    # Mirror _external_media_url so '#' in a folder or filename cannot hide the version query.
    encoded = quote(path.as_posix().lstrip("/"), safe="/:")
    return f"http://127.0.0.1:1234/external/{encoded}?v={path.stat().st_mtime_ns}"


def verify(projects):
    assert Path(picker.__file__).parent == ROOT
    shot = projects / "show/pipelines/shot/ai_shot/e206s001c002__"
    scene = shot / "source/20261214/test.mb"
    scene.parent.mkdir(parents=True)
    scene.touch()
    images = shot / "image"
    movie = scene.parent / "sample #1.mp4"
    other = projects / "other.mp4"
    render(movie)
    render(other, True)
    for path, times in [(movie, [(0, 0), (300000, 3), (399998, 3), (1200000, 11)]),
                        (other, [(0, 0), (622000, 1), (700000, 2), (1080000, 2), (1200000, 3)])]:
        for timestamp, index in times:
            assert picker._extract_paused_preview(path, timestamp, 1200000) == (index, expected(path, index))
    for rate, divisor in (("24", 1), ("24000/1001", 1001)):
        fractional = projects / f"fractional-{divisor}.mp4"
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=r={rate}:s=320x200",
               "-frames:v", "24", "-c:v", "libx264", str(fractional))
        duration = 1000000 if divisor == 1 else 1001000
        for index in (1, 7, 23):
            timestamp = index * duration // 24  # Chromium truncates HTMLMediaElement.currentTime.
            assert picker._extract_paused_preview(fractional, timestamp, duration) == (index, expected(fractional, index))

    node = picker.HMBVideoPickerLibrary(name="Paused movie")
    state = picker._append_video_asset({"scene_path": str(scene)}, {
        "video_uid": "displayed", "video_path": str(movie), "project_video_path": str(other),
        "video_url": url(movie), "source_fps": 10, "decoded_frame_count": 12,
        "start_frame": 101, "end_frame": 112,
    }, defer_thumbnail=True)
    owner = state["active_picker_shot_uuid"]
    payload = {"picker_shot_uuid": owner, "video_uid": "displayed", "channel_uuid": "", "bound_shot_uuid": "",
               "paused": True, "original": False, "time_us": 370000, "duration_us": 1200000,
               "start_frame": 101, "fps": 10, "source_version": str(movie.stat().st_mtime_ns),
               "source_signature": "", "x": 0, "y": -15.5, "drop_selection": "hmb-image-canvas-drop-" + "1" * 32}
    command = {"action": "preview_frame_to_loader", "action_id": "drag",
               "runtime_instance_id": node._hmb_runtime_instance_id, "payload": payload}
    with (patch.object(picker, "PRODUCTION_PROJECTS_ROOT", projects.as_posix()),
          patch.object(picker, "_external_media_url", side_effect=url),
          patch.object(picker, "_find_mayabatch", side_effect=AssertionError("Unexpected DCC lookup")),
          patch.object(node, "_picker_state", return_value=state),
          patch.object(node, "_write_state") as write,
          patch("_hmb_node_controls.create_image_canvas_loader", autospec=True) as loader):
        def reject(**changes):
            before = list(images.iterdir()) if images.exists() else []
            try:
                node._snapshot_to_loader({**payload, **changes}, preview_frame=True)
            except (ValueError, FileExistsError):
                pass
            else:
                raise AssertionError(f"Unexpectedly exported {changes!r}")
            assert before == (list(images.iterdir()) if images.exists() else [])
            loader.assert_not_called()

        for field, invalid in (("video_uid", "stale"), ("source_version", "0"), ("paused", False),
                               ("start_frame", 1), ("fps", 24), ("time_us", -1), ("time_us", 1200001),
                               ("time_us", True), ("duration_us", 3000000), ("original", True),
                               ("channel_uuid", "other"), ("picker_shot_uuid", ""), ("x", float("nan"))):
            reject(**{field: invalid})
        with patch.object(node, "_hmb_pending_operation_id", "busy"):
            reject()
        with patch.dict(state, viewport_mode="snapshot"):
            reject()
        with patch.dict(state["videos"][0], video_url="", thumbnail_source_signature=picker._video_thumbnail_signature(movie)):
            # The unversioned local URL is pinned to the exact visible card, never another readable fallback.
            request = {**payload, "source_version": "", "source_signature": picker._video_thumbnail_signature(movie)}
            reject(**request)
            with patch.dict(state["videos"][0], project_video_path=""):
                assert node._preview_frame_drop_record(request)[0] == movie
        with patch.dict(state, scene_path=""):
            assert node._preview_frame_drop_record(payload)[1] == shot
            with patch.dict(state["videos"][0], video_url=url(other)):
                alternate = {**payload, "source_version": str(other.stat().st_mtime_ns)}
                reject(**alternate)
                with (patch.dict(state, channel_uuid=owner),
                      patch.object(picker, "_picker_shot_source_identity", return_value=("show", shot.name))):
                    assert node._preview_frame_drop_record({**alternate, "channel_uuid": owner})[:2] == (other, shot)
        assert not images.exists()
        original = picker._original_preview_paths(scene)[0]
        original.parent.mkdir()
        shutil.copyfile(movie, original)
        with patch.dict(state, original_preview_enabled=True, original_video_path=str(original),
                        original_video_url=url(original), original_metadata={"start_frame": 101, "fps": 10}):
            request = {**payload, "original": True, "source_version": str(original.stat().st_mtime_ns)}
            assert node._preview_frame_drop_record(request)[0] == original
            with patch.dict(state, original_video_path=str(movie)):
                reject(**request)
        with patch.object(node, "_picker_state", side_effect=[state, {**state, "preview_video_uid": "changed"}]):
            reject()
        loader.side_effect = RuntimeError("Synthetic Loader rejection")
        with patch.object(picker, "_diagnostic_exception"):
            node._handle_picker_command({**command, "action_id": "failed"})
        loader.assert_called_once()
        assert not list(images.iterdir())
        loader.reset_mock()
        loader.side_effect = None
        write.reset_mock()
        node._handle_picker_command({**command, "runtime_instance_id": "retired"})
        loader.assert_not_called()
        node._handle_picker_command(command)
        node._handle_picker_command(command)
        result = images / "e206s001c002__snapshot_preview_f104_111111111111.png"
        assert result.read_bytes() == expected(movie, 3)
        loader.assert_called_once_with(node, result, 0, -15.5, drop_selection=payload["drop_selection"],
                                       snapshot_sha256=hashlib.sha256(result.read_bytes()).hexdigest())
        write.assert_not_called()
        loader.reset_mock()
        before = result.stat().st_mtime_ns
        reject()
        assert result.stat().st_mtime_ns == before and list(images.iterdir()) == [result]
        shutil.copyfile(other, movie)
        reject()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hmb-preview-frame-") as folder:
        verify(Path(folder).resolve(strict=True))
    print("PASS preview frame drop: CFR/VFR/EOF PNG equality, Shot ownership, Original, stale, rollback, duplicate")
