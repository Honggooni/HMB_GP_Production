"""Offline Maya auto-READ after naming, plus manual Maya/Blender Browse."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import Mock, patch
import uuid

ROOT = Path(os.environ.get("HMB_PICKER_TEST_ROOT", Path(__file__).resolve().parents[2])).resolve(strict=True)
sys.path.insert(0, str(ROOT))
import HMBVideoPickerLibrary as picker
assert Path(picker.__file__).resolve().parent == ROOT


def auto_sources(root: Path) -> None:
    """A newer Blender file or a similarly named Maya file cannot win the match."""
    name = "e205s109c001__"
    source = root / name / "source"
    choose = picker._picker_auto_maya_source
    assert choose(source, name) == "" and not source.exists()
    source.mkdir(parents=True)
    assert choose(source, name) == "" and not list(source.iterdir())
    for path in (source / "e205s109c002__.mb", source / (name + "_old.ma"),
                 source / "20260231" / (name + ".mb"), source / "20261213" / (name + ".blend")):
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"synthetic")
    assert choose(source, name) == ""
    direct = source / (name + ".ma")
    direct.touch()
    assert choose(source, name) == ""
    direct.write_bytes(b"synthetic")
    assert choose(source, name) == direct.as_posix()
    assert choose(source, "e205s109c002__") == ""
    with patch.object(picker.os, "scandir", side_effect=PermissionError()):
        assert choose(source, name) == ""
    for stamp, extension in (("20261212", ".mb"), ("20261207", ".ma")):
        path = source / stamp / (name + extension)
        path.parent.mkdir()
        path.write_bytes(b"synthetic")
    latest = source / "20261212" / (name + ".mb")
    older = [source / f"202611{day:02d}" for day in range(1, 31)]
    for folder in older:
        folder.mkdir()
        (folder / (name + ".ma")).write_bytes(b"synthetic")
    with patch.object(picker.os, "scandir", wraps=os.scandir) as scan:
        assert choose(source, name) == latest.as_posix()
        assert [call.args[0] for call in scan.call_args_list] == [source, source / "20261213", latest.parent]
    # Manual Browse still offers every valid date, Blender original and root file.
    assert len(picker._picker_shot_scene_matches(source)) == len(older) + 4
    latest.write_bytes(b"")
    assert choose(source, name) == ""
    latest.write_bytes(b"synthetic")
    real_scan = os.scandir

    def denied(folder):
        if folder == latest.parent:
            raise PermissionError()
        return real_scan(folder)

    with patch.object(picker.os, "scandir", side_effect=denied):
        assert choose(source, name) == ""
    latest.with_suffix(".ma").write_bytes(b"synthetic")
    assert choose(source, name) == ""  # No silent fallback to an older version.


def auto_reads(root: Path) -> None:
    """Only the named representative may reach the real READ queue boundary."""
    routing = picker._shot_routing
    channel = str(uuid.uuid4())
    ids = [str(uuid.uuid4()) for _ in range(3)]
    names = [f"e205s{i:03}c001__" for i in (107, 108, 109)]
    # 01 is a child of 03. 02 is an unrelated single. Each has its own Maya file.
    binding = routing.normalize_shot_hierarchy({
        "schema": routing.SHOT_HIERARCHY_SCHEMA, "version": 1, "binding_id": str(uuid.uuid4()),
        "revision": 1, "project_identity": "p:/projects/ai_ct_image/superwings12",
        "channel_uuid": channel, "cgt_account_id": None,
        "members": [{"member_id": "manual:" + uid, "manual_uuid": uid, "origin": "manual",
                     "gp_shot_uuid": uid, "source_name": name, "canonical_name": name,
                     "parent_id": "manual:" + ids[2] if i == 1 else None, "selection_order": i,
                     "cgt_task_id": None, "artist": None, "status": None}
                    for i, (uid, name) in enumerate(zip(ids, names), 1)],
    })
    labels = routing.hierarchy_derived_names(binding)
    assert labels[ids[2]] == "e205_s109c001-s107c001__"
    project = root / "superwings12" / "pipelines" / "shot" / "ai_shot"
    files = [project / name / "source" / "20261207" / (name + ".mb") for name in names]
    for path in files:
        path.parent.mkdir(parents=True)
        path.write_bytes(b"synthetic")
    publisher_id = str(uuid.uuid4())
    shots = [{"shot_uuid": uid, "number": i, "name": labels[uid], "revision": 1}
             for i, uid in enumerate(ids, 1)]
    publisher = SimpleNamespace(
        name="NamedShots", _hmb_shot_hierarchy_snapshot=Mock(return_value=binding),
        _hmb_project_identity=lambda: {"project_folder": "superwings12"},
        _hmb_shot_routing_catalog=lambda: {"channel_uuid": channel, "publisher_instance_uuid": publisher_id,
                                           "shots": copy.deepcopy(shots)},
        _hmb_shot_channel_subscription=lambda: {
            "schema": routing.SUBSCRIPTION_SCHEMA, "version": routing.SUBSCRIPTION_VERSION,
            "participant_kind": routing.KIND_IMAGE_ASSET, "enabled": True, "channel_uuid": channel,
            "shot_uuid": "", "shot_number": 0, "shot_name": "",
        },
    )
    workspaces = [picker._picker_workspace_uuid_for_bound_shot(uid) for uid in ids]
    state = picker._parse_state({
        "channel_uuid": channel, "shot_publisher_instance_uuid": publisher_id,
        "maya_available": True, "maya_executable": "C:/test/mayabatch.exe",
        "shot_selections": shots,
        "picker_shots": [picker._new_picker_workspace_row(i, bound_shot_uuid=uid, workspace_uuid=workspace)
                         for i, (uid, workspace) in enumerate(zip(ids, workspaces), 1)],
        "active_picker_shot_uuid": workspaces[0],
    })
    node = picker.HMBVideoPickerLibrary(name="NamedShotReadFixture")
    node._picker_state = lambda: copy.deepcopy(state)
    node._write_state = Mock()
    node._schedule_action_worker = lambda action, action_id, target: target()
    node._queue_picker_read = Mock()
    node._start_ui_operation = Mock(side_effect=AssertionError("Auto READ bypassed the queue"))
    manual = (root / "manual.blend").as_posix()

    with patch.object(picker, "PRODUCTION_PROJECTS_ROOT", str(root)), \
            patch.object(routing, "_same_flow_nodes", return_value=(object(), [publisher, node])), \
            patch.object(routing, "assert_shot_editable"), \
            patch.object(picker, "_choose_maya_scene_file", side_effect=AssertionError("unexpected dialog")) as dialog:
        def expect(requested, expected, *, owner=channel):
            node._queue_picker_read.reset_mock()
            node._hmb_auto_read_named_shots(owner, requested)
            commands = [call.args[0] for call in node._queue_picker_read.call_args_list]
            assert all(c["action"] == "read_scene" and c["runtime_instance_id"] == node._hmb_runtime_instance_id
                       and c["action_id"] for c in commands)
            assert len({c["action_id"] for c in commands}) == len(commands)
            assert [(c["payload"]["picker_shot_uuid"], Path(c["payload"]["scene_path"])) for c in commands] == [
                (workspaces[i], files[i]) for i in expected
            ], commands
            return commands

        expect(tuple(ids), [], owner=str(uuid.uuid4()))
        expect((workspaces[2], str(uuid.uuid4())), [])
        expect((ids[0],), [])  # A child cannot trigger its parent on its own.
        with patch.dict(state, shot_publisher_instance_uuid=str(uuid.uuid4())):
            expect((ids[2],), [])
        with patch.dict(shots[2], name="e205s999c001__"):
            expect((ids[2],), [])  # The publisher has renamed this Shot since dispatch.
        with patch.dict(state, picker_scene_owner_uuid=workspaces[0],
                        picker_scene_states={workspaces[2]: {"scene_draft_path": manual}}):
            expect((ids[2],), [])
        with patch.dict(state, picker_scene_owner_uuid=workspaces[2],
                        active_picker_shot_uuid=workspaces[2], scene_path=(root / "selected.ma").as_posix()):
            expect((ids[2],), [])
        expect(tuple(ids), [1, 2])  # Two independent representatives, one command each.
        command, = expect((ids[0], ids[2]), [2])
        assert "_auto_source" not in picker._parse_picker_command(command)

        def check_read_notifications(outcome, fail_at_start):
            # Exercise the real auto-READ queue. Only the native Maya boundary
            # and the two ImageAsset callbacks are simulated here.
            received = []
            peer_error = RuntimeError("detached ImageAsset fixture")

            def notify_peer():
                if node._hmb_picker_read_busy(channel) == fail_at_start:
                    raise peer_error

            def finish_read(command, *, _read_dispatched):
                assert _read_dispatched and node._hmb_picker_read_busy(channel)
                if outcome == "failed":
                    raise OSError("fixture READ failure")
                state.update(active_picker_shot_uuid=workspaces[2], picker_scene_owner_uuid=workspaces[2],
                             scene_stage="CANCELLED" if outcome == "cancelled" else "OUTLINER_READY",
                             native_read_ready=outcome == "complete", scene_path=files[2].as_posix())

            peer = SimpleNamespace(_hmb_picker_read_busy_changed=notify_peer)
            queue = picker.HMBVideoPickerLibrary._queue_picker_read.__get__(node)
            with patch.dict(state), patch.object(node, "_hmb_authoritative_state", state), \
                    patch.object(node, "_queue_picker_read", queue), \
                    patch.object(node, "_handle_picker_command", side_effect=finish_read) as dispatch, \
                    patch.object(picker, "_diagnostic_exception") as diagnostic, \
                    patch.object(publisher, "_hmb_picker_read_busy_changed",
                                 lambda: received.append(node._hmb_picker_read_busy(channel)), create=True), \
                    patch.object(routing, "_same_flow_nodes", return_value=(object(), [peer, publisher, node])):
                node._hmb_auto_read_named_shots(channel, (ids[2],))
                dispatch.assert_called_once()
                assert node._hmb_read_requests[workspaces[2]]["status"] == outcome
                assert any(call.args[1] is peer_error for call in diagnostic.call_args_list)
                assert received == [True, False], (outcome, received)
                assert not node._hmb_picker_read_busy(channel)

        check_read_notifications("complete", fail_at_start=False)
        check_read_notifications("failed", fail_at_start=True)
        check_read_notifications("cancelled", fail_at_start=False)
        choose = picker._picker_auto_maya_source

        def select_during_scan(source, name):
            state["picker_scene_owner_uuid"] = workspaces[0]
            state["picker_scene_states"] = {workspaces[2]: {"scene_draft_path": manual}}
            return choose(source, name)

        with patch.dict(state), patch.object(picker, "_picker_auto_maya_source", side_effect=select_during_scan) as scan:
            expect((ids[2],), [])
            scan.assert_called_once()
            # A READ already queued before the manual selection must also yield.
            with patch.object(node, "_handle_picker_command") as dispatch:
                picker.HMBVideoPickerLibrary._queue_picker_read(node, command)
                dispatch.assert_not_called()
                assert node._hmb_read_requests[workspaces[2]]["status"] == "cancelled"
        with patch.object(picker, "_picker_auto_maya_source", return_value=""):
            expect((ids[2],), [])
        with patch.object(publisher, "_hmb_shot_hierarchy_snapshot", return_value={}):
            expect((ids[1],), [1])
            short = names[1].removesuffix("__")
            with patch.dict(shots[1], name=short), patch.dict(state["shot_selections"][1], name=short):
                expect((ids[1],), [1])
            for label, expected in (("e205_s108c001-s109c001__", [1]),
                                    ("e205_s108c001-bad__", []), ("../e205s108c001__", [])):
                with patch.dict(shots[1], name=label), patch.dict(state["shot_selections"][1], name=label):
                    expect((ids[1],), expected)
            # Reconciliation/first naming never clears an occupied workspace. Only a
            # trusted change to a previously named shot can retire the old scene.
            old = files[0].as_posix()
            saved = dict(scene_path=old, scene_request_path=old, scene_draft_path=old,
                         native_read_ready=True, native_metadata={"scene_path": old},
                         scene_stage="OUTLINER_READY")
            for active in (workspaces[0], workspaces[1]):
                before = picker._parse_state(dict(state, active_picker_shot_uuid=active,
                    picker_scene_owner_uuid=active, picker_scene_states={w: dict(saved) for w in workspaces}, **saved))
                def commit(value):
                    state.clear()
                    state.update(picker._parse_state(value))

                with patch.dict(state, before), patch.object(node, "_write_state", side_effect=commit):
                    expect((ids[1],), [])
                    node._hmb_read_requests = {w: {"status":"complete","scene_path":old} for w in workspaces}
                    node._hmb_auto_read_named_shots(channel, (ids[1],), rebind_shot_uuids=(ids[1],))
                    cmd = node._queue_picker_read.call_args.args[0]
                    assert cmd["payload"]["scene_path"] == files[1].as_posix()
                    assert cmd["payload"]["picker_shot_uuid"] == workspaces[1]
                    assert state["active_picker_shot_uuid"] == active
                    assert set(node._hmb_read_requests) == {workspaces[0], workspaces[2]}
                    for w in workspaces:
                        scene = picker._activate_picker_workspace_projection(state, w)
                        assert scene["scene_path"] == ("" if w == workspaces[1] else old)
                        assert bool(scene["native_read_ready"]) == (w != workspaces[1])
                        if w == workspaces[1]:
                            assert not scene["native_metadata"] and not scene["outliner_nodes"]
                    assert not node._hmb_picker_read_busy()
            for label in ("e205s999c001__", "Untitled"):
                with patch.dict(state, before), patch.dict(shots[1], name=label), \
                     patch.dict(state["shot_selections"][1], name=label), \
                     patch.object(node, "_write_state", side_effect=commit):
                    node._queue_picker_read.reset_mock()
                    node._hmb_auto_read_named_shots(channel, (ids[1],), rebind_shot_uuids=(ids[1],))
                    assert not state["scene_path"] and not state["native_read_ready"]
                    node._queue_picker_read.assert_not_called()
                    assert not node._hmb_picker_read_busy()
        node._start_ui_operation.assert_not_called()
        dialog.assert_not_called()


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

        # Single and multiple matches require confirmation in the shared browser.
        with patch.dict(os.environ, HMB_MAYA_SCENE_TEST_SELECTION=""), \
                patch("_hmb_file_dialog.choose_paths", side_effect=[[], [str(chosen)], []]) as dialog:
            assert picker._choose_maya_scene_file(matches=[chosen]) == ""
            assert dialog.call_args.kwargs["initialfile"] == chosen.name
            assert dialog.call_args.kwargs["initialdir"] == chosen.parent
            assert picker._choose_maya_scene_file(matches=matches) == str(chosen)
            assert dialog.call_args.kwargs["matches"] == matches
            assert picker._choose_maya_scene_file(matches=matches) == ""
            assert dialog.call_args.kwargs["initialdir"] == source
            assert dialog.call_args.kwargs["initialfile"] == ""
            assert "*.blend" in dialog.call_args.kwargs["filetypes"][0][1]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hmb-shot-source-") as temporary:
        root = Path(temporary).resolve()
        run(root)
        auto_sources(root / "matches")
        auto_reads(root / "naming")
    print("PASS: manual Browse without READ, named-shot Maya auto-READ, exact source ranking and Shot isolation")
