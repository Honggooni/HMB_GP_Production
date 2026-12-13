"""Verify shot-owned Maya and Blender READ state without changing rendered media."""
from __future__ import annotations

import copy
from contextlib import contextmanager
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import HMBVideoPickerLibrary as picker


SHOTS = [f"11111111-1111-4111-8111-{number:012d}" for number in range(1, 6)]
BOUND = [f"22222222-2222-4222-8222-{number:012d}" for number in range(1, 6)]


def set_scene(state: dict, scene: Path, label: str) -> dict:
    scene_path = scene.as_posix()
    state.update({
        "scene_path": scene_path, "scene_draft_path": scene_path, "scene_request_path": scene_path,
        "scene_stage": "OUTLINER_READY", "status": "OUTLINER_READY", "native_read_ready": True,
        "native_metadata": {"scene_path": scene_path},
        "camera": f"{label}Camera", "selected_camera": f"{label}Camera",
        "cameras": [{"name": f"{label}Camera", "full_path": f"|{label}Camera"}],
        "outliner_nodes": [{"name": label, "full_path": f"|{label}", "maya_uuid": f"{label}-root"}],
        "outliner_expanded": [f"|{label}"], "selected_outliner_path": f"|{label}",
        "selected_outliner_uuid": f"{label}-root", "selected_color": "Red",
        "slot_assignments": [{"video_slot": 1, "bindings": [
            {"full_dag_path": f"|{label}", "maya_uuid": f"{label}-root", "color": "Red"},
        ]}],
        "slot_visibility": [{"video_slot": 1, "hidden_paths": [f"|{label}Hidden"]}],
        "smooth_preview_overrides": {f"|{label}": False},
        "start_frame": 101, "end_frame": 124, "current_frame": 105, "source_fps": 24,
        "has_maya_frame_range": True,
    })
    return picker._parse_state(state)


def switch(state: dict, shot: str) -> dict:
    projected = picker._activate_picker_workspace_projection(state, shot)
    assert projected is not None
    assert projected["active_picker_shot_uuid"] == shot
    return projected


def authored_scene(state: dict) -> dict:
    return {key: copy.deepcopy(state.get(key)) for key in (
        "scene_path", "scene_draft_path", "scene_request_path", "scene_engine",
        "native_read_ready", "native_metadata", "selected_camera",
        "outliner_nodes", "selected_outliner_path", "selected_color", "slot_assignments", "slot_visibility",
        "smooth_preview_overrides",
    )}


def rendered_media(state: dict) -> dict:
    return {
        "videos": sorted((row["video_uid"], row["picker_shot_uuid"], row["video_path"]) for row in state["videos"]),
        "shots": [(
            row["workspace_uuid"], row["bound_shot_uuid"], row["video_asset_uids"], row["selected_video_uids"],
            row["preview_video_uid"],
        ) for row in state["picker_shots"]],
    }


def install_test_state(node: picker.HMBVideoPickerLibrary, state: dict) -> None:
    node._store_initial_parameter_value(picker.WIDGET_STATE_PARAMETER, json.dumps(state))
    node._restore_dynamic_state(adopt_serialized=True)


def read_command(node: picker.HMBVideoPickerLibrary, shot: str, scene: Path, action_id: str) -> None:
    node._handle_picker_command({
        "runtime_instance_id": node._hmb_runtime_instance_id,
        "action": "read_scene", "action_id": action_id,
        "payload": {"picker_shot_uuid": shot, "scene_path": scene.as_posix()},
    })


@contextmanager
def mocked_scans(node, callback):
    # A routing regression must fail here, never start an external DCC.
    def dispatch(engine, path, context=None):
        assert engine == ("blender" if Path(path).suffix == ".blend" else "maya")
        return callback(path, context=context)

    with patch.object(node, "_read_scene_mode", side_effect=partial(dispatch, "maya")), \
            patch.object(node, "_blender_read_scene_mode", side_effect=partial(dispatch, "blender")):
        yield


def verify_legacy_scene(state: dict, scene: Path) -> None:
    # A legacy save has only top-level authoring. Do not assume the first shot owns it.
    active = SHOTS[3]
    legacy = set_scene(switch(copy.deepcopy(state), active), scene, "LegacyActor")
    legacy.pop("picker_scene_states", None)
    legacy.pop("picker_scene_owner_uuid", None)
    expected = authored_scene(legacy)
    restored = picker._parse_state(json.dumps(legacy))
    for target in SHOTS:
        current = switch(restored, target)
        if target == active:
            assert authored_scene(current) == expected
        else:
            assert not any(current[key] for key in picker._PICKER_SCENE_PATH_FIELDS)
            assert not current["native_read_ready"] and not current["outliner_nodes"]
            assert not any(row["bindings"] for row in current["slot_assignments"])
        restored = picker._parse_state(json.dumps(current))
        assert rendered_media(restored) == rendered_media(state)
    assert authored_scene(switch(restored, active)) == expected


def run_case(extensions: tuple[str, ...]) -> None:
    with tempfile.TemporaryDirectory(prefix="hmb-picker-shot-scenes-") as directory:
        folder = Path(directory).resolve()
        scenes = [folder / f"Shot-{number}.{ext}" for number, ext in enumerate(extensions, 1)]
        scene_a, scene_b = scenes[:2]
        replacement = folder / f"Replacement{scene_a.suffix}"
        for scene in [*scenes, replacement]:
            scene.write_bytes(f"Mocked scan fixture {scene.name}".encode())
        videos = [folder / f"render-{number}.mp4" for number in range(1, 6)]
        for video in videos:
            video.write_bytes(f"existing render {video.stem}".encode())
        source_hashes = {path: sha256(path.read_bytes()).hexdigest() for path in [*videos, *scenes, replacement]}

        state = picker._default_widget_state()
        state["picker_shots"] = [picker._new_picker_workspace_row(number, workspace_uuid=shot, bound_shot_uuid=bound)
                                 for number, (shot, bound) in enumerate(zip(SHOTS, BOUND), 1)]
        state["active_picker_shot_uuid"] = SHOTS[0]
        for number, (shot, video) in enumerate(zip(SHOTS, videos), 1):
            state = picker._append_video_asset(state, {
                "video_uid": f"saved-render-{number}", "source_uid": f"saved-render-{number}",
                "video_path": video.as_posix(), "label": video.stem, "generation_role": "mask",
            }, picker_shot_uuid=shot)

        verify_legacy_scene(state, scene_a)
        state = set_scene(state, scene_a, "ActorA")
        expected_a = authored_scene(state)
        if scene_a.suffix != ".blend":
            smooth_on = {**state, "smooth_preview_overrides": {}}
            for operation in ("run_video", "render_snapshot", "render_original_preview"):
                assert picker._operation_input_digest(operation, scene_a, state) != picker._operation_input_digest(operation, scene_a, smooth_on)
        expected_media = rendered_media(state)
        blank_b = switch(state, SHOTS[1])
        assert not blank_b["scene_path"] and not blank_b["native_read_ready"]
        assert not blank_b["outliner_nodes"]
        assert rendered_media(blank_b) == expected_media
        state = set_scene(blank_b, scene_b, "ActorB")
        expected_b = authored_scene(state)
        assert authored_scene(switch(state, SHOTS[0])) == expected_a
        assert not switch(state, SHOTS[2])["scene_path"]

        # Reopen using the retained serialized parameter and the SDK's ordinary
        # adoption hook. Neither the old native scene parameter nor an inactive
        # workspace may overwrite the saved active owner's path.
        node = picker.HMBVideoPickerLibrary(name="Picker shot scene regression")
        node._schedule_missing_video_thumbnail_recovery = lambda: None
        node._sync_outputs_from_state = lambda _state: None
        with patch.object(picker, "_request_parameter_value", return_value=False):
            node._store_initial_parameter_value("MAYA_SCENE", replacement.as_posix())
            scoped_only = copy.deepcopy(state)
            for field in picker._PICKER_SCENE_FIELDS:
                scoped_only.pop(field, None)
            scoped_only.update(
                scene_path="", scene_draft_path="", scene_request_path="",
                scene_stage="EMPTY", native_read_ready=False, outliner_nodes=[],
            )
            install_test_state(node, scoped_only)
            restored = node._picker_state()
            restored_scene = authored_scene(restored)
            assert restored_scene == expected_b, {
                key: (restored_scene[key], expected) for key, expected in expected_b.items()
                if restored_scene[key] != expected
            }
            assert authored_scene(switch(restored, SHOTS[0])) == expected_a
            assert not switch(restored, SHOTS[2])["scene_path"]
            assert rendered_media(restored) == expected_media

            older_blank = copy.deepcopy(scoped_only)
            older_blank["state_revision"] = restored["state_revision"] - 1
            older_blank["picker_scene_states"].pop(SHOTS[1])
            assert authored_scene(node._merge_widget_state(restored, older_blank)) == expected_b

            node._schedule_scene_selection("", "explicit scene clear regression", SHOTS[1])
            cleared = node._picker_state()
            assert not cleared["scene_path"] and not cleared["native_read_ready"]
            assert not cleared["outliner_nodes"]
            assert not switch(switch(cleared, SHOTS[0]), SHOTS[1])["scene_path"]
            assert authored_scene(switch(cleared, SHOTS[0])) == expected_a
            assert rendered_media(cleared) == expected_media
            install_test_state(node, state)

            # Use the normal READ command and operation reservation. Substitute
            # only the external scan so the test needs neither DCC nor media codecs.
            reads = []

            def scan(scene_text, context=None):
                assert context is not None and context.picker_shot_uuid == SHOTS[0]
                node._assert_operation_current(context, "binary READ regression scan")
                reads.append((Path(scene_text), switch(node._picker_state(), SHOTS[0])))

            with mocked_scans(node, scan):
                for index, scene in enumerate((scene_a, replacement), 1):
                    active = switch(node._picker_state(), SHOTS[0])
                    node._write_state(set_scene(active, scene_a, "ActorA"))
                    read_command(node, SHOTS[0], scene, f"binary-read-{index}")
                    assert len(reads) == index, node._picker_state().get("message")
                    captured_scene, accepted = reads[-1]
                    assert captured_scene.resolve() == scene.resolve()
                    assert not accepted["native_read_ready"] and not accepted["native_metadata"]
                    assert not accepted["outliner_nodes"] and not accepted["selected_camera"]
                    assert not any(row["bindings"] for row in accepted["slot_assignments"])
                    assert not any(row["hidden_paths"] for row in accepted["slot_visibility"])
                    assert accepted["smooth_preview_overrides"] == ({"|ActorA": False} if scene == scene_a else {})
                    assert rendered_media(accepted) == expected_media
                    assert authored_scene(switch(node._picker_state(), SHOTS[1])) == expected_b

            # A READ started on A must still commit to A while B is visible.
            # Only the external scan is simulated. Projection and the worker's
            # authoritative merge run against the real node state.
            entered, finish = threading.Event(), threading.Event()
            published = []

            def complete_after_navigation(scene_text, context=None):
                entered.set()
                assert finish.wait(10), "navigation did not finish"
                node._assert_operation_current(context, "binary READ after navigation")
                assert node._picker_state()["active_picker_shot_uuid"] == SHOTS[1]
                authored = node._operation_stage_state(context)
                assert authored["active_picker_shot_uuid"] == SHOTS[0]
                authored = set_scene(authored, Path(scene_text), "FreshActor")
                node._write_state(node._mark_operation_finished(authored))
                published.append(authored_scene(authored))

            node._write_state(switch(node._picker_state(), SHOTS[0]))
            with mocked_scans(node, complete_after_navigation):
                worker = threading.Thread(
                    target=read_command, args=(node, SHOTS[0], replacement, "binary-read-navigate"),
                )
                worker.start()
                try:
                    assert entered.wait(10), node._picker_state().get("message")
                    node._write_state(switch(node._picker_state(), SHOTS[1]))
                finally:
                    finish.set()
                    worker.join(10)
                assert not worker.is_alive()
            completed = node._picker_state()
            assert published, completed.get("message")
            assert completed["active_picker_shot_uuid"] == SHOTS[1]
            assert authored_scene(completed) == expected_b
            assert authored_scene(switch(completed, SHOTS[0])) == published[0]
            assert rendered_media(completed) == expected_media

            # Read five different scene identities through the same command
            # path. Every next READ leaves the prior results in their own shot.
            expected_scenes = {}

            def complete_scan(scene_text, context=None):
                node._assert_operation_current(context, "five-scene READ")
                owner = context.picker_shot_uuid
                scene = Path(scene_text)
                assert scene.resolve() == scenes[SHOTS.index(owner)].resolve()
                authored = node._operation_stage_state(context)
                assert authored["scene_engine"] == ("blender" if scene.suffix == ".blend" else "maya")
                assert not authored["native_read_ready"] and not authored["outliner_nodes"]
                authored = set_scene(authored, scene, f"Fresh{scene.stem}")
                node._write_state(node._mark_operation_finished(authored))
                expected_scenes[owner] = authored_scene(authored)

            with mocked_scans(node, complete_scan):
                for index, (shot, scene) in enumerate(zip(SHOTS, scenes), 1):
                    node._write_state(switch(node._picker_state(), shot))
                    read_command(node, shot, scene, f"binary-five-read-{index}")
                    snapshot = node._picker_state()
                    assert len(expected_scenes) == index, snapshot.get("message")
                    assert rendered_media(snapshot) == expected_media
                    for owner, expected in expected_scenes.items():
                        assert authored_scene(switch(snapshot, owner)) == expected

            saved = node._picker_state()
            reopened = picker.HMBVideoPickerLibrary(name="Five shot scenes reopened")
            reopened._schedule_missing_video_thumbnail_recovery = lambda: None
            reopened._sync_outputs_from_state = lambda _state: None
            install_test_state(reopened, saved)
            reopened_state = reopened._picker_state()
            assert rendered_media(reopened_state) == expected_media
            assert len({entry["scene_path"] for entry in expected_scenes.values()}) == 5
            for start in SHOTS:
                current = switch(reopened_state, start)
                for destination in SHOTS:
                    changed = switch(current, destination)
                    assert authored_scene(changed) == expected_scenes[destination]
                    assert rendered_media(changed) == expected_media

        assert all(sha256(path.read_bytes()).hexdigest() == expected for path, expected in source_hashes.items())
    print(f"{extensions}: five mocked scans, 20 directed shot transitions, migration, reopen, READ reset and media preservation: PASS")


def run() -> None:
    for extension in ("mb", "ma", "blend"):
        run_case((extension,) * len(SHOTS))
    run_case(("ma", "blend", "mb", "blend", "ma"))


if __name__ == "__main__":
    run()
