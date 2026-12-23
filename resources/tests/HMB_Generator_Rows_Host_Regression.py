"""Exercise one native Generator with five independently rendered pages, off network."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from copy import deepcopy
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
sys.path.insert(0, str(ROOT))
import HMB_Workflow_Consolidation_Host_Regression as fixture
import HMB_Seedance_Execution_Mode_Host_Regression as modes
from hmb_host_workflow import run_in_fixture_workflow

send = modes.send
CHANNEL = modes.CHANNEL
SHOTS = [dict(row, name=f"e202s{row['number']+75:03d}c001__") for row in modes.SHOTS]


async def exercise(engine, temp):
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    import _hmb_generator_rows as rows
    import _hmb_shot_routing as routing

    engine.event_manager.initialize_queue()
    _, _, images, _, _, g = fixture.register_library(engine)
    assert Path(rows.__file__).resolve().parent == Path(g.__file__).resolve().parent == ROOT
    try:
        send(engine, EnsureWorkflowAndFlowRequest(flow_name="IndependentVideoRows"))

        def create(kind, name):
            result = send(engine, CreateNodeRequest(node_type=kind, node_name=name, initial_setup=True,
                specific_library_name="HMB_GP_Production", create_error_proxy_on_failure=False))
            return engine.node_manager.get_node_by_name(result.node_name)

        source = create("HMBImageAssetLibrary", "Images")
        state = images._default_state()
        state["shot_routing"].update(channel_uuid=CHANNEL, publisher_instance_uuid=modes.PUBLISHER,
            generation=1, shots=[dict(row, selected_source_uids=[]) for row in SHOTS], active_shot_uuid=SHOTS[0]["shot_uuid"])
        send(engine, SetParameterValueRequest(node_name=source.name, parameter_name=images.WIDGET_STATE_PARAMETER,
            value=json.dumps(state, ensure_ascii=False), initial_setup=True))
        source._hmb_initial_catalog_scan_pending = False
        node = create("HMBSeedanceGeneration", "First")
        extra = create("HMBSeedanceGeneration", "Second")
        catalog = source._hmb_shot_routing_catalog()
        for n in (node, extra):
            n._hmb_reconcile_shot_routing(catalog)
            n._sync_seedance_shot_widget(emit_change=True)
        assert extra._hmb_seedance_routing_mode() == "only"
        assert extra.metadata["size"] == {"width": 980, "height": 1536}
        assert extra._hmb_reset_selected_shot() is False
        assert not extra._hmb_available_seedance_shot_catalog(catalog).get("shots")
        assert node._hmb_seedance_routing_mode() == "shot"
        assert node.get_parameter_by_name(g.SEEDANCE_PREFLIGHT_PARAMETER).hide
        gallery = node._hmb_video_gallery

        def ui():
            return node.get_parameter_value(rows.HEADER)

        def action(kind, number, **override):
            current = ui()
            command = dict(schema=rows.ACTION, version=1, action=kind, channel_uuid=CHANNEL,
                           shot_uuid=SHOTS[number - 1]["shot_uuid"], catalog_generation=catalog["generation"],
                           expected_revision=current["execution_mode_revision"],
                           expected_instance=current["execution_mode_instance"], request_id=uuid4().hex)
            command.update(override)
            request = SetParameterValueRequest(node_name=node.name, parameter_name=rows.HEADER,
                value=command, initial_setup=False)
            if (kind in {"open", "close"} and not override
                    and command["shot_uuid"] == node._shot_identity()["shot_uuid"]):
                # A repeated selection or a legacy collapse must not republish
                # the editor or replace a stored page just to keep it open.
                before = deepcopy(current)
                stored = deepcopy(rows.state(node))
                with patch.object(rows, "persist", wraps=rows.persist) as persist, patch.object(
                        node, "_sync_seedance_shot_widget", wraps=node._sync_seedance_shot_widget) as refresh:
                    send(engine, request)
                    persist.assert_not_called()
                    refresh.assert_not_called()
                assert ui() == before and rows.state(node) == stored
                assert ui()["shot_manager"]["expanded"] is True
                return ui()["shot_manager"]
            if kind == "open" and not override:
                before = gallery.revision
                with patch.object(node, "publish_update_to_parameter", wraps=node.publish_update_to_parameter) as events:
                    send(engine, request)
                updates = [call.args for call in events.call_args_list
                           if call.args and call.args[0] in (g.VIDEO_GALLERY, rows.HEADER)]
                assert [name for name, _ in updates] == [g.VIDEO_GALLERY, rows.HEADER], updates
                snapshot = updates[0][1]
                assert snapshot["slot"] == number and snapshot["revision"] == before + 1
                assert snapshot == gallery.value() == node.get_parameter_value(g.VIDEO_GALLERY)
                assert node.get_parameter_value(rows.HISTORY) == gallery.history()
            else:
                send(engine, request)
            after = ui()["shot_manager"]
            assert after["request_id"] == command["request_id"], (after, command)
            if not override:
                assert not after["error"], after
            return after

        assert len(ui()["shot_manager"]["rows"]) == 5
        assert not extra.get_parameter_value(rows.HEADER)["shot_manager"]["rows"]

        def check_display():
            from _hmb_client_review_media import _gallery_scope

            saved = deepcopy(rows.state(node))
            with patch.object(rows, "fresh", side_effect=AssertionError("display allocated an owner")), \
                    patch.object(rows, "read_page", side_effect=AssertionError("display hydrated a page")):
                manager = rows.view(node, catalog, ui())
                detached = rows.view(node, catalog, {**ui(), "shot": {}})
                assert all("display_page" not in row for row in detached["rows"])
                assert rows.view(node, catalog, ui())["rows"] == manager["rows"]
            for shot, row in zip(SHOTS, manager["rows"], strict=True):
                actual = rows.settings_view(node, {**shot, "channel_uuid": CHANNEL})
                page = row["display_page"]
                assert row["shot_uuid"] == shot["shot_uuid"]
                assert row["gallery_runtime_id"] == gallery.runtime
                assert row["gallery_channel"] == gallery.channel
                assert row["gallery_scope"] == _gallery_scope(rows.identity(catalog, shot))
                if row["number"] == gallery.slot:
                    assert row["gallery_scope"] == gallery.value()["scope"]
                assert set(page) == {*rows._DISPLAY_FIELDS, "output_file"}
                assert page == {k: actual.get_parameter_value(k) for k in page}, page
                assert type(page["duration"]) is int and type(page["generate_audio"]) is bool
            assert rows.state(node) == saved
            target = rows.identity(catalog, SHOTS[1])
            target_key = rows.key(target)
            card = "b" * 32
            history = dict(version=1, scope=_gallery_scope(target), ids=[card], removed=[])
            record = {rows.OWNER: "offline-owner", "model_id": "Kling 4.0",
                      "kling_output_file": r"C:\private\shot2.mov", "output_file": "private.mp4",
                      rows.RECOVERY: {"prompt": "private"}, "draft_job_id": "private", rows.HISTORY: history}

            def hint(value):
                return rows._display_row(node, {target_key: value}, target, rows.active(node), gallery)

            assert not hint({})
            assert "private" not in json.dumps(hint(record))
            assert hint(record)["display_page"]["kling_output_file"] == "shot2.mov"
            assert hint(record)["gallery_latest_id"] == card
            # Opening a legacy 2.6 page must agree with the fast row preview.
            # The original accepted task still describes its MP4 source.
            legacy = {**record, "model_id": "Seedance 2.6", "output_format": "mp4",
                      "output_file": r"C:\private\take_v{_index:03}.MP4",
                      rows.RECOVERY: {"task_id": "job-previous", "output_format": "mp4"}}
            original = deepcopy(legacy)
            preview = hint(legacy)["display_page"]
            assert (preview["output_format"], preview["output_file"]) == ("mov", "take_v{_index:03}.mov")
            with patch.object(rows, "state", return_value={"version": 1, "pages": {target_key: legacy}}):
                working = rows.values_for(node, target)
            assert working["output_format"] == "mov" and working["output_file"] == r"C:\private\take_v{_index:03}.mov"
            assert working[rows.RECOVERY] == original[rows.RECOVERY] and legacy == original
            assert hint({**legacy, "model_id": "Seedance 2.5"})["display_page"]["output_format"] == "mp4"
            assert "kling_output_file" not in hint({**record, "kling_output_file": "https://test.invalid/clip.mov"})["display_page"]
            for update in ({"removed": [card]}, {"scope": ""}, {"pending_ids": [card]}, {"ids": ["bad", card]}):
                assert "gallery_latest_id" not in hint({**record, rows.HISTORY: {**history, **update}})

        check_display()
        # A new shot with the same slot may arrive before the gallery event.
        # Only the opaque scope changes, even with the same name and runtime.
        orphan = SimpleNamespace(parameter_values={})
        peer = type(gallery)()
        old = rows.identity(catalog, SHOTS[0])
        new = {**old, "shot_uuid": str(uuid4())}
        peer.bind(orphan, old)
        stale = peer.value()
        header = rows._display_row(node, {}, new, rows.active(node), None)
        assert header["gallery_scope"] and header["gallery_scope"] != stale["scope"]
        assert not peer.value(default=True)["scope"]
        peer.bind(orphan, new)
        fresh = peer.value()
        assert all(stale[k] == fresh[k] for k in ("slot", "channel", "runtime_id"))
        assert fresh["scope"] == header["gallery_scope"]
        peer.bind(orphan, {})
        assert not peer.value()["scope"]
        peer.close()
        print("PASS same-slot replacement rejects the previous gallery scope, Only clears scope", flush=True)
        size = deepcopy(node.metadata["size"])
        initial_revision = ui()["execution_mode_revision"]
        assert size == {"width": 980, "height": 1304 + 42 * 5 - 38}, size
        for i in range(1, 6):
            if i == 2:
                # A transitioning status and two consecutive idle rows both
                # produce one complete gallery, ahead of the header receipt.
                gallery.set_activity(node, {"phase": "running", "model": "Seedance"})
            action("open", i)
            assert gallery.activity is None
            assert node._shot_identity()["shot_uuid"] == SHOTS[i-1]["shot_uuid"]
            node.set_parameter_value("duration", 3+i)
            node.set_parameter_value("generate_audio", i % 2 == 0)
            node.set_parameter_value("output_file", f"my_{i}.mov")
        check_display()
        print("PASS exact per-shot display, unopened and saved pages, gallery ownership, no private state", flush=True)
        # A delayed reset of the initial row cannot reset the newly mounted row.
        before = rows.capture(node)
        assert action("reset", 1, expected_revision=initial_revision)["error"]
        assert rows.capture(node) == before
        # A rejected transition cannot consume or replace the prior gallery.
        previous = deepcopy(gallery.value())
        with patch.object(node, "_hmb_commit_seedance_mode", side_effect=ValueError("offline rejection")):
            assert action("open", 2, request_id=uuid4().hex)["error"] == "offline rejection"
        assert gallery.value() == previous and node._shot_identity()["shot_uuid"] == SHOTS[4]["shot_uuid"]

        restore = gallery.restore

        def assert_staged(owner):
            assert owner.get_parameter_value(rows.HISTORY) == gallery.history()
            restore(owner)

        with (patch.object(gallery, "restore", side_effect=assert_staged) as restoring,
              patch.object(node, "_sync_video_gallery_activity", side_effect=RuntimeError("offline preview failed")),
              patch.object(node, "publish_update_to_parameter", wraps=node.publish_update_to_parameter) as events):
            assert not action("open", 2, request_id=uuid4().hex)["error"]
            restoring.assert_called_once_with(node)
            updates = [c.args[1] for c in events.call_args_list if c.args and c.args[0] == g.VIDEO_GALLERY]
            assert updates == [gallery.value()] and updates[0]["slot"] == 2
            gallery.publish(node)
            assert events.call_args.args == (g.VIDEO_GALLERY, gallery.value())
        print("PASS one gallery before row acknowledgement, intermediate history retained, rejection and preview failure recovery", flush=True)
        # Old saves could have all five rows closed with shot 02 selected.
        saved = dict(deepcopy(rows.state(node)), expanded=False)
        node.set_parameter_value(rows.STORE, deepcopy(saved), initial_setup=True)
        node._sync_seedance_shot_widget(emit_change=True)
        assert ui()["shot_manager"]["expanded"] is True
        assert ui()["shot"]["shot_uuid"] == SHOTS[1]["shot_uuid"]
        assert rows.state(node) == saved
        action("close", 2)
        action("open", 2)
        assert node.get_parameter_value("output_file") == "my_2.mov"
        for i in (3, 1, 5, 4, 2, 1):
            assert action("open", i)["expanded"]
            assert ui()["shot"]["shot_uuid"] == SHOTS[i-1]["shot_uuid"]
            assert routing._subscription_is_authoritative(routing._subscription_for(node))
            # The next event can come from an upstream editor, without a
            # Generator Reset or an explicit graph refresh in between.
            assert routing.reconcile_shot_routing(source)["code"] == "ready"
            assert node.get_parameter_value("duration") == 3+i
            assert node.get_parameter_value("generate_audio") == (i % 2 == 0)
            assert node.get_parameter_value("output_file") == f"my_{i}.mov"
            assert action("close", i)["expanded"]
            assert action("open", i)["expanded"]
            assert node.metadata["size"] == size
        print("PASS always-open Binding, legacy folded state, repeated selection without refresh", flush=True)
        assert action("run", 4, expected_instance="retired")["error"]
        assert action("open", 2, expected_revision=-1)["error"]
        assert action("run", 3, catalog_generation=catalog["generation"] + 1)["error"]
        assert not node._hmb_row_runs
        # The existing form's personal values must survive Binding -> Only
        # and returning to an earlier shot must not borrow personal settings.
        action("open", 4)
        modes.select(engine, g, node)
        assert not ui()["shot_manager"]["rows"]
        node.set_parameter_value("duration", 9)
        node.set_parameter_value("output_file", "only.mov")
        assert node.metadata["size"] == {"width": 980, "height": 1536}
        modes.select(engine, g, node, SHOTS[3]["shot_uuid"])
        assert node.get_parameter_value("duration") == 7
        assert node.get_parameter_value("output_file") == "my_4.mov"
        # Dropping the catalogue clears the four live routing fields. The form
        # still belongs to this shot, even when Only is requested while waiting.
        shot_owner = node.get_parameter_value(rows.OWNER)
        node._hmb_clear_shot_routing_catalog("publisher_unavailable")
        assert node._hmb_seedance_routing_mode() == "waiting"
        assert rows.active(node) == rows.key(rows.identity(catalog, SHOTS[3]))
        modes.select(engine, g, node)
        assert node.get_parameter_value("duration") == 9
        assert node.get_parameter_value("output_file") == "only.mov"
        assert node.get_parameter_value(rows.OWNER) != shot_owner
        node.set_parameter_value("duration", 11)
        node._hmb_reconcile_shot_routing(catalog)
        modes.select(engine, g, node, SHOTS[3]["shot_uuid"])
        assert node.get_parameter_value("duration") == 7
        assert node.get_parameter_value("output_file") == "my_4.mov"
        assert node.get_parameter_value(rows.OWNER) == shot_owner
        modes.select(engine, g, node)
        assert node.get_parameter_value("duration") == 11
        modes.select(engine, g, node, SHOTS[0]["shot_uuid"])
        assert node.metadata["size"] == size
        before = rows.capture(node)
        node._hmb_recheck_bound_shots()
        await node._hmb_preflight_task
        report = node.get_parameter_value(g.SEEDANCE_PREFLIGHT_PARAMETER)
        assert len(report["rows"]) == 5, report
        assert all(not any(issue["code"] in {"generator_missing", "row_unavailable", "output_duplicate"}
                           for issue in item["issues"]) for item in report["rows"])
        assert rows.capture(node) == before
        assert extra._hmb_seedance_routing_mode() == "only"
        # A migrated save can hold the same unnumbered managed basename
        # on multiple unopened pages. Their run copies must be distinct and
        # the stored originals must remain untouched.
        original_store = deepcopy(rows.state(node))
        imported = deepcopy(original_store["pages"])
        for shot in SHOTS[1:4]:
            key = rows.key(rows.identity(catalog, shot))
            imported[key].update(output_file="volcengine_seedance_video.mov",
                                 last_frame_file="seedance_2_5_last_frame.png", output_format="mov")
        rows.persist(node, pages=deepcopy(imported))
        for shot in SHOTS[1:4]:
            number = shot["number"]
            still = rows.read_page(node, rows.identity(catalog, shot))
            assert still.get_parameter_value("output_file") == f"volcengine_seedance_video_shot_{number:02d}.mov"
            assert still.get_parameter_value("last_frame_file") == f"seedance_2_5_last_frame_shot_{number:02d}.png"
        assert rows.state(node)["pages"] == imported
        node._hmb_recheck_bound_shots()
        await node._hmb_preflight_task
        report = node.get_parameter_value(g.SEEDANCE_PREFLIGHT_PARAMETER)
        assert len(report["rows"]) == 5
        assert not any(issue["code"] == "output_duplicate" for item in report["rows"] for issue in item["issues"])
        assert rows.state(node)["pages"] == imported
        rows.persist(node, pages=original_store["pages"])
        print("PASS 5 pages, independent controls, 2nd Only, stale commands, reset checks all rows", flush=True)

        entered, gates, results = {}, {i: asyncio.Event() for i in range(1, 6)}, []
        async def offline_execution(run):
            # The real aprocess/locks/admission run, provider boundary replaced.
            shot = run._shot_identity()
            number = shot["shot_number"]
            assert run._hmb_shot_channel_subscription()["enabled"]
            assert number not in entered
            entered[number] = run
            run._hmb_running_edit_shot = shot
            run._sync_render_edit_lock({})
            assert run.get_parameter_value("duration") == 3+number
            assert run.get_parameter_value("output_file") == f"my_{number}.mov"
            assert run._output_file._node is run
            check = run._generation_recovery_state()
            run._begin_generation_preview()
            run.set_parameter_value(rows.RECOVERY, dict(check, task_id=f"job-{number}", task_identity="broker_task",
                                    stage="accepted", status="queued", generation_origin=run._capture_generated_video_origin()))
            run._set_generation_status("running", generation_id=f"job-{number}")
            await asyncio.wait_for(gates[number].wait(), 10)
            assert run._shot_identity() == shot
            assert run._generation_recovery_state()["task_id"] == f"job-{number}"
            results.append(number)
            run.parameter_output_values["generation_id"] = f"job-{number}"
            run._set_status_results(was_successful=True, result_details=f"row {number}")

        with patch.object(g._GeneratorRowExecution, "_aprocess_impl", offline_execution):
            first = action("run", 1)
            assert "kling_output_file" in ui()["shot_edit_fields"]
            assert not node._generation_refresh_running
            node._on_refresh_clicked(None, None)
            assert not node._generation_refresh_running
            try:
                node._hmb_commit_seedance_mode()
            except ValueError:
                pass
            else:
                raise AssertionError("A running shot lost its Binding")
            action("run", 1, request_id=first["request_id"])
            action("run", 1)
            await asyncio.sleep(0)
            assert len(entered) == 1, entered
            for number in (2, 3, 4, 5):
                action("open", number)
                action("run", number)
                await asyncio.sleep(0)
            assert set(entered) == set(range(1, 6))
            assert len({run._draft_owner_id() for run in entered.values()}) == 5
            assert len({run._generation_recovery_state()["journal_id"] for run in entered.values()}) == 5
            assert len(routing.shot_edit_locks(node)) == 5
            assert all(row["running"] for row in ui()["shot_manager"]["rows"])
            for number in (3, 1, 5, 2, 4, 3):
                action("open", number)
                activity = gallery.activity
                assert activity["phase"] == "running" and activity["live"] and not activity.get("saved_wait")
                assert activity["shot"] == SHOTS[number-1]["name"]
                assert activity["started_at_ms"] == entered[number]._hmb_generation_started_at_ms
            print("PASS live progress and original timer follow only the selected running Shot", flush=True)
            for number in (2, 5, 4, 1, 3):
                gates[number].set()
                await asyncio.wait_for(entered[number]._hmb_row_task, 3)
                assert len(routing.shot_edit_locks(node)) == 5-len(results)
                action("open", number)
                assert node.get_parameter_value(rows.RECOVERY)["task_id"] == f"job-{number}"
                assert node.parameter_output_values["generation_id"] == f"job-{number}"
            assert not node._hmb_row_runs and results == [2, 5, 4, 1, 3]
        print("PASS 5 concurrent shot owners, 5 locks, independent recovery, out-of-order completion, no duplicates", flush=True)
        # A delayed share read must never deliver the prior file or job to a
        # different page, even if the user has already returned to its slot.
        checkpoint = dict(node._generation_recovery_state(), stage="local_succeeded", status="succeeded",
                          terminal=False, task_id="job-3")
        original = g.VideoUrlArtifact(value="P:/projects/fixture/shot03.mov", name="shot03.mov")
        node.parameter_output_values["VIDEO_OUT"] = original
        reads = node._hmb_row_preview_reads = threading.local()
        reads.values = {}
        gate = asyncio.Event()

        async def delayed(read):
            await gate.wait()
            return True, {"source": original.value, "url": "http://127.0.0.1:8124/external/shot03.mov"}

        with (patch.object(node, "_generation_recovery_state", return_value=checkpoint),
              patch.object(node, "_restore_generation_recovery_preview") as apply,
              patch.object(g.asyncio, "to_thread", delayed)):
            assert node._defer_completed_row_preview(checkpoint)
            task = node._hmb_row_preview_task
            assert not node._local_original_generation_preview()
            await asyncio.sleep(0)
            node.parameter_output_values["VIDEO_OUT"] = g.VideoUrlArtifact(value=original.value, name=original.name)
            gate.set()
            await task
            apply.assert_not_called()
            assert node._defer_completed_row_preview(checkpoint)
            task = node._hmb_row_preview_task
            rows._cancel_preview(node)
            await asyncio.gather(task, return_exceptions=True)
            apply.assert_not_called()
            assert node._defer_completed_row_preview(checkpoint)
            await node._hmb_row_preview_task
            apply.assert_called_once_with(verified_presence=True)
            assert not node._defer_completed_row_preview(dict(checkpoint, stage="accepted", status="running"))
        print("PASS late share preview rejected on replacement or switch, same job delivered once", flush=True)

        # Row 03 is selected. Ordinary Run must not retry an uncertain submission.
        # Explicit Reset retires the client key, retaining its separate receipt.
        selected = rows.key(rows.identity(catalog, SHOTS[2]))
        assert rows.active(node) == selected
        other_pages = deepcopy(rows.state(node)["pages"])
        video = temp / "previous-03.mov"
        video.write_bytes(b"offline previous result")
        node.parameter_output_values["VIDEO_OUT"] = g.VideoUrlArtifact(value=str(video), name=video.name)
        unknown = dict(checkpoint, task_id="hmb-" + "f" * 32, task_identity="client_request",
                       generation_origin=node._capture_generated_video_origin(), draft_action=g.DRAFT_ACTION_PREVIEW,
                       stage="submission_unknown", status="submission_unknown", terminal=False)
        assert rows.key(unknown["generation_origin"]) == selected
        node.set_parameter_value(rows.RECOVERY, unknown, emit_change=False)
        node.parameter_output_values.update(generation_id=unknown["task_id"], generation_status=unknown["status"])
        assert node._generation_recovery_blocks_new_submission()
        with patch.object(rows, "start") as submit:
            for pending in (dict(unknown, task_identity="broker_task", task_id="job-"+"f"*32),
                            dict(unknown, status="running", stage="accepted"),
                            dict(unknown, draft_action=g.DRAFT_ACTION_FINAL),
                            dict(unknown, generation_origin=dict(unknown["generation_origin"],
                                 shot_uuid=SHOTS[1]["shot_uuid"], name=SHOTS[1]["name"], number=2))):
                node.set_parameter_value(rows.RECOVERY, pending, emit_change=False)
                node.parameter_output_values["generation_id"] = pending["task_id"]
                before = rows.capture(node)
                try:
                    node._hmb_reset_selected_shot()
                except (ValueError, RuntimeError):
                    pass
                else:
                    raise AssertionError(("Reset forgot a protected request",pending["task_identity"],
                                          pending["status"],pending["draft_action"],pending["generation_origin"]["number"]))
                assert rows.capture(node) == before
            node.set_parameter_value(rows.RECOVERY, unknown, emit_change=False)
            node.parameter_output_values["generation_id"] = unknown["task_id"]
            node._submission_outcome_unknown = True
            node._publish_generation_preview("submission_unknown", generation_id=unknown["task_id"], action="refresh_existing")
            with (patch.object(g, "_write_seedance_recovery_journal", wraps=g._write_seedance_recovery_journal) as archive,
                  patch.dict(node._hmb_row_runs, {rows.key(rows.identity(catalog, SHOTS[1])): object()})):
                assert not action("reset", 3)["error"]
                archive.assert_called_once()
                old = archive.call_args.args[0]
                assert old["journal_id"] != unknown["journal_id"]
                assert json.loads(g._seedance_recovery_journal_path(old["journal_id"]).read_bytes())["task_id"] == unknown["task_id"]
            assert not node._generation_recovery_blocks_new_submission()
            assert not node._retry_uses_existing_generation(node._generation_recovery_state())
            assert not node._submission_outcome_unknown and not node._authoritative_existing_generation_id()
            assert node._hmb_generation_preview_state["phase"] == "idle"
            assert node.parameter_output_values["VIDEO_OUT"].value == str(video)
            assert rows.state(node)["pages"] == other_pages
            submit.assert_not_called()
        with patch.object(g._GeneratorRowExecution, "_aprocess_impl", autospec=True) as execute:
            action("run", 3)
            run = node._hmb_row_runs[selected]
            await asyncio.wait_for(run._hmb_row_task, 3)
            execute.assert_awaited_once_with(run)
            assert not run._generation_recovery_state()["task_id"]
            assert run._new_generation_client_request_id() != unknown["task_id"]

        with patch.object(rows, "start") as submit:
            failed = dict(checkpoint, task_id="job-" + "3" * 32, task_identity="broker_task",
                          stage="terminal", status="failed", terminal=True)
            node.set_parameter_value(rows.RECOVERY, failed, emit_change=False)
            node.parameter_output_values.update(generation_id=failed["task_id"], generation_status="failed")
            node._hmb_row_checks[selected] = {"status": "error", "detail": "offline failure"}
            siblings = {k: deepcopy(v) for k, v in node._hmb_row_checks.items() if k != selected}
            with patch.dict(node._hmb_row_runs, {rows.key(rows.identity(catalog, SHOTS[1])): object()}):
                assert not action("reset", 3)["error"]
                assert node._hmb_row_checks == siblings
            submit.assert_not_called()
        cleared = node._generation_recovery_state()
        assert not cleared["task_id"] and cleared["journal_id"] == failed["journal_id"]
        assert cleared["revision"] > failed["revision"] and cleared["updated_at_ms"] > failed["updated_at_ms"]
        assert rows.active(node) == selected and rows.state(node)["pages"] == other_pages
        assert node.parameter_output_values["VIDEO_OUT"].value == str(video)
        assert video.read_bytes() == b"offline previous result"
        assert not node._generation_recovery_blocks_new_submission() and not node._hmb_row_runs
        with patch.object(g._GeneratorRowExecution, "_aprocess_impl", autospec=True) as execute:
            action("run", 3)
            run = node._hmb_row_runs[selected]
            await asyncio.wait_for(run._hmb_row_task, 3)
            execute.assert_awaited_once_with(run)
        assert not node._hmb_row_runs and rows.state(node)["pages"] == other_pages
        print("PASS reset 03/05 archives client key, preserves video and siblings, rearms one fresh Run", flush=True)
        # A manual reset releases just the current Run latch. A later
        # successful receipt locks it again without losing the previous media.
        owner = node._draft_owner_id()
        checkpoint = dict(cleared, task_id="job-" + "c"*32, task_identity="broker_task",
                          generation_origin=node._capture_generated_video_origin(),
                          stage="local_succeeded", status="succeeded", render_input_sha256="a"*64)
        with patch.object(node, "_render_authoring_digest", return_value="a"*64):
            node.set_parameter_value(rows.RECOVERY, checkpoint, emit_change=False)
            node._remember_completed_render(checkpoint)
            assert node._draft_ui_state()["render_completed"]
            assert node._hmb_reset_selected_shot()
            ready = node._draft_ui_state()
            assert not ready["run_locked"] and not ready.get("render_completed")
            assert node._generation_recovery_state()["task_id"] == checkpoint["task_id"]
            assert node._draft_owner_id() == owner and rows.state(node)["pages"] == other_pages
            node._remember_completed_render(checkpoint)
            assert node._draft_ui_state()["render_completed"]
        print("PASS successful reset keeps delivered receipt, subsequent completion re-locks Run", flush=True)
        for provider, storage, field, failure in (
            ("_uses_local_kling", g.KLING_4_CHECKPOINT, g.KLING_4_RESUME, "errored"),
            ("_uses_managed_seedance", g._managed_seedance.CHECKPOINT, "resume_generation_id", "failed"),
        ):
            job = "job-" + uuid4().hex
            record = dict(status=failure, generation_id=job, origin=node._capture_generated_video_origin())
            with patch.object(node, provider, return_value=True):
                node.parameter_values[storage] = record
                node.parameter_values[field] = "job-" + uuid4().hex
                try:
                    node._hmb_reset_selected_shot()
                except ValueError:
                    pass
                else:
                    raise AssertionError("Different resume ID was forgotten")
                assert node.get_parameter_value(storage) == record
                node.parameter_values[field] = job
                assert node._hmb_reset_selected_shot()
                assert not node.get_parameter_value(storage) and not node.get_parameter_value(field)
                assert rows.state(node)["pages"] == other_pages
        print("PASS Kling and BytePlus clear terminal failure and matching resume only", flush=True)
        # Reset the closed first page without changing the mounted third page.
        action("open", 1)
        first_key = rows.active(node)
        request = dict(unknown, task_id="hmb-" + "1"*32, generation_origin=node._capture_generated_video_origin())
        node.set_parameter_value(rows.RECOVERY, request, emit_change=False)
        node.parameter_output_values.update(generation_id=request["task_id"], generation_status=request["status"])
        node.parameter_output_values["VIDEO_OUT"] = g.VideoUrlArtifact(value=str(video), name=video.name)
        node._publish_generation_preview("submission_unknown", generation_id=request["task_id"], action="refresh_existing")
        action("open", 3)
        current = rows.capture(node)
        snapshot = deepcopy(rows.state(node)["pages"])
        with patch.dict(node._hmb_row_runs, {first_key: object()}):
            assert action("reset", 1, request_id=uuid4().hex)["error"]
            assert rows.state(node)["pages"] == snapshot
        with patch.object(rows, "start") as submit:
            assert not action("reset", 1)["error"]
            submit.assert_not_called()
        assert rows.active(node) == selected and rows.capture(node) == current
        for k, page in rows.state(node)["pages"].items():
            if k != first_key:
                assert page == snapshot[k]
            else:
                assert not page[rows.RECOVERY]["task_id"]
                for field in (*rows.SETTINGS, rows.HISTORY, rows.OWNER, "HMB_GENERATED_VIDEO_SOURCE"):
                    assert page.get(field) == snapshot[k].get(field), field
        action("open", 1)
        assert not node._authoritative_existing_generation_id() and not node._generation_recovery_blocks_new_submission()
        assert node.parameter_output_values["VIDEO_OUT"].value == str(video)
        assert node._hmb_generation_preview_state["phase"] == "idle"
        print("PASS inactive row 01 reset without opening, edits, media loss or submission",flush=True)
    finally:
        LibraryRegistry.unregister_library("HMB_GP_Production", event_manager=engine.event_manager)


def main():
    with tempfile.TemporaryDirectory(prefix="hmb-generator-rows-") as directory, ExitStack() as stack:
        temp = Path(directory)
        overrides = {key: str(temp/key) for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
            "LOCALAPPDATA", "APPDATA", "GTN_CONFIG_WORKSPACE_DIRECTORY", "HMB_IMAGE_PROJECTS_ROOT")}
        for folder in overrides.values():
            Path(folder).mkdir()
        stack.enter_context(patch.dict(os.environ, overrides))
        stack.enter_context(patch.object(socket, "create_connection", modes.deny))
        # Windows asyncio builds its own loopback socket pair at startup.
        local_connect = socket.socket.connect
        def only_loopback(sock, target):
            if target[0] not in {"127.0.0.1", "::1"} or target[1] in modes._LIVE_SERVICE_PORTS:
                return modes.deny()
            return local_connect(sock, target)
        stack.enter_context(patch.object(socket.socket, "connect", only_loopback))
        from griptape_nodes.retained_mode.engine import engine_scope
        import HMBSeedanceGeneration as g
        import HMBImageAssetLibrary as images
        import HMBAgentLibrary as agents
        import _hmb_shot_routing as routing
        import _hmb_library_bootstrap as bootstrap
        stack.enter_context(patch.object(bootstrap._Registration, "start_web_worker", lambda *a, **kw: None))
        for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
            stack.enter_context(patch.object(routing, name, lambda *a, **kw: False))
        stack.enter_context(patch.object(images.HMBImageAssetLibrary, "_schedule_catalog_scan", lambda *a, **kw: None))
        stack.enter_context(patch.object(g.HMBSeedanceGeneration, "_process_generation", modes.deny))
        stack.enter_context(patch.object(agents.HMBAgentLibrary, "process", modes.deny))
        logging.disable(logging.WARNING)
        with engine_scope() as engine:
            asyncio.run(run_in_fixture_workflow(engine, "IndependentVideoRows", exercise, temp))
        assert not modes.ATTEMPTS, modes.ATTEMPTS


if __name__ == "__main__":
    main()
