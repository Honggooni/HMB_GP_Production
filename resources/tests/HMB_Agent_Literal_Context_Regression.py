from __future__ import annotations

import copy
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
STANDARD_ROOT = Path(
    os.environ.get(
        "HMB_GRIPTAPE_STANDARD_LIBRARY_PATH",
        Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard",
    )
)
os.environ["HMB_GRIPTAPE_STANDARD_LIBRARY_PATH"] = str(STANDARD_ROOT)
sys.path.insert(0, str(ROOT))

import HMBAgentLibrary as agent_module  # noqa: E402
import HMBPromptLibrary as prompt_module  # noqa: E402


CONTEXT_HEADER = "\n\nHMB ADDITIONAL CONTEXT DATA (JSON):\n"
CONTEXT_END = "\nEND HMB ADDITIONAL CONTEXT DATA"
preserved_text = (
    '[On-screen Text] {{SIGN}} / "한국어 간판"\n'
    '[Dialogue] {% if SIGN %}그대로{% endif %}\n'
    '[Lyrics] {{ unknown.value }} {# 문자 그대로 #} {{ 6 * 7 }}'
)
state = prompt_module._default_widget_state()
state["text"]["PRESERVED_TEXT"] = preserved_text
visible_prompt = prompt_module._build_prompt_package(state)
machine_prompt = prompt_module._build_data_only_prompt_package(state)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


snapshot = {
    "schema": agent_module._PAIRED_PROMPT_SNAPSHOT_SCHEMA,
    "version": agent_module._PAIRED_PROMPT_SNAPSHOT_VERSION,
    "generation": 1,
    "visible_sha256": digest(visible_prompt),
    "machine_sha256": digest(machine_prompt),
    "machine_prompt": machine_prompt,
}


class PairedPromptSource:
    @staticmethod
    def _hmb_agent_prompt_snapshot(expected_visible: str) -> dict:
        assert expected_visible == visible_prompt
        return dict(snapshot)


source = PairedPromptSource()
owner = SimpleNamespace(_hmb_verified_prompt_source_node=source)
verified_machine = agent_module._paired_machine_prompt(owner, visible_prompt)
assert verified_machine == machine_prompt
user_data = json.loads(machine_prompt.split("USER DESCRIPTION DATA (JSON):\n", 1)[1])
assert user_data["PRESERVED_TEXT"] == preserved_text

context = {
    "SIGN": "THIS MUST NOT SUBSTITUTE THE APPROVED SIGN",
    "label": "한국어 추가 자료 {{SIGN}}",
    "nested": {"quoted": '{% if SIGN %}원문{% endif %}', "values": [1, True, None]},
}
original_context = copy.deepcopy(context)
original_snapshot = copy.deepcopy(snapshot)
node = object.__new__(agent_module.HMBAgentLibrary)
node._hmb_rules_active = True
merged = node._handle_additional_context(verified_machine, context)
assert merged.startswith(machine_prompt + CONTEXT_HEADER)
assert merged[: len(machine_prompt)].encode("utf-8") == machine_prompt.encode("utf-8")
assert digest(merged[: len(machine_prompt)]) == snapshot["machine_sha256"]
assert json.loads(merged[len(machine_prompt) + len(CONTEXT_HEADER) : -len(CONTEXT_END)]) == context
assert merged.endswith(CONTEXT_END)
assert context == original_context and snapshot == original_snapshot
assert agent_module._paired_machine_prompt(owner, visible_prompt) == machine_prompt

# An empty mapping must not trigger any template interpretation either.
assert node._handle_additional_context(machine_prompt, {}).startswith(machine_prompt)

# Prove that non-HMB and non-dict calls delegate with the exact original values.
# This portable branch runs even without an installed Standard Agent runtime.
base_agent = agent_module.HMBAgentLibrary.__mro__[1]
native_handler = getattr(base_agent, "_handle_additional_context", None)
delegated = []


def native_sentinel(self, prompt, additional_context):
    delegated.append((self, prompt, additional_context))
    return "NATIVE_CONTEXT_RESULT"


try:
    base_agent._handle_additional_context = native_sentinel
    for active, value in ((False, context), (False, {}), (True, "추가 설명"), (True, 42)):
        node._hmb_rules_active = active
        assert node._handle_additional_context(machine_prompt, value) == "NATIVE_CONTEXT_RESULT"
        assert delegated[-1][1] is machine_prompt and delegated[-1][2] is value
finally:
    if native_handler is None:
        del base_agent._handle_additional_context
    else:
        base_agent._handle_additional_context = native_handler

print("HMB_AGENT_LITERAL_CONTEXT_CORE=PASS")

if agent_module._BuiltinAgent is None:
    print("HMB_AGENT_LITERAL_CONTEXT_NATIVE=SKIP (standard Agent not importable)")
    raise SystemExit(0)

# Run the real installed native lifecycle, replacing only its billable model
# step. This catches a gate that is enabled too late, and a later template pass.
from _hmb_agent_route_fixture import attach_prompt_shot  # noqa: E402
from _hmb_bundled_policy_session import install_bundled_policy_session  # noqa: E402

install_bundled_policy_session(agent_module._hmb)
native_module = inspect.getmodule(base_agent)
assert native_module is not None
from _hmb_native_agent.llm import runner as native_runner  # noqa: E402
from pydantic_ai.models.test import TestModel  # noqa: E402


def exercise_native(language: str) -> str:
    live = agent_module.HMBAgentLibrary(name=f"hmb_literal_context_native_{language}")
    assert live._hmb_rules_active is False
    attach_prompt_shot(live, PairedPromptSource())
    route = live._hmb_shot_channel_subscription()
    # Keep the visible editor and the execution route on the same Shot through
    # phase updates. A blank editor would restore the empty settings mid-run.
    live.parameter_values[agent_module._AGENT_WIDGET_PARAMETER] = live._hmb_widget_value({
        "channel_uuid": route["channel_uuid"], "shot_uuid": route["shot_uuid"],
        "number": route["shot_number"], "name": route["shot_name"],
    })
    live._hmb_switch_native_slot(route["channel_uuid"], route["shot_uuid"])
    original_connection = agent_module._is_direct_hmb_prompt_library_connection

    def fixture_connection(candidate, **kwargs):
        if candidate is live:
            return live._has_canonical_hmb_prompt_connection()
        return original_connection(candidate, **kwargs)

    live._model_access.raise_if_selection_denied = lambda *args, **kwargs: None
    live.set_parameter_value(agent_module._AGENT_OUTPUT_LANGUAGE, language)
    live.set_parameter_value(agent_module._AGENT_SHOT_PROMPT_INPUT_PARAMETER, visible_prompt)
    # The native text editor serializes dictionaries through its setter.
    # Supply the typed value as it arrives from an upstream input.
    live.parameter_values["additional_context"] = context
    assert isinstance(live.get_parameter_value("additional_context"), dict)
    captured = []
    original_run_agent = native_module.run_agent

    def capture_native_request(agent, prompt, **kwargs):
        value = str(getattr(prompt, "value", prompt))
        assert live._hmb_rules_active is True
        assert live._hmb_runtime_prompt == machine_prompt
        assert live._hmb_execution_project_id == "superwings12"
        assert live._hmb_policy_identity["project_id"] == "superwings12"
        selector = agent_module._AGENT_OUTPUT_LANGUAGE_RULESET
        selected_by_rule = any(selector in rule for rule in live._hmb_binding_rules)
        assert not live._hmb_policy_omitted
        assert selected_by_rule != live._hmb_has_v93_language_policy()
        assert live._hmb_runtime_output_language == language
        assert live._hmb_shot_channel_subscription()["shot_uuid"] == route["shot_uuid"]
        assert value == agent_module._with_shot_field_sources(merged, machine_prompt)
        assert value.startswith(merged + "\n\n") and value.count(CONTEXT_HEADER) == 1
        assert "Apply the artist's PRESERVED_TEXT direction." in value[len(merged):]
        assert agent_module._AGENT_ENGLISH_OUTPUT_CONTRACT not in value
        assert agent_module._SW_RENDER_DIRECTION not in value
        assert digest(value[: len(machine_prompt)]) == snapshot["machine_sha256"]
        captured.append(value)

        # Keep the pinned Standard Agent runner and its actual result history.
        # The chosen language belongs in the instructions, never the source data.
        result = original_run_agent(agent, prompt, **kwargs)
        assert isinstance(result, native_module.AgentRunResult)
        assert result.output == "Literal context boundary passed."
        messages = result.new_messages()
        assert messages
        instructions = messages[0].instructions or ""
        if selected_by_rule:
            marker = f'Ruleset name: {selector}\n"{selector}" rules:\nRule #1\n'
            assert instructions.count(marker) == 1
            assert instructions.split(marker)[1].splitlines()[0] == {"ko": "Korean", "en": "English"}[language]
            assert all(instructions.count(rule) == 1 for rule in live._hmb_policy_rules + live._hmb_binding_rules)
        else:
            assert (agent_module._agent_output_language_instruction("en") in instructions) == (language == "en")
        assert [part.content for message in messages for part in message.parts
                if part.part_kind == "user-prompt"] == [value]
        return result

    with (
        patch.object(agent_module, "_is_direct_hmb_prompt_library_connection", fixture_connection),
        patch.object(native_module, "resolve_cloud_api_key", return_value="offline-non-billable-test"),
        patch.object(native_module, "require_model_invocation_sync", return_value=None),
        patch.object(native_runner, "build_model",
                     return_value=TestModel(custom_output_text="Literal context boundary passed.")),
        patch.object(native_module, "run_agent", capture_native_request),
    ):
        iterator = live.process()
        pending = next(iterator, None)
        assert callable(pending), "The verified Prompt Shot did not reach the native scheduler"
        result = pending()
        try:
            iterator.send(result)
        except StopIteration:
            pass
        else:
            raise AssertionError("a second native/model step was requested")

    assert len(captured) == 1
    assert live._hmb_rules_active is False
    assert live._hmb_runtime_prompt == ""
    assert live._hmb_runtime_output_language == ""
    assert snapshot == original_snapshot and context == original_context
    assert live.parameter_output_values["output"] == "Literal context boundary passed."
    assert "{{SIGN}}" not in live.parameter_output_values["output"]
    saved_state = native_module.AgentState.from_wire(live.parameter_output_values["agent"])
    assert saved_state.runs() == [{
        "input": captured[0],
        "output": "Literal context boundary passed.",
    }]

    # Ordinary Agent workflows still retain the native Jinja semantics.
    ordinary_prompt = "{{SIGN}} / 한국어 / {% if flag %}YES{% endif %}"
    assert live._handle_additional_context(ordinary_prompt, {"SIGN": "간판", "flag": True}) == "간판 / 한국어 / YES"
    assert live._handle_additional_context("{{SIGN}}", {"unrelated": 1}) == ""
    assert live._handle_additional_context("{{SIGN}}", "설명") == "{{SIGN}}\n설명"
    assert live._handle_additional_context("{{SIGN}}", 42) == "{{SIGN}}\n42"
    return captured[0]


korean_input = exercise_native("ko")
english_input = exercise_native("en")
assert english_input == korean_input
print("HMB_AGENT_LITERAL_CONTEXT_NATIVE=PASS (KO/EN actual native lifecycle, offline TestModel)")
