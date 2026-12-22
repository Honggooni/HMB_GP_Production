"""Offline Griptape SDK, one legacy save per HMB node, repeated reopen in the same host."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import HMB_Seedance_Execution_Mode_Host_Regression as host

MARKER = "legacy_presentation_marker"
TEXT = "보존할 기존 지시 {KEEP} 0123"
IDENTITY = {"channel_uuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            "shot_uuid": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"}


def fields(element):
    if element.get("name") and element.get("element_id"):
        yield element
    for child in element.get("children", []):
        yield from fields(child)


async def exercise(engine, phase, out):
    import _hmb_library_bootstrap as boot
    import _hmb_shot_routing as routing
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.managers.library.module_loading import LibraryModuleLoading
    from griptape_nodes.retained_mode.events.context_events import EnsureWorkflowAndFlowRequest, CloseWorkflowRequest
    from griptape_nodes.retained_mode.events.connection_events import CreateConnectionRequest
    from griptape_nodes.retained_mode.events.parameter_events import AlterParameterDetailsRequest
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest, GetAllNodeInfoRequest
    from griptape_nodes.retained_mode.events.workflow_events import (
        RunWorkflowWithCurrentStateRequest, RunWorkflowFromScratchRequest, SaveWorkflowFileFromSerializedFlowRequest,
    )
    engine.event_manager.initialize_queue()
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_bytes())
    migration = boot._migration_module()
    assert len(schema.nodes) == 12
    modules = {}
    with ExitStack() as guards:
        guards.enter_context(mock.patch.object(boot, "_hmb_coordinate_environment_repair", return_value={"status": "test_guard"}))
        guards.enter_context(mock.patch.object(boot, "_hmb_coordinate_native_editor_update", return_value={"status": "test_guard"}))
        guards.enter_context(mock.patch.object(boot._Registration, "start_web_worker", lambda _self: None))
        advanced = boot.HMBProductionLibrary()
        library = LibraryRegistry.generate_new_library(schema, advanced_library=advanced)
        loader = LibraryModuleLoading(engine)
        for definition in schema.nodes:
            def load(definition=definition):
                name = definition.class_name
                if name not in modules:
                    modules[name] = loader.load_module_from_file(ROOT / definition.file_path, schema.name)
                    cls = getattr(modules[name], name)
                    guards.enter_context(mock.patch.object(cls, "process", host.deny, create=True))
                    guards.enter_context(mock.patch.object(cls, "aprocess", host.deny, create=True))
                    if name == "HMBImageAssetLibrary":
                        guards.enter_context(mock.patch.object(cls, "_schedule_catalog_scan", return_value=False))
                return getattr(modules[name], name)
            library.register_lazy_node_type(definition.class_name, definition.metadata, load)
        advanced.before_library_nodes_loaded(schema, library)
        guards.callback(advanced.before_library_unregistered, schema, library)

        def elements(node):
            info = host.send(engine, GetAllNodeInfoRequest(node_name=node.name))
            return {el["name"]: el.get("ui_options") or {} for el in fields(info.root_node_element)}

        async def close(owner):
            with engine.bind_workflow(owner):
                await host.asend(engine, CloseWorkflowRequest(workflow_id=owner.workflow_id))
            assert engine.open_workflows.find(owner.workflow_id) is None

        async def settle(flow):
            for _ in range(150):
                await asyncio.sleep(0.02)
                if not migration.flow_migration_pending(engine, flow.name):
                    return
            raise AssertionError(("migration pending", flow.name))

        def authored(node, kind, write=False):
            if kind == "HMBPromptLibrary":
                t = modules[kind]
                if write:
                    state = node._current_state()
                    state["text"]["PRESERVED_TEXT"] = TEXT
                    node.set_parameter_value(t.WIDGET_PARAMETER_NAME, t._json_dumps(state), initial_setup=True)
                assert node._current_state()["text"]["PRESERVED_TEXT"] == TEXT
            if kind in ("HMBAgentLibrary", "HMBSeedanceGeneration"):
                if write:
                    node.set_parameter_value("prompt", TEXT, initial_setup=True)
                assert node.get_parameter_value("prompt") == TEXT

        for index, definition in enumerate(schema.nodes):
            kind = definition.class_name
            print("BEGIN", kind, flush=True)
            label = "Legacy " + kind
            location = out / (kind + ".py")
            initial = host.send(engine, EnsureWorkflowAndFlowRequest(flow_name=f"Restore{index}"))
            owner = engine.open_workflows.get(initial.workflow_id)
            with engine.bind_workflow(owner):
                created = host.send(engine, CreateNodeRequest(node_type=kind, node_name=label,
                    specific_library_name=schema.name, metadata={}, initial_setup=True, create_error_proxy_on_failure=False))
                original = engine.node_manager.get_node_by_name(created.node_name)
                authored(original, kind, write=True)
                before = elements(original)
                widgets = [name for name, options in before.items() if options.get("widget")]
                assert widgets, (kind, list(before))
                for name in widgets:
                    field = original.get_parameter_by_name(name)
                    saved = dict(field.authored_ui_options())
                    mutated = {**saved, MARKER: True, "hide": True, "disabled": True,
                               "shot_status_revision": 92, "shot_edit_locks": [IDENTITY],
                               "completed_prompt_shots": ["/".join(IDENTITY.values())]}
                    if kind == "HMBPromptLibrary":
                        mutated["height"] = 1888
                    field.ui_options = mutated
                serialized = host.send(engine, SerializeFlowToCommandsRequest(flow_name=initial.flow_name))
                await host.asend(engine, SaveWorkflowFileFromSerializedFlowRequest(
                    serialized_flow_commands=serialized.serialized_flow_commands,
                    file_path=str(location), file_name=location.stem, display_name=label))
            wire = location.read_bytes()
            assert MARKER.encode() in wire, (kind, "missing serialized UI")
            await close(owner)
            previous = original
            for cycle in range(2):
                loaded = await host.asend(engine, RunWorkflowWithCurrentStateRequest(file_path=str(location)))
                assert str(getattr(loaded.status, "name", loaded.status)) == "GOOD", loaded.status
                owner = engine.open_workflows.get(loaded.workflow_id)
                with engine.bind_workflow(owner):
                    restored = engine.node_manager.get_node_by_name(label)
                    flow = engine.context_manager.get_current_flow()
                    await settle(flow)
                    result = migration.last_migration_result(engine, flow.name)
                    assert result and result["ok"], (kind, result)
                    assert restored is not previous and type(restored) is type(original)
                    assert not migration.flow_migration_blocked(engine, flow.name), kind
                    actual = elements(restored)
                    assert set(widgets) <= set(actual)
                    for name in widgets:
                        value = actual[name]
                        assert MARKER not in value, (kind, name, "stale presentation")
                        assert value.get("widget") == before[name]["widget"]
                        assert bool(value.get("hide")) == bool(before[name].get("hide")), (kind, name, "hide")
                        assert bool(value.get("disabled")) == bool(before[name].get("disabled")), (kind, name, "disabled")
                        assert not value.get("shot_edit_locks") and not value.get("completed_prompt_shots")
                        if kind == "HMBPromptLibrary":
                            assert value["height"] == 1888
                    authored(restored, kind)
                    assert not getattr(restored, "_hmb_legacy_notice_added", False), kind
                    if kind == "HMBSeedanceGeneration":
                        # Keep the SDK error and show one visible Korean warning
                        # even when a saved companion node is collapsed.
                        from types import SimpleNamespace
                        from griptape_nodes.exe_types.node_types import ErrorProxyNode
                        proxy = ErrorProxyNode("Retired", "HMBOutputNaming", "HMB_RoutingFix", "unavailable")
                        diagnostic = proxy.failure_reason
                        view = SimpleNamespace(nodes={restored.name: restored, proxy.name: proxy})
                        for _ in range(2):
                            migration.restore_current_flow_ui(view)
                        info = host.send(engine, GetAllNodeInfoRequest(node_name=restored.name))
                        assert sum(el["name"] == "HMB_LEGACY_UI_NOTICE" for el in fields(info.root_node_element)) == 1
                        assert "구형 HMB_RoutingFix 노드 1개" in str(info.root_node_element)
                        assert proxy.failure_reason == diagnostic
                    assert location.read_bytes() == wire
                    previous = restored
                await close(owner)
            print("PASS", kind, *widgets, flush=True)
            host.record(kind, reopen_count=2, widgets=widgets)

        # The next open may be admitted before the previous file's detached
        # completion hook runs. A failed open owns no part of that first tab.
        location = out / "HMBSeedanceGeneration.py"
        with mock.patch.object(migration, "restore_current_flow_ui", wraps=migration.restore_current_flow_ui) as refresh:
            loaded = await host.asend(engine, RunWorkflowWithCurrentStateRequest(file_path=str(location)))
            missing = RunWorkflowWithCurrentStateRequest(file_path=str(out / "missing.py"), broadcast_result=False)
            failed = await engine.ahandle_request(missing)
            assert not failed.succeeded()
            owner = engine.open_workflows.get(loaded.workflow_id)
            with engine.bind_workflow(owner):
                flow = engine.context_manager.get_current_flow()
                await settle(flow)
                assert migration.last_migration_result(engine, flow.name)["ok"]
                assert not routing._flow_migration_is_pending(flow.name)
                authored(engine.node_manager.get_node_by_name("Legacy HMBSeedanceGeneration"), "HMBSeedanceGeneration")
                assert [call.args[0] for call in refresh.call_args_list] == [flow]
            await close(owner)
        print("PASS successful open immediately followed by a missing file", flush=True)

        # Same node names in two open workflows must never leak locks to one
        # another. The connected workflow has a real physical Prompt -> Agent
        # edge. Both files are generated by this private engine only.
        initial = host.send(engine, EnsureWorkflowAndFlowRequest(flow_name="LegacyPair"))
        owner = engine.open_workflows.get(initial.workflow_id)
        pair = out / "paired.py"
        with engine.bind_workflow(owner):
            nodes = {}
            for kind in ("HMBPromptLibrary", "HMBAgentLibrary"):
                created = host.send(engine, CreateNodeRequest(node_type=kind, node_name="Legacy " + kind,
                    specific_library_name=schema.name, metadata={}, initial_setup=True, create_error_proxy_on_failure=False))
                nodes[kind] = engine.node_manager.get_node_by_name(created.node_name)
            prompt, agent = nodes.values()
            authored(prompt, "HMBPromptLibrary", write=True)
            agent.set_parameter_value("additional_context", TEXT, initial_setup=True)
            host.send(engine, CreateConnectionRequest(source_node_name=prompt.name,
                source_parameter_name="PROMPT_OUT", target_node_name=agent.name,
                target_parameter_name="prompt", initial_setup=True))
            expected_edges = migration._edge_records(engine, {prompt.name, agent.name})
            assert len(expected_edges) == 1
            serialized = host.send(engine, SerializeFlowToCommandsRequest(flow_name=initial.flow_name))
            await host.asend(engine, SaveWorkflowFileFromSerializedFlowRequest(
                serialized_flow_commands=serialized.serialized_flow_commands,
                file_path=str(pair), file_name=pair.stem, display_name="LegacyPair"))
        await close(owner)
        wire = pair.read_bytes()
        first = await host.asend(engine, RunWorkflowFromScratchRequest(file_path=str(out / "HMBPromptLibrary.py")))
        sibling = engine.open_workflows.get(first.workflow_id)
        with engine.bind_workflow(sibling):
            await settle(engine.context_manager.get_current_flow())
            kept = engine.node_manager.get_node_by_name(prompt.name)
            routing.set_shot_edit_lock(kept, IDENTITY)
            assert routing.shot_edit_locks(kept) == [IDENTITY]
        for cycle in range(2):
            loaded = await host.asend(engine, RunWorkflowFromScratchRequest(file_path=str(pair)))
            owner = engine.open_workflows.get(loaded.workflow_id)
            assert owner is not sibling
            with engine.bind_workflow(owner):
                flow = engine.context_manager.get_current_flow()
                await settle(flow)
                assert migration.last_migration_result(engine, flow.name)["ok"]
                other = engine.node_manager.get_node_by_name(prompt.name)
                assert other is not kept and not routing.shot_edit_locks(other)
                authored(other, "HMBPromptLibrary")
                assert engine.node_manager.get_node_by_name(agent.name).get_parameter_value("additional_context") == TEXT
                assert expected_edges == migration._edge_records(engine, set(flow.nodes))
                assert not getattr(other, "_hmb_legacy_notice_added", False)
                # Simulate an obsolete removed control, never write the file.
                request = AlterParameterDetailsRequest(node_name=other.name, parameter_name="REMOVED_WIDGET",
                                                       ui_options={"hide": True}, initial_setup=True)
                migration.project_current_parameter_ui(other, request)
                for _ in range(2):
                    migration.restore_current_flow_ui(flow, standalone=True)
                assert other._hmb_legacy_notice_added
                info = host.send(engine, GetAllNodeInfoRequest(node_name=other.name))
                assert sum(el["name"] == "HMB_LEGACY_UI_NOTICE" for el in fields(info.root_node_element)) == 1
                assert "구형 세이브 확인" in str(info.root_node_element)
                authored(other, "HMBPromptLibrary")
                assert expected_edges == migration._edge_records(engine, set(flow.nodes))
                assert pair.read_bytes() == wire
            # Follow the explicit editor close path for a connected view.
            await close(owner)
            with engine.bind_workflow(sibling):
                assert engine.node_manager.get_node_by_name(prompt.name) is kept
                assert routing.shot_edit_locks(kept) == [IDENTITY]
                assert not getattr(kept, "_hmb_legacy_notice_added", False)
        with engine.bind_workflow(sibling):
            routing.set_shot_edit_lock(kept, None)
        await close(sibling)
        print("PASS linked Prompt/Agent, parallel same-name tab, Korean legacy notice", flush=True)

        # Retire one UI declaration in the synthetic save, keeping its real
        # authored value. The host should warn and preserve the rest of the file.
        synthetic = (out / "HMBPromptLibrary.py").read_bytes().splitlines(keepends=True)
        positions = [i for i, line in enumerate(synthetic)
                     if b"AlterParameterDetailsRequest(" in line and b"parameter_name='HMB_UI_STATE'" in line]
        assert len(positions) == 1
        index = positions[0]
        synthetic[index] = synthetic[index].replace(b"parameter_name='HMB_UI_STATE'", b"parameter_name='REMOVED_WIDGET'", 1)
        removed = out / "retired.py"
        removed.write_bytes(b"".join(synthetic))
        loaded = await host.asend(engine, RunWorkflowFromScratchRequest(file_path=str(removed)))
        owner = engine.open_workflows.get(loaded.workflow_id)
        with engine.bind_workflow(owner):
            flow = engine.context_manager.get_current_flow()
            await settle(flow)
            restored = engine.node_manager.get_node_by_name(prompt.name)
            assert getattr(restored, "_hmb_legacy_notice_added", False), "retired control"
            authored(restored, "HMBPromptLibrary")
            assert removed.read_bytes() == b"".join(synthetic)
        await close(owner)
        print("PASS incoming legacy control warning", flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="hmb-ui-restore-") as tmp:
        out = Path(tmp)
        with mock.patch.dict(os.environ, {"TMP": tmp, "TEMP": tmp}):
            host.run_phase("individual", out, exercise_flow=exercise)
        report = json.loads((out / "individual-result.json").read_bytes())
        assert report["passed"] and len(report["cases"]) == 12
        print("PASS 12 independent saves / 24 same-engine reopen cycles; no render or network")


if __name__ == "__main__":
    main()
