from __future__ import annotations

from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import importlib.util
from pathlib import Path
import os
import sys
import tempfile
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "HMBVideoPickerLibrary.py"
SPEC = importlib.util.spec_from_file_location(
    "hmb_video_picker_snapshot_history_regression",
    MODULE_PATH,
)
assert SPEC is not None and SPEC.loader is not None
picker = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = picker
SPEC.loader.exec_module(picker)


def video(uid: str, order: int) -> dict:
    return {
        "video_uid": uid,
        "source_uid": uid,
        "video_path": f"C:/shot/catalog/{uid}.mp4",
        "label": uid,
        "selected": True,
        "selection_order": order,
        "video_slot": order,
        "source_fps": 24.0,
        "decoded_frame_count": 24,
    }


def snapshot(
    uid: str,
    frame: float,
    *,
    video_uid: str = "video-a",
    path: str = "",
    created_at_ms: int = 0,
) -> dict:
    return {
        "snapshot_uid": uid,
        "video_uid": video_uid,
        "render_video_slot": picker.PRIMARY_COLOR_VIDEO_SLOT,
        "video_slot": picker.PRIMARY_COLOR_VIDEO_SLOT,
        "frame": frame,
        "data_uri": f"data:image/png;base64,{uid.encode().hex()}",
        "path": path,
        "created_at_ms": created_at_ms,
    }


node = picker.HMBVideoPickerLibrary(name="Snapshot History Contract")
base = picker._parse_state({
    **picker._default_widget_state(),
    "active_slot_count": 2,
    "videos": [video("video-a", 1), video("video-b", 2)],
    "preview_video_uid": "video-a",
    "selected_video_uid": "video-a",
})


# Snapshot creation appends records instead of replacing the previous frame.
first = snapshot("snapshot-a", 101.0, created_at_ms=1001)
second = snapshot("snapshot-b", 109.0, created_at_ms=1002)
history_state = picker._append_snapshot_history_record(base, first)
history_state = picker._append_snapshot_history_record(history_state, second)
assert [item["snapshot_uid"] for item in history_state["snapshots"]] == [
    "snapshot-a",
    "snapshot-b",
]
assert history_state["active_snapshot_uid"] == "snapshot-b"
assert history_state["viewport_mode"] == "snapshot"
assert history_state["snapshot_active"] is True
assert history_state["snapshot_frame"] == 109.0


# Navigation changes only the pointer/projection. Every record and its content
# hash survives while heavyweight legacy inline PNG bytes stay excluded.
navigation = deepcopy(history_state)
navigation["active_snapshot_uid"] = "snapshot-a"
navigation["viewport_mode"] = "snapshot"
navigation = picker._parse_state(navigation)
assert navigation["snapshot_frame"] == 101.0
assert navigation["snapshots"] == history_state["snapshots"]
video_mode = picker._apply_active_snapshot_projection(
    deepcopy(navigation),
    viewport_mode="video",
)
assert video_mode["viewport_mode"] == "video"
assert video_mode["snapshot_active"] is False
assert video_mode["active_snapshot_uid"] == "snapshot-a"
assert video_mode["snapshots"] == history_state["snapshots"]


# Maya authoring always stays on private render slot 1, while the stable video
# UID is frozen separately in the operation context.
context_state = deepcopy(history_state)
context_state["selected_video_slot"] = 2
context_state["preview_video_uid"] = "video-b"
context_state["selected_video_uid"] = "video-b"
context_state["snapshot_request_video_uid"] = "video-b"
context = node._create_operation_context(
    "render_snapshot",
    "C:/shot/scene.ma",
    context_state,
    video_slot=2,
)
assert context.video_slot == picker.PRIMARY_COLOR_VIDEO_SLOT
assert context.snapshot_video_uid == "video-b"


# Slot-only saved states migrate once to deterministic snapshot/video UIDs.
legacy_source = {
    "videos": [video("legacy-video", 1)],
    "snapshots": [{
        "video_slot": 1,
        "frame": 117.0,
        "data_uri": "data:image/png;base64,TEVHQUNZ",
        "path": "C:/legacy/snapshot_video1.png",
    }],
    "snapshot_active": True,
    "snapshot_video_slot": 1,
    "snapshot_frame": 117.0,
    "snapshot_data_uri": "data:image/png;base64,TEVHQUNZ",
    "snapshot_path": "C:/legacy/snapshot_video1.png",
}
legacy = picker._parse_state(legacy_source)
assert len(legacy["snapshots"]) == 1
legacy_record = legacy["snapshots"][0]
assert legacy_record["snapshot_uid"].startswith("snapshot-legacy-")
assert legacy_record["video_uid"] == "legacy-video"
assert legacy_record["render_video_slot"] == 1
assert legacy["active_snapshot_uid"] == legacy_record["snapshot_uid"]
assert legacy["viewport_mode"] == "snapshot"
assert picker._parse_state(legacy)["snapshots"][0]["snapshot_uid"] == legacy_record[
    "snapshot_uid"
]


# Once associated, deleting/reordering video cards never relinks an orphaned
# Snapshot to a new card occupying the readable slot.
orphan = picker._parse_state({
    **history_state,
    "videos": [video("replacement-video", 1)],
})
assert [item["video_uid"] for item in orphan["snapshots"]] == [
    "video-a",
    "video-a",
]


# A stale browser echo cannot replace the backend-authoritative history.
authoritative = deepcopy(history_state)
authoritative["state_revision"] = 10
stale_widget = picker._parse_state({
    **picker._default_widget_state(),
    "state_revision": 9,
    "snapshots": [snapshot("stale-widget", 1.0)],
    "active_snapshot_uid": "stale-widget",
    "viewport_mode": "snapshot",
})
merged = node._merge_widget_state(authoritative, stale_widget)
assert [item["snapshot_uid"] for item in merged["snapshots"]] == [
    "snapshot-a",
    "snapshot-b",
]
assert merged["active_snapshot_uid"] == "snapshot-b"


tmp_parent = Path(os.environ.get("HMB_RUN_TEMP") or ROOT / ".tmp")
tmp_parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(
    prefix="hmb_snapshot_history_",
    dir=tmp_parent,
) as temporary:
    temporary_root = Path(temporary)
    scene_path = temporary_root / "shot.ma"
    scene_path.write_text("// snapshot history regression\n", encoding="utf-8")

    first_path = node._snapshot_cache_path(scene_path, "delete-a")
    second_path = node._snapshot_cache_path(scene_path, "delete-b")
    first_path.write_bytes(b"PNG-A")
    second_path.write_bytes(b"PNG-B")
    delete_state = picker._parse_state({
        **base,
        "scene_path": str(scene_path),
        "scene_request_path": str(scene_path),
        "native_read_ready": True,
    })
    delete_state = picker._append_snapshot_history_record(
        delete_state,
        snapshot("delete-a", 201.0, path=str(first_path), created_at_ms=2001),
        scene_path=scene_path,
    )
    delete_state = picker._append_snapshot_history_record(
        delete_state,
        snapshot("delete-b", 202.0, path=str(second_path), created_at_ms=2002),
        scene_path=scene_path,
    )
    state_store = {"value": deepcopy(delete_state)}
    node._picker_state = lambda: deepcopy(state_store["value"])
    node._write_state = lambda value: state_store.__setitem__(
        "value", deepcopy(value)
    )

    # Exact UID removal deletes only its validated private PNG and selects the
    # nearest surviving history record.
    node._handle_delete_snapshot_action(
        deepcopy(delete_state),
        snapshot_uid="delete-b",
    )
    after_second_delete = state_store["value"]
    assert not second_path.exists()
    assert first_path.exists()
    assert [item["snapshot_uid"] for item in after_second_delete["snapshots"]] == [
        "delete-a"
    ]
    assert after_second_delete["active_snapshot_uid"] == "delete-a"
    assert after_second_delete["viewport_mode"] == "snapshot"

    # Untrusted paths are removed from metadata but never deleted from disk.
    outside_path = temporary_root / "outside.png"
    outside_path.write_bytes(b"DO-NOT-DELETE")
    unsafe_state = picker._append_snapshot_history_record(
        after_second_delete,
        snapshot("unsafe-path", 203.0, path=str(outside_path), created_at_ms=2003),
        scene_path=scene_path,
    )
    state_store["value"] = deepcopy(unsafe_state)
    node._handle_delete_snapshot_action(
        deepcopy(unsafe_state),
        snapshot_uid="unsafe-path",
    )
    assert outside_path.exists()
    assert [item["snapshot_uid"] for item in state_store["value"]["snapshots"]] == [
        "delete-a"
    ]

    node._handle_delete_snapshot_action(
        deepcopy(state_store["value"]),
        snapshot_uid="delete-a",
    )
    empty_history = state_store["value"]
    assert not first_path.exists()
    assert empty_history["snapshots"] == []
    assert empty_history["active_snapshot_uid"] == ""
    assert empty_history["viewport_mode"] == "video"
    assert empty_history["snapshot_active"] is False

    # The eleventh append evicts the oldest record and only its safe private
    # PNG. The remaining history stays ordered and bounded at ten.
    capped = picker._parse_state({
        **base,
        "scene_path": str(scene_path),
        "scene_request_path": str(scene_path),
    })
    cache_paths: list[Path] = []
    for index in range(11):
        uid = f"cap-{index}"
        cache_path = node._snapshot_cache_path(scene_path, uid)
        cache_path.write_bytes(f"PNG-{index}".encode())
        cache_paths.append(cache_path)
        capped = picker._append_snapshot_history_record(
            capped,
            snapshot(
                uid,
                300.0 + index,
                path=str(cache_path),
                created_at_ms=3000 + index,
            ),
            scene_path=scene_path,
        )
    assert len(capped["snapshots"]) == picker.MAX_SNAPSHOT_HISTORY
    assert [item["snapshot_uid"] for item in capped["snapshots"]] == [
        f"cap-{index}" for index in range(1, 11)
    ]
    assert not cache_paths[0].exists()
    assert all(path.exists() for path in cache_paths[1:])

    # Generate's new viewport transition preserves both history and cache.
    generated_view = picker._apply_active_snapshot_projection(
        deepcopy(capped),
        viewport_mode="video",
    )
    assert generated_view["viewport_mode"] == "video"
    assert generated_view["snapshots"] == capped["snapshots"]
    assert all(path.exists() for path in cache_paths[1:])

    # Same-scene LOAD/READ preparation retains history. Selecting another
    # scene clears all Snapshot state so records cannot leak across scenes.
    same_scene = node._build_native_scene_selection_state(
        str(scene_path),
        capped,
    )
    assert same_scene["snapshots"] == capped["snapshots"]
    other_scene_path = temporary_root / "other.ma"
    other_scene_path.write_text("// another scene\n", encoding="utf-8")
    other_scene = node._build_native_scene_selection_state(
        str(other_scene_path),
        capped,
    )
    assert other_scene["snapshots"] == []
    assert other_scene["active_snapshot_uid"] == ""
    assert other_scene["viewport_mode"] == "video"

    # Deletion is blocked while Maya/FFmpeg work is reserved, just like video
    # catalog deletion. History and files remain untouched.
    state_store["value"] = deepcopy(capped)
    node._hmb_pending_operation_id = "active-snapshot-operation"
    try:
        node._handle_delete_snapshot_action(
            deepcopy(capped),
            snapshot_uid="cap-10",
        )
    finally:
        node._hmb_pending_operation_id = ""
    assert len(state_store["value"]["snapshots"]) == picker.MAX_SNAPSHOT_HISTORY
    assert cache_paths[10].exists()
    assert "ignored while a Picker operation is running" in state_store["value"][
        "message"
    ]


def check_snapshot_drop(projects: Path, shot_name: str, subfolder: str, role: str) -> None:
    shot = projects / "show" / "pipelines" / "shot" / "ai_shot" / shot_name
    scene = shot / "source" / subfolder / f"{shot_name}anim.mb"
    scene.parent.mkdir(parents=True)
    scene.write_bytes(b"isolated scene fixture")
    images = shot / "image"
    uid = f"snap-{role}"
    cache = node._snapshot_cache_path(scene, uid)
    png = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
    cache.write_bytes(png)
    digest = sha256(png).hexdigest()
    state = picker._append_snapshot_history_record(
        {**base, "scene_path": str(scene), "scene_request_path": str(scene)},
        {"snapshot_uid": uid, "artifact_type": role, "path": str(cache), "sha256": digest,
         "frame": 101, "created_at_ms": 1000}, scene_path=scene,
    )
    state_store["value"] = deepcopy(state)
    owner = state["active_picker_shot_uuid"]
    ticket = "hmb-image-canvas-drop-" + "1" * 32
    payload = {"snapshot_uid": uid, "picker_shot_uuid": owner, "sha256": digest,
               "drop_selection": ticket, "x": -23.5, "y": 440}
    command = {"action": "snapshot_to_loader", "action_id": f"drop-{role}",
               "runtime_instance_id": node._hmb_runtime_instance_id, "payload": payload}

    with mock.patch.object(picker, "PRODUCTION_PROJECTS_ROOT", str(projects)), \
            mock.patch("_hmb_node_controls.create_image_canvas_loader", autospec=True) as loader:
        def reject(**changes) -> None:
            before = set(images.iterdir()) if images.exists() else set()
            try:
                node._snapshot_to_loader({**payload, **changes})
            except (ValueError, FileExistsError):
                pass
            else:
                raise AssertionError(f"Unexpectedly exported a stale or invalid snapshot: {changes}")
            assert (set(images.iterdir()) if images.exists() else set()) == before
            loader.assert_not_called()

        reject(x=True)
        reject(y=float("nan"))
        reject(drop_selection="invalid")
        reject(snapshot_uid="stale")
        reject(picker_shot_uuid="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
        reject(sha256="f" * 64)
        with mock.patch.object(node, "_hmb_pending_operation_id", "playblast"):
            reject()
        with mock.patch.object(node, "_hmb_node_deleted", True):
            reject()
        with mock.patch.object(picker._shot_routing, "shot_edit_locks", return_value=[
            {"channel_uuid": node._hmb_picker_publisher_uuid, "shot_uuid": owner},
        ]):
            reject()
        with mock.patch.object(node, "_picker_state", return_value={**state, "viewport_mode": "video"}):
            reject()
        linked = {**state, "channel_uuid": "11111111-1111-4111-8111-111111111111"}
        with mock.patch.object(node, "_picker_state", return_value=linked):
            for identity in (None, ("show", "other"), ("other", shot_name)):
                with mock.patch.object(picker, "_picker_shot_source_identity", return_value=identity):
                    reject()
            for identity in (("show", shot_name), ("show", "")):
                with mock.patch.object(picker, "_picker_shot_source_identity", return_value=identity):
                    assert node._snapshot_drop_record(payload)[0] == scene
        foreign = deepcopy(state)
        foreign["snapshots"][0]["path"] = str(scene.parent / "untrusted.png")
        with mock.patch.object(node, "_picker_state", return_value=foreign):
            reject()
        assert not images.exists(), "No file operations before validating the Shot and cache"
        cache.write_bytes(png + b"tampered")
        reject()
        cache.write_bytes(png)
        with mock.patch.object(node, "_picker_state", side_effect=[state, {**state, "active_snapshot_uid": ""}]):
            reject()

        # A native loader failure must discard just this attempted copy.
        loader.side_effect = RuntimeError("synthetic loader failure")
        with mock.patch.object(picker, "_diagnostic_exception"):
            node._handle_picker_command({**command, "action_id": f"failed-drop-{role}"})
        loader.assert_called_once()
        assert cache.read_bytes() == png and not list(images.iterdir())
        assert state_store["value"]["snapshots"] == state["snapshots"]
        assert state_store["value"]["status"] == state["status"]
        state_store["value"] = deepcopy(state)
        loader.side_effect = None
        loader.reset_mock()
        node._handle_picker_command(command)
        node._handle_picker_command(command)
        loader.assert_called_once()
        target = loader.call_args.args[1]
        loader.assert_called_once_with(node, target, -23.5, 440, drop_selection=ticket, snapshot_sha256=digest)
        assert target.parent == images and target.suffix == ".png" and role in target.name
        assert list(images.iterdir()) == [target] and target.read_bytes() == cache.read_bytes() == png
        assert not target.samefile(cache) and state_store["value"] == state

        # A different action reusing a colliding ticket must not overwrite.
        loader.reset_mock()
        modified = target.stat().st_mtime_ns
        reject()
        assert target.stat().st_mtime_ns == modified
        for index in range(picker.MAX_SNAPSHOT_HISTORY):
            state = picker._append_snapshot_history_record(
                state, snapshot(f"new-{index}", 200 + index, created_at_ms=2000 + index), scene_path=scene,
            )
        assert not cache.exists() and target.read_bytes() == png


with tempfile.TemporaryDirectory(prefix="hmb_snapshot_drop_", dir=tmp_parent) as temporary:
    for number, pass_name in enumerate(("original", "mask", "depth"), start=5):
        check_snapshot_drop(Path(temporary), f"e206s{number:03d}c001__", "20261214" if number == 6 else "", pass_name)


print(
    "HMB VideoPicker Snapshot history regression: PASS "
    "(append/navigation/UID delete/fallback/migration/merge/cap/safety/Shot image export)"
)
