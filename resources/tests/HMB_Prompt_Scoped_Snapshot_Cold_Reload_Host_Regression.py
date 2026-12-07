"""Real SDK cold reopen rebases five exact source views with high saved clocks."""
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
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
CHANNEL = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
PUBLISHER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ROWS = [dict(shot_uuid=f"cccccccc-cccc-4ccc-8ccc-{n:012d}", number=n,
    name=f"Exact asset {n}", revision=1, selected_source_uids=[f"import:image-{n}"])
    for n in range(1, 6)]


def send(engine, request):
    request.broadcast_result = False
    result = engine.handle_request(request)
    assert result.succeeded(), str(result.result_details)
    return result


async def exercise(engine, *, check_image_repair=False):
    import HMBImageAssetLibrary as images
    import HMBVideoPickerLibrary as pickers
    import HMBPromptLibrary as prompts
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.flow_events import (
        SerializeFlowToCommandsRequest, DeserializeFlowFromCommandsRequest, DeleteFlowRequest)
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8-sig"))
    library = LibraryRegistry.generate_new_library(schema)
    classes = {cls.__name__: cls for cls in (images.HMBImageAssetLibrary,
        pickers.HMBVideoPickerLibrary, prompts.HMBPromptLibrary)}
    for definition in schema.nodes:
        cls = classes.get(definition.class_name)
        if cls:
            library.register_lazy_node_type(definition.class_name, definition.metadata, lambda cls=cls: cls)
    engine.event_manager.initialize_queue()
    workflow_context = ExitStack()
    try:
        result = send(engine, EnsureWorkflowAndFlowRequest(flow_name="PrivateScopedColdReload"))
        if getattr(result, "open_workflow", None) is not None:
            workflow = engine.open_workflows.get(result.open_workflow.workflow_id)
            workflow_context.enter_context(engine.bind_workflow(workflow))
        flow = engine.flow_manager.get_flow_by_name(result.flow_name)
        def create(kind, name):
            result = send(engine, CreateNodeRequest(node_type=kind, node_name=name,
                specific_library_name=schema.name, initial_setup=True))
            return engine.node_manager.get_node_by_name(result.node_name)
        image = create("HMBImageAssetLibrary", "Real scoped Image")
        picker = create("HMBVideoPickerLibrary", "Real scoped Picker")
        prompt = create("HMBPromptLibrary", "Real scoped Prompt")
        image_state = images._default_state()
        image_state.update(project_id="superwings12", assets=[dict(
            asset_library_id=f"import:image-{n}", source_uid=f"import:image-{n}", source_kind="user",
            asset_id=f"actor-{n}", image_name=f"Actor {n}", path=f"https://media.invalid/image-{n}.png",
            selected=True, selection_order=n, import_index=n, connected=True,
            registered=False, media_ref_kind="url") for n in range(1, 6)])
        image_state["shot_routing"].update(channel_uuid=CHANNEL, publisher_instance_uuid=PUBLISHER,
            generation=1, active_shot_uuid=ROWS[0]["shot_uuid"], shots=deepcopy(ROWS))
        send(engine, SetParameterValueRequest(node_name=image.name,
            parameter_name=images.WIDGET_STATE_PARAMETER, value=images._json_text(image_state), initial_setup=True))
        image._hmb_initial_catalog_scan_pending = False
        picker_state = pickers._default_widget_state()
        picker_state.update(channel_uuid=CHANNEL, shot_publisher_instance_uuid=PUBLISHER,
            shot_uuid=ROWS[0]["shot_uuid"], shot_number=1, shot_name=ROWS[0]["name"],
            shot_selections=[{**row, "selected_source_uids": []} for row in ROWS], videos=[], picker_shots=[])
        for n, row in enumerate(ROWS, 1):
            uid = f"video-{n}"
            workspace = pickers._new_picker_workspace_row(n, bound_shot_uuid=row["shot_uuid"],
                video_asset_uids=[uid], selected_video_uids=[uid], preview_video_uid=uid)
            picker_state["picker_shots"].append(workspace)
            picker_state["videos"].append(dict(video_uid=uid, source_uid=uid,
                picker_shot_uuid=workspace["workspace_uuid"], label=uid,
                video_url=f"https://media.invalid/video-{n}.mp4", selected=n == 1,
                selection_order=1 if n == 1 else 0, video_slot=1 if n == 1 else 0))
        picker_state["active_picker_shot_uuid"] = picker_state["picker_shots"][0]["workspace_uuid"]
        picker_state["state_writer"] = "python"
        send(engine, SetParameterValueRequest(node_name=picker.name,
            parameter_name=pickers.WIDGET_STATE_PARAMETER, value=picker_state, initial_setup=True))

        def bind_publisher_state(image, picker):
            catalog = image._hmb_shot_routing_catalog()
            picker._hmb_shot_catalog_snapshot = deepcopy(catalog)
            picker._hmb_shot_route_status = dict(ok=True, code="ready")
            return catalog

        catalog = bind_publisher_state(image, picker)
        assert catalog["channel_uuid"] == CHANNEL, ("image", catalog["channel_uuid"])
        assert picker._picker_state()["channel_uuid"] == CHANNEL, ("picker", picker._picker_state()["channel_uuid"])
        state = prompts._normalize_state({**prompts._default_widget_state(), "multi_shot_enabled": True,
            "shot": {**ROWS[0], "channel_uuid": CHANNEL}, "image_asset": dict(project_id="superwings12",
                shot_catalog=[{**row, "channel_uuid": CHANNEL} for row in ROWS],
                shot_catalog_routing=prompts._catalog_routing_projection(catalog))})
        text_field = next(iter(prompts.TEXT_FIELD_DEFAULTS))
        for n, row in enumerate(ROWS, 1):
            state = prompts._select_prompt_shot_document(state, {**row, "channel_uuid": CHANNEL})
            state["text"][text_field] = f"Cold-reload exact literal {n} {{SIGN}} OFF 0"
            state = prompts._store_prompt_shot_document(state)
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(state))
        for source, output, input_name in ((image, "SHOT_ASSET_OUT", "SHOT_ASSET_IN"),
                (picker, "SHOT_PICKER_OUT", "SHOT_PICKER_IN")):
            send(engine, CreateConnectionRequest(source_node_name=source.name, source_parameter_name=output,
                target_node_name=prompt.name, target_parameter_name=input_name, initial_setup=True))
        prompt._reconcile_connected_source_inputs_from_graph()

        async def warm(image, picker):
            for row in ROWS:
                await asyncio.to_thread(image._hmb_shot_routing_snapshot_for,
                    channel_uuid=CHANNEL, shot_uuid=row["shot_uuid"])
            state = picker._picker_state()
            _payload, _media, cache = await asyncio.to_thread(picker._prepare_execution_media, state)
            picker._hmb_verified_media = (picker._execution_media_identity(state), cache)

        await warm(image, picker)
        # A moved project image can keep its display name but acquire a new UID.
        # Replay an old row alongside the verified selection in this real SDK graph.
        probe = prompts._select_prompt_shot_document(deepcopy(state), {**ROWS[0], "channel_uuid": CHANNEL})
        probe, media, *_ = prompt._apply_exact_shot_routes(probe)
        active = deepcopy(probe["images"][0])
        old = dict(active, asset_source_uid="project:removed-path", asset_library_id="removed-path",
                   asset_last_source_path="old/e203/A.png", asset_source_unavailable=True)
        probe["images"] = [old, active]
        prompts._renumber_image_rows(probe["images"])
        probe["text"]["SCENE_CONTEXT"] = "Old @image1 / live @image2"
        stale_prompt = deepcopy(probe)
        probe, actual_media, *_ = prompt._apply_exact_shot_routes(probe)
        assert probe["text"]["SCENE_CONTEXT"] == "Old [deselected image source #1] / live @image1", probe["text"]["SCENE_CONTEXT"]
        assert actual_media == media and len(actual_media) == 1
        assert [r["asset_source_uid"] for r in probe["images"] if r.get("asset_managed")] == ROWS[0]["selected_source_uids"]
        assert probe["images"][0]["slot"] == 1 and not probe["images"][0].get("asset_source_unavailable")
        assert probe["image_link_notices"] == [{"uid": "project:removed-path", "label": active["label"], "path": "old/e203/A.png"}]
        probe = prompts._store_prompt_shot_document(probe)
        other = prompts._select_prompt_shot_document(probe, {**ROWS[1], "channel_uuid": CHANNEL})
        assert not other.get("image_link_notices")
        probe = prompts._select_prompt_shot_document(other, {**ROWS[0], "channel_uuid": CHANNEL})
        assert probe["image_link_notices"][0]["uid"] == "project:removed-path"
        published, history = image._hmb_prompt_snapshot_and_link_notices(channel_uuid=CHANNEL, shot_uuid=ROWS[0]["shot_uuid"])
        assert history == probe["image_link_notices"]
        assert "project:removed-path" not in published["shots"][0]["selected_source_uids"]
        # The paired Prompt is already displaying this Shot. No editor refresh,
        # source read, preparation or Shot change should be needed after X.
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(probe))
        paired_before = prompt._current_state()
        paired_key = prompts._prompt_document_key(paired_before["shot"])
        # Submit the ImageAsset tray's X through the native compact edit,
        # then replay a Prompt document captured before the exact-media repair.
        live = image._current_state()
        routing = live["shot_routing"]
        shot = routing["shots"][0]
        shot["image_link_notices"] = []
        shot["revision"] += 1
        routing["generation"] += 1
        edit = {
            "schema": images.IMAGE_ASSET_EDIT_SCHEMA, "version": 1,
            images.WIDGET_RUNTIME_LEASE_KEY: image._hmb_widget_runtime_lease,
            images.UI_EDIT_REVISION_KEY: live[images.UI_EDIT_REVISION_KEY] + 1,
            "catalog_identity": {key: live[key] for key in images.IMAGE_ASSET_EDIT_CATALOG_FIELDS},
            "selected_source_uids": [row["source_uid"] for row in live["assets"] if row["selected"]],
            "edits": {"shot_routing": routing},
        }
        with mock.patch.object(prompt, "_apply_exact_shot_routes", side_effect=AssertionError("Re-resolved Prompt sources")):
            send(engine, SetParameterValueRequest(node_name=image.name, parameter_name=images.WIDGET_STATE_PARAMETER,
                value=images._json_text(edit)))
            await asyncio.sleep(0)
        paired_after = prompt._current_state()
        assert not paired_after.get("image_link_notices"), "ImageAsset X did not update the open Prompt"
        assert not json.loads(paired_after["shot_documents"][paired_key]).get("image_link_notices")
        assert paired_after["images"] == paired_before["images"] and paired_after["text"] == paired_before["text"]
        assert paired_after[prompts.SOURCE_SYNC_REVISION_KEY] == paired_before[prompts.SOURCE_SYNC_REVISION_KEY] + 1
        probe, actual_media, *_ = prompt._apply_exact_shot_routes(probe)
        assert not probe.get("image_link_notices") and actual_media == media
        replayed, actual_media, *_ = prompt._apply_exact_shot_routes(stale_prompt)
        assert not replayed.get("image_link_notices"), "A stale Prompt row restored a dismissed ImageAsset notice"
        assert actual_media == media
        assert not image._current_state()["shot_routing"]["shots"][0].get("image_link_notices")
        # Re-registration at the same path can produce the very same UID.
        # Dismissing the historical notice must never remove the new live row.
        current_uid = ROWS[0]["selected_source_uids"][0]
        same_uid_notice = {"uid": current_uid, "label": active["label"], "path": "old/e203/A.png"}
        image._hmb_update_shot_link_notices(CHANNEL, ROWS[0]["shot_uuid"], additions=[same_uid_notice])
        await asyncio.sleep(0)
        before_prompt_x = prompt._current_state()
        assert before_prompt_x["image_link_notices"] == [same_uid_notice], "ImageAsset notice did not reach the open Prompt"
        # A saved Prompt can carry an older notice list before any new write
        # occurs on ImageAsset. Reconcile it even while media is preparing.
        stale_saved_prompt = deepcopy(before_prompt_x)
        stale_saved_prompt["image_link_notices"] = [{"uid": "different-old-link", "label": "Old label", "path": None}]
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(stale_saved_prompt))
        with mock.patch.object(prompt, "_sync_prompt_output_now",
                               side_effect=images._ImageAssetSelectionPreparing("Media is still preparing")):
            assert not prompt._reconcile_initial_prompt_hydration(schedule_after=False)
            await asyncio.sleep(0)
        before_prompt_x = prompt._current_state()
        assert before_prompt_x["image_link_notices"] == [same_uid_notice], "Pending media blocked notice reconciliation"
        probe, actual_media, *_ = prompt._apply_exact_shot_routes(probe)
        assert probe["image_link_notices"] == [same_uid_notice] and actual_media == media
        prompt_x = deepcopy(before_prompt_x)
        prompt_x["image_link_notices"] = []
        prompt_x[prompts.UI_EDIT_REVISION_KEY] += 1
        send(engine, SetParameterValueRequest(node_name=prompt.name, parameter_name=prompts.WIDGET_PARAMETER_NAME,
            value=prompts._json_dumps(prompt_x)))
        await asyncio.sleep(0)
        assert not image._current_state()["shot_routing"]["shots"][0].get("image_link_notices"), "Prompt X did not update ImageAsset"
        assert not prompt._current_state().get("image_link_notices")
        probe, actual_media, *_ = prompt._apply_exact_shot_routes(probe)
        assert not probe.get("image_link_notices") and actual_media == media
        assert [r["asset_source_uid"] for r in probe["images"] if r.get("asset_managed")] == [current_uid]
        reset = images._reset_image_asset_state_preserving_shot_media(image._current_state())
        assert current_uid in reset["shot_routing"]["shots"][0]["dismissed_image_link_uids"]
        images._retire_shot_image_links(reset, {current_uid: {"image_name": active["label"], "path": "new/A.png"}})
        reset_shot = reset["shot_routing"]["shots"][0]
        assert reset_shot["image_link_notices"] == [dict(same_uid_notice, path="new/A.png")]
        assert current_uid not in reset_shot["dismissed_image_link_uids"]

        def dismiss_command(notice, **scope):
            request = {"schema": "hmb-prompt-image-link-dismiss-v1",
                       "channel": CHANNEL, "shot": ROWS[0]["shot_uuid"], "publisher": PUBLISHER,
                       **notice, **scope}
            return SetParameterValueRequest(node_name=prompt.name, parameter_name=prompts.WIDGET_PARAMETER_NAME,
                value=prompts._json_dumps(request), broadcast_result=False)

        notice_a = {"uid": "old-a", "label": "Old A", "path": "old/A.png"}
        notice_b = {"uid": "old-b", "label": "Old B", "path": "old/B.png"}
        image._hmb_update_shot_link_notices(CHANNEL, ROWS[0]["shot_uuid"], additions=[notice_a, notice_b])
        await asyncio.sleep(0)
        old_prompt_snapshot = prompt._current_state()
        assert old_prompt_snapshot["image_link_notices"] == [notice_a, notice_b]
        notice_b_click = dismiss_command(notice_b)
        image._hmb_update_shot_link_notices(CHANNEL, ROWS[0]["shot_uuid"], dismiss={notice_a["uid"]})
        await asyncio.sleep(0)
        assert prompt._current_state()[prompts.SOURCE_SYNC_REVISION_KEY] > old_prompt_snapshot[prompts.SOURCE_SYNC_REVISION_KEY]
        send(engine, notice_b_click)
        await asyncio.sleep(0)
        assert not image._current_state()["shot_routing"]["shots"][0]["image_link_notices"]
        assert not prompt._current_state().get("image_link_notices"), "Crossed ImageAsset and Prompt X lost one dismissal"
        revision = image._current_state()["shot_routing"]["shots"][0]["revision"]
        send(engine, dismiss_command(notice_b))
        assert image._current_state()["shot_routing"]["shots"][0]["revision"] == revision

        original = {"uid": "reused", "label": "Old", "path": "old/reused.png"}
        replacement = dict(original, label="New", path="new/reused.png")
        image._hmb_update_shot_link_notices(CHANNEL, ROWS[0]["shot_uuid"], additions=[original])
        await asyncio.sleep(0)
        obsolete_click = dismiss_command(original)
        image._hmb_update_shot_link_notices(CHANNEL, ROWS[0]["shot_uuid"], additions=[replacement])
        await asyncio.sleep(0)
        send(engine, obsolete_click)
        await asyncio.sleep(0)
        assert prompt._current_state()["image_link_notices"] == [replacement]
        foreign = engine.handle_request(dismiss_command(replacement, shot=ROWS[1]["shot_uuid"]))
        assert not foreign.succeeded(), "Prompt dismissed a notice for an inactive Shot"
        send(engine, dismiss_command(replacement))
        await asyncio.sleep(0)
        assert not image._current_state()["shot_routing"]["shots"][0]["image_link_notices"]
        assert not prompt._current_state().get("image_link_notices")
        for _ in range(24):
            for n, row in enumerate(ROWS, 1):
                state = prompts._select_prompt_shot_document(state, {**row, "channel_uuid": CHANNEL})
                state, image_media, video_media, image_exact, picker_exact = prompt._apply_exact_shot_routes(state)
                assert image_exact and picker_exact
                assert image_media == [f"https://media.invalid/image-{n}.png"]
                assert video_media == [f"https://media.invalid/video-{n}.mp4"]
                state = prompts._store_prompt_shot_document(state)
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(state))
        saved = deepcopy(prompt._current_state())
        stored = [json.loads(value) for value in saved["shot_documents"].values()]
        assert min(doc["image_asset"]["shot_routing"]["generation"] for doc in stored) > 100
        assert min(doc["picker"]["shot_routing"]["generation"] for doc in stored) > 100
        # Reading/preparing sibling pages changes the private snapshot clocks,
        # not the active editor document. Repeated preparation used to create
        # a retained-mode write loop even with no user/source changes.
        prompt._write_dashboard_state()
        prompt._hmb_prepare_prompt_shot_views()
        prompt._write_dashboard_state()
        idle_before = prompt._get_raw_parameter_value(prompts.WIDGET_PARAMETER_NAME)
        proof_before = deepcopy(getattr(prompt, '_hmb_dashboard_route_content', {}))
        for _ in range(10):
            prompt._hmb_prepare_prompt_shot_views()
            prompt._write_dashboard_state()
        idle_after = prompt._get_raw_parameter_value(prompts.WIDGET_PARAMETER_NAME)
        if idle_after != idle_before:
            old, new = json.loads(idle_before), json.loads(idle_after)
            def diff(a, b, prefix=''):
                if isinstance(a, dict) and isinstance(b, dict):
                    return [line for k in set(a)|set(b) for line in diff(a.get(k), b.get(k), prefix+'.'+k)]
                return [] if a == b else [prefix]
            print('state diff', diff(old, new), 'content proofs', proof_before,
                  getattr(prompt, '_hmb_dashboard_route_content', {}))
        assert idle_after == idle_before, "Read-only five-shot preparation rewrote the active Prompt dashboard"
        # A media notification keeps already prepared sibling pages only while
        # their actual producer, authored document and Shot's inputs still match.
        routed = []
        original_route = prompts.HMBPromptLibrary._apply_exact_shot_routes
        def observe_routes(node, value, **kwargs):
            routed.append(value["shot"]["shot_uuid"])
            return original_route(node, value, **kwargs)
        with mock.patch.object(prompts.HMBPromptLibrary, "_apply_exact_shot_routes", observe_routes):
            prompt._hmb_prepare_prompt_shot_views(media_edit=True)
            active = prompt._current_state()["shot"]["shot_uuid"]
            assert routed == [active], routed
            routed.clear()
            prompt._hmb_prepare_prompt_shot_views()
            assert set(routed) == {row["shot_uuid"] for row in ROWS}, routed
            # An execution-side publication still verifies the requested Shot,
            # but a prepared sibling needs a new read only if its proof changed.
            routed.clear()
            prompt._hmb_last_machine_prompt_output = None
            issued = prompt._hmb_prompt_shot_document(channel_uuid=CHANNEL, shot_uuid=active,
                                                      _publish_for_agent=True)
            assert issued["subscription"]["shot_uuid"] == active
            assert routed == [active, active], routed
            sibling = next(row["shot_uuid"] for row in ROWS if row["shot_uuid"] != active)
            read_epoch = image._hmb_prompt_view_epoch

            def changed_epoch(channel, shot):
                epoch = read_epoch(channel, shot)
                return (epoch, "changed display metadata") if shot == sibling else epoch

            routed.clear()
            prompt._hmb_last_machine_prompt_output = None
            with mock.patch.object(image, "_hmb_prompt_view_epoch", side_effect=changed_epoch):
                prompt._hmb_prompt_shot_document(channel_uuid=CHANNEL, shot_uuid=active, _publish_for_agent=True)
            assert sorted(routed) == sorted([active, active, sibling]), routed
        serialized = send(engine, SerializeFlowToCommandsRequest(flow_name=flow.name)).serialized_flow_commands
        original_names = set(flow.nodes)
        send(engine, DeleteFlowRequest(flow_name=flow.name))
        loaded = await engine.ahandle_request(DeserializeFlowFromCommandsRequest(
            serialized_flow_commands=serialized, broadcast_result=False))
        assert loaded.succeeded(), str(loaded.result_details)
        cold = engine.flow_manager.get_flow_by_name(loaded.flow_name)
        assert set(cold.nodes) == original_names
        image, picker, prompt = cold.nodes[image.name], cold.nodes[picker.name], cold.nodes[prompt.name]
        bind_publisher_state(image, picker)
        prompt._reconcile_connected_source_inputs_from_graph()
        assert getattr(image, "_hmb_image_snapshot_view_generation", 0) < 100
        assert getattr(picker, "_hmb_shot_snapshot_generation", 0) < 100
        await warm(image, picker)
        assert image._hmb_image_snapshot_view_generation < 100
        raw_before = prompt._get_raw_parameter_value(prompts.WIDGET_PARAMETER_NAME)
        cold_replay = prompts._select_prompt_shot_document(prompt._current_state(), {**ROWS[0], "channel_uuid": CHANNEL})
        cold_replay["images"] = deepcopy(stale_prompt["images"])
        cold_replay, actual_media, *_ = prompt._apply_exact_shot_routes(cold_replay)
        assert not cold_replay.get("image_link_notices"), "Cold reload lost the ImageAsset notice dismissal"
        assert actual_media == media
        assert not image._current_state()["shot_routing"]["shots"][0].get("image_link_notices")
        print("PASS bidirectional and crossed ImageAsset/Prompt X, stale occurrence and duplicate checks, pending-media hydration and cold reopen; original Shot media preserved")
        for n in [5, 1, 4, 2, 3, 1, 5, 2, 4, 3]:
            record = prompt._hmb_prompt_shot_document(channel_uuid=CHANNEL, shot_uuid=ROWS[n - 1]["shot_uuid"])
            assert f"Cold-reload exact literal {n} {{SIGN}} OFF 0" in record["machine_prompt"]
            assert record["image_media"] == [f"https://media.invalid/image-{n}.png"]
            assert record["video_media"] == [f"https://media.invalid/video-{n}.mp4"]
        assert prompt._get_raw_parameter_value(prompts.WIDGET_PARAMETER_NAME) == raw_before
        assert len(prompt._current_state()["shot_documents"]) == 5
        # The real Editor measures the remaining blank video textarea as 34px.
        # Reapplying an empty Picker selection must not interpret that generated
        # placeholder as another deselected source and erase its measured size.
        picker_saved = deepcopy(picker._picker_state())
        empty_picker = deepcopy(picker_saved)
        for workspace in empty_picker["picker_shots"]:
            workspace["selected_video_uids"] = []
            workspace["preview_video_uid"] = ""
        for video in empty_picker["videos"]:
            video.update(selected=False, selection_order=0, video_slot=0)
        send(engine, SetParameterValueRequest(node_name=picker.name,
            parameter_name=pickers.WIDGET_STATE_PARAMETER, value=empty_picker, initial_setup=True))
        await warm(image, picker)
        prompt._write_dashboard_state()
        measured = deepcopy(prompt._current_state())
        measured["ui"]["textarea_heights"]["video:1:keep_out"] = 34
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(measured))
        prompt._write_dashboard_state()
        measured = prompt._current_state()
        assert measured["ui"]["textarea_heights"].get("video:1:keep_out") == 34, "Empty Picker erased the Editor's placeholder measurement"
        empty_before = prompt._get_raw_parameter_value(prompts.WIDGET_PARAMETER_NAME)
        for _ in range(10):
            prompt._hmb_prepare_prompt_shot_views()
            prompt._write_dashboard_state()
        assert prompt._get_raw_parameter_value(prompts.WIDGET_PARAMETER_NAME) == empty_before
        send(engine, SetParameterValueRequest(node_name=picker.name,
            parameter_name=pickers.WIDGET_STATE_PARAMETER, value=picker_saved, initial_setup=True))
        await warm(image, picker)
        restored = prompt._write_dashboard_state()
        assert restored["picker"]["selected_video_count"] == 1
        print("PASS empty Picker preserves 34px Editor measurement without idle writes; real video reselection still publishes")
        print("PASS actual Image/Picker exact readers; 120 alternating views; 10 idle five-view preparations without dashboard writes; five saved generations >100; SDK serialize/delete/cold reload; fresh lower source clocks safely rebase all five exact Prompt/media documents without UI writes")
        if not check_image_repair:
            # Other host tests continue using this exact five-page workflow.
            return
        # A late empty editor acknowledgement can carry the already-observed
        # upstream identity. The repaired option rows still need a new UI clock.
        empty_ack = deepcopy(restored)
        empty_ack["images"] = [prompts._default_image_item(1)]
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(empty_ack))
        repaired = prompt._write_dashboard_state()
        assert repaired["images"] == restored["images"]
        assert repaired[prompts.SOURCE_SYNC_REVISION_KEY] > empty_ack[prompts.SOURCE_SYNC_REVISION_KEY], "Repaired image rows reused the empty editor clock"
        assert prompt._write_dashboard_state()[prompts.SOURCE_SYNC_REVISION_KEY] == repaired[prompts.SOURCE_SYNC_REVISION_KEY]
        # Keep one unavailable file in the Shot while selecting three working siblings.
        # Its UID has never had a visible row on this reopened Prompt page.
        selected = image._current_state()
        shot_id = restored["shot"]["shot_uuid"]
        shot = next(row for row in selected["shot_routing"]["shots"] if row["shot_uuid"] == shot_id)
        previous_uid = shot["selected_source_uids"][0]
        available = [previous_uid, *[r["source_uid"] for r in selected["assets"] if r["source_uid"] != previous_uid][:2]]
        missing_asset = next(row for row in selected["assets"] if row["source_uid"] not in available)
        missing = missing_asset["source_uid"]
        missing_asset["path"] = str(Path(os.environ["GTN_CONFIG_WORKSPACE_DIRECTORY"]) / "gone.png")
        shot["selected_source_uids"] = [missing, *available]
        shot["revision"] += 1
        selected["shot_routing"]["generation"] += 1
        image._publish_state(selected)
        try:
            await asyncio.to_thread(image._hmb_shot_routing_snapshot_for, channel_uuid=CHANNEL, shot_uuid=shot_id)
        except images._hmb_shot_routing.ShotImageUnavailable as error:
            assert list(error.source_paths) == [missing] and error.dashboard_selection is None
        else:
            raise AssertionError("ImageAsset published a local file that no longer exists")
        dashboard = prompt._write_dashboard_state()
        actual = [r["asset_source_uid"] for r in dashboard["images"]]
        assert actual == available + [missing], (actual, available, missing)
        assert all(row["asset_managed"] and not row.get("asset_source_unavailable") for row in dashboard["images"][:-1])
        assert dashboard["images"][-1]["asset_source_unavailable"] and prompt._hmb_current_shot_images == []
        edited = deepcopy(dashboard)
        edited["images"][0]["owner"] = "Edited while sibling unavailable"
        edited[prompts.UI_EDIT_REVISION_KEY] += 1
        send(engine, SetParameterValueRequest(node_name=prompt.name, parameter_name=prompts.WIDGET_PARAMETER_NAME,
            value=prompts._json_dumps(edited)))
        edited = prompt._write_dashboard_state()
        assert edited["images"][0]["owner"] == "Edited while sibling unavailable"
        try:
            prompt._compile_current_prompt_pair()
        except prompts._ShotRoutingContractError as error:
            assert missing in str(error) or "disconnected image" in str(error)
        else:
            raise AssertionError("Mixed selection reached the execution compiler")
        removed = deepcopy(edited)
        removed["images"].pop()
        removed[prompts.UI_EDIT_REVISION_KEY] += 1
        send(engine, SetParameterValueRequest(node_name=prompt.name, parameter_name=prompts.WIDGET_PARAMETER_NAME,
            value=prompts._json_dumps(removed)))
        recovered = prompt._write_dashboard_state()
        assert [r["asset_source_uid"] for r in recovered["images"]] == available
        assert not any(r.get("asset_source_unavailable") for r in recovered["images"])
        assert recovered["images"][0]["owner"] == "Edited while sibling unavailable"
        assert prompt._hmb_current_shot_images == [f"https://media.invalid/{uid.removeprefix('import:')}.png" for uid in available]
        build_snapshot = images._build_shot_routing_snapshot
        def wrong_order(*args, **kwargs):
            snapshot = build_snapshot(*args, **kwargs)
            snapshot["shots"][0]["selected_source_uids"].reverse()
            return snapshot
        with mock.patch.object(images, "_build_shot_routing_snapshot", wrong_order):
            try:
                image._hmb_shot_routing_snapshot_for(channel_uuid=CHANNEL, shot_uuid=shot_id)
            except ValueError as error:
                assert "media order" in str(error)
            else:
                raise AssertionError("Exact publisher accepted reordered media")
        print("PASS repaired editor after stale empty acknowledgement; three editable images plus a missing file; fail-closed execution, X dismissal and exact ordered media recovery")
    finally:
        workflow_context.close()
        LibraryRegistry.unregister_library(schema.name, event_manager=engine.event_manager)


def main():
    from griptape_nodes.retained_mode.engine import engine_scope
    import HMBImageAssetLibrary as images
    import HMBPromptLibrary as prompts
    import _hmb_shot_routing as routing
    with tempfile.TemporaryDirectory(prefix="hmb-scoped-cold-epoch-") as temporary, ExitStack() as stack:
        root = Path(temporary)
        for name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "GTN_CONFIG_WORKSPACE_DIRECTORY", "HMB_IMAGE_PROJECTS_ROOT"):
            directory = root / name; directory.mkdir()
            stack.enter_context(mock.patch.dict(os.environ, {name: str(directory)}))
        stack.enter_context(mock.patch.object(socket, "create_connection", side_effect=AssertionError("No external work")))
        stack.enter_context(mock.patch.object(images.HMBImageAssetLibrary, "_schedule_catalog_scan", lambda *a, **k: None))
        stack.enter_context(mock.patch.object(prompts.HMBPromptLibrary, "_schedule_prompt_sync", lambda *a, **k: None))
        for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
            stack.enter_context(mock.patch.object(routing, name, lambda *a, **k: False))
        logging.disable(logging.CRITICAL)
        with engine_scope() as engine:
            asyncio.run(exercise(engine, check_image_repair=True))


if __name__ == "__main__":
    main()
