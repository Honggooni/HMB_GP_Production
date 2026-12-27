from __future__ import annotations

from contextlib import suppress
from concurrent.futures import ThreadPoolExecutor
import copy
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import uuid


ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "HMBVideoPickerLibrary.py"
SPEC = importlib.util.spec_from_file_location(
    "hmb_video_picker_thumbnail_backfill_regression",
    TARGET,
)
assert SPEC is not None and SPEC.loader is not None
picker = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = picker
SPEC.loader.exec_module(picker)


module_names = (
    "griptape_nodes",
    "griptape_nodes.retained_mode",
    "griptape_nodes.retained_mode.griptape_nodes",
)
saved_modules = {name: sys.modules.get(name) for name in module_names}
saved_run = picker.subprocess.run
saved_find_ffmpeg = picker._find_ffmpeg
saved_external_media_url = picker._external_media_url
saved_player_metadata = picker._local_video_player_metadata

published_static_files: list[tuple[bytes, str]] = []


class FakeStaticFilesManager:
    def save_static_file(self, value, filename):
        published_static_files.append((bytes(value), str(filename)))
        return f"http://127.0.0.1:9888/workspace/static_files/{filename}"


class FakeGriptapeNodes:
    StaticFilesManager = FakeStaticFilesManager


package = ModuleType(module_names[0])
package.__path__ = []
retained = ModuleType(module_names[1])
retained.__path__ = []
leaf = ModuleType(module_names[2])
leaf.GriptapeNodes = FakeGriptapeNodes


def install_fake_static_manager() -> None:
    sys.modules[module_names[0]] = package
    sys.modules[module_names[1]] = retained
    sys.modules[module_names[2]] = leaf


def reset_thumbnail_cache() -> None:
    picker._VIDEO_THUMBNAIL_URLS.clear()
    picker._VIDEO_THUMBNAIL_ATTEMPTED.clear()
    picker._VIDEO_THUMBNAIL_SOURCE_LOCKS.clear()
    picker._VIDEO_THUMBNAIL_FFMPEG = None
    picker._VIDEO_THUMBNAIL_FFMPEG_RESOLVED = False
    published_static_files.clear()


def fake_node(state_store: dict, writes: list[dict]):
    node = object.__new__(picker.HMBVideoPickerLibrary)
    node._hmb_node_deleted = False
    node._hmb_lifecycle_generation = 1
    node._hmb_thumbnail_worker_lock = threading.Lock()
    node._hmb_thumbnail_worker = None
    node._hmb_thumbnail_recovery_generation = 0
    node._hmb_catalog_commit_lock = threading.RLock()
    node._hmb_state_write_lock = threading.RLock()
    node._hmb_authoritative_state = copy.deepcopy(state_store["value"])
    node._picker_state = lambda: copy.deepcopy(state_store["value"])

    def write_state(value):
        writes.append(copy.deepcopy(value))
        state_store["value"] = copy.deepcopy(value)
        node._hmb_authoritative_state = copy.deepcopy(value)

    node._write_state = write_state
    return node


def fifty_video_state(media_path: Path) -> dict:
    state = picker._default_widget_state()
    videos = []
    rows = []
    for shot_index in range(5):
        workspace_uuid = str(uuid.UUID(int=shot_index + 100))
        uids = []
        for card_index in range(10):
            uid = f"shot-{shot_index + 1}-video-{card_index + 1}"
            uids.append(uid)
            videos.append({
                "video_uid": uid,
                "source_uid": uid,
                "picker_shot_uuid": workspace_uuid,
                "catalog_order": len(videos) + 1,
                "video_path": str(media_path.resolve()),
                "project_video_path": str(media_path.resolve()),
                "video_url": "http://127.0.0.1:7000/stale-video.mp4",
                "thumbnail_url": "http://127.0.0.1:7000/stale-thumb.png",
                "thumbnail_runtime_id": "previous-engine-process",
                "label": uid,
                "generation_role": "imported",
                "selected": card_index == 0,
                "selection_order": 1 if card_index == 0 else 0,
            })
        row = copy.deepcopy(state["picker_shots"][0])
        row.update({
            "workspace_uuid": workspace_uuid,
            "number": shot_index + 1,
            "name": f"Shot {shot_index + 1}",
            "video_asset_uids": list(uids),
            "selected_video_uids": [uids[0]],
            "preview_video_uid": uids[0],
        })
        rows.append(row)
    state.update({
        "videos": videos,
        "picker_shots": rows,
        "active_picker_shot_uuid": rows[0]["workspace_uuid"],
        "preview_video_uid": rows[0]["preview_video_uid"],
        "selected_video_uid": rows[0]["preview_video_uid"],
    })
    parsed = picker._parse_state(state)
    assert len(parsed["videos"]) == picker.MAX_PICKER_VIDEO_ASSETS == 50
    return parsed


try:
    install_fake_static_manager()
    picker._find_ffmpeg = lambda *_args, **_kwargs: Path("C:/fake/ffmpeg.exe")
    picker._external_media_url = (
        lambda path, *, already_resolved=False: f"http://127.0.0.1:9888/external/{Path(path).name}"
    )

    with tempfile.TemporaryDirectory(
        prefix="hmb-video-thumbnail-",
    ) as temporary:
        media_path = Path(temporary) / "source.mp4"
        media_path.write_bytes(b"local-video-source")

        repeated = fifty_video_state(media_path)
        repeated["original_video_path"] = str(media_path.resolve())
        with patch.object(picker, "_video_frame_metadata", wraps=picker._video_frame_metadata) as metadata:
            parsed = picker._parse_state(repeated)
            assert metadata.call_count == len(parsed["videos"]) == 50
            assert parsed["videos"][0]["frame_metadata"]["video_slot"] == "@video1"

        # A repeated source is probed, resolved and rebound once per load,
        # even when the same file backs all five Shots and Original Preview.
        with (
            patch.object(picker, "_probe_readable_video_reference", wraps=picker._probe_readable_video_reference) as probes,
            patch.object(picker, "_resolve_picker_read_path", wraps=picker._resolve_picker_read_path) as resolves,
            patch.object(picker, "_external_media_url", wraps=saved_external_media_url) as urls,
            patch.object(FakeStaticFilesManager, "static_server_base_url", "http://127.0.0.1:9888", create=True),
        ):
            refreshed, _ = picker._refresh_saved_video_media_urls(repeated)
            assert probes.call_count == resolves.call_count == urls.call_count == 1
            assert refreshed["saved_video_restore_count"] == 50
            url = refreshed["original_video_url"]
            assert url.startswith("http://127.0.0.1:9888/external/")
            assert all(card["video_url"] == url for card in refreshed["videos"])
            version = media_path.stat().st_mtime_ns
            assert url.endswith(f"?v={version}")

            # Changes on disk and a new static host must be visible on the
            # very next restore without touching the saved catalog.
            os.utime(media_path, ns=(version, version + 5_000_000_000))
            FakeStaticFilesManager.static_server_base_url = "http://127.0.0.1:9889"
            reloaded, _ = picker._refresh_saved_video_media_urls(refreshed)
            assert probes.call_count == resolves.call_count == urls.call_count == 2
            new_url = reloaded["original_video_url"]
            assert new_url.startswith("http://127.0.0.1:9889/external/")
            assert new_url.endswith(f"?v={media_path.stat().st_mtime_ns}")
            assert media_path.stat().st_mtime_ns != version
            assert all(card["video_url"] == new_url for card in reloaded["videos"])
            assert refreshed["original_video_url"] == url

        immediate_calls: list[list[str]] = []

        def immediate_run(command, **_kwargs):
            immediate_calls.append([str(value) for value in command])
            return SimpleNamespace(
                returncode=0,
                stdout=b"\x89PNG\r\n\x1a\nposter",
                stderr=b"",
            )

        picker.subprocess.run = immediate_run
        reset_thumbnail_cache()
        state = picker._append_video_asset(
            picker._default_widget_state(),
            {
                "video_uid": "poster-a",
                "source_uid": "poster-a",
                "video_path": str(media_path),
                "label": "Poster A",
            },
        )
        state = picker._append_video_asset(
            state,
            {
                "video_uid": "poster-b",
                "source_uid": "poster-b",
                "video_path": str(media_path),
                "label": "Poster B",
            },
        )
        assert len(immediate_calls) == 1
        assert len(published_static_files) == 1
        assert "scale=320:180" in " ".join(immediate_calls[0])
        assert "pad=320:180" in " ".join(immediate_calls[0])
        first, second = state["videos"]
        assert first["thumbnail_url"] == second["thumbnail_url"]
        assert first["thumbnail_runtime_id"] == (
            picker._VIDEO_THUMBNAIL_RUNTIME_ID
        )
        assert picker._parse_state(state)["videos"][0]["thumbnail_url"] == (
            first["thumbnail_url"]
        )

        # Fifty stale cards must hydrate without invoking FFmpeg. Only the
        # process-local poster URL is cleared; ownership and ordering survive.
        saved_fifty = fifty_video_state(media_path)
        before_rows = copy.deepcopy(saved_fifty["picker_shots"])
        before_catalog_order = [
            item["video_uid"] for item in saved_fifty["videos"]
        ]
        run_count_before_restore = len(immediate_calls)
        restore_started = time.perf_counter()
        restored, changed = picker._refresh_saved_video_media_urls(saved_fifty)
        restore_seconds = time.perf_counter() - restore_started
        assert changed is True
        assert len(immediate_calls) == run_count_before_restore
        assert restore_seconds < 2.0
        assert len(restored["videos"]) == 50
        assert [
            (
                row["workspace_uuid"],
                row["video_asset_uids"],
                row["selected_video_uids"],
                row["preview_video_uid"],
            )
            for row in restored["picker_shots"]
        ] == [
            (
                row["workspace_uuid"],
                row["video_asset_uids"],
                row["selected_video_uids"],
                row["preview_video_uid"],
            )
            for row in before_rows
        ]
        assert [item["video_uid"] for item in restored["videos"]] == (
            before_catalog_order
        )
        assert all(not item["thumbnail_url"] for item in restored["videos"])

        # The visible poster must reach the editor before a blocked background
        # clip. Both merges must retain concurrent label and selection edits.
        reset_thumbnail_cache()
        worker_started = threading.Event()
        worker_release = threading.Event()
        background_started = threading.Event()
        background_release = threading.Event()
        background_path = media_path.with_name("background.mp4")
        background_path.write_bytes(b"background-video-source")
        worker_calls: list[list[str]] = []
        probes: list[Path] = []

        def metadata_probe(path):
            assert not node._hmb_catalog_commit_lock._is_owned()
            probes.append(path)
            return {"duration_seconds": 4.25}

        def blocking_run(command, **_kwargs):
            worker_calls.append([str(value) for value in command])
            if str(background_path) in worker_calls[-1]:
                background_started.set()
                assert background_release.wait(timeout=5.0)
            else:
                worker_started.set()
                assert worker_release.wait(timeout=5.0)
            return SimpleNamespace(
                returncode=0,
                stdout=b"\x89PNG\r\n\x1a\nbackground-poster",
                stderr=b"",
            )

        picker.subprocess.run = blocking_run
        picker._local_video_player_metadata = metadata_probe
        store = {"value": copy.deepcopy(restored)}
        store["value"]["videos"][-1].update(
            video_path=str(background_path), project_video_path=str(background_path),
        )
        preferred = store["value"]["preview_video_uid"]
        writes: list[dict] = []
        node = fake_node(store, writes)
        schedule_started = time.perf_counter()
        assert node._schedule_missing_video_thumbnail_recovery() is True
        schedule_seconds = time.perf_counter() - schedule_started
        worker = node._hmb_thumbnail_worker
        assert worker is not None and worker.daemon is True
        assert schedule_seconds < 1.0
        assert worker_started.wait(timeout=5.0)
        assert not store["value"]["videos"][0]["thumbnail_url"]
        store["value"]["videos"][0]["label"] = "newest-label"
        store["value"]["videos"][0]["video_metadata"] = {"duration_seconds": 5.5}
        store["value"]["picker_shots"][0]["selected_video_uids"] = [
            store["value"]["picker_shots"][0]["video_asset_uids"][1]
        ]
        worker_release.set()
        try:
            assert background_started.wait(timeout=5.0)
            assert len(writes) == 1
            assert [item["video_uid"] for item in writes[0]["videos"] if item["thumbnail_url"]] == [preferred]
        finally:
            background_release.set()
        worker.join(timeout=10.0)
        assert worker.is_alive() is False
        assert len(worker_calls) == 2
        assert probes == [media_path, background_path]
        assert len(published_static_files) == 2
        assert len(writes) == 2
        assert store["value"]["videos"][0]["label"] == "newest-label"
        assert store["value"]["picker_shots"][0]["selected_video_uids"] == [
            store["value"]["picker_shots"][0]["video_asset_uids"][1]
        ]
        assert all(item["thumbnail_url"] for item in store["value"]["videos"])
        assert all(
            item["thumbnail_runtime_id"]
            == picker._VIDEO_THUMBNAIL_RUNTIME_ID
            for item in store["value"]["videos"]
        )
        assert [item["video_metadata"]["duration_seconds"] for item in store["value"]["videos"]] == [5.5] + [4.25] * 49

        retry_writes: list[dict] = []
        retry_node = fake_node({"value": restored}, retry_writes)
        write = retry_node._write_state

        def interrupt_first_write(value):
            if attempts.call_count == 1:
                raise RuntimeError("first poster publication interrupted")
            write(value)

        with patch.object(retry_node, "_write_state", side_effect=interrupt_first_write) as attempts, \
                patch.object(picker, "_diagnostic_exception") as diagnostic:
            retry_node._recover_missing_video_thumbnails(1)
        diagnostic.assert_called_once()
        assert attempts.call_count == 2
        assert all(item["thumbnail_url"] for item in retry_writes[0]["videos"])

        # A current thumbnail does not disqualify a legacy card from missing
        # duration recovery. An already-known generated duration needs no probe.
        duration_only = copy.deepcopy(store["value"])
        catalog = duration_only["videos"]
        catalog[0].pop("video_metadata")
        catalog[0]["frame_metadata"] = {"duration_seconds": 6.0}
        catalog[1]["video_metadata"] = {"width": 1920}
        duration_store = {"value": duration_only}
        duration_writes: list[dict] = []
        duration_node = fake_node(duration_store, duration_writes)
        probes.clear()
        assert duration_node._schedule_missing_video_thumbnail_recovery() is True
        duration_worker = duration_node._hmb_thumbnail_worker
        if duration_worker is not None:
            duration_worker.join(timeout=5.0)
            assert not duration_worker.is_alive()
        assert probes == [media_path]
        assert len(worker_calls) == 2 and len(duration_writes) == 1
        current_videos = duration_store["value"]["videos"]
        assert "video_metadata" not in current_videos[0]
        assert current_videos[1]["video_metadata"] == {"width": 1920, "duration_seconds": 4.25}
        assert current_videos[1]["thumbnail_url"] == catalog[1]["thumbnail_url"]

        known = copy.deepcopy(duration_store["value"])
        known["videos"][0]["frame_metadata"] = {}
        known["videos"][0]["video_metadata"] = {"duration": "4.25"}
        known["videos"][1]["video_metadata"] = {"nb_frames": "102", "frame_rate": "24000/1001"}
        known["videos"][2].pop("video_metadata")
        known["videos"][2]["frame_metadata"] = {"frame_count": 85, "fps": 20}
        known["videos"][3].pop("video_metadata")
        known["videos"][3].update({"output_frame_count": 85, "output_fps": 20})
        known_writes: list[dict] = []
        known_node = fake_node({"value": known}, known_writes)
        with patch.object(picker, "_resolved_video_asset_path") as media_reads:
            assert not known_node._schedule_missing_video_thumbnail_recovery()
            known_node._recover_missing_video_thumbnails(1)
            media_reads.assert_not_called()
        assert known_writes == []
        assert not picker._video_asset_has_duration({"video_metadata": {"nb_frames": 102, "frame_rate": "1/0"}})

        # A deleted/replaced lifecycle may finish FFmpeg, but it may never write
        # its result into the retired node state.
        reset_thumbnail_cache()
        worker_started.clear()
        worker_release.clear()
        retired_store = {"value": copy.deepcopy(restored)}
        retired_writes: list[dict] = []
        retired = fake_node(retired_store, retired_writes)
        assert retired._schedule_missing_video_thumbnail_recovery() is True
        retired_worker = retired._hmb_thumbnail_worker
        assert retired_worker is not None
        assert worker_started.wait(timeout=5.0)
        retired._hmb_node_deleted = True
        retired._hmb_lifecycle_generation += 1
        worker_release.set()
        retired_worker.join(timeout=10.0)
        assert retired_worker.is_alive() is False
        assert retired_writes == []
        assert all(
            not item["thumbnail_url"]
            for item in retired_store["value"]["videos"]
        )

        # Independent files may decode concurrently, while publication stays
        # serialized by the static-file/cache lock.
        reset_thumbnail_cache()
        second_media = Path(temporary) / "source-two.mp4"
        second_media.write_bytes(b"another-local-video-source")
        decode_barrier = threading.Barrier(2)

        def concurrent_run(_command, **_kwargs):
            decode_barrier.wait(timeout=5.0)
            return SimpleNamespace(
                returncode=0,
                stdout=b"\x89PNG\r\n\x1a\nparallel-poster",
                stderr=b"",
            )

        picker.subprocess.run = concurrent_run
        with ThreadPoolExecutor(max_workers=2) as workers:
            first_future = workers.submit(
                picker._video_asset_thumbnail_url, media_path, "parallel-a"
            )
            second_future = workers.submit(
                picker._video_asset_thumbnail_url, second_media, "parallel-b"
            )
            first_url, first_signature = first_future.result(timeout=8.0)
            second_url, second_signature = second_future.result(timeout=8.0)
        assert first_url and second_url and first_signature != second_signature
        assert len(published_static_files) == 2
finally:
    picker.subprocess.run = saved_run
    picker._find_ffmpeg = saved_find_ffmpeg
    picker._external_media_url = saved_external_media_url
    picker._local_video_player_metadata = saved_player_metadata
    for name, saved in saved_modules.items():
        if saved is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = saved
    with suppress(Exception):
        picker._VIDEO_THUMBNAIL_URLS.clear()
        picker._VIDEO_THUMBNAIL_ATTEMPTED.clear()


print(
    "HMB VideoPicker 320x180 poster cache + nonblocking 50-card backfill + "
    "latest-state/lifecycle merge regression: PASS"
)
