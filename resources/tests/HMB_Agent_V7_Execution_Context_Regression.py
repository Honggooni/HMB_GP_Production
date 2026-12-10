"""Offline effective-settings and scoped-input contracts for the v7 policy.

Exercises the real Generator parent mapper, Agent snapshot/facade and native
input seam. Model invocation, network and graph execution are never performed.
No private policy plaintext is loaded or reproduced by these fixtures.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import socket
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hmb_seedance_clean_ci_stubs import install_clean_ci_griptape_stubs

install_clean_ci_griptape_stubs()
standard = Path.home() / "Documents/GriptapeNodes/libraries/griptape-nodes-library-standard"
if standard.is_dir():
    os.environ.setdefault("HMB_GRIPTAPE_STANDARD_LIBRARY_PATH", str(standard))

import HMBAgentLibrary as agent_module
import HMBSeedanceGeneration as generator
import _hmb_agent_media as media_module


PROMPT = (
    'PROJECT_STYLE_LOOK: cel finish for hero only; camera unchanged.\n'
    'PRESERVED_TEXT: {{SIGN}} {% include "literal" %} 안녕 0 OFF\n'
    'Use @image1 for hero-A identity, @image2 for scene lighting, '
    '@video1 for approved camera/animation; revise only hero-A expression in 121-132.'
)


def media_snapshot():
    intervals = [{"enabled": True, "video": "@video1", "segments": [
        {"start_frame": 101, "end_frame": 120},
        {"start_frame": 140, "end_frame": 160}]}]
    return {"schema": "hmb-agent-reference-media", "version": 1, "images": [
        {"token": "@image1", "source": "C:/offline/hero.png", "image_main_type": "Character",
         "image_sub_type": "Full Appearance", "target_id": "hero-A", "frame_ranges": copy.deepcopy(intervals)},
        {"token": "@image2", "source": "C:/offline/look.png", "image_main_type": "Look Reference",
         "image_sub_type": "Lighting / Atmosphere", "target_id": "", "frame_ranges": copy.deepcopy(intervals)},
    ], "videos": [
        {"token": "@video1", "source": "C:/offline/preview.mov",
         "video_main_type": "Maya Preview / Playblast", "video_sub_type": "Original Preview",
         "control_role": "Primary Unified Shot Control", "target_id": "", "frame_ranges": []},
        {"token": "@video2", "source": "C:/offline/layout.mov", "video_main_type": "Motion Reference",
         "video_sub_type": "Layout Reference", "control_role": "Camera / Layout Preserved; Free Character Motion",
         "target_id": "hero-B", "frame_ranges": copy.deepcopy(intervals)},
    ]}


def frozen_parent(**changes):
    value = {"model": generator.SEEDANCE_2_5_MODEL_ID,
             "input_mode": generator.INPUT_MODE_MULTIMODAL_REFERENCES,
             "quality": "480p", "duration_seconds": 4, "aspect_ratio": "16:9",
             "generate_audio": False, "watermark": False, "output_format": "mov",
             "return_last_frame": False, "priority": 0, "draft": True}
    value.update(changes)
    return value


def owner():
    node = object.__new__(agent_module.HMBAgentLibrary)
    node.name = "offline_v7_execution_context"
    node.metadata = {"library": "HMB_GP_Production", "node_type": "HMBAgentLibrary"}
    node._hmb_node_deleted = False
    node._hmb_lifecycle_generation = 1
    node._cancellation_requested = threading.Event()
    node._hmb_lifecycle_is_live = lambda *_args: True
    node._hmb_rules_active = False
    node.parameter_values = {"prompt": "ORIGINAL USER PROMPT", "model": "unchanged-native-model",
        "model_provider": "unchanged-native-provider", "output_schema": {"type": "object"},
        "tools": [], "rulesets": [], "additional_context": {"SIGN": "DO NOT SUBSTITUTE"}}
    node.parameter_output_values = {"output": "ORIGINAL OUTPUT"}
    node.get_parameter_value = lambda name: copy.deepcopy(node.parameter_values.get(name))
    node.get_parameter_list_value = lambda name: copy.deepcopy(node.parameter_values.get(name, []))
    node._begin_hmb_reference_observation = lambda *_args: "offline-observation"
    node._store_hmb_reference_observation = lambda *_args: None
    node._mark_hmb_reference_observation_submission = lambda *_args: None
    return node


class ExecutionContextTests(unittest.TestCase):
    def test_stock_editor_preserves_managed_shots_and_authored_only_language(self):
        node = owner()
        node._hmb_shot_channel_subscription = lambda: {"enabled": True}
        with patch("_hmb_connection_management.uses_native_controls", return_value=True):
            self.assertFalse(node._hmb_uses_native_execution())
            node._hmb_shot_channel_subscription = lambda: {"enabled": False}
            node._hmb_manual_rebind = {"required": True}
            self.assertFalse(node._hmb_uses_native_execution())
            node._hmb_manual_rebind = {}
            self.assertTrue(node._hmb_uses_native_execution())
            node._hmb_explicit_only = True
            for language in ("en", "ko"):
                node._hmb_selected_output_language = lambda: language
                with patch.object(agent_module._BaseAgent, "process",
                        lambda self: iter([self._hmb_runtime_output_language]), create=True):
                    self.assertEqual(list(node.process()), [language])
                    self.assertEqual(node._hmb_runtime_output_language, "")
                    with patch("_hmb_connection_management.is_detached", return_value=True):
                        self.assertEqual(list(node.process()), [""])

    def test_output_language_accepts_a_single_supported_value(self):
        for value, expected in (("ko", "ko"), ("en", "en"), (None, ""), ("", ""),
                                ("fr", ""), (True, ""), (["ko", "en"], "")):
            with self.subTest(value=value):
                self.assertEqual(agent_module._agent_output_language(value), expected)
        self.assertEqual(agent_module._agent_output_language_instruction(""), "")
        for value, label in (("ko", "Korean"), ("en", "English")):
            with self.subTest(value=value):
                instruction = agent_module._agent_output_language_instruction(value)
                self.assertIn(label, instruction)

    def test_v93_language_switch_is_scoped_to_the_two_signed_superwings_contracts(self):
        node = owner()
        for contract in ("5bda7bac135cfd795a8e1bfd0dffbea3e825f065900509691382b56175b7144a",
                         "2d28c4b7adfc5243f661ae65fee12b907c0d054945c74ba5c9095646a6fe437f"):
            node._hmb_policy_identity = {"contract_sha256": contract}
            node._hmb_execution_project_id = "superwings12"
            self.assertTrue(node._hmb_has_v93_language_policy())
            node._hmb_execution_project_id = "katuri8"
            self.assertFalse(node._hmb_has_v93_language_policy())
        node._hmb_execution_project_id = "superwings12"
        for unknown in (None, [], "0" * 64):
            node._hmb_policy_identity = {"contract_sha256": unknown}
            self.assertFalse(node._hmb_has_v93_language_policy())

    def test_output_language_is_saved_and_invalidates_the_same_shot_result(self):
        node = owner()
        node._native_parameter_value = lambda name, default=None: node.parameter_values.get(name, default)
        node._hmb_slot_list_children = lambda _name: []
        node._hmb_execution_result_snapshot = lambda: {}
        node._hmb_web_rerender_policy_status = lambda _project_id: {"ready": True, "version": "signed-fixture"}
        document = {
            "schema": "hmb-prompt-shot-document", "paired_snapshot": True,
            "subscription": {"channel_uuid": "fixture-channel", "shot_uuid": "fixture-shot"},
            "visible_prompt": PROMPT, "machine_prompt": PROMPT,
            "project_identity": {"project_id": "superwings12"},
        }
        before = copy.deepcopy(document)
        digests = {}
        for language in ("ko", "en"):
            with self.subTest(language=language):
                node.parameter_values["output_language"] = language
                self.assertEqual(node._hmb_selected_output_language(), language)
                slot = node._hmb_native_slot_snapshot()
                self.assertEqual(slot["values"]["output_language"], language)
                self.assertEqual(slot["outputs"]["output"], "ORIGINAL OUTPUT")
                digests[language] = node._hmb_model_input_digest(document, slot, {}, [])
                self.assertTrue(digests[language])
        self.assertNotEqual(digests["ko"], digests["en"])
        self.assertEqual(document, before)
        self.assertEqual(node.parameter_values["prompt"], "ORIGINAL USER PROMPT")
        self.assertEqual(node.parameter_values["output_schema"], {"type": "object"})

    def test_output_language_rule_is_runtime_only_and_cannot_be_spoofed(self):
        reserved = "HMB final prose output language"
        author_rule = {"name": "Artist direction", "rules": ["Keep the supplied motion."]}
        spoofed_rule = {"name": reserved, "rules": ["ES"]}
        original = SimpleNamespace(rulesets=[author_rule, spoofed_rule],
                                   messages=["prior conversation"], tools=["calculator"])
        self.assertIs(agent_module._agent_output_language_state(original, ""), original)
        for signed, selected, expected in (
            (False, "en", [agent_module._agent_output_language_instruction("en")]),
            (True, "", []),
            (True, "ko", ["Korean"]),
            (True, "en", ["English"]),
        ):
            with self.subTest(signed=signed, selected=selected):
                runtime = agent_module._agent_output_language_state(original, selected, signed=signed)
                self.assertIsNot(runtime, original)
                self.assertEqual(runtime.messages, original.messages)
                self.assertEqual(runtime.tools, original.tools)
                self.assertEqual(runtime.rulesets, [author_rule] + (
                    [{"name": reserved, "rules": expected}] if expected else []))
                self.assertEqual(original.rulesets, [author_rule, spoofed_rule])

    def test_managed_language_requires_signed_opt_in_and_leaves_native_prompt_exact(self):
        node = owner()
        node._hmb_rules_active = True
        node._hmb_execution_project_id = "superwings12"
        node._hmb_runtime_prompt = PROMPT
        reserved = "HMB final prose output language"
        native_rules = [{"name": "Artist direction", "rules": ["Keep the supplied motion."]}]
        agent = SimpleNamespace(tasks=[], rulesets=copy.deepcopy(native_rules))
        calls = []

        def native(_node, invocation, value):
            calls.append((value, copy.deepcopy(invocation.rulesets)))
            return value

        with patch.object(agent_module._BaseAgent, "_process", native, create=True), \
             patch.object(agent_module, "_run_native_with_literal_hmb_input",
                side_effect=lambda processor, target, value: processor(target, value)), \
             patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")):
            for selected, expected in (("en", "English"), ("ko", "Korean"), ("", "")):
                with self.subTest(selected=selected):
                    calls.clear()
                    node._hmb_runtime_output_language = selected
                    node._hmb_binding_rules = [f"Signed fixture recognizes {reserved}."]
                    self.assertEqual(node._process(agent, PROMPT), PROMPT)
                    projected_rules = native_rules + ([{"name": reserved, "rules": [expected]}] if expected else [])
                    self.assertEqual(calls, [(PROMPT, projected_rules)])
                    self.assertEqual(agent.rulesets, native_rules)

            node._hmb_binding_rules = ["Existing signed fixture without a language selector."]
            node._hmb_runtime_output_language = "en"
            calls.clear()
            with self.assertRaisesRegex(RuntimeError, "서명된 정책"):
                node._process(agent, PROMPT)
            self.assertEqual(calls, [])

            node._hmb_runtime_output_language = ""
            self.assertEqual(node._process(agent, PROMPT), PROMPT)
            self.assertEqual(calls, [(PROMPT, native_rules)])

    def test_text_only_direction_requires_an_empty_reference_list_in_both_snapshots(self):
        fields = {"SCENE_CONTEXT": "Follow the clockwork bird."}
        job = {"schema": "hmb-public-job-data", "images": [], "videos": []}

        def prompt(data):
            return "\n".join(("HMB JOB DATA (JSON):", json.dumps(data),
                              "USER DESCRIPTION DATA (JSON):", json.dumps(fields)))

        empty = {"images": [], "videos": []}
        self.assertEqual(agent_module._sw_text_only_fields(prompt(job), empty), fields)
        for kind in ("images", "videos", "audios"):
            with self.subTest(kind=kind):
                bound = {kind: [{"target_id": "clockwork-bird"}]}
                self.assertEqual(agent_module._sw_text_only_fields(prompt(job | bound), empty), {})
                self.assertEqual(agent_module._sw_text_only_fields(prompt(job), empty | bound), {})

    def test_preserved_text_and_qualified_directions_survive_the_output_pass(self):
        scene = "Replace the humanoid proxy with a winged robot. Keep the original acting and camera."
        output = "Maintain the existing established lighting setup, unchanged from the original scene lighting."
        finish = agent_module._sw_finish_text_only_direction
        self.assertEqual(finish(output, {"SCENE_CONTEXT": scene}), "Maintain the existing lighting setup.")
        for edits in ({"PRESERVED_TEXT": "Stage LEFT"}, {"EMOTION_INTENT": "Hold before the turn."},
                      {"SCENE_CONTEXT": scene + " Except when the second performer enters."}):
            with self.subTest(edits=edits):
                self.assertEqual(finish(output, {"SCENE_CONTEXT": scene} | edits), output)
        quoted = 'The screen reads "Maintain the existing established lighting setup."'
        self.assertEqual(finish(quoted, {"SCENE_CONTEXT": scene}), quoted)

    def test_draft_parent_mode_matches_frozen_generator_context(self):
        for draft, expected in ((True, generator.DRAFT_ACTION_PREVIEW), (False, generator.DRAFT_ACTION_OFF)):
            with self.subTest(draft=draft):
                frozen = frozen_parent(draft=draft)
                before = copy.deepcopy(frozen)
                execution, context = generator._web_rerender_parent_execution_settings(frozen)
                _, captured = agent_module._web_rerender_snapshots(media_snapshot(), context, PROMPT)
                self.assertEqual(captured["draft_action"], expected)
                self.assertEqual(captured["draft_action"], execution["draft_action"])
                self.assertEqual(captured["resolution"], "480p")
                self.assertEqual(frozen, before)

    def test_absent_parent_draft_is_not_invented_as_an_authoritative_setting(self):
        frozen = frozen_parent()
        del frozen["draft"]
        execution, context = generator._web_rerender_parent_execution_settings(frozen)
        _, captured = agent_module._web_rerender_snapshots(media_snapshot(), context, PROMPT)
        self.assertEqual(execution["draft_action"], generator.DRAFT_ACTION_OFF)
        self.assertNotIn("draft_action", context)
        self.assertNotIn("draft_action", captured)

    def test_scalar_types_false_zero_format_and_arbitrary_current_model_are_preserved(self):
        for output_format in ("mov", "mp4"):
            with self.subTest(output_format=output_format):
                settings = {"model_id": "native-custom-model", "task": "native-task", "resolution": "480p",
                    "draft_action": generator.DRAFT_ACTION_PREVIEW, "generate_audio": False,
                    "return_last_frame": False, "seed": 0, "priority": 0, "output_format": output_format,
                    "broker_api_key": "NEVER_MODEL_CONTEXT", "draft_job_id": "NEVER_SOURCE_CAPABILITY"}
                _, captured = agent_module._web_rerender_snapshots(media_snapshot(), settings, PROMPT)
                self.assertEqual(captured, {key: value for key, value in settings.items()
                    if key not in {"broker_api_key", "draft_job_id"}})
                self.assertIs(captured["generate_audio"], False)
                self.assertIs(type(captured["seed"]), int)
        for invalid in (True, 0, {}, [], None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                agent_module._web_rerender_snapshots(media_snapshot(), {"draft_action": invalid}, PROMPT)

    def test_web_rerender_leaves_original_media_with_its_owner(self):
        original = media_snapshot()
        before = copy.deepcopy(original)
        captured, settings = agent_module._web_rerender_snapshots(original, {}, PROMPT)
        self.assertEqual(captured, {})
        self.assertEqual(settings, {})
        self.assertEqual(original, before)

    def test_web_facade_preserves_frozen_draft_settings_and_calls_native_once_with_literal_prompt(self):
        retained = owner()
        before = copy.deepcopy((retained.parameter_values, retained.parameter_output_values))
        _, context = generator._web_rerender_parent_execution_settings(frozen_parent())
        selected, context = agent_module._web_rerender_snapshots(media_snapshot(), context, PROMPT)
        facade = agent_module._HMBWebRerenderExecution._from_owner(retained, PROMPT, selected, context)
        calls = []
        def native(_node, target, prompt):
            calls.append(prompt)
            return target

        with patch.object(agent_module._BaseAgent, "_process", native, create=True), \
             patch.object(agent_module, "_run_native_with_literal_hmb_input",
                side_effect=lambda processor, target, value: processor(target, value)), \
             patch.object(media_module, "augment_prompt", side_effect=AssertionError("web media decoding forbidden")) as augment, \
             patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")), \
             patch.object(agent_module._hmb, "_load_agent_rule_payload", side_effect=AssertionError("web policy reload forbidden")):
            target = SimpleNamespace(tasks=[])
            self.assertIs(facade._process(target, PROMPT), target)
        self.assertEqual(calls, [PROMPT])
        augment.assert_not_called()
        source = facade._hmb_verified_prompt_source_node
        self.assertEqual(source._hmb_agent_reference_media(PROMPT), {})
        frozen = source._hmb_agent_generation_context(PROMPT)
        self.assertEqual(frozen, context)
        self.assertEqual(frozen["draft_action"], generator.DRAFT_ACTION_PREVIEW)
        self.assertIs(frozen["generate_audio"], False)
        self.assertIs(type(frozen["priority"]), int)
        self.assertEqual(frozen["priority"], 0)
        self.assertEqual((retained.parameter_values, retained.parameter_output_values), before)
        self.assertEqual(facade.parameter_values["model"], "unchanged-native-model")
        self.assertFalse(facade._hmb_rules_active)

    def test_direct_native_input_does_not_read_generator_settings_or_media(self):
        node = owner()
        node._hmb_rules_active = True
        node._hmb_runtime_prompt = PROMPT
        source = SimpleNamespace(_hmb_agent_generation_context=lambda _expected: {},
                                 _hmb_agent_reference_media=lambda _expected: {})
        node._hmb_verified_prompt_source_node = source
        calls = []
        with patch.object(agent_module._BaseAgent, "_process",
                lambda _node, _target, value: calls.append(value) or value, create=True), \
             patch.object(agent_module, "_run_native_with_literal_hmb_input",
                side_effect=lambda processor, target, value: processor(target, value)), \
             patch.object(source, "_hmb_agent_generation_context", side_effect=AssertionError("Generator context read")) as settings, \
             patch.object(source, "_hmb_agent_reference_media", side_effect=AssertionError("Generator media read")) as media, \
             patch.object(media_module, "augment_prompt", side_effect=AssertionError("media decoded")) as augment, \
             patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")):
            result = node._process(SimpleNamespace(tasks=[]), PROMPT)
        self.assertEqual(calls, [PROMPT])
        self.assertEqual(result, PROMPT)
        settings.assert_not_called()
        media.assert_not_called()
        augment.assert_not_called()
        self.assertEqual(node.parameter_values["model"], "unchanged-native-model")

    def test_text_only_driver_continuation_does_not_decode_or_drop_typed_sources(self):
        selected = media_snapshot()
        before = copy.deepcopy(selected)
        reports = []
        with patch.object(media_module, "driver_accepts_images", return_value=False), \
             patch.object(media_module, "_source", side_effect=AssertionError("must not decode")), \
             patch.object(socket.socket, "connect", side_effect=AssertionError("network forbidden")):
            result = media_module.augment_prompt(PROMPT, selected, SimpleNamespace(tasks=[]), report_sink=reports.append)
        self.assertEqual(result, PROMPT)
        self.assertEqual(selected, before)
        self.assertEqual(reports[0]["native_input_status"], "text_only")
        self.assertEqual(reports[0]["unobserved_media_tokens"], ["@image1", "@image2", "@video1", "@video2"])
        self.assertEqual(reports[0]["coverage"], [])

    def test_pixel_labels_preserve_declared_scope_and_do_not_promote_path_to_authority(self):
        selected = media_snapshot()
        for kind in ("image", "video"):
            for record in selected[kind + "s"]:
                with self.subTest(token=record["token"]):
                    before = copy.deepcopy(record)
                    label = media_module._label(record, kind)
                    self.assertEqual(label["target_id"], record["target_id"])
                    self.assertEqual(label["frame_ranges"], record["frame_ranges"])
                    self.assertEqual(label[kind + "_sub_type"], record[kind + "_sub_type"])
                    self.assertNotIn("source", label)
                    self.assertNotIn("priority", label)
                    self.assertEqual(record, before)

    def test_stale_web_source_snapshot_is_rejected_without_guessing_replacement(self):
        selected, context = agent_module._web_rerender_snapshots(media_snapshot(), {"priority": 0}, PROMPT)
        source = agent_module._HMBWebRerenderSource(PROMPT, selected, context)
        for getter in (source._hmb_agent_reference_media, source._hmb_agent_generation_context):
            with self.subTest(getter=getter.__name__), self.assertRaises(RuntimeError):
                getter("different-parent")
        returned_media = source._hmb_agent_reference_media(PROMPT)
        returned_settings = source._hmb_agent_generation_context(PROMPT)
        returned_media["images"] = ["unverified-image"]
        returned_settings["priority"] = 99
        self.assertEqual(source._hmb_agent_reference_media(PROMPT), {})
        self.assertEqual(source._hmb_agent_generation_context(PROMPT), {"priority": 0})


if __name__ == "__main__":
    unittest.main(verbosity=2)
