"""Installed SDK: five saved Prompt/Agent editors consolidate without execution."""
from __future__ import annotations

import asyncio
import ast
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import inspect
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest import mock

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
CHANNEL = "11111111-1111-4111-8111-111111111111"
PUBLISHER = "22222222-2222-4222-8222-222222222222"
SHOTS = [{"shot_uuid": f"33333333-3333-4333-8333-{number:012d}", "number": number,
    "name": f"Renamed authored asset {number}", "revision": number, "selected_source_uids": []} for number in range(1, 6)]
EXECUTED = []
NETWORK = []
NATIVE_HYDRATION_SCHEDULER = None


def no_network(*args, **kwargs):
    NETWORK.append(True)
    raise AssertionError("Consolidation attempted network transport")


def no_execution(*args, **kwargs):
    EXECUTED.append(True)
    raise AssertionError("Consolidation executed a model or render")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")).hexdigest()


def send(engine, request):
    request.broadcast_result = False
    result = engine.handle_request(request)
    assert result.succeeded(), str(result.result_details)
    return result


def disconnect_fixture_nodes(engine, flow, names):
    """Use the public connection command before intentionally deleting fixtures.

    Snapshot native inputs/outputs and five-Shot stores separately from the
    connection metadata. A teardown must obey the same protection as the UI.
    """
    import _hmb_connection_management as connections
    import _hmb_deletion_guard as deletion

    def authored():
        return {name: deepcopy({
            "inputs": dict(node.parameter_values),
            "outputs": dict(node.parameter_output_values),
            "agent_slots": getattr(node, "_hmb_shot_slots", None),
            "agent_results": getattr(node, "_hmb_shot_results", None),
            "finish_documents": getattr(node, "_hmb_finish_documents", None),
        }) for name, node in flow.nodes.items()}

    identities = {name: id(node) for name, node in flow.nodes.items()}
    before = authored()
    with engine.context_manager.flow(flow):
        for name in names:
            state = send(engine, connections.HMBGetNodeConnectionsRequest(node_name=name))
            if state.can_disconnect:
                send(engine, connections.HMBManageNodeConnectionsRequest(
                    node_name=name, operation="disconnect", expected_state_token=state.state_token))
            assert not deletion.connected_targets(engine, [name]), name
        assert identities == {name: id(node) for name, node in flow.nodes.items()}
        assert authored() == before, "Explicit fixture detach changed saved inputs or Shot results"


async def delete_fixture_nodes(engine, flow, names):
    """Retire synthetic fixture nodes through the editor's confirmation path."""
    from _hmb_deletion_guard import HMBCheckNodeDeletionRequest, HMBDeleteCheckedNodeRequest
    from griptape_nodes.retained_mode.events.node_events import DeleteNodeRequest

    disconnect_fixture_nodes(engine, flow, names)
    with engine.context_manager.flow(flow):
        for name in names:
            if flow.nodes[name].metadata.get("library") != "HMB_GP_Production":
                send(engine, DeleteNodeRequest(node_name=name))
                continue
            plan = send(engine, HMBCheckNodeDeletionRequest(node_names=[name], confirm_libraries=True))
            assert plan.can_delete and plan.check_token, plan.result_details
            result = await engine.ahandle_request(HMBDeleteCheckedNodeRequest(
                node_name=name, check_token=plan.check_token, confirmed=True, broadcast_result=False))
            assert result.succeeded(), result.result_details


def register_library(engine):
    import HMBImageAssetLibrary as images
    import HMBPromptLibrary as prompts
    import HMBAgentLibrary as agents
    import HMBSeedanceGeneration as generators
    import HMBVideoPickerLibrary as pickers
    from _hmb_library_bootstrap import HMBProductionLibrary
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_text(encoding="utf-8-sig"))
    advanced = HMBProductionLibrary()
    library = LibraryRegistry.generate_new_library(schema, advanced_library=advanced)
    classes = {cls.__name__: cls for cls in (images.HMBImageAssetLibrary, prompts.HMBPromptLibrary,
        agents.HMBAgentLibrary, generators.HMBSeedanceGeneration, pickers.HMBVideoPickerLibrary)}
    for definition in schema.nodes:
        cls = classes.get(definition.class_name)
        if cls:
            library.register_lazy_node_type(definition.class_name, definition.metadata, lambda cls=cls: cls)
    advanced.before_library_nodes_loaded(schema, library)
    return library, advanced, images, prompts, agents, generators


async def canonical_case(engine, directory):
    engine.event_manager.initialize_queue()
    import _hmb_generator_rows as rows
    import _hmb_workflow_migration as migration
    import _hmb_shot_routing as routing
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    library, advanced, images, prompts, agents, generators = register_library(engine)
    flow_contexts = ExitStack()
    try:
        ensured = send(engine, EnsureWorkflowAndFlowRequest(flow_name="CanonicalLegacyFive"))
        flow = engine.flow_manager.get_flow_by_name(ensured.flow_name)
        migration.mark_flow_migration_pending(engine, flow.name)
        def create(kind, name):
            result = send(engine, CreateNodeRequest(node_type=kind, specific_library_name="HMB_GP_Production",
                node_name=name, initial_setup=True))
            return engine.node_manager.get_node_by_name(result.node_name)
        source = create("HMBImageAssetLibrary", "Renamed Image Library")
        source._hmb_initial_catalog_scan_pending = False
        catalog_document = {"channel_uuid": CHANNEL, "generation": 1,
            "shots": [{key: row[key] for key in ("shot_uuid", "number", "name", "revision")} for row in SHOTS]}
        catalog = {"schema": "hmb-shot-routing-catalog", "version": 1, "publisher_instance_uuid": PUBLISHER,
            **catalog_document, "metadata_sha256": digest(catalog_document)}
        source._hmb_shot_routing_catalog = lambda: deepcopy(catalog)
        source._hmb_project_identity = lambda: {"project_id": "katuri8", "project_name": "까투리8"}
        prompt_nodes, agent_nodes, generator_nodes = [], [], []
        for number, shot in enumerate(SHOTS, 1):
            prompt = create("HMBPromptLibrary", f"Renamed Prompt {number}")
            state = prompt._hmb_prompt_merge_snapshot()["state"]
            state["multi_shot_enabled"] = False
            state["shot"] = {"channel_uuid": CHANNEL, **shot}
            state["text"]["PRESERVED_TEXT"] = f"Authored literal {number} {{{{SIGN}}}}"
            prompt.set_parameter_value(prompts.WIDGET_PARAMETER_NAME, prompts._json_dumps(state), initial_setup=True)
            prompt_nodes.append(prompt)
            agent = create("HMBAgentLibrary", f"Renamed Agent {number}")
            agent.set_parameter_value(agents._AGENT_WIDGET_PARAMETER, agent._hmb_widget_value(
                shot={"channel_uuid": CHANNEL, **shot}, shot_catalog=catalog, shot_manager=True), initial_setup=True)
            agent.set_parameter_value("additional_context", f"Native settings {number}", initial_setup=True)
            agent.set_parameter_value("output_schema", {"type": "object", "properties": {str(number): {"type": "string"}}}, initial_setup=True)
            rule = agent.get_parameter_by_name("rulesets").add_child_parameter()
            agent.set_parameter_value(rule.name, {"name": f"Authored rules {number}", "rules": [f"Rule {number}"]}, initial_setup=True)
            agent.parameter_output_values["output"] = f"Preserved final text {number}"
            agent.parameter_output_values["logs"] = f"Preserved result log {number}"
            agent_nodes.append(agent)
            generator = create("HMBSeedanceGeneration", f"Renamed Generator {number}")
            for key, value in (("shot_channel_uuid", CHANNEL), ("shot_uuid", shot["shot_uuid"]),
                ("shot_number", number), ("shot_name", shot["name"]), ("resolution", "480p"),
                ("duration", [5, 8, 8, 5, 10][number - 1]),
                ("resume_generation_id", "job-" + str(number) * 32), ("draft_job_id", "job-" + str(number + 1) * 32)):
                generator.set_parameter_value(key, value, initial_setup=True)
            generator._draft_owner_id()  # Exercise a live claim, not only the persisted UUID.
            status = "submission_unknown" if number <= 2 else "succeeded"
            task = "job-" + str(number) * 32
            generator.parameter_values[rows.RECOVERY] = generators._seedance_recovery_value({
                **generator.get_parameter_value(rows.RECOVERY), "task_id": task, "task_identity": "broker_task",
                "status": status, "stage": "accepted" if number <= 2 else "local_succeeded",
                "revision": 1, "updated_at_ms": 10, "terminal": number > 2})
            generator.parameter_output_values.update(generation_id=task, generation_status=status)
            if number > 2:
                generator.parameter_output_values["HMB_GENERATED_VIDEO_SOURCE"] = {
                    "generation_id": task, "result_revision": number}
            generator_nodes.append(generator)
            for src, out, dst, inp in ((source, "SHOT_ASSET_OUT", prompt, "SHOT_ASSET_IN"),
                (prompt, "PROMPT_OUT", agent, "SHOT_PROMPT_IN"), (agent, "output", generator, "prompt"),
                (source, "SHOT_ASSET_OUT", generator, "SHOT_ASSET_IN")):
                send(engine, CreateConnectionRequest(source_node_name=src.name, source_parameter_name=out,
                    target_node_name=dst.name, target_parameter_name=inp, initial_setup=True))
            if number in (2, 4, 5):
                intent = {"schema": generators.SEEDANCE_EXECUTION_MODE_SCHEMA, "version": 1,
                    "mode": "shot", "revision": 7, **rows.identity(catalog, shot)}
                generator.metadata[rows.MODE] = intent
                generator.metadata[generators._HMB_ONLY_PROMPT_DRAFT_METADATA] = generator._hmb_only_prompt_stamp(
                    intent, f"이전 Only {{{{한글}}}} OFF {number}")
            if number > 1:
                generator.parameter_values["prompt"] = ("Direct literal" if number == 5 else
                                                        f"Preserved final text {number}")
        original = {node.name: migration._raw_node_state(node) for node in flow.nodes.values()}
        records = {node.name: rows.capture(node) for node in generator_nodes}
        original_edges = migration._edge_records(engine, set(flow.nodes))
        exported = {node.name: node._hmb_export_agent_authoring_state() for node in agent_nodes}
        snapshots = []
        dispatch = engine.handle_request
        def observe(request, *args, **kwargs):
            if type(request).__name__ in {"SerializeFlowToCommandsRequest", "SerializeNodeToCommandsRequest"}:
                snapshots.append((type(request).__name__, request.broadcast_result))
            return dispatch(request, *args, **kwargs)
        with mock.patch.object(engine, "handle_request", side_effect=observe):
            result = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert ("SerializeFlowToCommandsRequest", False) in snapshots
        assert snapshots.count(("SerializeNodeToCommandsRequest", False)) >= len(original)
        assert result["ok"] and result["code"] == "consolidated", result
        assert len(flow.nodes) == 8 and len(result["removed_nodes"]) == 8
        assert flow.nodes[prompt_nodes[0].name] is prompt_nodes[0] and flow.nodes[agent_nodes[0].name] is agent_nodes[0]
        owner = generator_nodes[0]
        keys = [CHANNEL + ":" + item["shot_uuid"] for item in SHOTS]
        assert result["generator_rows"] == {"owner": owner.name, "keys": keys,
            "only_nodes": [node.name for node in generator_nodes[1:]]}
        assert rows.state(owner)["last"] == keys[0] and set(rows.state(owner)["pages"]) == set(keys[1:])
        assert rows.active(owner) == keys[0]
        for index, node in enumerate(generator_nodes):
            assert flow.nodes[node.name] is node
            before = records[node.name]
            after = migration._raw_node_state(node)
            original_state = deepcopy(original[node.name])
            after["parameter_values"].pop(rows.STORE)
            original_state["parameter_values"].pop(rows.STORE, None)
            if index == 0:
                assert after == original_state and rows.capture(node) == before
                continue
            assert node._hmb_seedance_routing_mode() == "only" and rows.active(node) == rows.ONLY
            archive = rows.state(node)["legacy_source"]
            assert rows.key(archive["identity"]) == keys[index] and archive["values"] == before
            assert rows.values_for(owner, archive["identity"]) == before
            assert owner._hmb_row_runtime[keys[index]][1]["generation_id"] == before[rows.RECOVERY]["task_id"]
            assert generators._DRAFT_OWNERS[before[rows.OWNER]] is owner
            assert generators._RECOVERY_JOURNAL_OWNERS[before[rows.RECOVERY]["journal_id"]] is owner
            assert not node._generation_recovery_state()["task_id"]
            assert not node.get_parameter_value("resume_generation_id") and not node.get_parameter_value("draft_job_id")
            assert node.get_parameter_value(rows.OWNER) != before[rows.OWNER]
            assert node.get_parameter_value(rows.RECOVERY)["journal_id"] != before[rows.RECOVERY]["journal_id"]
            assert not node.parameter_output_values.get("generation_id")
            assert not node.parameter_output_values.get("HMB_GENERATED_VIDEO_SOURCE")
            # Only the explicit mode and transferred result fields may change.
            after["metadata"].pop(rows.MODE)
            original_state["metadata"].pop(rows.MODE, None)
            original_state["parameter_values"].update(was_successful=False, result_details="")
            for raw in (after, original_state):
                for field in rows.RECORDS:
                    raw["parameter_values"].pop(field, None)
                for field in rows.RESULTS + rows.RECORDS:
                    raw["parameter_output_values"].pop(field, None)
            assert after == original_state, node.name
        assert rows.state(owner)["pages"][keys[1]][rows.RECOVERY]["status"] == "submission_unknown"
        assert rows.state(owner)["pages"][keys[2]]["HMB_GENERATED_VIDEO_SOURCE"]["result_revision"] == 3
        # Two uncertain submissions and two downloaded results must coexist.
        # Even a stale Resume entry must not divert the uncertain row's lookup.
        pages = [rows._prepare_run(owner, rows.identity(catalog, shot)) for shot in SHOTS[:4]]
        owner._hmb_row_runs.update(zip(keys, pages))
        try:
            pages[1].parameter_values["resume_generation_id"] = records[generator_nodes[2].name][rows.RECOVERY]["task_id"]
            for index, page in enumerate(pages):
                expected = records[generator_nodes[index].name]
                checkpoint = page._generation_recovery_state()
                assert checkpoint == expected[rows.RECOVERY]
                assert page._generation_recovery_blocks_new_submission(checkpoint) == (index < 2)
                assert page._authoritative_existing_generation_id() == checkpoint["task_id"]
                assert page._draft_owner_id() == expected[rows.OWNER]
                assert page.get_parameter_value("duration") == [5, 8, 8, 5][index]
            assert len({page.get_parameter_value(rows.RECOVERY)["task_id"] for page in pages}) == 4
            assert rows.capture(owner) == records[owner.name]
            assert rows.state(owner)["pages"][keys[1]] == records[generator_nodes[1].name]
        finally:
            owner._hmb_row_runs.clear()
            for page in pages:
                page._hmb_video_gallery.close()
            assert owner._generation_recovery_state() == records[owner.name][rows.RECOVERY]
            owner._draft_owner_id()
        print("PASS pending/pending/succeeded/succeeded independent lookup IDs, Draft UUIDs and submission guards")
        documents = prompt_nodes[0]._hmb_prompt_merge_snapshot()["materialized_documents"]
        for number, shot in enumerate(SHOTS, 1):
            document = json.loads(documents[CHANNEL + "/" + shot["shot_uuid"]])
            assert document["text"]["PRESERVED_TEXT"] == f"Authored literal {number} {{{{SIGN}}}}"
            key = agent_nodes[0]._hmb_slot_key(CHANNEL, shot["shot_uuid"])
            slot = agent_nodes[0]._hmb_shot_slots[key]
            assert slot["values"]["additional_context"] == f"Native settings {number}"
            assert slot["outputs"]["output"] == f"Preserved final text {number}"
            assert slot["values"]["output_schema"] == exported[agent_nodes[number - 1].name]["native_slot"]["values"]["output_schema"]
        from griptape_nodes.serialization.values import decode_value
        backup = decode_value(json.loads(Path(result["backup_path"]).read_text(encoding="utf-8")))
        assert set(backup["nodes"]) == set(original) and backup["edges"] == original_edges
        assert all(backup["nodes"][name]["raw"] == value for name, value in original.items())
        assert len(result["aliases"]) == 10 and all(item["node_name"] in flow.nodes for item in result["aliases"].values())
        assert not migration.flow_migration_pending(engine, flow.name)
        before_again = [migration._raw_node_state(node) for node in generator_nodes]
        again = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert again["ok"] and again["code"] == "already_single"
        assert "generator_rows" not in again and before_again == [migration._raw_node_state(node) for node in generator_nodes]
        print("PASS actual Prompt5+Agent5 -> one each; authored UUID/name/text/native rules/schema/results, Generator Resume/Draft/480p, exact edges and full recovery retained")
        from griptape_nodes.retained_mode.events.connection_events import DeleteConnectionRequest
        generator_nodes[3].parameter_values["prompt"] = "Edited after migration"
        for node, expected in zip(generator_nodes[1:], (
                "이전 Only {{한글}} OFF 2", "", "Edited after migration", "Direct literal")):
            assert node._manual_agent_prompt_source() is agent_nodes[0]
            send(engine, DeleteConnectionRequest(source_node_name=agent_nodes[0].name, source_parameter_name="output",
                                                 target_node_name=node.name, target_parameter_name="prompt"))
            assert node._manual_agent_prompt_source() is None
            assert node.get_parameter_value("prompt") == expected, (node.name, node.parameter_values.get("prompt"))
            assert not getattr(node, "_hmb_pending_only_prompt", None)
        assert generator_nodes[1]._hmb_only_prompt_before_switch() == "이전 Only {{한글}} OFF 2"
        print("PASS Only text restored after exact manager disconnect, projected text cleared, direct and later edits retained")
        # Restore the durable pre-migration document using real SDK node replay,
        # then force one final deletion to fail. A rollback must restore all 16.
        token = migration._INTERNAL.set(True)
        try:
            await migration._restore(engine, flow, backup, set(result["aliases"]))
        finally:
            migration._INTERNAL.reset(token)
        assert migration._edge_records(engine, set(flow.nodes)) == original_edges
        for node in generator_nodes:
            before = records[node.name]
            assert migration._raw_node_state(node) == original[node.name]
            assert node._draft_owner_id() == before[rows.OWNER]
            assert generators._DRAFT_OWNERS[before[rows.OWNER]] is node
            assert generators._RECOVERY_JOURNAL_OWNERS[before[rows.RECOVERY]["journal_id"]] is node
        assert not owner._hmb_row_runtime
        before_failure = migration._stamp(engine, flow)
        deleted = {"count": 0}
        original_send = migration._send
        async def fail_third_delete(host, request, expected):
            if type(request).__name__ == "DeleteNodeRequest":
                deleted["count"] += 1
                if deleted["count"] == 3:
                    raise RuntimeError("Injected one-time structural deletion failure")
            return await original_send(host, request, expected)
        with mock.patch.object(migration, "_send", fail_third_delete):
            failed = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert not failed["ok"] and failed["rollback"] == "verified", failed
        assert migration._stamp(engine, flow) == before_failure
        await asyncio.sleep(0.05)
        assert migration._stamp(engine, flow) == before_failure
        blocked_route = routing.reconcile_shot_routing(flow.nodes[source.name])
        assert blocked_route["code"] == "workflow_migration_failed" and not blocked_route["ok"]
        assert migration._stamp(engine, flow) == before_failure
        print("PASS injected partial deletion failure restores every exact original node name/input/output/edge; no partial consolidation")
        original_import = prompts.HMBPromptLibrary._hmb_import_prompt_documents
        def fail_after_prompt_commit(self, *args, **kwargs):
            original_import(self, *args, **kwargs)
            raise RuntimeError("Injected failure after the first Prompt state commit")
        with mock.patch.object(prompts.HMBPromptLibrary, "_hmb_import_prompt_documents", fail_after_prompt_commit):
            failed_import = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert not failed_import["ok"] and failed_import["rollback"] == "verified", failed_import
        assert migration._stamp(engine, flow) == before_failure
        deleted["count"] = 0
        async def cancel_third_delete(host, request, expected):
            if type(request).__name__ == "DeleteNodeRequest":
                deleted["count"] += 1
                if deleted["count"] == 3:
                    raise asyncio.CancelledError()
            return await original_send(host, request, expected)
        with mock.patch.object(migration, "_send", cancel_third_delete):
            try:
                await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
            except asyncio.CancelledError:
                pass
            else:
                raise AssertionError("Cancellation was not propagated after rollback")
        assert migration.last_migration_result(engine, flow.name)["rollback"] == "verified"
        assert migration._stamp(engine, flow) == before_failure
        await asyncio.sleep(0.05)
        assert migration._stamp(engine, flow) == before_failure
        print("PASS first-hook post-commit failure and cancellation during deletion each finish a verified rollback before releasing the flow")
        removed_names = [name for name, node in flow.nodes.items()
            if node.metadata.get("node_type") in {"HMBAgentLibrary", "HMBSeedanceGeneration"}]
        await delete_fixture_nodes(engine, flow, removed_names)
        prompt_only = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert prompt_only["ok"] and set(prompt_only["survivors"]) == {"prompt"}, prompt_only
        assert len(flow.nodes) == 2
        prompt = flow.nodes[prompt_only["survivors"]["prompt"]]
        state = prompt._hmb_prompt_merge_snapshot()["state"]
        state["multi_shot_enabled"] = False
        state["shot_documents"] = {}
        prompt._hmb_write_merged_prompt_state(prompts._json_dumps(state))
        preserved = state["text"]["PRESERVED_TEXT"]
        edges_before_upgrade = migration._edge_records(engine, set(flow.nodes))
        upgraded = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert upgraded["ok"] and upgraded["code"] == "consolidated", upgraded
        assert prompt._hmb_shot_manager_enabled() and prompt._hmb_prompt_merge_snapshot()["state"]["text"]["PRESERVED_TEXT"] == preserved
        assert migration._edge_records(engine, set(flow.nodes)) == edges_before_upgrade
        print("PASS Prompt-only legacy flow consolidates without requiring an Agent; legacy single Prompt upgrades in place without changing inputs/edges")
        from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest, DeserializeFlowFromCommandsRequest
        from griptape_nodes.retained_mode.events.parameter_events import SetParameterValueRequest
        from griptape_nodes.retained_mode.events.workflow_events import RunWorkflowWithCurrentStateRequest
        other = send(engine, CreateFlowRequest(flow_name="UnrelatedEditableFlow", parent_flow_name=flow.name, set_as_new_context=True))
        flow_contexts.enter_context(engine.context_manager.flow(other.flow_name))
        before_guard = migration._stamp(engine, flow)
        with migration._LOCK:
            migration._INFLIGHT.setdefault(migration._migration_scope(engine), set()).add(flow.name)
        try:
            blocked_requests = [
                CreateNodeRequest(node_type="HMBAgentLibrary", specific_library_name="HMB_GP_Production", override_parent_flow_name=flow.name),
                CreateConnectionRequest(source_node_name=source.name, source_parameter_name="SHOT_ASSET_OUT", target_node_name=prompt.name, target_parameter_name="SHOT_ASSET_IN"),
                SetParameterValueRequest(node_name=prompt.name, parameter_name=prompts.WIDGET_PARAMETER_NAME, value="unwanted concurrent edit"),
                DeserializeFlowFromCommandsRequest(serialized_flow_commands=backup["flow_commands"]),
                RunWorkflowWithCurrentStateRequest(file_path=str(directory / "does_not_exist.py")),
            ]
            for request in blocked_requests:
                response = engine.handle_request(request)
                assert not response.succeeded() and "연결을 복원 중입니다" in str(response.result_details), (type(request).__name__, str(response.result_details))
            assert migration._stamp(engine, flow) == before_guard
        finally:
            with migration._LOCK:
                migration._INFLIGHT.get(migration._migration_scope(engine), set()).discard(flow.name)
        # One ordinary standalone editor requires no Shot choice when there is
        # no publisher and no saved binding. Preserve it without consolidation.
        legacy_agent = create("HMBAgentLibrary", "Single legacy unbound Agent")
        legacy_agent.set_parameter_value("additional_context", "Unassigned authored native value", initial_setup=True)
        legacy_raw = legacy_agent._hmb_widget_value(shot={}, shot_catalog={}, shot_manager=True)
        legacy_raw.pop("shot_manager", None)
        legacy_agent._hmb_capture_saved_parameter_value(agents._AGENT_WIDGET_PARAMETER, legacy_raw)
        agent_before = deepcopy(migration._raw_node_state(legacy_agent))
        agent_only = await migration.migrate_flow(engine, other.flow_name, backup_root=directory / "backups")
        assert agent_only["ok"] and agent_only["code"] == "standalone_preserved", agent_only
        assert migration._raw_node_state(legacy_agent) == agent_before
        assert engine.node_manager.get_node_by_name(legacy_agent.name) is legacy_agent
        assert not migration.flow_migration_blocked(engine, other.flow_name)
        assert not agent_only.get("backup_path")
        print("PASS explicit cross-flow-target mutations/load are blocked during commit; one standalone legacy Agent is preserved exactly without an invented Shot choice")
        # A library unload invalidates the queued generation, clears loading,
        # and retains an explicit blocked result without running migration.
        before_unload = migration._stamp(engine, flow)
        migration.mark_flow_migration_pending(engine, flow.name)
        migration.schedule_loaded_flow_migrations(engine)
        advanced.before_library_unregistered(library.get_library_data(), library)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert not migration.flow_migration_pending(engine, flow.name)
        assert migration.flow_migration_blocked(engine, flow.name)["code"] == "workflow_migration_failed"
        assert migration._stamp(engine, flow) == before_unload
        print("PASS unload invalidates queued coordinator and clears pending without changing the graph")
    finally:
        flow_contexts.close()
        LibraryRegistry.unregister_library("HMB_GP_Production", event_manager=engine.event_manager)


async def generator_only_case(engine, directory):
    """An already-single editor graph must still upgrade the old Generator layout."""
    import _hmb_generator_rows as rows
    import _hmb_workflow_migration as migration
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.workflow_events import (
        RunWorkflowWithCurrentStateRequest, SaveWorkflowFileFromSerializedFlowRequest)
    from griptape_nodes.serialization.values import decode_value
    engine.event_manager.initialize_queue()
    library, _, images, _, _, generators = register_library(engine)
    workflow_view = ExitStack()
    try:
        ensured = send(engine, EnsureWorkflowAndFlowRequest(flow_name="LegacyVideoPair"))
        flow = engine.flow_manager.get_flow_by_name(ensured.flow_name)
        migration.mark_flow_migration_pending(engine, flow.name)
        def create(kind, name):
            result = send(engine, CreateNodeRequest(node_type=kind, specific_library_name="HMB_GP_Production",
                node_name=name, initial_setup=True))
            return flow.nodes[result.node_name]
        source = create("HMBImageAssetLibrary", "Publisher")
        source._hmb_initial_catalog_scan_pending = False
        state = source._current_state()
        template = state["shot_routing"]["shots"][0]
        state["shot_routing"].update(channel_uuid=CHANNEL, active_shot_uuid=SHOTS[0]["shot_uuid"],
            shots=[dict(template, **shot, name_is_custom=True) for shot in SHOTS[:2]])
        source.set_parameter_value(images.WIDGET_STATE_PARAMETER, images._json_text(state), initial_setup=True)
        catalog = source._hmb_shot_routing_catalog()
        assert len(catalog["shots"]) == 2
        only, owner, peer = [create("HMBSeedanceGeneration", name)
            for name in ("Existing Only", "First Binding", "Second Binding")]
        from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
        picker = create("HMBVideoPickerLibrary", "Saved Picker")
        for node in (owner, peer):
            send(engine, CreateConnectionRequest(source_node_name=picker.name, source_parameter_name="SHOT_PICKER_OUT",
                target_node_name=node.name, target_parameter_name="SHOT_PICKER_IN", initial_setup=True))
        only._hmb_commit_seedance_mode()
        only.set_parameter_value("prompt", "Only authoring 0 OFF", initial_setup=True)
        for number, (node, shot) in enumerate(zip((owner, peer), catalog["shots"]), 1):
            for field, value in (("shot_channel_uuid", catalog["channel_uuid"]), ("shot_uuid", shot["shot_uuid"]),
                    ("shot_number", number), ("shot_name", shot["name"]), ("duration", 8 + 2 * number),
                    ("resolution", "480p"), ("draft_job_id", "job-" + str(number + 2) * 32)):
                node.set_parameter_value(field, value, initial_setup=True)
            node.parameter_values[rows.RECOVERY] = generators._seedance_recovery_value({
                **node.get_parameter_value(rows.RECOVERY), "task_id": "job-" + str(number) * 32,
                "task_identity": "broker_task", "status": "succeeded", "stage": "local_succeeded",
                "revision": 4, "updated_at_ms": 10, "terminal": True})
            node.parameter_output_values["HMB_GENERATED_VIDEO_SOURCE"] = {
                "generation_id": node.get_parameter_value(rows.RECOVERY)["task_id"], "result_revision": number}
        old_picker = "55555555-5555-4555-8555-555555555555"
        draft = {"draft_job_id": "job-" + "4" * 32, "completed": True, "created_at_ms": 1800000000000,
            "project_id": "dinoster5", "project_name": "다이노스터", "broker_server_url": generators.AI_BROKER_INTERNAL_ORIGIN,
            "generation_origin": {"channel_uuid": catalog["channel_uuid"], "source_node_instance_id": PUBLISHER,
                "shot_uuid": catalog["shots"][1]["shot_uuid"], "number": 2, "name": catalog["shots"][1]["name"]},
            "owner_id": peer.get_parameter_value(rows.OWNER), "source_bindings": {"video_picker": old_picker},
            "render_input_sha256": "a" * 64}
        assert generators._seedance_draft_source_value(draft) == draft
        peer.set_parameter_value(generators.DRAFT_SOURCE_PARAMETER, draft, initial_setup=True)
        assert peer._hmb_restored_draft_pickers[draft["draft_job_id"]] == picker._hmb_picker_publisher_uuid
        first, second = rows.capture(owner), rows.capture(peer)
        assert (first["duration"], second["duration"]) == (10, 12)
        assert first["resolution"] == second["resolution"] == "480p"
        before = {name: migration._raw_node_state(node) for name, node in flow.nodes.items()}
        baseline = migration._stamp(engine, flow)
        peer._generation_run_active.set()
        try:
            blocked = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
            assert not blocked["ok"] and blocked["stage"] == "generator_preflight"
            assert not blocked["manual_rebind_editors"] and baseline == migration._stamp(engine, flow)
        finally:
            peer._generation_run_active.clear()
        with mock.patch.dict(peer.parameter_values, {"shot_uuid": owner.get_parameter_value("shot_uuid")}):
            same_shot = migration._stamp(engine, flow)
            blocked = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
            assert blocked["code"] == "migration_conflict" and blocked["stage"] == "generator_preflight", blocked
            assert same_shot == migration._stamp(engine, flow)
            # Distinct requested Shots cannot authorize moving native values
            # whose retained UUID still belongs to the other Generator.
            intent = {"schema": generators.SEEDANCE_EXECUTION_MODE_SCHEMA, "version": 1, "mode": "shot",
                      "revision": 1, **rows.identity(catalog, catalog["shots"][1])}
            with mock.patch.dict(peer.metadata, {rows.MODE: intent}):
                assert rows.active(peer) != rows.active(owner)
                assert rows.key(peer._retained_shot_identity()) == rows.active(owner)
                mismatched = migration._stamp(engine, flow)
                blocked = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
                assert blocked["code"] == "migration_conflict" and blocked["stage"] == "generator_preflight", blocked
                assert mismatched == migration._stamp(engine, flow) and Path(blocked["backup_path"]).is_file()
        print("PASS duplicate Shots and conflicting native/requested UUIDs block import without mutating the graph")
        with mock.patch.dict(peer.parameter_values, {rows.RECOVERY: {
                **second[rows.RECOVERY], "task_id": first[rows.RECOVERY]["task_id"]}}):
            same_job = migration._stamp(engine, flow)
            blocked = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
            assert blocked["code"] == "migration_conflict" and blocked["stage"] == "import_generators", blocked
            assert same_job == migration._stamp(engine, flow) and not blocked["manual_rebind_editors"]
        project = rows._project
        def injected(*args, **kwargs):
            project(*args, **kwargs)
            raise RuntimeError("Injected failure after the inactive result was moved")
        with mock.patch.object(rows, "_project", injected):
            failed = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert not failed["ok"] and failed["stage"] == "import_generators" and failed["rollback"] == "verified", failed
        assert baseline == migration._stamp(engine, flow) and not owner._hmb_row_runtime
        assert rows.capture(peer) == second
        result = await migration.migrate_flow(engine, flow.name, backup_root=directory / "backups")
        assert result["ok"] and result["code"] == "already_single" and result["executed_nodes"] == 0, result
        assert result["generator_rows"]["owner"] == owner.name and result["generator_rows"]["only_nodes"] == [peer.name]
        assert result["removed_nodes"] == [] and migration._raw_node_state(only) == before[only.name]
        backup = decode_value(json.loads(Path(result["backup_path"]).read_text(encoding="utf-8")))
        assert all(backup["nodes"][name]["raw"] == raw for name, raw in before.items())
        target = rows.identity(catalog, catalog["shots"][1])
        assert rows.capture(owner) == first and rows.values_for(owner, target) == second
        assert getattr(owner, "_hmb_restored_draft_pickers", {}).get(draft["draft_job_id"]) == picker._hmb_picker_publisher_uuid
        assert rows.state(peer)["legacy_source"]["values"] == second and rows.active(peer) == rows.ONLY
        assert peer.get_parameter_value("duration") == 12 and not peer.get_parameter_value(rows.RECOVERY)["task_id"]
        store = deepcopy(rows.state(owner))
        async def reopen(flow, path, store):
            serialized = send(engine, SerializeFlowToCommandsRequest(flow_name=flow.name)).serialized_flow_commands
            assert store in serialized.unique_parameter_uuid_to_values.values()
            old_name = flow.name
            destination = directory / path
            saved = await engine.ahandle_request(SaveWorkflowFileFromSerializedFlowRequest(
                serialized_flow_commands=serialized, file_name=destination.stem, file_path=str(destination),
                display_name="Generator pair fixture", broadcast_result=False))
            assert saved.succeeded() and destination.is_file(), str(saved.result_details)
            saved_bytes = destination.read_bytes()
            with migration._LOCK:
                migration._RESULTS.get(migration._migration_scope(engine), {}).pop(old_name, None)
            if hasattr(engine, "close_workflow"):
                from griptape_nodes.retained_mode.engine import NO_WORKFLOW
                from griptape_nodes.retained_mode.events.context_events import CloseWorkflowRequest
                transition = await engine.ahandle_request(CloseWorkflowRequest(
                    workflow_id=engine.current_workflow().workflow_id, broadcast_result=False))
                assert transition.succeeded(), str(transition.result_details)
                workflow_view.enter_context(engine.bind_workflow(NO_WORKFLOW))
            else:
                import _hmb_deletion_guard as deletion
                transition = await engine.ahandle_request(deletion.HMBPrepareWorkflowTransitionRequest(broadcast_result=False))
                assert transition.succeeded(), str(transition.result_details)
            loaded = await engine.ahandle_request(RunWorkflowWithCurrentStateRequest(
                file_path=str(destination), broadcast_result=False))
            assert loaded.succeeded(), str(loaded.result_details)
            assert destination.read_bytes() == saved_bytes
            if getattr(loaded, "open_workflow", None) is not None:
                workflow_view.enter_context(engine.bind_workflow(engine.open_workflows.get(loaded.workflow_id)))
            reloaded = engine.flow_manager.get_flow_by_name(old_name)
            for _ in range(100):
                result = migration.last_migration_result(engine, reloaded.name)
                if result is not None:
                    break
                await asyncio.sleep(0.02)
            assert result and result["ok"] and "generator_rows" not in result, result
            return reloaded

        reloaded = await reopen(flow, "generator-pair-saved.py", store)
        current = reloaded.nodes["First Binding"]
        assert rows.state(current) == store and rows.values_for(current, target) == second
        new_picker = reloaded.nodes["Saved Picker"]._hmb_picker_publisher_uuid
        assert new_picker != picker._hmb_picker_publisher_uuid
        assert current._hmb_restored_draft_pickers[draft["draft_job_id"]] == new_picker
        # The same restored edge may acquire a new SDK publisher identity.
        # A different Shot or a later Picker replacement is not a restore.
        bindings = {"video_picker": new_picker}
        snapshot = {"channel_uuid": catalog["channel_uuid"], "publisher_instance_uuid": new_picker,
                    "shots": [catalog["shots"][1]]}
        with mock.patch.dict(current.parameter_values, {generators.SHOT_PICKER_INPUT_PARAMETER: snapshot}):
            assert current._matches_reopened_draft_picker(draft, bindings, draft["source_bindings"])
            replacement = "66666666-6666-4666-8666-666666666666"
            snapshot["publisher_instance_uuid"] = replacement
            with mock.patch.object(reloaded.nodes["Saved Picker"], "_hmb_picker_publisher_uuid", replacement):
                current._hmb_restore_loaded_draft_rows()
                assert not current._matches_reopened_draft_picker(draft, {"video_picker": replacement}, draft["source_bindings"])
        for record in ({generators.DRAFT_SOURCE_PARAMETER: draft},
                       {generators.DRAFT_SOURCES_PARAMETER: {"sources": {"item": draft}}},
                       {rows.RECOVERY: {"draft_source": draft}}):
            page = {rows.OWNER: draft["owner_id"], **record}
            def jobs(key, data):
                return current._saved_row_draft_jobs({"version": 1, "pages": {key: data}})
            assert jobs(rows.key(target), page) == {draft["draft_job_id"]}
            assert not jobs(rows.ONLY, page)
            assert not jobs(rows.active(current), page)
            assert not jobs(rows.key(target), {**page, rows.OWNER: first[rows.OWNER]})
        assert current.get_parameter_value(rows.RECOVERY)["task_id"] == first[rows.RECOVERY]["task_id"]
        for name in ("Existing Only", "Second Binding"):
            assert reloaded.nodes[name]._hmb_seedance_routing_mode() == "only"
        assert rows.state(reloaded.nodes["Second Binding"])["legacy_source"]["values"] == second

        def verify_selected(node, index):
            expected = (first, second)[index]
            assert rows.active(node) == rows.key(rows.identity(catalog, catalog["shots"][index]))
            assert node._draft_owner_id() == expected[rows.OWNER]
            assert node.get_parameter_value("draft_job_id") == expected["draft_job_id"]
            actual_checkpoint = node._generation_recovery_state()
            for field in ("task_id", "journal_id"):
                assert actual_checkpoint[field] == expected[rows.RECOVERY][field], (index, field)

        def select(node, index, request):
            fields = node._hmb_seedance_mode_widget_fields()
            rows.handle(node, {"schema": rows.ACTION, "version": 1, "request_id": request, "action": "open",
                "expected_instance": fields["execution_mode_instance"], "expected_revision": fields["execution_mode_revision"],
                "channel_uuid": catalog["channel_uuid"], "shot_uuid": catalog["shots"][index]["shot_uuid"]})
            assert not node._hmb_row_error, node._hmb_row_error
            verify_selected(node, index)

        current._hmb_reconcile_shot_routing(reloaded.nodes["Publisher"]._hmb_shot_routing_catalog())
        verify_selected(current, 0)
        select(current, 1, "open-second")
        reloaded = await reopen(reloaded, "generator-second-open.py", deepcopy(rows.state(current)))
        current = reloaded.nodes["First Binding"]
        current._hmb_reconcile_shot_routing(reloaded.nodes["Publisher"]._hmb_shot_routing_catalog())
        verify_selected(current, 1)
        select(current, 0, "first-again")
        select(current, 1, "second-again")
        select(current, 0, "reset-first")
        new_picker = reloaded.nodes["Saved Picker"]._hmb_picker_publisher_uuid
        before_reset = rows.values_for(current, target)
        current._reset_previous_model_render()
        assert current._hmb_restored_draft_pickers == {draft["draft_job_id"]: new_picker}
        assert rows.values_for(current, target) == before_reset
        print("PASS second Shot open during save, 2-1-2 switch after reload keeps journal, Draft owner and restored Picker")
        print("PASS existing Only + 10s/12s pair; active-run block, post-transfer rollback, exact SDK save/reload and one owner")
    finally:
        workflow_view.close()
        LibraryRegistry.unregister_library("HMB_GP_Production", event_manager=engine.event_manager)


def legacy_workflow_path():
    fixture = ROOT / "reports/finish-look-manager-20261015/preupdate-workflows/hmb_draft_shot_live_test_20261013_v002.py"
    return Path(os.environ.get("HMB_LEGACY_MIGRATION_WORKFLOW", str(fixture)))


async def actual_saved_file_case(engine, directory, *, complete_manual_rebind=False):
    """Replay the untouched user document in an isolated engine from a copy.

    Only the library registration line is replaced: source-under-test classes
    are already registered locally. Every authored value/connection is original.
    """
    engine.event_manager.initialize_queue()
    import _hmb_workflow_migration as migration
    from griptape_nodes.node_library.library_registry import LibraryRegistry
    from griptape_nodes.retained_mode.events.workflow_events import RunWorkflowWithCurrentStateRequest
    # The working document changes as its owner saves the upgraded graph. Use
    # the immutable pre-update capture for this legacy5+5 migration contract.
    source = legacy_workflow_path()
    if not source.is_file():
        print("SKIP real saved document case (host-specific fixture absent)")
        return
    original_bytes = source.read_bytes()
    if "HMB_LEGACY_MIGRATION_WORKFLOW" not in os.environ:
        assert hashlib.sha256(original_bytes).hexdigest() == "1829690768c5b9327c76a6e3261a5b905b3942a97a20622b291f3fe2bcc0bfea", "Immutable legacy5+5 fixture changed"
    tree = ast.parse(original_bytes.decode("utf-8-sig"))
    values = next(ast.literal_eval(node.value) for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "top_level_unique_values_dict" for target in node.targets))
    node_names = {}
    expected = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Attribute) or not isinstance(node.value.value, ast.Await):
            continue
        outer = node.value.value.value
        if not isinstance(outer, ast.Call) or not outer.args or not isinstance(outer.args[0], ast.Call):
            continue
        inner = outer.args[0]
        if ast.unparse(inner.func) != "CreateNodeRequest":
            continue
        arguments = {item.arg: ast.literal_eval(item.value) for item in inner.keywords if isinstance(item.value, ast.Constant)}
        node_names[ast.unparse(node.targets[0])] = (arguments.get("node_name"), arguments.get("node_type"))
    assert sum(kind == "HMBPromptLibrary" for _, kind in node_names.values()) == 5
    assert sum(kind == "HMBAgentLibrary" for _, kind in node_names.values()) == 5
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or ast.unparse(node.func) != "SetParameterValueRequest":
            continue
        keywords = {item.arg: item.value for item in node.keywords}
        if not isinstance(keywords.get("node_name"), ast.Name) or keywords["node_name"].id not in node_names:
            continue
        value = keywords.get("value")
        if not isinstance(value, ast.Call) or not value.args or not isinstance(value.args[0], ast.Subscript):
            continue
        key = ast.literal_eval(value.args[0].slice)
        expected[(node_names[keywords["node_name"].id][0], ast.literal_eval(keywords["parameter_name"]),
            ast.literal_eval(keywords.get("is_output", ast.Constant(False))))] = values[key]
    text = original_bytes.decode("utf-8-sig")
    lines = text.splitlines(keepends=True)
    replaced = 0
    for node in ast.walk(tree):
        if (isinstance(node, ast.Expr) and isinstance(node.value, ast.Await)
                and isinstance(node.value.value, ast.Call) and node.value.value.args
                and isinstance(node.value.value.args[0], ast.Call)
                and ast.unparse(node.value.value.args[0].func) == "RegisterLibraryFromFileRequest"):
            assert node.lineno == node.end_lineno
            lines[node.lineno - 1] = "    pass  # Current HMB source is registered in this isolated SDK fixture.\n"
            replaced += 1
    assert replaced == 1
    controlled = directory / "actual_saved_document.py"
    controlled.write_text("".join(lines), encoding="utf-8")
    library, advanced, images, prompts, agents, generators = register_library(engine)
    try:
        result = await engine.ahandle_request(RunWorkflowWithCurrentStateRequest(file_path=str(controlled), broadcast_result=False))
        assert result.succeeded(), str(result.result_details)
        outcome = None
        for _ in range(100):
            for flow_name in tuple(engine.flow_manager._name_to_parent_name):
                candidate = migration.last_migration_result(engine, flow_name)
                if candidate is not None:
                    outcome = candidate
                    break
            if outcome is not None:
                break
            await asyncio.sleep(0.02)
        if outcome and not outcome["ok"] and outcome.get("backup_path"):
            from griptape_nodes.serialization.values import decode_value
            failed_backup = decode_value(json.loads(Path(outcome["backup_path"]).read_text(encoding="utf-8")))
            diagnostic = {name: {"active": item.get("active_subscription"), "slots": list(item.get("slots", {})),
                "legacy_widget_present": isinstance(item.get("legacy_widget"), dict)}
                for name, item in failed_backup["authoring_exports"].items() if item.get("schema") == "hmb-agent-authoring-export"}
            print("FAILED_SAVED_AGENT_EXPORTS=" + json.dumps(diagnostic, ensure_ascii=False))
        manual_rebound_originals = False
        if outcome and outcome.get("code") == "migration_conflict" and outcome.get("manual_rebind_editors"):
            # Current release requires a human choice for old independent
            # editors. The original real file contains two unbound Agents;
            # silently archiving/deleting them is no longer the approved path.
            # The separate ManualRebindHost covers ten actual UI confirmations,
            # consolidation, native inputs and Generator recovery preservation.
            flow = engine.flow_manager.get_flow_by_name(outcome["flow_name"])
            assert len(flow.nodes) == len(failed_backup["nodes"]) == 17
            assert migration._edge_records(engine, set(flow.nodes)) == failed_backup["edges"]
            assert len(failed_backup["edges"]) == 26
            unbound_names = []
            for name, exported in failed_backup["authoring_exports"].items():
                if exported.get("schema") != "hmb-agent-authoring-export":
                    continue
                raw = expected.get((name, agents._AGENT_WIDGET_PARAMETER, False))
                if isinstance(raw, str):
                    raw = json.loads(raw)
                if isinstance(raw, dict) and not raw.get("shot", {}).get("shot_uuid"):
                    unbound_names.append(name)
                    assert exported.get("legacy_widget") == raw
                    node = flow.nodes[name]
                    assert node._hmb_native_slot_snapshot() == exported["native_slot"]
                    assert getattr(node, "_hmb_manual_rebind", {}).get("required") is True
            assert len(unbound_names) == 2
            assert set(outcome["manual_rebind_editors"]) == set(unbound_names)
            assert source.read_bytes() == original_bytes
            print("PASS original saved Prompt5/Agent5/Gen5 preserved: two independent Agents require explicit rebind before consolidation; backup17/edges26; models/renders0")
            if complete_manual_rebind:
                # This is an explicit fixture user's choice, never a production
                # rule deriving ownership from a node name or display number.
                publisher = next(node for node in flow.nodes.values()
                    if node.metadata.get("node_type") == "HMBImageAssetLibrary")
                catalog = publisher._hmb_shot_routing_catalog()
                targets = sorted(catalog["shots"], key=lambda row: row["number"])[3:5]
                for index, (name, shot) in enumerate(zip(sorted(unbound_names), targets), 1):
                    node = flow.nodes[name]
                    confirmed = node._hmb_apply_manual_rebind({"kind": "manual_rebind",
                        "request_id": f"{index:032x}", "channel_uuid": catalog["channel_uuid"],
                        "shot_uuid": shot["shot_uuid"],
                        "expected_source_digest": node._hmb_manual_rebind["expected_source_digest"]})
                    assert confirmed["ok"] is True
                for _ in range(250):
                    await asyncio.sleep(.02)
                    retried = migration.last_migration_result(engine, flow.name)
                    if retried and retried.get("code") == "consolidated":
                        break
                assert retried and retried.get("ok") is True and retried.get("code") == "consolidated", retried
                assert len(flow.nodes) == 9
                assert len([node for node in flow.nodes.values() if node.metadata.get("node_type") == "HMBPromptLibrary"]) == 1
                assert len([node for node in flow.nodes.values() if node.metadata.get("node_type") == "HMBAgentLibrary"]) == 1
                assert source.read_bytes() == original_bytes
                print("PASS fixture user explicitly reconnected the two original independent Agents; one Prompt/Agent manager, five Generators; no inferred binding or execution")
                manual_rebound_originals = True
                outcome = retried
            else:
                return
        assert outcome and outcome["ok"] and outcome["code"] == "consolidated", outcome
        flow = engine.flow_manager.get_flow_by_name(outcome["flow_name"])
        assert len(flow.nodes) == 9 and len(outcome["removed_nodes"]) == 8, outcome
        from griptape_nodes.serialization.values import decode_value
        backup = decode_value(json.loads(Path(outcome["backup_path"]).read_text(encoding="utf-8")))
        assert len(backup["nodes"]) == 17 and len(backup["edges"]) == 26
        manager = flow.nodes[outcome["survivors"]["agent"]]
        unbound = []
        for name, exported in backup["authoring_exports"].items():
            if exported.get("schema") != "hmb-agent-authoring-export":
                continue
            raw = expected.get((name, agents._AGENT_WIDGET_PARAMETER, False))
            if isinstance(raw, str):
                raw = json.loads(raw)
            if isinstance(raw, dict) and not raw.get("shot", {}).get("shot_uuid"):
                unbound.append(name)
                archive = manager._hmb_agent_migration_archives[name]
                if manual_rebound_originals:
                    assert failed_backup["authoring_exports"][name]["legacy_widget"] == raw
                    assert exported["active_subscription"]["enabled"] is True
                    assert any(item.get("legacy_widget") == raw
                        and item.get("native_slot") == failed_backup["authoring_exports"][name]["native_slot"]
                        for item in archive["source_archives"].values())
                    assert not exported["native_slot"]["outputs"].get("output")
                else:
                    assert exported.get("legacy_widget") == raw, name
                    assert not exported["active_subscription"].get("enabled"), name
                    assert archive["unbound_slots"] and archive["source_digest"] == exported["digest"]
        assert len(unbound) == 2, unbound
        import _hmb_generator_rows as rows
        transferred = outcome.get("generator_rows", {})
        for name, saved in backup["nodes"].items():
            if saved["raw"]["metadata"].get("node_type") == "HMBSeedanceGeneration":
                node = flow.nodes[name]
                actual = migration._raw_node_state(node)
                expected_raw = deepcopy(saved["raw"])
                if name == transferred.get("owner") or name in transferred.get("only_nodes", []):
                    active = name == transferred["owner"]
                    store = actual["parameter_values"].pop(rows.STORE)
                    assert not expected_raw["parameter_values"].pop(rows.STORE, {})
                    if active:
                        assert store["legacy_binding_keys"] == transferred["keys"]
                    else:
                        archive = store["legacy_source"]
                        assert rows.active(node) == rows.ONLY
                        assert archive["values"] == rows.values_for(flow.nodes[transferred["owner"]], archive["identity"])
                        assert not node.get_parameter_value(rows.RECOVERY)["task_id"]
                        assert not node.get_parameter_value("resume_generation_id")
                        assert actual["metadata"].pop(rows.MODE)["mode"] == "only"
                        expected_raw["metadata"].pop(rows.MODE, None)
                        expected_raw["parameter_values"].update(was_successful=False, result_details="")
                        for field in rows.RECORDS:
                            if field in expected_raw["parameter_values"]:
                                assert archive["values"][field] == expected_raw["parameter_values"][field]
                            for raw in (actual, expected_raw):
                                raw["parameter_values"].pop(field, None)
                        for field in rows.RECORDS + rows.RESULTS:
                            for raw in (actual, expected_raw):
                                raw["parameter_output_values"].pop(field, None)
                before_signal = expected_raw["parameter_values"].get("SHOT_ASSET_IN")
                after_signal = actual["parameter_values"].get("SHOT_ASSET_IN")
                if before_signal != after_signal:
                    # A native post-hydration media scan can finish after the
                    # migration backup. This input is a publisher notification,
                    # not authored Generator state. Require the live publisher
                    # signal, and permit only its resolved-media digest to advance.
                    before_token, after_token = json.loads(before_signal), json.loads(after_signal)
                    publisher = next(node for node in flow.nodes.values()
                        if node.metadata.get("node_type") == "HMBImageAssetLibrary")
                    live_token = json.loads(publisher.parameter_output_values["SHOT_ASSET_OUT"])
                    assert after_token == live_token
                    assert {k: v for k, v in before_token.items() if k != "media_sha256"} == {
                        k: v for k, v in after_token.items() if k != "media_sha256"}
                    expected_raw["parameter_values"]["SHOT_ASSET_IN"] = after_signal
                def differences(left, right, path=""):
                    if isinstance(left, str) and isinstance(right, str):
                        try:
                            decoded_left, decoded_right = json.loads(left), json.loads(right)
                            if isinstance(decoded_left, dict) and isinstance(decoded_right, dict):
                                return differences(decoded_left, decoded_right, path + "/json")
                        except (ValueError, TypeError):
                            pass
                    if isinstance(left, dict) and isinstance(right, dict):
                        return [item for key in left.keys() | right.keys()
                            for item in differences(left.get(key), right.get(key), path + "/" + str(key))]
                    return [] if left == right else [(path, repr(left)[:180], repr(right)[:180])]
                assert actual == expected_raw, (name, differences(expected_raw, actual)[:15])
        assert source.read_bytes() == original_bytes
        print("PASS original saved file Prompt5/Agent5/Gen5+Picker+Image -> one Prompt/Agent; legacy unbound4/5 archived without guessed Shot; exact Generator Resume/Draft/results retained")
        # Re-open a real SDK serialization of that now-single graph. The load
        # coordinator must resume the publisher even when no contraction is
        # necessary; a real router ACK proves it is not stranded as pending.
        import _hmb_shot_routing as routing
        from griptape_nodes.retained_mode.events.flow_events import (
            SerializeFlowToCommandsRequest, DeleteFlowRequest, DeserializeFlowFromCommandsRequest)
        for _ in range(100):
            serialization = engine.handle_request(SerializeFlowToCommandsRequest(flow_name=flow.name))
            if serialization.succeeded():
                break
            await asyncio.sleep(.02)
        assert serialization.succeeded(), (str(serialization.result_details),
            [(len(r.load_requests), len(r.snapshot_requests)) for r in advanced._registrations],
            migration.flow_migration_inflight(engine))
        serialized = serialization.serialized_flow_commands
        old_name = flow.name
        await delete_fixture_nodes(engine, flow, tuple(flow.nodes))
        send(engine, DeleteFlowRequest(flow_name=old_name))
        with migration._LOCK:
            migration._RESULTS.get(migration._migration_scope(engine), {}).pop(old_name, None)
        with mock.patch.object(routing, "schedule_post_hydration_reconcile", NATIVE_HYDRATION_SCHEDULER):
            loaded = await engine.ahandle_request(DeserializeFlowFromCommandsRequest(
                serialized_flow_commands=serialized, broadcast_result=False))
            assert loaded.succeeded(), str(loaded.result_details)
            reloaded = engine.flow_manager.get_flow_by_name(loaded.flow_name)
            publisher = next(node for node in reloaded.nodes.values()
                if node.metadata.get("node_type") == "HMBImageAssetLibrary")
            for _ in range(100):
                resumed = migration.last_migration_result(engine, loaded.flow_name)
                if resumed and getattr(publisher, "_hmb_last_reconciled_shot_catalog_identity", ""):
                    break
                await asyncio.sleep(0.02)
            assert resumed and resumed["ok"] and resumed["code"] == "already_single", resumed
            assert not migration.flow_migration_pending(engine, loaded.flow_name)
            assert getattr(publisher, "_hmb_last_reconciled_shot_catalog_identity", ""), (
                getattr(publisher, "_hmb_hydration_adopted", None),
                getattr(publisher, "_hmb_reserved_shot_catalog_identity", None), resumed)
            assert not getattr(publisher, "_hmb_reserved_shot_catalog_identity", "")
            assert len(reloaded.nodes) == 9
        print("PASS saved singleton SDK reload resumes exactly its ImageAsset publisher and completes a real ready ACK after event-loop drain")
    finally:
        LibraryRegistry.unregister_library("HMB_GP_Production", event_manager=engine.event_manager)


def main():
    global NATIVE_HYDRATION_SCHEDULER
    with tempfile.TemporaryDirectory(prefix="hmb-workflow-consolidation-") as directory:
        temporary = Path(directory)
        overrides = {key: str(temporary / leaf) for key, leaf in (("XDG_CONFIG_HOME", "config"),
            ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("LOCALAPPDATA", "local"),
            ("APPDATA", "app"), ("GTN_CONFIG_WORKSPACE_DIRECTORY", "workspace"), ("HMB_IMAGE_PROJECTS_ROOT", "images"))}
        for target in overrides.values():
            Path(target).mkdir(parents=True, exist_ok=True)
        with mock.patch.dict(os.environ, overrides), ExitStack() as stack:
            stack.enter_context(mock.patch.object(socket, "create_connection", no_network))
            try:
                from griptape_nodes.retained_mode.engine import engine_scope
            except ImportError:
                print("HMB_WORKFLOW_CONSOLIDATION_HOST=SKIP (installed SDK required)")
                return
            import _hmb_shot_routing as routing
            NATIVE_HYDRATION_SCHEDULER = routing.schedule_post_hydration_reconcile
            import HMBAgentLibrary as agents
            import HMBSeedanceGeneration as generators
            import HMBImageAssetLibrary as images
            import _hmb_library_bootstrap as bootstrap
            stack.enter_context(mock.patch.object(bootstrap._Registration, "start_web_worker", lambda *a, **k: None))
            for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
                stack.enter_context(mock.patch.object(routing, name, lambda *a, **k: False))
            stack.enter_context(mock.patch.object(images.HMBImageAssetLibrary, "_schedule_catalog_scan", lambda *a, **k: None))
            stack.enter_context(mock.patch.object(agents.HMBAgentLibrary, "process", no_execution))
            stack.enter_context(mock.patch.object(generators.HMBSeedanceGeneration, "_process_generation", no_execution))
            logging.disable(logging.CRITICAL)
            from hmb_host_workflow import run_in_fixture_workflow
            with engine_scope() as engine:
                asyncio.run(run_in_fixture_workflow(engine, "LegacyVideoPair", generator_only_case, temporary))
            with engine_scope() as engine:
                asyncio.run(run_in_fixture_workflow(engine, "CanonicalLegacyFive", canonical_case, temporary))
            with engine_scope() as engine:
                asyncio.run(actual_saved_file_case(engine, temporary))
            assert EXECUTED == [] and NETWORK == []
    print("HMB_WORKFLOW_CONSOLIDATION_HOST=PASS (actual SDK structure; no models/renders/network/user graph changes)")


if __name__ == "__main__":
    main()
