"""Offline, click-only Maya/Blender original-file suggestions for multi-shot Browse."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import HMBVideoPickerLibrary as picker


def run(root: Path) -> None:
    routing = picker._shot_routing
    channel = str(uuid.uuid4())
    ids = [str(uuid.uuid4()) for _ in range(5)]
    names = [f"e205s{i:03}c001__" for i in range(1, 6)]
    group = "e205_s001c001-s002c001-s003c001-s004c001-s005c001__"
    binding = {
        "project_identity": "p:/projects/ai_ct_image/superwings12", "channel_uuid": channel,
        "members": [{"gp_shot_uuid": uid, "source_name": "e205/" + name, "canonical_name": name}
                    for uid, name in reversed(list(zip(ids, names)))],
    }
    publisher = SimpleNamespace(
        name="SourcePublisher", _hmb_shot_hierarchy_snapshot=Mock(return_value=binding),
        _hmb_shot_channel_subscription=lambda: {
            "schema": routing.SUBSCRIPTION_SCHEMA, "version": routing.SUBSCRIPTION_VERSION,
            "participant_kind": routing.KIND_IMAGE_ASSET, "enabled": True, "channel_uuid": channel,
            "shot_uuid": "", "shot_number": 0, "shot_name": "",
        },
    )
    node = picker.HMBVideoPickerLibrary(name="ShotSourceBrowseFixture")
    state = picker._parse_state({
        "channel_uuid": channel, "shot_publisher_instance_uuid": str(uuid.uuid4()),
        "shot_selections": [{"shot_uuid": uid, "number": i, "name": group if i == 1 else name, "revision": 1}
                            for i, (uid, name) in enumerate(zip(ids, names), 1)],
        "picker_shots": [picker._new_picker_workspace_row(
            i, bound_shot_uuid=uid, workspace_uuid=picker._picker_workspace_uuid_for_bound_shot(uid)
        ) for i, uid in enumerate(ids, 1)],
    })
    workspaces = [row["workspace_uuid"] for row in state["picker_shots"]]
    assert len(workspaces) == 5
    node._picker_state = lambda: copy.deepcopy(state)
    node._write_state = Mock()
    node._schedule_scene_selection = Mock()
    node._queue_picker_read = Mock(side_effect=AssertionError("Browse must not READ"))
    node._start_ui_operation = Mock(side_effect=AssertionError("Browse must not launch DCC"))

    def browse(index: int, hint: str = "") -> None:
        node._handle_picker_command({
            "schema": picker.COMMAND_SCHEMA, "version": picker.COMMAND_VERSION,
            "runtime_instance_id": node._hmb_runtime_instance_id,
            "action": "browse_maya_scene", "action_id": str(uuid.uuid4()),
            "payload": {"picker_shot_uuid": workspaces[index], "scene_path": hint},
        })

    project = root / "superwings12" / "pipelines" / "shot" / "ai_shot"
    folders = [project / name / "source" for name in names]
    with patch.object(picker, "PRODUCTION_PROJECTS_ROOT", str(root)), \
            patch.object(routing, "_same_flow_nodes", return_value=(object(), [publisher])), \
            patch.object(routing, "assert_shot_editable"):
        assert not publisher._hmb_shot_hierarchy_snapshot.called
        for i, workspace in enumerate(workspaces):
            assert picker._picker_shot_source(node, state, workspace) == folders[i]
            publisher._hmb_shot_hierarchy_snapshot.assert_called_with(channel, ids[i])
        assert not project.exists()
        with patch.object(picker, "_choose_maya_scene_file", return_value="") as dialog:
            browse(0)
            dialog.assert_called_once_with("")
            assert not project.exists()
        assert picker._picker_shot_source(node, {**state, "channel_uuid": ""}, workspaces[0]) is None
        assert picker._picker_shot_source(node, {**state, "shot_selections": []}, workspaces[0]) is None
        with patch.object(routing, "_same_flow_nodes", return_value=(object(), [publisher, publisher])):
            assert picker._picker_shot_source(node, state, workspaces[0]) is None
        for bad in ({"project_identity": "unknown"}, {"channel_uuid": str(uuid.uuid4())},
                    {"members": binding["members"] * 2}):
            with patch.dict(binding, bad):
                assert picker._picker_shot_source(node, state, workspaces[0]) is None
        for wrong in (group, "e206/" + names[0], names[1], "../" + names[0]):
            with patch.dict(binding["members"][-1], source_name=wrong):
                assert picker._picker_shot_source(node, state, workspaces[0]) is None

        source = folders[1]
        source.mkdir(parents=True)
        with patch.object(picker, "_choose_maya_scene_file", return_value="") as dialog:
            browse(1)
            dialog.assert_called_once_with(str(source))
            assert not list(source.iterdir())
        chosen = source / "20261207" / (names[1] + ".mb")
        for file in (chosen, source / (names[1] + ".blend1"), source / (names[1] + "_old.ma"),
                     source / (names[0] + ".ma"), source / "20260231" / chosen.name,
                     source / "20261207" / "archive" / chosen.name, source / "misc" / chosen.name):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        before = set(root.rglob("*"))
        with patch.object(picker, "_choose_maya_scene_file", return_value="") as dialog:
            browse(1)
            dialog.assert_called_once_with("", matches=[chosen])
            node._schedule_scene_selection.assert_not_called()
            manual = str(root / "manual.blend")
            with patch.object(picker, "_picker_shot_source", side_effect=AssertionError("draft was ignored")):
                browse(1, manual)
                dialog.assert_called_with(manual)
                saved = {**state, "scene_draft_path": manual, "picker_scene_owner_uuid": workspaces[0]}
                with patch.object(node, "_picker_state", side_effect=lambda: copy.deepcopy(saved)):
                    browse(0)
                    assert Path(dialog.call_args.args[0]) == Path(manual)
                    assert node._write_state.call_args.args[0]["scene_draft_path"] == manual
            with patch.object(picker.os, "scandir", side_effect=PermissionError()):
                browse(1)
                dialog.assert_called_with("")
        assert set(root.rglob("*")) == before
        second = source / (names[1] + ".ma")
        third = source / "20261208" / (names[1] + ".BLEND")
        third.parent.mkdir()
        second.touch()
        third.touch()
        matches = [third, chosen, second]
        assert picker._picker_shot_scene_matches(source) == matches

        # Click on B may arrive while A is visible. Confirm exactly the chosen B file.
        assert state["active_picker_shot_uuid"] == workspaces[0]
        with patch.object(picker, "_choose_maya_scene_file", return_value=str(second)) as dialog:
            browse(1)
            dialog.assert_called_once_with("", matches=matches)
            # The selected file is resolved before scheduling, even when the
            # dialog returned an 8.3 alias under the Windows runner's TEMP.
            node._schedule_scene_selection.assert_called_once_with(
                second.resolve(strict=True).as_posix(), "widget native OS browser", workspaces[1]
            )
            node._schedule_scene_selection.reset_mock()
            def type_during_browse(*args, **kwargs):
                state["picker_scene_owner_uuid"] = workspaces[0]
                state["picker_scene_states"] = {workspaces[1]: {"scene_draft_path": manual}}
                return str(second)

            with patch.dict(state):
                dialog.side_effect = type_during_browse
                browse(1)
                node._schedule_scene_selection.assert_not_called()
            dialog.side_effect = lambda *a, **k: binding.update(project_identity="unknown") or str(second)
            browse(1)
            node._schedule_scene_selection.assert_not_called()
            assert "선택을 취소" in node._write_state.call_args.args[0]["message"]

        # Dialog wiring only. No actual desktop windows, scene reads or network.
        native = Mock(return_value="")
        fake_tk = SimpleNamespace(Tk=Mock(), filedialog=SimpleNamespace(askopenfilename=native))
        with patch.dict(os.environ, HMB_MAYA_SCENE_TEST_SELECTION=""), \
                patch.dict(sys.modules, tkinter=fake_tk), \
                patch.object(picker, "_choose_shot_scene_match", return_value=str(chosen)) as multi:
            assert picker._choose_maya_scene_file(matches=[chosen]) == ""
            assert native.call_args.kwargs["initialfile"] == chosen.name
            assert native.call_args.kwargs["initialdir"] == str(chosen.parent)
            assert picker._choose_maya_scene_file(matches=matches) == str(chosen)
            multi.return_value = ""
            assert picker._choose_maya_scene_file(matches=matches) == ""
            assert native.call_count == 1
            multi.return_value = None
            assert picker._choose_maya_scene_file(matches=matches) == ""
            assert native.call_args.kwargs["initialdir"] == str(source)
            assert native.call_args.kwargs["initialfile"] == ""

        if os.name == "nt":
            # The foreground editor is on a left-hand monitor. Use no real window handles.
            import ctypes
            from ctypes import wintypes
            ui = Mock()
            ui.GetForegroundWindow.return_value = 42
            ui.MonitorFromWindow.return_value = 43

            def monitor_info(handle, info):
                info._obj.work = wintypes.RECT(-1920, 0, 0, 1040)
                return True

            def window_rect(handle, info):
                info._obj.right, info._obj.bottom = 500, 300
                return True

            ui.GetMonitorInfoW.side_effect = monitor_info
            ui.GetWindowRect.side_effect = window_rect
            dialog = Mock()
            dialog.wm_frame.return_value = "0x2c"
            with patch.object(ctypes, "WinDLL", return_value=ui):
                picker._center_shot_scene_dialog(dialog)
                dialog.bind.call_args.args[1](SimpleNamespace(widget=dialog))
            assert ui.SetWindowPos.call_args.args[2:4] == (-1210, 370)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hmb-shot-source-") as temporary:
        run(Path(temporary))
    print("PASS: five shot sources, direct/date exact matches, manual fallback, cancel and stale guard, no READ")
