from __future__ import annotations

import inspect
import hashlib
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STANDARD_ROOT = (
    Path.home()
    / "Documents"
    / "GriptapeNodes"
    / "libraries"
    / "griptape-nodes-library-standard"
)
STANDARD_ROOT = Path(
    os.environ.get("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH", DEFAULT_STANDARD_ROOT)
)

os.environ["HMB_GRIPTAPE_STANDARD_LIBRARY_PATH"] = str(STANDARD_ROOT)
sys.path.insert(0, str(ROOT))

import HMBAgentLibrary as module  # noqa: E402
import HMBPromptLibrary as prompt_module  # noqa: E402
from _hmb_bundled_policy_session import install_bundled_policy_session  # noqa: E402
from _hmb_agent_route_fixture import attach_prompt_shot  # noqa: E402


# A source checkout can exist without the Standard Library's import-time
# dependencies being available to this regression interpreter.  Exercise the
# real boundary only when production resolved the actual Standard Agent class;
# the stub boundary remains covered by the other Agent regressions.
if module._BuiltinAgent is None:
    print("HMB_REAL_STANDARD_AGENT_BOUNDARY=SKIP (standard Agent not importable)")
    raise SystemExit(0)


node = module.HMBAgentLibrary(name="hmb_real_standard_boundary")
assert node._hmb_rules_active is False
assert node._hmb_capture_publications is False

base_agent = module.HMBAgentLibrary.__mro__[1]
original_process = base_agent.process


def fake_native_process(self):
    self.append_value_to_parameter("logs", "started")

    def native_scheduler_step():
        self.append_value_to_parameter("output", "PRIVATE_STREAM_FRAGMENT")
        self.append_value_to_parameter("logs", "PRIVATE_TRACE_FRAGMENT")
        return {"scheduler": "result"}

    scheduler_result = yield native_scheduler_step
    assert scheduler_result == {"scheduler": "result"}
    self.set_parameter_value("output", "FINAL_SAFE_OUTPUT")
    return "native-return"


try:
    base_agent.process = fake_native_process
    node._hmb_rules_active = True
    generator = node._run_native_agent_once()
    protected_step = next(generator)
    assert callable(protected_step)
    scheduler_result = protected_step()
    assert "PRIVATE_STREAM_FRAGMENT" not in str(node.parameter_output_values)
    try:
        generator.send(scheduler_result)
    except StopIteration as stop:
        assert stop.value == "native-return"
    else:
        raise AssertionError("protected native generator did not complete")
    assert node.parameter_output_values["output"] == "FINAL_SAFE_OUTPUT"
    assert "PRIVATE_STREAM_FRAGMENT" not in node.parameter_output_values["output"]

    def failing_native_process(self):
        def failing_scheduler_step():
            raise RuntimeError("PRIVATE_PROVIDER_FAILURE_DETAIL")

        yield failing_scheduler_step

    base_agent.process = failing_native_process
    failed = module.HMBAgentLibrary(name="hmb_real_standard_failure_boundary")
    failed._hmb_rules_active = True
    generator = failed._run_native_agent_once()
    protected_step = next(generator)
    assert protected_step() is None
    try:
        generator.send(None)
    except RuntimeError as exc:
        assert "PRIVATE_PROVIDER_FAILURE_DETAIL" not in str(exc)
    else:
        raise AssertionError("protected scheduler failure did not fail closed")
finally:
    base_agent.process = original_process


# Keep the installed Standard Agent's real process implementation in place and
# replace only its billable scheduler step. This proves that the native Agent
# object receives exactly the two sealed 4-rule sets and that the callable-yield
# contract remains intact through final publication and cleanup.
install_bundled_policy_session(module._hmb)
standard_module = inspect.getmodule(base_agent)
assert standard_module is not None
original_resolve_cloud_api_key = standard_module.resolve_cloud_api_key
original_require_model_invocation_sync = standard_module.require_model_invocation_sync
current_native = hasattr(standard_module, "AgentState")
original_try_throw_error = getattr(standard_module, "try_throw_error", None)
original_native_process_step = base_agent._process
original_prompt_connection = module._is_direct_hmb_prompt_library_connection

canonical_state = prompt_module._default_widget_state()
visible_prompt = prompt_module._build_prompt_package(canonical_state)
machine_prompt = prompt_module._build_data_only_prompt_package(canonical_state)


class PairedPromptSource:
    @staticmethod
    def _hmb_agent_prompt_snapshot(prompt_value):
        assert str(prompt_value) == visible_prompt
        return {
            "schema": module._PAIRED_PROMPT_SNAPSHOT_SCHEMA,
            "version": module._PAIRED_PROMPT_SNAPSHOT_VERSION,
            "generation": 1,
            "visible_sha256": hashlib.sha256(
                visible_prompt.encode("utf-8")
            ).hexdigest(),
            "machine_sha256": hashlib.sha256(
                machine_prompt.encode("utf-8")
            ).hexdigest(),
            "machine_prompt": machine_prompt,
        }

real_node = module.HMBAgentLibrary(name="hmb_real_standard_4x4_boundary")
attach_prompt_shot(real_node, PairedPromptSource())
# The fixture represents one already selected snapshot. Without a retained
# shot catalog a widget phase write tries to switch back to the empty editor
# slot, which would discard the caller-owned inputs before the native step.
real_node._set_agent_execution_phase = lambda _phase: None


def fixture_prompt_connection(node, **kwargs):
    # Editor and execution must see the same exact source in this headless flow.
    if node is real_node:
        return real_node._has_canonical_hmb_prompt_connection()
    return original_prompt_connection(node, **kwargs)
real_node._model_access.raise_if_denied = lambda *args, **kwargs: None
if current_native:
    real_node._model_access.raise_if_selection_denied = lambda: None
# Production Shot routing executes from the hidden, router-owned Prompt input.
# Keep the private machine envelope out of the native public Prompt editor and
# seed only that authoritative input so this fixture matches current topology.
real_node.set_parameter_value(
    module._AGENT_SHOT_PROMPT_INPUT_PARAMETER,
    visible_prompt,
)
stored_visible_prompt = getattr(
    real_node.get_parameter_value(module._AGENT_SHOT_PROMPT_INPUT_PARAMETER),
    "value",
    None,
)
if stored_visible_prompt is None:
    stored_visible_prompt = real_node.get_parameter_value(
        module._AGENT_SHOT_PROMPT_INPUT_PARAMETER
    )
stored_visible_prompt = str(stored_visible_prompt)
assert stored_visible_prompt == visible_prompt
assert real_node._has_canonical_hmb_prompt_connection()
assert module._paired_machine_prompt(real_node, stored_visible_prompt) == machine_prompt
real_node.set_parameter_value("additional_context", "CALLER_CONTEXT_MUST_RUN")
caller_ruleset_parameter = module.Parameter(
    name="Behavior_1",
    type="str",
    default_value="CALLER_RULE_MUST_RUN",
)
real_node.get_parameter_by_name("rulesets").add_child(caller_ruleset_parameter)
real_node.set_parameter_value("Behavior_1", "CALLER_RULE_MUST_RUN")
real_node.set_parameter_value(
    "agent_memory",
    {"runs": [{"input": "before", "output": "before"}]},
)
real_node.set_parameter_value(
    "output_schema",
    {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
    },
)

captured = {}


def capture_shot_prompt(node, runtime_prompt):
    # This fixture is a verified, bound Super Wings shot with five empty fields.
    # Standard merges caller context before HMB appends the field directions.
    caller_prompt = machine_prompt + "\nCALLER_CONTEXT_MUST_RUN"
    expected = module._with_shot_field_sources(caller_prompt, machine_prompt)
    captured["prompt_exact"] = runtime_prompt == expected
    captured["paired_snapshot_exact"] = node._hmb_runtime_prompt == machine_prompt
    assert runtime_prompt.startswith(caller_prompt + "\n\n")
    directions = runtime_prompt[len(caller_prompt) + 2:].splitlines()
    assert [line.split(" — ", 1)[0] for line in directions[1:]] == [
        "Colour and look", "Staging and camera", "Acting and emotion", "Effects",
        "Dialogue and on-screen text",
    ]
    captured["caller_context_present"] = runtime_prompt.count("CALLER_CONTEXT_MUST_RUN") == 1
    captured["english_output_contract_count"] = runtime_prompt.count(module._AGENT_ENGLISH_OUTPUT_CONTRACT)


def non_billable_model_step(self, agent, prompt, *native_args):
    if current_native:
        from pydantic_ai.models.test import TestModel
        from _hmb_native_agent.llm.models import override_model
        rulesets = list(agent.rulesets or [])
        capture_shot_prompt(self, str(prompt))
        captured["rule_counts"] = [len(ruleset["rules"]) for ruleset in rulesets]
        captured["ruleset_names"] = [ruleset["name"] for ruleset in rulesets]
        captured["caller_rule_present_during_native_call"] = "CALLER_RULE_MUST_RUN" in rulesets[0]["rules"]
        captured["tool_count"] = len(agent.tools)
        captured["output_schema"] = native_args[0]
        captured["memory_runs"] = len(agent.runs())
        captured["sealed_rule"] = rulesets[-2]["rules"][0]
        self.append_value_to_parameter("output", "PRIVATE_REAL_STREAM_FRAGMENT")
        self.append_value_to_parameter("logs", captured["sealed_rule"])
        with override_model(TestModel(custom_output_args={"answer": "FINAL_SAFE_OUTPUT"})):
            return original_native_process_step(self, agent, prompt, *native_args)
    rulesets = list(agent.rulesets or [])
    task = agent.tasks[0]
    prompt_value = getattr(prompt, "value", prompt)
    capture_shot_prompt(self, str(prompt_value))
    captured["rule_counts"] = [len(ruleset.rules or []) for ruleset in rulesets]
    captured["ruleset_names"] = [str(ruleset.name or "") for ruleset in rulesets]
    captured["caller_rule_present_during_native_call"] = any(
        str(getattr(rule, "value", rule)) == "CALLER_RULE_MUST_RUN"
        for rule in (rulesets[0].rules or [])
    )
    captured["tool_count"] = len(getattr(task, "tools", ()) or ())
    captured["output_schema"] = getattr(task, "output_schema", None)
    captured["memory_runs"] = len(
        getattr(getattr(agent, "conversation_memory", None), "runs", ()) or ()
    )
    sealed_rule = rulesets[-2].rules[0]
    captured["sealed_rule"] = str(getattr(sealed_rule, "value", sealed_rule))
    self.append_value_to_parameter("output", "PRIVATE_REAL_STREAM_FRAGMENT")
    self.append_value_to_parameter("logs", captured["sealed_rule"])
    task.output = standard_module.TextArtifact(value="FINAL_SAFE_OUTPUT")
    self._last_raw_output = "FINAL_SAFE_OUTPUT"
    return agent


try:
    module._is_direct_hmb_prompt_library_connection = fixture_prompt_connection
    standard_module.resolve_cloud_api_key = lambda: "non-billable-test-key"
    standard_module.require_model_invocation_sync = lambda *args, **kwargs: None
    if original_try_throw_error is not None:
        standard_module.try_throw_error = lambda *args, **kwargs: None
    # Keep the real native process and observe the exact authored prompt plus
    # caller context at the billable boundary, including the old footer's absence.
    base_agent._process = non_billable_model_step

    generator = real_node.process()
    protected_step = next(generator)
    assert callable(protected_step)
    assert "PRIVATE_REAL" not in str(real_node.parameter_output_values)
    scheduler_result = protected_step()
    assert "PRIVATE_REAL" not in str(real_node.parameter_output_values)
    try:
        generator.send(scheduler_result)
    except StopIteration:
        pass
    else:
        raise AssertionError("real Standard Agent boundary did not complete")
finally:
    module._is_direct_hmb_prompt_library_connection = original_prompt_connection
    standard_module.resolve_cloud_api_key = original_resolve_cloud_api_key
    standard_module.require_model_invocation_sync = (
        original_require_model_invocation_sync
    )
    if original_try_throw_error is not None:
        standard_module.try_throw_error = original_try_throw_error
    base_agent._process = original_native_process_step

assert captured["prompt_exact"] is True
assert captured["paired_snapshot_exact"] is True
assert captured["caller_context_present"] is True
assert captured["english_output_contract_count"] == 0
assert captured["rule_counts"] == [1, 4, 4], ("native rule counts", captured["rule_counts"])
assert captured["caller_rule_present_during_native_call"] is True
assert captured["ruleset_names"][0] == "behavior_1"
sealed_ruleset_names = captured["ruleset_names"][-2:]
assert len(set(sealed_ruleset_names)) == 2
assert all(
    len(name) == 32 and all(character in "0123456789abcdef" for character in name)
    for name in sealed_ruleset_names
)
assert captured["tool_count"] == 0
assert captured["output_schema"] is not None
assert captured["memory_runs"] == 1
if current_native:
    import json
    assert json.loads(real_node.parameter_output_values["output"]) == {"answer": "FINAL_SAFE_OUTPUT"}
else:
    assert real_node.parameter_output_values["output"] == "FINAL_SAFE_OUTPUT"
assert captured["sealed_rule"] not in str(real_node.parameter_output_values)
# The caller rule reaches the native invocation above, but runtime rule state is
# intentionally absent from the public Agent wrapper after final sanitization.
assert "CALLER_RULE_MUST_RUN" not in str(real_node.parameter_output_values["agent"])
assert all(
    name not in str(real_node.parameter_output_values["agent"])
    for name in sealed_ruleset_names
)
assert real_node._hmb_rules_active is False
assert real_node._hmb_capture_publications is False
assert real_node._hmb_policy == ""
assert real_node._hmb_binding == ""
assert real_node._hmb_policy_rules == []
assert real_node._hmb_binding_rules == []
assert real_node._hmb_ruleset_names == ("", "")
captured["sealed_rule"] = ""

print("HMB_REAL_STANDARD_AGENT_BOUNDARY=PASS")
