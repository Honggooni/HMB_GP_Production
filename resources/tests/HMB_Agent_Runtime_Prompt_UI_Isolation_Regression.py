from __future__ import annotations

from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
import sys
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STANDARD_ROOT = (
    Path.home()
    / "Documents"
    / "GriptapeNodes"
    / "libraries"
    / "griptape-nodes-library-standard"
)
if (DEFAULT_STANDARD_ROOT / "griptape_nodes_library" / "agents" / "agent.py").is_file():
    os.environ.setdefault(
        "HMB_GRIPTAPE_STANDARD_LIBRARY_PATH",
        str(DEFAULT_STANDARD_ROOT),
    )
SPEC = importlib.util.spec_from_file_location(
    "_hmb_agent_runtime_prompt_ui_isolation_regression",
    ROOT / "HMBAgentLibrary.py",
)
assert SPEC is not None and SPEC.loader is not None
agent = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = agent
SPEC.loader.exec_module(agent)


@contextmanager
def _native_parent_fixture():
    if agent._BuiltinAgent is not None:
        yield
        return

    # Public CI uses the import-only DataNode fallback, not the installed
    # Standard Agent. Supply its native parameter store and prompt converter;
    # all HMB getter/setter, private-echo, and publication guards stay real.
    def get_native_value(self, name):
        if name in self.parameter_values:
            return self.parameter_values[name]
        parameter = self.parameters.get(name)
        return getattr(parameter, "default_value", None)

    def set_native_value(self, name, value, *, initial_setup=False, **_kwargs):
        parameter = self.parameters[name]
        candidate = value.strip() if name == "prompt" and isinstance(value, str) else value
        final = candidate if initial_setup else self.before_value_set(parameter, candidate)
        self.parameter_values[name] = final

    with patch.object(agent._BaseAgent, "get_parameter_value", get_native_value), patch.object(
        agent._BaseAgent, "set_parameter_value", set_native_value
    ):
        yield


def _run_regression():
    assert agent._agent_widget_value(execution_phase="authorizing")[
        "execution_phase"
    ] == "authorizing"
    assert agent._agent_widget_value(execution_phase="private-policy-text")[
        "execution_phase"
    ] == ""


    if agent._BuiltinAgent is None:
        # Public CI intentionally has no Standard Library checkout. Build the same
        # minimal DataNode surface used by the production-independent UI guard.
        node = object.__new__(agent.HMBAgentLibrary)
        agent.DataNode.__init__(node, name="agent_runtime_prompt_ui_isolation")
        node.parameter_values = {}
        node.add_parameter(
            agent.Parameter(
                name=agent._AGENT_PROMPT_INPUT_PARAMETER,
                type="str",
                default_value="Manual Only prompt",
            )
        )
        node._ensure_hmb_shot_prompt_input()
    else:
        node = agent.HMBAgentLibrary(name="agent_runtime_prompt_ui_isolation")
        node.set_parameter_value(
            agent._AGENT_PROMPT_INPUT_PARAMETER,
            "Manual Only prompt",
        )
    node._hmb_node_deleted = False
    # This test targets the retained native execution surface (also reused by
    # _HMBAgentShotExecution), not manager readiness or its Prompt-owner lookup.
    node._hmb_shot_manager_mode = False
    node._hmb_rules_active = False
    node._hmb_capture_publications = False
    node._hmb_native_prompt_read_active = False
    node._hmb_prompt_preview_syncing = False
    node._hmb_prompt_preview_active = False
    node._hmb_prompt_preview_value = ""
    node._hmb_prompt_before_preview = "Manual Only prompt"

    visible = "HMB_GP_Production\n\nIMAGE SOURCE:\n@image1 = Jett_02\n"
    visible_editor = visible.rstrip()
    # The private Prompt payload is deliberately opaque here. UI isolation must be
    # based on exact active bytes, not recognizable headers or content markers.
    machine = "PRIVATE RUNTIME PROMPT\n비공개 실행문 🎬\nopaque authenticated bytes\n"
    node.set_parameter_value(agent._AGENT_SHOT_PROMPT_INPUT_PARAMETER, visible)
    node._hmb_shot_channel_subscription = lambda: {"enabled": True}
    node._refresh_routed_prompt_preview()
    assert node._native_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER) == visible_editor

    # Simulate a host graph/UI refresh reading the protected value during an Agent
    # run and echoing it back through either setter path. The public prompt must
    # remain the concise Prompt document.
    node._hmb_rules_active = True
    node._hmb_runtime_prompt = machine
    assert node.get_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER) == visible_editor
    node._hmb_native_prompt_read_active = True
    assert node.get_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER) == machine
    node._hmb_native_prompt_read_active = False
    node.set_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER, machine)
    assert node._native_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER) == visible_editor
    prompt_parameter = agent._parameter_by_name(node, agent._AGENT_PROMPT_INPUT_PARAMETER)
    assert node.before_value_set(prompt_parameter, machine) == visible

    # The narrow guard must still deliver the exact runtime envelope to the native
    # Agent while advancing its generator, then close again before host/UI work.
    observed_native_prompts: list[str] = []
    original_base_process = getattr(agent._BaseAgent, "process", None)


    def fake_native_process(self):
        observed_native_prompts.append(str(self.get_parameter_value("prompt") or ""))
        yield lambda: "native-step"


    agent._BaseAgent.process = fake_native_process
    try:
        node._hmb_native_calls_this_process = 0
        node._hmb_lifecycle_generation = 1
        node._hmb_lifecycle_is_live = lambda _generation: True
        node._hmb_publication_buffer = {"output": "", "logs": ""}
        node._hmb_scheduler_step_failed = False
        node.parameter_output_values = {"output": "", "logs": ""}
        native_wrapper = node._run_native_agent_once(1)
        protected_step = next(native_wrapper)
        assert callable(protected_step)
        assert observed_native_prompts == [machine]
        assert node._hmb_native_prompt_read_active is False
        assert node.get_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER) == visible_editor
        native_wrapper.close()
    finally:
        if original_base_process is None:
            delattr(agent._BaseAgent, "process")
        else:
            agent._BaseAgent.process = original_base_process

    # An active private prompt is recognized only by exact runtime bytes, never by
    # content markers. A near miss must remain ordinary user-authored text.
    # Simulate a retained-mode hydration write that has already bypassed callback
    # normalization by placing the raw value in the native parameter store.
    node.parameter_values[agent._AGENT_PROMPT_INPUT_PARAMETER] = machine
    stored_after_direct_base_set = node._native_parameter_value(
        agent._AGENT_PROMPT_INPUT_PARAMETER
    )
    assert node._matches_active_private_runtime_prompt(stored_after_direct_base_set)
    assert not node._matches_active_private_runtime_prompt(machine + "\n")
    assert not hasattr(agent, "_is_private_hmb_runtime_prompt")
    if node._matches_active_private_runtime_prompt(stored_after_direct_base_set):
        node._set_native_prompt_preview(visible, enabled=True)
    assert node._native_parameter_value(agent._AGENT_PROMPT_INPUT_PARAMETER) == visible_editor
    assert machine not in node._hmb_prompt_before_preview

    node._clear_hmb_runtime_policy()
    assert node._hmb_native_prompt_read_active is False
    assert node._hmb_runtime_prompt == ""

    print(
        "HMB Agent runtime prompt UI isolation regression: PASS "
        "(Picker-triggered host echo blocked, public preview restored, native read scoped)"
    )


with _native_parent_fixture():
    _run_regression()
