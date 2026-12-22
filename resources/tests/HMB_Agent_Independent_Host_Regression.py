"""Exercise HMB's own Agent type and wire with Standard absent, without a provider request."""
import asyncio
from contextlib import ExitStack
import importlib.abc
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
from unittest.mock import patch

ROOT = Path(os.environ.get("HMB_MODE_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(Path(__file__).resolve().parent))
from HMB_Seedance_Standalone_Host_Regression import offline, UNEXPECTED_ACCESS


class AbsentStandard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname.split(".", 1)[0] == "griptape_nodes_library":
            raise AssertionError("HMB Agent tried to import Standard: " + fullname)
        return None


def expect_rejected(agent, name, version):
    try:
        agent.check_tool_dependency(name, name)
    except RuntimeError as error:
        assert f"{name} {version}" in str(error)
    else:
        raise AssertionError(f"An unprepared or incompatible {name} was accepted")


def check_tool_paths(work):
    """Check import selection without executing untrusted or synthetic packages."""
    import _hmb_native_agent as agent

    root = work / "fixture-library"
    edit = root / ".venv/Lib/site-packages"
    primary = root / ".hmb-agent-deps"
    receipt = root / ".hmb-install-receipt.json"
    name, version = "dateparser", "1.4.1"

    def fixture(site, pin):
        package = site / name
        package.mkdir(parents=True, exist_ok=True)
        (package / "__init__.py").write_text("raise AssertionError('unexpected import')", encoding="utf-8")
        info = site / f"{name}-{pin}.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Name: {name}\nVersion: {pin}\n", encoding="utf-8")

    fixture(edit, version)
    (root / ".venv/pyvenv.cfg").write_text("include-system-site-packages = false\n", encoding="utf-8")
    with (
        patch.object(agent, "_root", root),
        patch.object(agent, "_local_dependencies", primary),
        patch.object(sys, "path", [str(edit)]),
        patch.dict(sys.modules),
    ):
        sys.modules.pop(name, None)
        expect_rejected(agent, name, version)  # a developer checkout
        for status in ("pending", "ready"):
            receipt.write_text(json.dumps({"schema": "hmb-install-receipt", "version": 1,
                                           "edit_environment": {"status": status}}), encoding="utf-8")
            if status == "pending":
                expect_rejected(agent, name, version)
        with patch.object(sys, "path", []):
            expect_rejected(agent, name, version)  # provisioned but not activated
        agent.check_tool_dependency(name, name)
        other = work / "other/.venv/Lib/site-packages"
        fixture(other, version)
        with patch.object(sys, "path", [str(other), str(edit)]):
            expect_rejected(agent, name, version)  # shadowed by an identical pin
        fixture(primary, version)
        expect_rejected(agent, name, version)  # no fallback around a primary copy
        sys.path.insert(0, str(primary))
        agent.check_tool_dependency(name, name)
        # Reproduce two writes in the same filesystem clock tick so the
        # distribution lookup still has a cached, single-version directory.
        stamp = primary.stat().st_mtime_ns
        fixture(primary, "0.0.0")
        os.utime(primary, ns=(stamp, stamp))
        expect_rejected(agent, name, version)  # duplicate distributions
        assert name not in sys.modules and sys.path == [str(primary), str(edit)]


def check_prepared_tools(work):
    from datetime import datetime
    import _hmb_native_agent as agent
    from _hmb_native_agent.llm.tools import _date_time, _calculator

    primary = ROOT / ".hmb-agent-deps"
    edit = ROOT / ".venv/Lib/site-packages"
    expected = primary if primary.is_dir() else edit
    with patch.object(sys, "path", list(sys.path)):
        # This isolated test registers the class directly, skipping the SDK's
        # edit-environment registration. Simulate that step only for this check.
        if expected == edit and str(edit) not in sys.path:
            sys.path.insert(0, str(edit))
        previous = list(sys.path)
        for name, version in (("dateparser", "1.4.1"), ("asteval", "1.0.9")):
            agent.check_tool_dependency(name, name)
            module = importlib.import_module(name)
            assert Path(module.__file__).resolve() == expected / name / "__init__.py"
            assert module.__version__ == version
            agent.check_tool_dependency(name, name)
            external = ModuleType(name)
            external.__file__ = str(work / ".venv/Lib/site-packages" / name / "__init__.py")
            external.__version__ = version
            with patch.dict(sys.modules, {name: external}):
                expect_rejected(agent, name, version)
                assert sys.modules[name] is external
            with patch.object(module, "__version__", "0.0.0"):
                expect_rejected(agent, name, version)
            with patch.object(module, "__path__", [str(work / name)]):
                expect_rejected(agent, name, version)
        assert datetime.fromisoformat(_date_time().tools["get_relative_datetime"].function("tomorrow"))
        with patch.dict(sys.modules, {"dateparser": ModuleType("dateparser")}):
            expect_rejected(agent, "dateparser", "1.4.1")
            assert str(_calculator().tools["calculate"].function("6 * 7")) == "42"
        assert sys.path == previous


async def exercise(engine, work):
    from griptape_nodes.node_library.library_registry import LibraryRegistry, LibrarySchema
    from griptape_nodes.retained_mode.events import context_events
    from griptape_nodes.retained_mode.events.flow_events import SerializeFlowToCommandsRequest
    from griptape_nodes.retained_mode.events.node_events import CreateNodeRequest
    from griptape_nodes.retained_mode.events.object_events import ClearAllObjectStateRequest
    from griptape_nodes.retained_mode.events.workflow_events import RunWorkflowFromScratchRequest, SaveWorkflowFileFromSerializedFlowRequest
    from griptape_nodes.utils.version_utils import engine_package_versions
    from packaging.requirements import Requirement
    import HMBAgentLibrary as hmb
    from _hmb_native_agent.agents.agent import Agent
    from _hmb_native_agent.llm.agent_state import AgentState
    from _hmb_native_agent.llm.model_config import cloud_model_config
    from _hmb_agent_media import _uses_native_user_content

    assert hmb.HMBAgentLibrary.__mro__[1] is Agent
    assert Path(sys.modules[Agent.__module__].__file__).resolve().is_relative_to(ROOT / "_hmb_native_agent")
    state = AgentState(model=cloud_model_config("test-model"))
    assert _uses_native_user_content(state) and AgentState.from_wire(json.dumps(state.to_wire())).to_wire() == state.to_wire()
    schema = LibrarySchema.model_validate_json((ROOT / "griptape-nodes-library.json").read_bytes())
    dependencies = {
        req.name: req for req in map(Requirement, schema.metadata.dependencies.pip_dependencies)
    }
    stock = engine_package_versions()
    assert stock["httpx"] in dependencies["httpx"].specifier
    assert {"pydantic-ai-slim", "pydantic-graph"}.isdisjoint(dependencies)
    assert {"anthropic", "boto3", "cohere"}.issubset(dependencies)
    assert str(dependencies["dateparser"].specifier) == "==1.4.1"
    assert str(dependencies["asteval"].specifier) == "==1.0.9"
    for name in ("pydantic-ai-slim", "pydantic-graph"):
        assert importlib.metadata.version(name) == stock[name], name
    entry = next(node for node in schema.nodes if node.class_name == "HMBAgentLibrary")
    library = LibraryRegistry.generate_new_library(schema)
    library.register_lazy_node_type(entry.class_name, entry.metadata, lambda: hmb.HMBAgentLibrary)
    engine.event_manager.initialize_queue()
    async def send(request):
        request.broadcast_result = False
        result = await engine.ahandle_request(request)
        assert result.succeeded(), result.result_details
        return result

    with ExitStack() as view:
        async def open_view(request):
            view.close()
            result = await send(request)
            if hasattr(engine, "bind_workflow"):
                view.enter_context(engine.bind_workflow(engine.open_workflows.get(result.workflow_id)))
            return result
        opened = await open_view(context_events.EnsureWorkflowAndFlowRequest(flow_name="HMB Independent Agent"))
        name = "Saved Agent"
        await send(CreateNodeRequest(node_type=entry.class_name, specific_library_name=schema.name, node_name=name))
        original = engine.node_manager.get_node_by_name(name)
        original.set_parameter_value("prompt", "보존할 Agent 입력")
        original._set_visible_output("보존할 이전 결과")
        original._hmb_capture_active_slot()
        options = {key: original.get_parameter_value(key) for key in ("model", "model_provider", "prompt")}
        serialized = await send(SerializeFlowToCommandsRequest(flow_name=engine.context_manager.get_current_flow().name))
        saved = work / "agent.py"
        await send(SaveWorkflowFileFromSerializedFlowRequest(serialized_flow_commands=serialized.serialized_flow_commands,
            file_path=str(saved), file_name=saved.stem, display_name=name))
        if hasattr(context_events, "CloseWorkflowRequest"):
            await send(context_events.CloseWorkflowRequest(workflow_id=opened.workflow_id))
        else:
            await send(ClearAllObjectStateRequest(i_know_what_im_doing=True))
        await open_view(RunWorkflowFromScratchRequest(file_path=str(saved)))
        restored = engine.node_manager.get_node_by_name(name)
        assert type(restored) is hmb.HMBAgentLibrary and restored is not original
        assert {key: restored.get_parameter_value(key) for key in options} == options
        with patch.object(restored, "_run_native_agent_once") as native_run:
            await restored.aprocess()
            await restored.aprocess()
        native_run.assert_not_called()
        assert restored._hmb_execution_result["status"] == "failed"
        assert restored._hmb_execution_result["code"] == "SOURCE_UNAVAILABLE"
        assert restored.parameter_output_values["output"] == ""
        restored._hmb_capture_active_slot()
        assert restored._hmb_shot_slots["__hmb_only__"]["outputs"]["output"] == "보존할 이전 결과"
        assert {key: restored.get_parameter_value(key) for key in options} == options
        if "--require-tools" in sys.argv:
            check_prepared_tools(work)
    print("HMB_PINNED_AGENT=PASS saved authoring preserved; unbound execution blocked before inference; Standard absent")


def main():
    sys.meta_path.insert(0, AbsentStandard())
    sys.addaudithook(offline)
    with tempfile.TemporaryDirectory(prefix="hmb-agent-independent-") as temp, ExitStack() as env:
        work = Path(temp)
        paths = {key: str(work/key) for key in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
            "XDG_STATE_HOME", "GTN_ENGINE_CONFIG_DIR", "GTN_ENGINE_DATA_DIR", "GTN_ENGINE_STATE_DIR", "GTN_CONFIG_WORKSPACE_DIRECTORY")}
        for value in paths.values(): Path(value).mkdir()
        env.enter_context(patch.dict(os.environ, paths | {"HMB_GRIPTAPE_STANDARD_LIBRARY_PATH": str(work / "absent")}))
        check_tool_paths(work)
        from griptape_nodes.retained_mode.engine import engine_scope
        from griptape_nodes.common.log_capture import configure_diagnostic_logging
        try:
            with engine_scope() as engine:
                asyncio.run(exercise(engine, work))
        finally:
            configure_diagnostic_logging(log_to_file=False,buffer_lines=0)
    assert not UNEXPECTED_ACCESS and not any(name.startswith("griptape_nodes_library") for name in sys.modules)


if __name__ == "__main__":
    main()
