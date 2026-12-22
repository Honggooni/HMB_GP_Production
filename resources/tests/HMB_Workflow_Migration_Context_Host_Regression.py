"""Actual SDK migration: empty/nested caller context and rollback stay isolated."""
from __future__ import annotations
import asyncio
from contextlib import ExitStack, nullcontext
import importlib.util
import inspect
import json
import logging
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]
spec = importlib.util.spec_from_file_location("migration_context_fixture",
    ROOT / "resources/tests/HMB_Workflow_Consolidation_Host_Regression.py")
base = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = base
spec.loader.exec_module(base)

def context_identity(manager):
    if not hasattr(manager, "_workflow_stack"):
        if not manager.has_current_workflow():
            return ()
        return ((manager.get_current_workflow_id(), manager.get_current_workflow_name(),
            id(manager.get_current_flow()) if manager.has_current_flow() else None,
            id(manager.get_current_node()) if manager.has_current_node() else None,
            id(manager.get_current_element()) if hasattr(manager, "element") and manager.has_current_element() else None),)
    return tuple((id(workflow), workflow._name,
        tuple((id(flow), id(flow._flow), tuple((id(node), id(node.node),
            tuple(id(element) for element in node._element_stack))
            for node in flow._node_stack)) for flow in workflow._flow_stack))
        for workflow in manager._workflow_stack)

async def exercise(engine, directory):
    import _hmb_workflow_migration as migration
    from griptape_nodes.retained_mode.events.flow_events import CreateFlowRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    original = migration.migrate_flow
    original_structure = migration._structural_request
    calls, structures, observer_samples = [], [], []
    caller = {}
    # New SDKs bind a workflow, flow and node without a separate element scope.
    has_element = hasattr(engine.context_manager, "element")
    nested_mode = "nested_other_flow_node_element" if has_element else "nested_other_flow_node"

    def assert_nested_caller(manager):
        assert manager.get_current_flow() is caller["flow"]
        assert manager.get_current_node() is caller["node"]
        assert manager.get_current_node().get_parameter_by_name("prompt") is caller["element"]
        if has_element:
            assert manager.get_current_element() is caller["element"]

    def observed_structure(host, flow, request, expected, *, broadcast_result=True):
        before = context_identity(host.context_manager)
        result = original_structure(host, flow, request, expected, broadcast_result=broadcast_result)
        assert not inspect.isawaitable(result)
        assert request.broadcast_result is broadcast_result
        assert context_identity(host.context_manager) == before
        structures.append(type(request).__name__)
        return result

    async def isolated_call(host, flow_name, **kwargs):
        manager = host.context_manager
        if not caller:
            created = base.send(host, CreateFlowRequest(flow_name="MigrationContextCaller",
                parent_flow_name=None, set_as_new_context=False))
            caller["flow"] = host.flow_manager.get_flow_by_name(created.flow_name)
            made = base.send(host, CreateNodeRequest(node_type="HMBAgentLibrary",
                specific_library_name="HMB_GP_Production", node_name="Migration context sentinel",
                override_parent_flow_name=created.flow_name, set_as_new_context=False))
            caller["node"] = host.node_manager.get_node_by_name(made.node_name)
            caller["element"] = caller["node"].get_parameter_by_name("prompt")
            assert caller["element"] is not None
        before = context_identity(manager)
        mode = ("empty_flow" if hasattr(manager, "_workflow_stack") else "native_current_flow") if len(calls) % 2 == 0 else nested_mode
        record = {"mode": mode}
        async def run_current_context():
            expected = context_identity(manager)
            done = False
            async def observer():
                while not done:
                    assert context_identity(manager) == expected, "Migration leaked a target context across a task boundary"
                    observer_samples.append(1)
                    await asyncio.sleep(0)
            task = asyncio.create_task(observer())
            await asyncio.sleep(0)
            try:
                result = await original(host, flow_name, **kwargs)
                record.update(code=result["code"], ok=result["ok"], rollback=result.get("rollback"))
                return result
            except asyncio.CancelledError:
                record.update(code="migration_cancelled", ok=False, rollback=migration.last_migration_result(host, flow_name)["rollback"])
                raise
            finally:
                done = True
                await task
                assert context_identity(manager) == expected
                calls.append(record)
        # This official nested Workflow scope has no Flow or Node, while the
        # real caller's entire Workflow/Flow/Node/element stack stays below it.
        if mode == "native_current_flow":
            assert manager.has_current_flow()
            return await run_current_context()
        scope = manager.workflow(manager.get_current_workflow_name()) if hasattr(manager, "_workflow_stack") else nullcontext()
        with scope:
            if mode == "empty_flow":
                assert not manager.has_current_flow() and not manager.has_current_node()
                try:
                    return await run_current_context()
                finally:
                    assert not manager.has_current_flow() and not manager.has_current_node()
                    assert manager.get_current_workflow_name() == before[-1][1]
                    # Workflow scope itself restores the original stack below.
            else:
                with manager.flow(flow=caller["flow"]), manager.node(node=caller["node"]), ExitStack() as nested:
                    if has_element:
                        nested.enter_context(manager.element(caller["element"]))
                    assert_nested_caller(manager)
                    try:
                        return await run_current_context()
                    finally:
                        assert_nested_caller(manager)

    # Outer wrapper checks after the temporary Workflow itself has popped.
    async def checked_call(host, flow_name, **kwargs):
        before = context_identity(host.context_manager)
        try:
            return await isolated_call(host, flow_name, **kwargs)
        finally:
            assert context_identity(host.context_manager) == before

    with mock.patch.object(migration, "migrate_flow", checked_call), \
            mock.patch.object(migration, "_structural_request", observed_structure):
        await base.canonical_case(engine, directory)
    assert observer_samples and len(calls) >= 8
    expected_base_mode = "empty_flow" if hasattr(engine.context_manager, "_workflow_stack") else "native_current_flow"
    assert {row["mode"] for row in calls} == {expected_base_mode, nested_mode}
    assert sum(row.get("rollback") == "verified" for row in calls) >= 3
    assert {"SerializeFlowToCommandsRequest", "SerializeNodeToCommandsRequest", "DeleteNodeRequest",
        "DeserializeNodeFromCommandsRequest", "SetParameterValueRequest"}.issubset(structures)
    print("MIGRATION_CONTEXT_EVIDENCE " + json.dumps({"calls": calls,
        "synchronous_structural_requests": len(structures), "observer_samples": len(observer_samples),
        "context_leaks": 0, "executed_nodes": len(base.EXECUTED), "network_attempts": len(base.NETWORK)}))

def main():
    from griptape_nodes.retained_mode.engine import engine_scope
    import _hmb_shot_routing as routing
    import _hmb_library_bootstrap as bootstrap
    import HMBAgentLibrary as agents
    import HMBSeedanceGeneration as generators
    import HMBImageAssetLibrary as images
    with tempfile.TemporaryDirectory(prefix="hmb-migration-context-") as directory:
        temporary = Path(directory)
        overrides = {key: str(temporary / leaf) for key, leaf in (("XDG_CONFIG_HOME", "config"),
            ("XDG_DATA_HOME", "data"), ("XDG_CACHE_HOME", "cache"), ("LOCALAPPDATA", "local"),
            ("APPDATA", "app"), ("GTN_CONFIG_WORKSPACE_DIRECTORY", "workspace"), ("HMB_IMAGE_PROJECTS_ROOT", "images"))}
        for target in overrides.values():
            Path(target).mkdir(parents=True, exist_ok=True)
        with mock.patch.dict(os.environ, overrides), ExitStack() as stack:
            stack.enter_context(mock.patch.object(socket, "create_connection", base.no_network))
            base.NATIVE_HYDRATION_SCHEDULER = routing.schedule_post_hydration_reconcile
            stack.enter_context(mock.patch.object(bootstrap._Registration, "start_web_worker", lambda *a, **k: None))
            for name in ("schedule_post_registration_reconcile", "schedule_post_hydration_reconcile"):
                stack.enter_context(mock.patch.object(routing, name, lambda *a, **k: False))
            stack.enter_context(mock.patch.object(images.HMBImageAssetLibrary, "_schedule_catalog_scan", lambda *a, **k: None))
            stack.enter_context(mock.patch.object(agents.HMBAgentLibrary, "process", base.no_execution))
            stack.enter_context(mock.patch.object(generators.HMBSeedanceGeneration, "_process_generation", base.no_execution))
            logging.disable(logging.CRITICAL)
            from hmb_host_workflow import run_in_fixture_workflow
            with engine_scope() as engine:
                asyncio.run(run_in_fixture_workflow(engine, "CanonicalLegacyFive", exercise, temporary))
            assert not base.NETWORK and not base.EXECUTED
    print("HMB_WORKFLOW_MIGRATION_CONTEXT_HOST=PASS (actual SDK; no provider or live graph calls)")

if __name__ == "__main__":
    main()
