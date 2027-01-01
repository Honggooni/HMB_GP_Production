"""Actual SDK Shot add/delete/reorder delivery; private synthetic flow and media only.

Measures retained request and next-turn catalog publication separately.  It
does not establish desktop paint latency or run models/providers/renders.
"""
from __future__ import annotations

import asyncio
import cProfile
from collections import Counter
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
import time
from unittest import mock
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("_hmb_shot_add_base", Path(__file__).with_name(
    "HMB_Library_Lifecycle_Order_Host_Regression.py"))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
RESULTS = []


async def confirmed_removal(engine, nodes, indices, *, managed, reorder=False, first_binding=False):
    """Test committed manager changes separately from temporary catalog loss."""
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    from griptape_nodes.retained_mode.events.node_events import SerializeNodeToCommandsRequest
    from griptape_nodes.serialization.values import decode_value
    import HMBImageAssetLibrary as image
    import HMBPromptLibrary as prompts
    import _hmb_generator_rows as rows
    import _hmb_shot_routing as routing
    source, picker, prompt, agent, finish, generators = (nodes[k] for k in base.KINDS)
    state = deepcopy(source._current_state())
    route = state["shot_routing"]
    original = route["shots"]
    retired = frozenset(row["shot_uuid"] for row in original if row["number"] in indices)
    live = [row for row in original if row["shot_uuid"] not in retired]
    ids = [row["shot_uuid"] for row in live]
    channel = route["channel_uuid"]
    number = {row["shot_uuid"]: row["number"] for row in original}
    targets = {row["shot_uuid"]: rows.identity(route, row) for row in original}
    by_owner = {node._shot_identity()["shot_uuid"]: node for node in generators}
    manager = generators[0]
    old_prompt = deepcopy(prompt._current_state())
    custom_kling = "artist/kling_omni_video_shot_01.mov"
    if reorder:
        picker_state = picker._picker_state()
        picker_state["videos"] = []
        owned = {}
        for row in picker_state["picker_shots"]:
            uid = row["bound_shot_uuid"]
            i = number[uid]
            token = f"fixture-video-{i}"
            picker_state["videos"].append(dict(video_uid=token, source_uid=token,
                video_url=f"https://media.invalid/{token}.mp4", label=f"Synthetic video {i}",
                selected=True, selection_order=i, video_slot=i))
            row.update(video_asset_uids=[token], selected_video_uids=[token], preview_video_uid=token)
            owned[uid] = (row["workspace_uuid"], [token])
        picker._write_state(picker_state)
        picker_state = picker._picker_state()
        picker._hmb_verified_media = (picker._execution_media_identity(picker_state), {})
        picker._sync_outputs_from_state(picker_state, enforce_media_availability=False)
    only_owner = original[4]["shot_uuid"]
    if not managed:
        node = by_owner[only_owner]
        intent = node._hmb_seedance_mode_intent()
        node.metadata["hmb_only_prompt_draft_v1"] = node._hmb_only_prompt_stamp(intent, "private Only draft")
    if managed and not first_binding:
        for i in (1, 2, 4, 5, 3):
            uid = original[i-1]["shot_uuid"]
            header = manager.get_parameter_value(rows.HEADER)
            rows.handle(manager, dict(schema=rows.ACTION, version=1, action="open", channel_uuid=channel,
                shot_uuid=uid, expected_revision=header["execution_mode_revision"],
                expected_instance=header["execution_mode_instance"], request_id=f"open-{i}"))
            assert manager._shot_identity()["shot_uuid"] == uid, manager._hmb_row_error
            if reorder:
                manager.set_parameter_value("model_id", "Kling 4.0")
                if i == 1:
                    manager.set_parameter_value("kling_output_file", custom_kling)
            manager.set_parameter_value("duration", 3+i)
            manager.set_parameter_value("output_file", f"custom_{i}.mov")
            manager.parameter_values["draft_job_id"] = f"saved-task-{i}"
        assert manager._shot_identity()["shot_uuid"] in retired
        with mock.patch.dict(manager._hmb_row_runs, {rows.key(targets[original[3]["shot_uuid"]]): object()}):
            try:
                routing.assert_shots_retirable(source, channel, frozenset(number))
            except ValueError:
                pass
            else:
                raise AssertionError("An active render did not protect a renumbered survivor")

    def check_kling_paths():
        catalog = source._current_state()["shot_routing"]
        visible = manager.get_parameter_value(rows.HEADER)["shot_manager"]["rows"]
        destinations = set()
        for row in catalog["shots"]:
            uid, n = row["shot_uuid"], row["number"]
            expected = custom_kling if number.get(uid) == 1 else f"kling_omni_video_shot_{n:02d}.mov"
            page = rows.read_page(manager, rows.identity(catalog, row))
            assert page.get_parameter_value("kling_output_file") == expected, (uid, n)
            if uid in number:
                display = visible[n-1]["display_page"]
                assert display["kling_output_file"] == Path(expected).name, (uid, display)
            if uid == manager._shot_identity()["shot_uuid"]:
                assert manager.get_parameter_value("kling_output_file") == expected
            assert expected not in destinations
            destinations.add(expected)

    async def submit(live, *, ordered, failure=None):
        state = source._current_state()
        route = state["shot_routing"]
        prior = state.get("shot_hierarchy") or {}
        previous = {m["gp_shot_uuid"]: m for m in prior.get("members", [])}
        revision = prior.get("revision", 0)
        ids = [row["shot_uuid"] for row in live]
        retired = {r["shot_uuid"] for r in route["shots"]} - set(ids)
        project = routing.hierarchy_project_key(state)
        members = []
        for i, row in enumerate(live, 1):
            if row["shot_uuid"] in previous:
                members.append(dict(previous[row["shot_uuid"]], selection_order=i))
                continue
            manual = str(uuid4())
            members.append(dict(member_id="manual:"+manual, origin="manual", manual_uuid=manual,
                source_name=row["name"], canonical_name=row["name"], gp_shot_uuid=row["shot_uuid"],
                selection_order=i, parent_id=None, cgt_task_id=None, artist=None, status=None))
        command = dict(schema=routing.SHOT_HIERARCHY_REQUEST_SCHEMA, version=2, expected_generation=route["generation"],
            expected_binding_revision=revision, expected_structure=routing.shot_hierarchy_edit_structure(state),
            removed_member_ids=[m["member_id"] for uid, m in previous.items() if uid in retired], removed_shot_uuids=sorted(retired),
            removed_shot_revisions={row["shot_uuid"]:row["revision"] for row in route["shots"] if row["shot_uuid"] in retired},
            binding=dict(schema=routing.SHOT_HIERARCHY_SCHEMA, version=1, binding_id=prior.get("binding_id") or str(uuid4()), revision=revision+1,
                         project_identity=project, channel_uuid=channel, cgt_account_id=None, members=members))
        if ordered:
            command["ordered_shot_uuids"] = ids
        request = dict(schema=image.THUMBNAIL_BRIDGE_SCHEMA, version=image.THUMBNAIL_BRIDGE_VERSION,
            operation="cgt_confirm", phase="request", session_id=str(uuid4()), request_id=str(uuid4()),
            runtime_instance_id=source._thumbnail_runtime_id(state), project_identity=project,
            widget_runtime_lease=source._hmb_widget_runtime_lease, hierarchy_request=command)
        expected = [(uid, i) for i, uid in enumerate(ids, 1)]
        replies, at_reply = [], {}
        respond = source._set_thumbnail_bridge_value
        def observe(value):
            if value.get("phase") == "result" and value.get("request_id") == request["request_id"]:
                if failure:
                    replies.append(value)
                    return respond(value)
                catalogs = {
                    "image": source._current_state()["shot_routing"]["shots"],
                    "picker": picker._hmb_shot_catalog_snapshot["shots"],
                    "agent": agent._hmb_shot_catalog_snapshot["shots"],
                    "finish": finish._widget_state["shot_catalog"]["shots"],
                    "generator": manager._hmb_shot_catalog_snapshot["shots"],
                }
                if not prompt._hmb_node_deleted:
                    catalogs["prompt"] = prompt._current_state()["image_asset"]["shot_catalog"]
                if managed:
                    catalogs["generator_rows"] = manager.get_parameter_value(rows.HEADER)["shot_manager"]["rows"]
                for key, catalog in catalogs.items():
                    at_reply[key] = [(row["shot_uuid"], row["number"]) for row in catalog]
                if ordered and reorder:
                    at_reply["picker_workspaces"] = [(row["bound_shot_uuid"], row["number"])
                                                     for row in picker._picker_state()["picker_shots"]]
                    for subscriptions in (prompt._hmb_prompt_shot_subscriptions, agent._hmb_agent_shot_subscriptions,
                                          finish._hmb_shot_manager_subscriptions):
                        at_reply[subscriptions.__name__] = [(row["shot_uuid"], row["shot_number"]) for row in subscriptions()]
                replies.append(value)
            return respond(value)
        with mock.patch.object(source, "_set_thumbnail_bridge_value", side_effect=observe):
            base.send(engine, SetParameterValueRequest(node_name=source.name,
                parameter_name=image.THUMBNAIL_PATCH_PARAMETER, value=request))
            await base.settle(lambda: bool(replies), seconds=5)
            if failure:
                assert len(replies) == 1 and replies[0]["outcome"] == "rejected", replies
                assert replies[0]["state"]["status"] == failure, replies
                return
            assert len(replies) == 1 and replies[0]["outcome"] == "committed", replies
            for key, order in at_reply.items():
                assert order == expected, (key, order, expected)
            assert not source._hmb_shot_retirement
        after = source._current_state()
        assert [member["gp_shot_uuid"] for member in after["shot_hierarchy"]["members"]] == ids
        assert [r["selected_source_uids"] for r in after["shot_routing"]["shots"]] == [
            r.get("selected_source_uids", []) for r in live]
        if ordered and reorder:
            check_kling_paths()
            for row in picker._picker_state()["picker_shots"]:
                uid = row["bound_shot_uuid"]
                if uid in owned:
                    assert (row["workspace_uuid"], row["selected_video_uids"]) == owned[uid], (uid, row)
                else:
                    assert not row["selected_video_uids"]
        if managed:
            active = manager._shot_identity()
            index = ids.index(active["shot_uuid"]) + 1
            assert active["shot_number"] == index
            assert manager.get_parameter_value(rows.HEADER)["pending_shot"]["number"] == index
            intent = manager._hmb_seedance_mode_intent()
            if intent:
                assert intent["shot_number"] == index
            assert len(generators) == 5
            assert all(node._hmb_seedance_routing_mode() == "only" for node in generators[1:])
        return expected

    async def missing_manager_prompt():
        """A missing execution edge cannot hold a completed catalog edit hostage."""
        from griptape_nodes.retained_mode.events.node_events import DeleteNodeRequest

        def set_multi(enabled):
            edited = prompt._current_state()
            edited["multi_shot_enabled"] = enabled
            edited[prompts.UI_EDIT_REVISION_KEY] += 1
            base.send(engine, SetParameterValueRequest(node_name=prompt.name,
                parameter_name=prompts.WIDGET_PARAMETER_NAME, value=json.dumps(edited)))
            assert prompt._hmb_shot_manager_enabled() is enabled

        def check_missing():
            result = routing.reconcile_shot_routing(source)
            assert result["code"] == "incomplete" and not result["ok"]
            assert result["failures"] == (f"{agent.name}: prompt_unavailable",), result
            assert agent._hmb_shot_route_status["code"] == "prompt_unavailable"

        def current():
            return source._current_state()["shot_routing"]["shots"]

        def add():
            revision = source._current_state()["shot_hierarchy"]["revision"]
            return [*current(), dict(shot_uuid=str(uuid4()), name=f"Replacement {revision}")]

        for detached in (False, True):
            if detached:
                await base.asend(engine, DeleteNodeRequest(node_name=prompt.name))
                assert prompt._hmb_node_deleted
            else:
                set_multi(False)
            check_missing()
            await submit(add(), ordered=False)
            full = current()
            survivors = [full[i] for i in (0, 1, 3, 4)]
            await submit(survivors, ordered=False)
            await submit([survivors[i] for i in (3, 0, 1, 2)], ordered=True)
            check_missing()
            if not detached:
                set_multi(True)
                await base.settle(lambda: routing.reconcile_shot_routing(source)["code"] == "ready")
                assert agent._hmb_shot_route_status["code"] == "ready"

        # A recipient can silently keep its previous generation. Neither that
        # nor an explicit failure is excused by an unrelated missing Prompt.
        previous = source._hmb_shot_routing_catalog()
        dropped = current()[-1]["shot_uuid"]
        with mock.patch.object(agent, "_hmb_reconcile_shot_routing", return_value=None):
            await submit(current()[:-1], ordered=False, failure="REDISTRIBUTION_FAILED")
        assert source._hmb_shot_retirement == (channel, frozenset([dropped]))
        assert agent._hmb_shot_catalog_snapshot == previous

        async def retry():
            await submit(add(), ordered=False, failure="EDIT_LOCKED")
            await base.settle(lambda: not source._hmb_reserved_shot_catalog_identity)
            assert len(current()) == 3

        with mock.patch.object(source, "_hmb_shot_routing_catalog", return_value=previous):
            await retry()
        assert source._hmb_shot_retirement
        with mock.patch.object(agent, "_hmb_assert_shots_retirable", side_effect=ValueError("busy")):
            await retry()
        assert source._hmb_shot_retirement
        with mock.patch.object(agent, "_hmb_retire_shots", side_effect=RuntimeError("interrupted")):
            await retry()
        assert source._hmb_shot_retirement
        await retry()
        assert not source._hmb_shot_retirement
        assert agent._hmb_shot_catalog_snapshot == source._hmb_shot_routing_catalog()
        await submit(add(), ordered=False)

        # The reservation exists, but its event-loop turn never arrives.
        # Expire just this reply and verify a later pass can still retire it.
        wait = source._await_shot_redistribution
        def expire(request, response, committed):
            return wait(dict(request, _deadline=time.monotonic()), response, committed)
        with mock.patch.object(routing, "schedule_post_hydration_reconcile", return_value=True), \
                mock.patch.object(source, "_await_shot_redistribution", side_effect=expire):
            await submit(current()[:-1], ordered=False, failure="REDISTRIBUTION_FAILED")
        assert source._hmb_shot_retirement and not source._hmb_redistribution_reply
        await retry()
        assert not source._hmb_shot_retirement
        await submit(add(), ordered=False)
        check_missing()
        print("CONFIRMED_SHOT_CATALOG_ONLY=PASS single + deleted Prompt, restore, stale, busy, failed retirement and timeout retry", flush=True)

    def serialized_pages():
        pool = {}
        commands = base.send(engine, SerializeNodeToCommandsRequest(node_name=manager.name,
            unique_parameter_uuid_to_values=pool, serialize_all_parameter_values=True))
        entry = next(item for item in commands.set_parameter_value_commands
                     if item.set_parameter_value_command.parameter_name == rows.STORE)
        return decode_value(deepcopy(pool[entry.unique_value_uuid]))

    async def replace_all():
        # Keep every name and replace every UUID. A fresh Shot must never
        # inherit the former owner's job, output, prompt or completed video.
        old = source._current_state()["shot_routing"]["shots"]
        fresh = [dict(shot_uuid=str(uuid4()), name=r["name"]) for r in old]
        retired_key = rows.active(manager)
        uid = manager._shot_identity()["shot_uuid"]
        key = agent._hmb_slot_key(channel, uid)
        slot = agent._hmb_shot_slots.setdefault(key, agent._hmb_default_native_slot())
        slot["outputs"]["output"] = "Prior Agent projection"
        if key == agent._hmb_active_slot_key:
            agent.parameter_output_values["output"] = slot["outputs"]["output"]
        agent._hmb_notify_shot_preview()
        assert manager._get_raw_parameter_value("prompt") == "Prior Agent projection"
        manager.set_parameter_value("output_file", "prior-result.mov")
        manager.parameter_values["draft_job_id"] = "prior-job"
        result = dict(channel_uuid=channel, shot_uuid=uid,
                      completed=True, result_revision=1, path="prior-result.mov")
        manager.parameter_output_values["HMB_GENERATED_VIDEO_SOURCE"] = result
        owner = manager.get_parameter_value(rows.OWNER)
        await submit(fresh, ordered=False)
        assert manager._hmb_seedance_routing_mode() == "shot"
        assert manager._shot_identity()["shot_uuid"] == fresh[0]["shot_uuid"]
        assert manager.get_parameter_value(rows.OWNER) != owner
        assert not manager.get_parameter_value("draft_job_id")
        assert manager.get_parameter_value("output_file") != "prior-result.mov"
        assert not manager.parameter_output_values.get("HMB_GENERATED_VIDEO_SOURCE")
        assert not manager._get_raw_parameter_value("prompt")
        assert key not in agent._hmb_shot_slots
        store = serialized_pages()
        assert set(store["pages"]) <= {rows.ONLY}
        archived = store["retired_pages"][retired_key]
        assert archived["draft_job_id"] == "prior-job" and archived["output_file"] == "prior-result.mov"
        assert archived["HMB_GENERATED_VIDEO_SOURCE"] == result
        print("CONFIRMED_SHOT_REPLACEMENT=PASS", len(old), "manager", flush=True)

    if first_binding:
        await submit(original[:1], ordered=False)
        assert not manager._hmb_seedance_mode_intent() and not rows.state(manager).get("last")
        await replace_all()
        first = source._current_state()["shot_routing"]["shots"][0]
        await submit([first, dict(shot_uuid=str(uuid4()), name="Next shot")], ordered=False)
        assert manager._shot_identity()["shot_uuid"] == first["shot_uuid"]
        return

    if reorder:
        await submit([original[i-1] for i in (1, 4, 2, 3, 5)], ordered=True)
        assert manager._shot_identity()["shot_uuid"] == original[2]["shot_uuid"]
        assert manager.get_parameter_value("draft_job_id") == "saved-task-3"
        # A wired delivery path can happen to equal a managed filename.
        old_four = rows.key(targets[original[3]["shot_uuid"]])
        archived = deepcopy(rows.state(manager)["pages"][old_four])
        with mock.patch.object(manager, "_has_incoming_parameter_connection", return_value=True):
            assert rows._display_page(manager, archived, 2)["kling_output_file"] == "kling_omni_video_shot_04.mov"
            assert rows.values_for(manager, dict(targets[original[3]["shot_uuid"]], shot_number=2))[
                "kling_output_file"] == "kling_omni_video_shot_04.mov"
        assert rows.state(manager)["pages"][old_four] == archived
        live = [original[i-1] for i in (2, 1, 4)]
        ids = [row["shot_uuid"] for row in live]
    expected = await submit(live, ordered=reorder)
    current = prompt._current_state()
    assert [(row["shot_uuid"], row["number"]) for row in current["image_asset"]["shot_catalog"]] == expected
    for uid in retired:
        assert f"{channel}/{uid}" not in current["shot_documents"]
        assert agent._hmb_slot_key(channel, uid) not in agent._hmb_shot_slots
        assert finish._hmb_finish_key(channel, uid) not in finish._hmb_finish_documents
    # A delayed writer can carry a newer text edit and the old page map.
    # Check both the crossed-clock path and a second echo on the current clock.
    retired_key = f"{channel}/{original[2]['shot_uuid']}"
    stale_document = old_prompt["shot_documents"].get(retired_key, '{"text":{}}')
    for crossed in (True, False):
        before = prompt._current_state()
        echo = deepcopy(before)
        echo[prompts.UI_EDIT_REVISION_KEY] += 1
        if crossed:
            echo[prompts.SOURCE_SYNC_REVISION_KEY] -= 1
        echo["shot_documents"][retired_key] = stale_document
        base.send(engine, SetParameterValueRequest(node_name=prompt.name,
            parameter_name=prompts.WIDGET_PARAMETER_NAME, value=json.dumps(echo)))
        accepted = prompt._current_state()
        assert accepted[prompts.UI_EDIT_REVISION_KEY] == echo[prompts.UI_EDIT_REVISION_KEY]
        assert retired_key not in accepted["shot_documents"]
        assert accepted["shot"]["shot_uuid"] == before["shot"]["shot_uuid"]
    if managed:
        view = manager.get_parameter_value(rows.HEADER)["shot_manager"]
        assert [(r["shot_uuid"], r["number"]) for r in view["rows"]] == expected
        # Pick the next surviving page in the order the user saw before
        # deletion. In 14235, deleting 3 and 5 leaves 2 as that last page.
        fallback = original[1 if reorder else 3]["shot_uuid"]
        assert manager._shot_identity()["shot_uuid"] == fallback
        saved = serialized_pages()
        assert set(saved["pages"]) - {rows.ONLY} == {rows.key(targets[uid]) for uid in ids} - {rows.active(manager)}
        manager.set_parameter_value(rows.STORE, saved, initial_setup=True)
        manager._hmb_reconcile_shot_routing(source._hmb_shot_routing_catalog())
        restored = manager.get_parameter_value(rows.HEADER)["shot_manager"]
        assert [(r["shot_uuid"], r["number"]) for r in restored["rows"]] == expected
        for uid in ids:
            page = rows.values_for(manager, targets[uid])
            i = number[uid]
            assert (page["duration"], page["output_file"], page["draft_job_id"]) == (
                3+i, f"custom_{i}.mov", f"saved-task-{i}")
        for uid in retired:
            key = rows.key(targets[uid])
            assert key not in rows.state(manager)["pages"]
            assert rows.state(manager)["retired_pages"][key]["draft_job_id"] == f"saved-task-{number[uid]}"
        if reorder:
            check_kling_paths()
            added = [{"shot_uuid": str(uuid4()), "name": f"New shot {i}"} for i in (6, 7)]
            await submit([added[0], live[2], live[1], added[1], live[0]], ordered=True)
            assert manager._shot_identity()["shot_uuid"] == fallback
            for row in source._current_state()["shot_routing"]["shots"]:
                page = rows.values_for(manager, rows.identity(route, row))
                prior_number = number.get(row["shot_uuid"])
                if prior_number:
                    assert page["draft_job_id"] == f"saved-task-{prior_number}"
                    assert page["output_file"] == f"custom_{prior_number}.mov"
                else:
                    assert not page["draft_job_id"] and not page["output_file"].startswith("custom_")
            print("CONFIRMED_SHOT_REORDER=PASS 14235 -> 214 -> 64172", flush=True)
            await replace_all()
        elif indices == {3}:
            await missing_manager_prompt()
    else:
        for uid, node in by_owner.items():
            if uid in retired:
                assert node._hmb_seedance_routing_mode() == "only"
                assert not node._hmb_seedance_requested_shot_identity()
                assert not node._current_remote_prompt_route()["connected"]
                expected_prompt = "private Only draft" if uid == only_owner else ""
                assert (node.get_parameter_value("prompt") or "") == expected_prompt, (uid, node.get_parameter_value("prompt"))
            else:
                assert node._shot_identity()["shot_uuid"] == uid
                assert node._shot_identity()["shot_number"] == ids.index(uid)+1
        # One surviving legacy pin has the same single-row UI as a new
        # manager. Removing its target must not silently bind a replacement.
        await submit(original[:1], ordered=False)
        assert manager._hmb_seedance_mode_intent()["mode"] == "shot"
        assert not rows.state(manager).get("last")
        await submit([dict(shot_uuid=str(uuid4()), name=original[0]["name"])], ordered=False)
        assert all(node._hmb_seedance_routing_mode() == "only" for node in generators)
        assert not manager._hmb_seedance_requested_shot_identity()
        assert not manager._current_remote_prompt_route()["connected"]
        assert by_owner[only_owner].get_parameter_value("prompt") == "private Only draft"
        print("CONFIRMED_SHOT_REPLACEMENT=PASS 1 legacy", flush=True)
    print("CONFIRMED_SHOT_REMOVAL=PASS", sorted(indices), "manager", managed, flush=True)


async def exercise(engine, modules, project_state, order, label, replacement=None):
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
    import _hmb_shot_routing as routing

    captured = {}
    original_graph, original_unregister = base.assert_graph, LibraryRegistry.unregister_library
    cleanup = []
    def capture(*args, **kwargs):
        result = original_graph(*args, **kwargs)
        captured.update(flow=args[1], nodes=args[2], shots=args[3])
        return result
    with mock.patch.object(base, "assert_graph", capture), mock.patch.object(
            LibraryRegistry, "unregister_library", side_effect=lambda *a, **k: cleanup.append((a, k))):
        await ORIGINAL_SCENARIO(engine, modules, project_state, order, label, replacement)
    nodes = captured["nodes"]
    if label.startswith("BindingDefaults"):
        try:
            # assert_graph receives just the bound node in the default flow.
            # Inspect the four independent Only nodes in the retained flow too.
            generators = [node for node in captured["flow"].nodes.values() if isinstance(node, modules[base.KINDS[-1]].HMBSeedanceGeneration)]
            assert generators[0] is nodes[base.KINDS[-1]][0]
            nodes = {**nodes, base.KINDS[-1]: generators}
            await confirmed_removal(engine, nodes, {3} if label.endswith("0") else {3, 5},
                                    managed=True, reorder=label.endswith("2"), first_binding=label.endswith("3"))
        finally:
            for args, kwargs in cleanup:
                original_unregister(*args, **kwargs)
        return
    images, _, prompts, agents, _finishes, seedance = (modules[k] for k in base.KINDS)
    source, picker, prompt, agent, finish = (nodes[k] for k in base.KINDS[:5])
    generators = nodes[base.KINDS[5]]
    full_shots = deepcopy(source._current_state()["shot_routing"]["shots"])
    exact_bindings = {node.name: node._hmb_shot_channel_subscription()["shot_uuid"] for node in generators}
    if os.environ.get("HMB_SHOT_ADD_EXPLICIT_INTENT") == "1":
        for node in generators:
            node._hmb_commit_seedance_mode(exact_bindings[node.name])
    current_agent = agent._hmb_shot_channel_subscription()
    original_outputs = {}
    for shot in full_shots:
        key = agent._hmb_slot_key(base.CHANNEL, shot["shot_uuid"])
        slot = deepcopy(agent._hmb_shot_slots[key])
        slot["outputs"]["output"] = "Exact immutable output " + shot["shot_uuid"]
        agent._hmb_shot_slots[key] = slot
        original_outputs[shot["shot_uuid"]] = slot["outputs"]["output"]
    # Capture current native output before switching away, matching real edit
    # ownership; otherwise its first legitimate capture would replace our seed.
    agent.parameter_output_values["output"] = original_outputs[current_agent["shot_uuid"]]
    agent._hmb_notify_shot_preview()
    catalogs = (picker, prompt, agent, finish, *generators)
    events, passes = Counter(), []
    real_event, real_reconcile = engine.event_manager.put_event, routing.reconcile_shot_routing
    def event(value):
        events[type(value).__name__] += 1
        return real_event(value)
    def reconcile(*args, **kwargs):
        started = time.perf_counter()
        result = real_reconcile(*args, **kwargs)
        passes.append(dict(ms=round((time.perf_counter()-started)*1000, 3), code=result.get("code")))
        return result
    def catalog_rows(node):
        if node is picker:
            value = getattr(node, "_hmb_shot_catalog_snapshot", {}) or {}
        elif node is prompt:
            value = {"shots": node._current_state().get("image_asset", {}).get("shot_catalog", [])}
        elif node is finish:
            value = node._widget_state.get("shot_catalog") or {}
        elif node is agent:
            value = getattr(node, "_hmb_shot_catalog_snapshot", {}) or {}
        else:
            value = getattr(node, "_hmb_shot_catalog_snapshot", {}) or {}
        return [(row["shot_uuid"], row["number"], row["name"]) for row in value.get("shots", [])]
    def edit(rows):
        state = source._current_state()
        route = deepcopy(state["shot_routing"])
        route["shots"] = [dict(deepcopy(row), number=index) for index, row in enumerate(rows, 1)]
        route["generation"] += 1
        if route["active_shot_uuid"] not in {row["shot_uuid"] for row in rows}:
            route["active_shot_uuid"] = rows[0]["shot_uuid"]
        value = dict(schema=images.IMAGE_ASSET_EDIT_SCHEMA, version=1,
            scan_revision=state["scan_revision"], ui_edit_revision=state[images.UI_EDIT_REVISION_KEY]+1,
            catalog_identity={key:state[key] for key in ("catalog_root", "project_root", "project_uid",
                "project_cache_uid", "manifest_signature", "folder_signature", "scan_revision")},
            selected_source_uids=[row["source_uid"] for row in sorted(state["assets"],
                key=lambda row:row["selection_order"]) if row["selected"]],
            edits={"shot_routing":route})
        value[images.WIDGET_RUNTIME_LEASE_KEY] = state[images.WIDGET_RUNTIME_LEASE_KEY]
        base.send(engine, SetParameterValueRequest(node_name=source.name,
            parameter_name=images.WIDGET_STATE_PARAMETER, value=json.dumps(value)))
    try:
        with mock.patch.object(engine.event_manager, "put_event", event), mock.patch.object(
                routing, "reconcile_shot_routing", reconcile):
            for seed in (7, 29, 503):
                rng = random.Random(seed)
                # Shrink to one, then restore the exact retained UUIDs in random
                # insertion order. Display numbering remains current catalog
                # order; histories and Generator ownership remain UUID based.
                remaining = [deepcopy(full_shots[0])]
                transitions = [("shrink", deepcopy(remaining))]
                shuffled = deepcopy(full_shots[1:]); rng.shuffle(shuffled)
                for shot in shuffled:
                    remaining.append(shot)
                    remaining.sort(key=lambda row:row["number"])
                    transitions.append(("add", deepcopy(remaining)))
                # Rename all rows, then remove and recreate each 2..5 member.
                for victim in rng.sample(full_shots[1:], 4):
                    rows = [deepcopy(row) for row in remaining if row["shot_uuid"] != victim["shot_uuid"]]
                    transitions.append(("delete", rows))
                    transitions.append(("restore", deepcopy(remaining)))
                victim = rng.choice(full_shots[1:])
                new_uuid = f"44444444-4444-4444-8444-{seed:012d}"
                replacement_rows = [dict(deepcopy(row), shot_uuid=new_uuid)
                    if row["shot_uuid"] == victim["shot_uuid"] else deepcopy(row) for row in remaining]
                transitions.append(("replace_uuid", replacement_rows))
                transitions.append(("restore_uuid", deepcopy(remaining)))
                for operation, rows in transitions:
                    expected = [(row["shot_uuid"], index, row["name"]) for index, row in enumerate(rows, 1)]
                    available_ids = {row["shot_uuid"] for row in rows}
                    # A Generator waiting for a deleted exact UUID deliberately
                    # rejects unrelated catalogs. It must receive the newest
                    # catalog immediately when its own UUID returns.
                    recipients = [node for node in catalogs if node not in generators
                        or not node._hmb_seedance_requested_shot_identity()
                        or exact_bindings[node.name] in available_ids]
                    prior_events, prior_passes = events.copy(), len(passes)
                    profile = cProfile.Profile() if os.environ.get("HMB_SHOT_ADD_PROFILE") == "1" and not RESULTS else None
                    if profile is not None:
                        profile.enable()
                    start = time.perf_counter()
                    edit(rows)
                    request_ms = (time.perf_counter()-start)*1000
                    missing = [node.name for node in recipients if catalog_rows(node) != expected]
                    # No sleep/debounce hidden in the acceptance predicate.
                    # Run only scheduled retained callbacks until all received.
                    turns = 0
                    deadline = time.perf_counter()+4
                    while missing and time.perf_counter()<deadline:
                        await asyncio.sleep(0)
                        turns += 1
                        missing = [node.name for node in recipients if catalog_rows(node) != expected]
                    assert not missing, dict(operation=operation, missing=missing,
                        expected=expected, actual={node.name:catalog_rows(node) for node in catalogs})
                    elapsed_ms = (time.perf_counter()-start)*1000
                    rebound = lambda: all(node._hmb_shot_channel_subscription()["shot_uuid"] == exact_bindings[node.name]
                        for node in generators if exact_bindings[node.name] in {row["shot_uuid"] for row in rows})
                    while not rebound() and time.perf_counter()<deadline:
                        await asyncio.sleep(0)
                        turns += 1
                    for node in generators:
                        sub = node._hmb_shot_channel_subscription()
                        if exact_bindings[node.name] in {row["shot_uuid"] for row in rows}:
                            assert sub["shot_uuid"] == exact_bindings[node.name], ("reassigned", node.name,
                                dict(sub=sub, suspended=getattr(node,"_hmb_suspended_shot_identity",None),
                                    intent=node._hmb_seedance_mode_intent(), status=getattr(node,"_hmb_shot_route_status",{})),
                                {target.name:dict(sub=target._hmb_shot_channel_subscription(),
                                    suspended=getattr(target,"_hmb_suspended_shot_identity",None),
                                    intent=target._hmb_seedance_mode_intent()) for target in generators},passes[prior_passes:])
                    for shot in full_shots:
                        key = agent._hmb_slot_key(base.CHANNEL, shot["shot_uuid"])
                        assert agent._hmb_shot_slots[key]["outputs"]["output"] == original_outputs[shot["shot_uuid"]]
                    if operation == "replace_uuid":
                        replacement_output = agent._hmb_agent_shot_preview(channel_uuid=base.CHANNEL,
                            shot_uuid=new_uuid)
                        assert replacement_output is None or replacement_output["text"] == "", (
                            "output_reused_for_new_UUID", replacement_output)
                        # Only controls remain available while routing waits for
                        # the exact UUID. Neither entry point may start a new job.
                        owner, = (node for node in generators if exact_bindings[node.name] == victim["shot_uuid"])
                        assert owner._hmb_seedance_routing_mode() == "waiting"
                        assert owner._hmb_seedance_execution_mode() == "only"
                        assert not owner._hmb_shot_channel_subscription()["shot_uuid"]
                        assert not owner._shot_identity()["shot_uuid"]
                        requested = owner._hmb_seedance_requested_shot_identity()
                        assert (requested["channel_uuid"], requested["shot_uuid"]) == (base.CHANNEL, victim["shot_uuid"])
                        for from_play in (False, True):
                            try:
                                owner._require_production_shot_code(from_play=from_play)
                            except ValueError as exc:
                                assert str(exc) == seedance.PRODUCTION_SHOT_CATALOG_WAITING
                            else:
                                raise AssertionError(("replacement_allowed_generation", owner.name, from_play))
                    if len(rows)==5:
                        for node in generators:
                            if exact_bindings[node.name] not in available_ids:
                                continue
                            assert node._hmb_seedance_routing_mode() == "shot"
                            assert node._hmb_seedance_execution_mode() == "shot"
                            assert node._shot_identity()["shot_uuid"] == exact_bindings[node.name]
                            expected_text = original_outputs[exact_bindings[node.name]]
                            actual_text = node._get_raw_parameter_value("prompt")
                            assert actual_text == expected_text, (node.name, expected_text, actual_text)
                    record=dict(seed=seed, operation=operation, shots=len(rows),
                        native_request_ms=round(request_ms,3), all_catalogs_ms=round(elapsed_ms,3),
                        event_loop_turns=turns, recipients=len(recipients),
                        passes=passes[prior_passes:], events=dict(events-prior_events))
                    RESULTS.append(record)
                    print("SHOT_ADD_DELIVERY_CASE "+json.dumps(record), flush=True)
                    if profile is not None:
                        profile.disable()
                        profile.print_stats(sort="cumulative")
            await confirmed_removal(engine, nodes, {3, 5}, managed=False)
            assert not base.ATTEMPTS
    finally:
        for args, kwargs in cleanup:
            original_unregister(*args, **kwargs)


ORIGINAL_SCENARIO = base.scenario
def main():
    base.scenario = exercise
    with mock.patch.dict(os.environ, {"HMB_LIFECYCLE_CASE":"BindingDefaults0,BindingDefaults1,BindingDefaults2,BindingDefaults3,LifecycleOrder0"}):
        base.main()
    print("HMB_SHOT_ADD_IMMEDIATE_DELIVERY_HOST=PASS "+json.dumps(dict(
        cases=len(RESULTS), maximum_native_request_ms=max(row["native_request_ms"] for row in RESULTS),
        maximum_catalog_delivery_ms=max(row["all_catalogs_ms"] for row in RESULTS),
        maximum_event_loop_turns=max(row["event_loop_turns"] for row in RESULTS),
        independent_outputs=5, paid_calls=0, live_graph_calls=0)))

if __name__ == "__main__":
    main()
