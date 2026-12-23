"""Installed Standard native processing and PydanticAI serialization, paid-free.

The actual model's HTTP client uses httpx.MockTransport, not a provider. The
Standard process/build/runner/output-schema/tool/cancellation implementations
remain intact. No user workflow or credential is read.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import socket
import sys
import os
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock
import wave

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
if importlib.util.find_spec("griptape_nodes") is None:
    print("HMB_AGENT_CURRENT_STANDARD_TRANSPORT=SKIP (installed SDK required)")
    raise SystemExit(0)

import httpx
from openai import AsyncOpenAI
from PIL import Image
from griptape_nodes.drivers.cloud_models import VISION_MODEL_CHOICES
from griptape_nodes.retained_mode.engine import engine_scope
from _hmb_native_agent.llm import models as native_models
from _hmb_native_agent.llm.agent_state import AgentState
from _hmb_native_agent.llm.model_config import (
    ModelConfig, ModelProvider, model_config_for_engine_provider, model_config_from_legacy_driver,
)
import HMBAgentLibrary as hmb
import HMBAnalysisAgent
import HMBImageAssetLibrary as asset_module
import HMBPromptLibrary as prompt_module
import _hmb_agent_media as media
from _hmb_bundled_policy_session import install_bundled_policy_session

assert hmb._BuiltinAgent is not None
native = sys.modules[hmb._BuiltinAgent.__module__]
install_bundled_policy_session(hmb._hmb)
LITERAL = '{{SIGN}} {% include "unavailable" %} {# literal #} 한글😀\r\nC:\\asset\\hero'
FINAL = "Use @image1 for the approved character; retain {{SIGN}} and the assigned motion."
ATTEMPTS = []


def deny(*_args, **_kwargs):
    ATTEMPTS.append("external_or_provider")
    raise AssertionError("External/provider operations are forbidden")


class NativeTransport(unittest.TestCase):
    def setUp(self):
        self.scope = engine_scope()
        self.engine = self.scope.__enter__()
        self.temporary = tempfile.TemporaryDirectory(prefix="hmb-current-native-media-")
        server_projects = Path(self.temporary.name).resolve() / "Projects"
        asset_root = server_projects / "FixtureShow" / "Ai_Ct_image"
        manifest = asset_root / ".json" / asset_module.MANIFEST_NAMES[0]
        manifest.parent.mkdir(parents=True)
        self.image = asset_root / "shared-fixture.png"
        Image.new("RGB", (4, 3), (233, 14, 75)).save(self.image)
        manifest.write_text(json.dumps({
            "schema": asset_module.ASSET_MANIFEST_SCHEMA,
            "version": asset_module.ASSET_MANIFEST_VERSION,
            "assets": [{"path": self.image.name, "asset_id": "Fixture", "image_name": "Registered shared fixture"}],
        }), encoding="utf-8")
        self.values = {"model_provider": "griptape_cloud", "model": VISION_MODEL_CHOICES[0],
            "agent": None, "prompt": "human view", "include_details": False,
            "additional_context": {"zero": 0, "off": False, "unset": "", "literal": LITERAL},
            "agent_memory": {"runs": [{"input": "prior authored input", "output": "prior output"}]},
            "output_schema": None}
        self.node = hmb.HMBAgentLibrary(name="Isolated current Standard Agent")
        self.node._hmb_rules_active = True
        self.node._hmb_policy_omitted = False
        self.node._hmb_native_prompt_read_active = True
        self.node._hmb_ruleset_names = ("private-project-scope", "private-shot-scope")
        _p, _s, self.node._hmb_policy_rules, self.node._hmb_binding_rules = self.node._load_hmb_rules()
        self.node._hmb_runtime_prompt = "VERIFIED MACHINE DATA\n" + LITERAL
        machine_hash = hashlib.sha256(self.node._hmb_runtime_prompt.encode()).hexdigest()
        self.snapshot = {"schema": "hmb-agent-reference-media", "version": 1,
            "machine_sha256": machine_hash,
            "images": [{"source": str(self.image), "media_token": "shared-fixture-image",
                "reference_index": 1, "role": "character", "label": "Registered shared fixture"}], "videos": []}
        self.source = SimpleNamespace(
            _hmb_agent_generation_context=lambda _expected: {"resolution": "480p", "generate_audio": False, "seed": 0},
            _hmb_agent_reference_media=lambda _expected: deepcopy(self.snapshot))
        setattr(self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, self.source)
        self.captured = []
        self.clients = []
        self.cancellation = False
        self.slow = False
        self.call_tool = False
        self.final_text = FINAL
        self.structured_field = "instruction"
        self.patchers = ExitStack()
        self.patchers.enter_context(mock.patch.object(asset_module, "PRODUCTION_PROJECTS_ROOT", server_projects.as_posix()))
        native_get = hmb._BaseAgent.get_parameter_value
        self.patchers.enter_context(mock.patch.object(hmb._BaseAgent, "get_parameter_value",
            lambda _self, name: self.values[name] if name in self.values and _self is self.node else native_get(_self, name)))
        self.patchers.enter_context(mock.patch.object(hmb._BaseAgent, "get_parameter_list_value",
            lambda _self, name: ([{"name": "caller", "rules": ["Keep caller-owned rule."]}] if name == "rulesets"
                else [{"tool_type": "Calculator"}] if name == "tools" else [])))
        self.patchers.enter_context(mock.patch.object(self.node._model_access, "raise_if_selection_denied", lambda: None))
        self.patchers.enter_context(mock.patch.object(native, "require_model_invocation_sync", lambda *_a, **_k: None))
        self.patchers.enter_context(mock.patch.object(native_models, "resolve_api_key", lambda _config: "offline-never-sent"))
        self.patchers.enter_context(mock.patch.object(hmb.HMBAgentLibrary, "is_cancellation_requested",
            property(lambda _self: self.cancellation)))
        self.patchers.enter_context(mock.patch.object(native_models, "AsyncOpenAI", self.client))
        self.patchers.enter_context(mock.patch.object(socket, "create_connection", deny))

    def tearDown(self):
        self.patchers.close()
        self.temporary.cleanup()
        self.scope.__exit__(None, None, None)

    def client(self, **kwargs):
        kwargs["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(self.respond))
        client = AsyncOpenAI(**kwargs)
        self.clients.append(client)
        return client

    async def respond(self, request):
        body = json.loads(request.content)
        self.captured.append(body)
        self.assertEqual(request.method, "POST")
        if self.slow:
            self.cancellation = True
            await asyncio.sleep(3)
        tools = body.get("tools") or []
        output_tool = next((tool["function"]["name"] for tool in tools
            if tool["function"]["name"].startswith("final_result")), None)
        tool_round = self.call_tool and not any(item["role"] == "tool" for item in body["messages"])
        delta = ({"tool_calls": [{"index": 0, "id": "offline-calculator", "type": "function",
            "function": {"name": "calculate", "arguments": '{"expression":"0+1"}'}}]} if tool_round else
            {"tool_calls": [{"index": 0, "id": "offline-output", "type": "function",
            "function": {"name": output_tool, "arguments": json.dumps({self.structured_field: self.final_text})}}]}
            if output_tool else {"content": self.final_text})
        payload = {"id": "offline-chat", "object": "chat.completion.chunk", "created": 1,
            "model": body["model"], "choices": [{"index": 0, "delta": delta,
                "finish_reason": "tool_calls" if output_tool or tool_round else "stop"}]}
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
            content=("data: " + json.dumps(payload) + "\n\ndata: [DONE]\n\n").encode())

    def run_native(self):
        iterator = self.node._run_native_agent_once()
        returned, steps = None, 0
        while True:
            try:
                callback = iterator.send(returned)
            except StopIteration:
                break
            self.assertTrue(callable(callback))
            returned = callback()
            steps += 1
        self.assertEqual(steps, 1)
        return returned

    def assert_bound(self):
        self.assertEqual(len(self.captured), 1)
        body = self.captured[0]
        self.assertEqual(body["model"], VISION_MODEL_CHOICES[0])
        serialized = json.dumps(body, ensure_ascii=False)
        user_messages = [m for m in body["messages"] if m["role"] == "user"]
        current = user_messages[-1]["content"]
        texts = current if isinstance(current, str) else "\n".join(p["text"] for p in current if p["type"] == "text")
        self.assertIn(self.node._hmb_runtime_prompt, texts)
        self.assertIn(LITERAL, texts)
        self.assertIn('"zero":0,"off":false,"unset":""', texts)
        self.assertIn("Keep caller-owned rule.", serialized)
        for rule in self.node._hmb_policy_rules + self.node._hmb_binding_rules:
            self.assertEqual(serialized.count(json.dumps(rule, ensure_ascii=False)[1:-1]), 1)
        self.assertIn("prior authored input", serialized)
        if isinstance(current, list):
            self.assertTrue(all(part["type"] == "text" for part in current))
        self.assertNotIn(str(self.image), serialized)
        self.assertIn("calculate", serialized)
        self.assertEqual(self.values["additional_context"]["zero"], 0)
        self.assertIs(self.values["additional_context"]["off"], False)
        self.assertFalse(ATTEMPTS)

    def test_current_native_text_model_bound_bytes_rules_and_literals(self):
        result = self.run_native()
        self.assertEqual(result.output, FINAL)
        self.assertEqual(self.node.parameter_output_values["output"], FINAL)
        self.assert_bound()
        self.node._secure_hmb_outputs()
        self.assertFalse(any(rule in str(self.node.parameter_output_values)
            for rule in self.node._hmb_policy_rules + self.node._hmb_binding_rules))

    def test_paired_primary_preview_addresses_require_the_actual_role(self):
        original = dict(video="@video2", video_main_type="Maya Preview / Playblast",
                        video_sub_type="Original Preview", control_role="Primary Unified Shot Control",
                        source_type="Unified Shot-Control Video", identity={"video_uid": "v-1"})
        blender = dict(original, video="@video3", video_main_type="Blender Preview / Render",
                       identity={"source_uid": "v-2"})
        marker = "Original Preview assignments in this Shot: "
        def prompt_for(videos, picker=True):
            job = dict(schema="hmb-public-job-data", videos=videos, connections={"picker": picker})
            machine = ("HMB JOB DATA (JSON):\n" + json.dumps(job)
                       + "\nUSER DESCRIPTION DATA (JSON):\n" + json.dumps({"SCENE_CONTEXT": "원본 @video9"}))
            return hmb._with_shot_field_sources("hold", machine)

        for picker in (False, None, "true", 1):
            self.assertNotIn(marker, prompt_for([original], picker))
        self.assertNotIn(marker, prompt_for([dict(original, picker_selection_pending=True)]))
        for key in (None, {}, {"source_uid": " "}, {"video_uid": 123}):
            unbound = prompt_for([dict(original, identity=key)])
            self.assertNotIn(marker, unbound)
            self.assertIn("omit unbound video addresses", unbound)
        self.assertIn(marker + "@video3.", prompt_for([dict(original, identity={}), blender]))
        decoys = [None, "Original Preview", {}, dict(original, source_type="Context"),
                  dict(original, control_role="Mask / Guide Only"),
                  dict(original, video_main_type="Motion Reference"),
                  dict(original, video="@video0"), dict(original, video="@video1 extra")]
        decoys.extend(dict(original, video_sub_type=k) for k in ("Mask", "Depth", "Motion Guide", "Analysis"))
        for rows in ([row] for row in decoys):
            self.assertNotIn(marker, prompt_for(rows))
        for rows in (None, [], {}, [original, original], [original, dict(original, video_sub_type="Mask")]):
            self.assertNotIn(marker, prompt_for(rows))
        for rows, expected in (([original], "@video2"), ([blender], "@video3"),
                               ([blender, original], "@video3, @video2")):
            text = prompt_for(rows)
            self.assertEqual(text.count(marker), 1)
            self.assertIn(marker + expected + ".", text)
            self.assertIn("primary actually delivered", text)
            self.assertIn("independently frame by frame", text)
            self.assertIn("Respect explicit changes", text)
            self.assertNotIn("@video9", text)

    def test_saved_preview_role_is_not_a_picker_selection(self):
        row = dict(present=False, video_main_type="Maya Preview / Playblast",
                   video_sub_type="Original Preview")
        for linked, uid, order, waiting, assigned in (
            (False, "", [], False, False), (False, "cached", ["cached"], False, False),
            (True, "", [], True, False), (True, "master", ["master"], True, False),
            (True, "cached", ["new"], False, False), (True, "cached", [], True, False),
            (True, "master", ["master", "master"], False, False),
            (True, "master", ["master"], False, True),
        ):
            state = dict(videos=[dict(row, video_uid=uid)], text={"SCENE_CONTEXT": "Apply the sheet."},
                         image_asset=dict(enabled=True, project_id="superwings12"),
                         picker=dict(enabled=linked, selected_video_count=len(order),
                                     ordered_video_uids=order, awaiting_data=waiting))
            machine = prompt_module._build_data_only_prompt_package(state)
            job, fields = hmb._paired_prompt_directions(machine)
            self.assertEqual(fields["SCENE_CONTEXT"], "Apply the sheet.")
            self.assertEqual(hmb._shot_primary_previews(job), ["@video1"] if assigned else [])
            instruction = hmb._with_shot_field_sources("keep", machine)
            self.assertEqual("Original Preview assignments in this Shot:" in instruction, assigned)

    def test_five_area_shot_request_and_sound_ranges_in_native_transport(self):
        from HMBSeedanceGeneration import SEEDANCE_2_5_MODEL_ID

        scope = {"enabled": True, "channel_uuid": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                 "shot_uuid": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "shot_number": 1, "shot_name": "Fixture"}
        self.node._hmb_shot_channel_subscription = lambda: scope
        self.node._hmb_revalidate_prompt_manager_owner = lambda: setattr(
            self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, self.source)
        state = prompt_module._default_widget_state()
        shot = {**scope, "number": 1, "name": "Fixture", "selected_source_uids": []}
        scene = "Hold the original camera from 2 to 4 seconds; a blue flash at 3."
        restriction = "제트는 2–4초에 대사하지 마라. 디지는 3–4초에 그대로 말한다."
        state["text"]["EMOTION_INTENT"] = "Hold Jett's existing look of concentration."
        prompt_module._merge_analysis_generated_text(state, {
            "PROJECT_STYLE_LOOK": "The selected frame has warm light.",
            "EMOTION_INTENT": "The report suggests a smile.\nIts reading is uncertain.",
            "PRESERVED_TEXT": "Unedited reading",})
        literal = '  [Screen] {{OPEN}}\u2028B\n[Dizzy] "준비됐어!"  '
        state["text"]["PRESERVED_TEXT"] = literal
        tracks = [
            {"audio": "@audio1", "enabled": True, "role": "Dialogue", "purpose": "reference", "lipsync": False,
             "ranges": [{"in_seconds": 0.5, "out_seconds": 2.5, "start_seconds": 2, "speaker_reference": {"source": "@image1"}}]},
            {"audio": "@audio2", "enabled": True, "role": "Dialogue", "purpose": "both",
             "ranges": [{"in_seconds": 8, "out_seconds": 9, "start_seconds": 3, "speaker_reference": {"source": "@image2"}}]},
            {"audio": "@audio3", "enabled": True, "role": "SFX", "purpose": "mix", "lipsync": False},
        ]
        inactive_tracks = [dict(tracks[0], enabled=False), dict(tracks[1], purpose="mix"),
                           dict(tracks[2], purpose="reference", lipsync=True)]
        for bound, project, language, model, audio, spoken in (
            (True, "superwings12", "ko", SEEDANCE_2_5_MODEL_ID, tracks, True),
            (True, "superwings12", "en", SEEDANCE_2_5_MODEL_ID, tracks, True),
            (True, "superwings12", "en", "kling-4.0", tracks, True),
            (True, "superwings12", "en", "kling-4.0", [], False),
            (True, "superwings12", "en", SEEDANCE_2_5_MODEL_ID, inactive_tracks, False),
            (False, "superwings12", "ko", "kling-4.0", tracks, False), (True, "katuri8", "", "", tracks, False),
        ):
            with self.subTest(bound=bound, project=project, language=language):
                scope["enabled"] = bound
                self.node._hmb_execution_project_id = project
                self.node._hmb_runtime_output_language = language
                state["text"]["SCENE_CONTEXT"] = scene if language == "en" and model == SEEDANCE_2_5_MODEL_ID else scene + "\n" + restriction
                state["shot"] = shot if bound else {}
                state["image_asset"] = {"enabled": bound, "project_id": project, "shot_catalog": [shot],
                    "shot_catalog_routing": {"channel_uuid": scope["channel_uuid"], "publisher_instance_uuid": scope["channel_uuid"],
                                             "generation": 1, "metadata_sha256": "a" * 64}}
                state["text"]["PRESERVED_TEXT"] = "" if model == "kling-4.0" and spoken else literal
                envelope = prompt_module._build_data_only_prompt_package(state)
                job, _ = hmb._paired_prompt_directions(envelope)
                lines = envelope.split("\n")
                speakers = [{"image": "@image1", "target_id": "Jett"}, {"image": "@image2", "target_id": "Dizzy"}]
                lines[2] = json.dumps(dict(job, images=speakers, audios=audio), ensure_ascii=False, separators=(",", ":"))
                machine = "\n".join(lines)
                self.node._hmb_runtime_prompt = machine
                doc = {"schema": "hmb-prompt-shot-document", "version": 1, "subscription": scope,
                       "visible_prompt": "human view", "machine_prompt": machine, "paired_snapshot": {"machine_prompt": machine},
                       "generation_context": {"common": {"model_id": model}}}
                source = hmb._HMBAgentShotSource(self.source, doc, scope)
                self.node._hmb_revalidate_prompt_manager_owner = lambda: setattr(
                    self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, source)
                self.node._hmb_native_calls_this_process = 0
                self.captured.clear()
                self.assertEqual(self.run_native().output, FINAL)
                texts = [m["content"] for m in self.captured[0]["messages"] if m["role"] == "user"][-1]
                text = texts if isinstance(texts, str) else "\n".join(p["text"] for p in texts if p["type"] == "text")
                self.assertIn(machine, text)
                sent_job, fields = hmb._paired_prompt_directions(text)
                self.assertEqual(sent_job["audios"], audio)
                self.assertEqual(sent_job["images"], speakers)
                self.assertEqual(fields["SCENE_CONTEXT"], state["text"]["SCENE_CONTEXT"])
                self.assertEqual(fields.get("PRESERVED_TEXT", ""), state["text"]["PRESERVED_TEXT"])
                expected = bound and project == "superwings12"
                self.assertEqual(sent_job.get("analysis_field_sources", {}), {
                    "PROJECT_STYLE_LOOK": {"source": "analysis"},
                    "EMOTION_INTENT": {"source": "artist_then_analysis", "analysis_suffix_lines": 2}} if expected else {})
                if expected:
                    self.assertIn("The PROJECT_STYLE_LOOK text is a selected analysis observation.", text)
                    self.assertIn("Apply the artist's SCENE_CONTEXT direction.", text)
                    self.assertIn("Read the final 2 lines of that field as selected analysis.", text)
                    self.assertEqual("Apply the artist's PRESERVED_TEXT direction." in text, bool(state["text"]["PRESERVED_TEXT"]))
                self.assertEqual("Staging and camera —" in text, expected)
                self.assertEqual("For dialogue entries 1, 2, preserve" in text, spoken)
                self.assertEqual("does not receive these separate recordings" in text, spoken and model == "kling-4.0")
                self.assertEqual("synchronize the speaker's mouth with its actual speech" in text, spoken and model != "kling-4.0")
                self.assertEqual("each assigned utterance" in text, spoken)
                if spoken:
                    self.assertIn("only to the named speaker, requested action and specified interval", text)
                    self.assertIn("Keep concurrent speakers and speech outside that restriction.", text)
                    self.assertIn("transcript for words and pronunciation. Never dub the line a second time.", text)
                    self.assertEqual("actual speech, timing, pauses and breaths" in text, model != "kling-4.0")
                self.assertEqual("Delivery-mix-only audio, music and sound effects do not direct mouth animation" in text, bool(expected and audio))
                self.assertNotIn("Apply the artist's VIDEO_VFX direction.", text)
                self.assertIn("@image1", self.node.parameter_output_values["output"])

    def test_signed_policy_switches_only_final_prose_in_the_native_request(self):
        node = self.node
        node._hmb_execution_project_id = "superwings12"
        original = node._hmb_policy_rules + node._hmb_binding_rules
        selector = hmb._AGENT_OUTPUT_LANGUAGE_RULESET
        if any(selector in rule for rule in node._hmb_binding_rules):
            self.assertFalse(node._hmb_has_v93_language_policy())
            user_inputs = None
            for lang in ("ko", "en", "", "ko"):
                with self.subTest(lang=lang):
                    self.captured.clear()
                    node._hmb_native_calls_this_process = 0
                    node._hmb_runtime_output_language = lang
                    self.run_native()
                    self.assert_bound()
                    messages = self.captured[0]["messages"]
                    inputs = [m for m in messages if m["role"] == "user"]
                    if user_inputs is None:
                        user_inputs = inputs
                    self.assertEqual(inputs, user_inputs)
                    self.assertNotIn(selector, json.dumps(inputs, ensure_ascii=False))
                    text = "\n".join(m["content"] for m in messages if isinstance(m["content"], str))
                    marker = f'Ruleset name: {selector}\n"{selector}" rules:\nRule #1\n'
                    self.assertEqual(text.count(marker), int(bool(lang)))
                    if lang:
                        self.assertEqual(text.split(marker)[1].splitlines()[0],
                                         {"ko": "Korean", "en": "English"}[lang])
                    self.assertEqual(node._hmb_policy_rules + node._hmb_binding_rules, original)
            node.parameter_output_values["output"] = original[-1]
            node._secure_hmb_outputs()
            self.assertNotIn(original[-1], node.parameter_output_values["output"])
            return
        self.assertTrue(node._hmb_has_v93_language_policy())
        node._hmb_runtime_output_language = "ko"
        self.run_native()
        self.assert_bound()
        korean_inputs = [m for m in self.captured[0]["messages"] if m["role"] == "user"]
        self.captured.clear()
        node._hmb_native_calls_this_process = 0  # The next shot execution gets its own native call gate.
        node._hmb_runtime_output_language = "en"
        self.run_native()
        self.assertEqual(len(self.captured), 1)
        english_request = self.captured[0]
        self.assertEqual([m for m in english_request["messages"] if m["role"] == "user"], korean_inputs)
        projected = node._hmb_runtime_rulesets([])
        effective = projected[0]["rules"] + projected[1]["rules"]
        changed = {n for n, (before, after) in enumerate(zip(original, effective, strict=True)) if after != before}
        self.assertEqual(len(changed), 2)
        self.assertEqual(sum(before.count("Korean") - after.count("Korean")
                             for before, after in zip(original, effective, strict=True)), 5)
        self.assertEqual([after.replace("English", "Korean") for before, after in zip(original, effective, strict=True)
                          if before != after], [rule for n, rule in enumerate(original) if n in changed])
        request = json.dumps(english_request, ensure_ascii=False)
        for rule in effective:
            self.assertTrue(json.dumps(rule, ensure_ascii=False)[1:-1] in request)
        self.assertIn(hmb._agent_output_language_instruction("en"), request)
        self.assertEqual(node._hmb_policy_rules + node._hmb_binding_rules, original)
        projected_rule = effective[min(changed)]
        node.parameter_output_values["output"] = projected_rule
        node._secure_hmb_outputs()
        self.assertNotIn(projected_rule, node.parameter_output_values["output"])

    def test_korean_five_prompt_fields_analysis_and_exact_dialogue_reach_native_request(self):
        fields = {
            "PROJECT_STYLE_LOOK": "슈퍼윙스의 기존 디자인과 따뜻한 노을빛을 유지하세요.",
            "SCENE_CONTEXT": "까투리가 왼쪽에서 들어와 소품을 집습니다.\n카메라는 천천히 오른쪽으로 이동합니다.",
            "EMOTION_INTENT": "처음에는 당황하고, 친구를 본 뒤 안도합니다. 과장하지 마세요.",
            "VIDEO_VFX": "@video2의 불꽃 타이밍을 참고하세요. 강도 0, 흔들림 OFF.\n이름: ‘재호’·까투리 😀",
            "PRESERVED_TEXT": '  [Dialogue] "괜찮아, 함께 가자!"\r\n[On-screen Text] “출입 금지”\n' + LITERAL,
        }
        state = prompt_module._normalize_state({"text": fields})
        restored = prompt_module._normalize_state(json.loads(prompt_module._json_dumps(state)))
        self.assertEqual(restored["text"], fields)
        machine = prompt_module._build_data_only_prompt_package(restored)
        self.node._hmb_runtime_prompt = machine
        self.snapshot["machine_sha256"] = hashlib.sha256(machine.encode("utf-8")).hexdigest()
        scope = {"enabled": True, "channel_uuid": "korean-channel", "shot_uuid": "korean-shot"}
        self.node._hmb_shot_channel_subscription = lambda: scope
        self.node._hmb_revalidate_prompt_manager_owner = lambda: setattr(
            self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, self.source)
        observation = '카메라가 왼쪽으로 움직이고, 파란 불꽃이 "두 번" 나타납니다.'
        raw = {"schema": "hmb-reference-analysis-context", "version": 1,
            "channel_uuid": scope["channel_uuid"], "shot_uuid": scope["shot_uuid"],
            "source_kind": "video", "source_reference": "@video2", "analysis_status": "completed",
            "items": [{"category": "effect_timing", "observation": observation, "start": 0, "end": 1.5}]}
        self.final_text = 'Keep the original character design. Exact dialogue: "괜찮아, 함께 가자!" On-screen text: “출입 금지”.'
        with mock.patch("_hmb_analysis_delivery.get_analysis_context", return_value=raw):
            result = self.run_native()
        self.assertEqual(len(self.captured), 1)
        user = [item for item in self.captured[0]["messages"] if item["role"] == "user"][-1]["content"]
        text = user if isinstance(user, str) else "\n".join(item["text"] for item in user if item["type"] == "text")
        self.assertIn(machine, text)
        sent_fields = json.loads(text.split(prompt_module.USER_DESCRIPTION_DATA_HEADER + "\n", 1)[1].splitlines()[0])
        for field, original in fields.items():
            self.assertEqual(sent_fields[field], original, field)
            self.assertEqual(sent_fields[field].encode("utf-8"), original.encode("utf-8"), field)
        analysis = json.loads(text.split("HMB SELECTED REFERENCE ANALYSIS (READ-ONLY SOURCE DATA):\n", 1)[1].splitlines()[0])
        self.assertEqual(analysis["items"][0]["observation"], observation)
        self.assertEqual(analysis["items"][0]["start_source_seconds"], 0)
        self.assertEqual(analysis["source_reference"], "@video2")
        self.assertIn("follow the Prompt direction", text)
        self.assertNotIn("\ufffd", text)
        self.assertEqual(result.output, self.final_text)
        self.assertEqual(self.node.parameter_output_values["output"], self.final_text)
        self.assertFalse(ATTEMPTS)


    def test_explicit_only_native_execution(self):
        self.node._clear_hmb_runtime_policy()
        self.node.set_parameter_value(hmb._AGENT_WIDGET_PARAMETER, {"execution_mode":"only"})
        self.assertTrue(self.node._hmb_native_only_enabled())
        self.assertFalse(self.node._hmb_shot_manager_enabled())
        self.assertFalse(self.node._hmb_shot_channel_subscription()["enabled"])
        self.values["prompt"] = "Direct native input"
        with mock.patch.object(self.node, "_load_hmb_rules", side_effect=AssertionError("Shot policy accessed")), mock.patch.object(self.node,"_refresh_agent_shot_route", side_effect=AssertionError("Shot route accessed")):
            asyncio.run(self.node.aprocess())
        self.assertEqual(self.node.parameter_output_values["output"], FINAL)
        self.assertEqual(len(self.captured), 1)
        body=json.dumps(self.captured[0],ensure_ascii=False)
        self.assertIn("Direct native input", body)
        self.assertIn("Keep caller-owned rule.", body)
        self.assertNotIn("private-project-scope", body)

    def test_anthropic_provider_uses_native_endpoint_and_saved_provider_key_name(self):
        provider = SimpleNamespace(type="anthropic", name="test-provider", base_url="https://offline.invalid/proxy/v1/",
                                   api_key_secret_name="SYNTHETIC_PROVIDER_KEY")
        config = model_config_for_engine_provider(provider, "claude-haiku-5-5")
        self.assertEqual(config.provider, ModelProvider.ANTHROPIC)
        self.assertEqual(native_models._anthropic_base_url(config.base_url), "https://offline.invalid/proxy")
        self.assertEqual(native_models._anthropic_base_url("https://offline.invalid/v10/"), "https://offline.invalid/v10")
        self.assertEqual(native_models._api_key_secret_name(config), "SYNTHETIC_PROVIDER_KEY")
        with mock.patch.object(native_models, "_anthropic_model", return_value=mock.sentinel.model) as build:
            self.assertIs(native_models.build_model(config), mock.sentinel.model)
            build.assert_called_once_with(config)
        legacy = model_config_from_legacy_driver({"model": config.model}, vars(provider))
        self.assertEqual(legacy.provider, ModelProvider.ANTHROPIC)
        with mock.patch.object(native_models, "_engine_provider_secret", return_value="SYNTHETIC_PROVIDER_KEY") as lookup:
            self.assertEqual(native_models._api_key_secret_name(legacy), "SYNTHETIC_PROVIDER_KEY")
            lookup.assert_called_once_with(provider.name)
        provider.type = "custom"
        self.assertEqual(model_config_for_engine_provider(provider, config.model).provider, ModelProvider.OPENAI_COMPATIBLE)

    def test_each_agent_widget_keeps_its_own_trait_and_saved_state_after_restore(self):
        rows = [f"HMB_AGENT_SHOT_ROW_{index}" for index in range(1, 6)]
        names = ["HMB_AGENT_UI", "output_language", *rows]
        for restoring in (False, True):
            if restoring:
                self.node._prepare_hmb_node_surface()
            widgets = []
            for name in names:
                with self.subTest(parameter=name, restoring=restoring):
                    parameter = self.node.get_parameter_by_name(name)
                    self.assertIsNotNone(parameter)
                    traits = parameter.find_elements_by_type(hmb.Widget)
                    self.assertEqual(len(traits), 1)
                    widgets.append(traits[0])
                    synced = ["prompt", "additional_context", "output"] if name in rows else []
                    options = parameter.ui_options
                    self.assertEqual(options["widget"], "HMBAgentLibraryWidget")
                    self.assertEqual(options["library"], "HMB_GP_Production")
                    self.assertEqual(options.get("synced_parameters", []), synced)
                    saved = [entry["trait_state"] for entry in parameter.trait_states()
                             if entry["trait_name"] == "Widget"]
                    self.assertEqual(saved, [{"name": options["widget"], "library": options["library"],
                                              "synced_parameters": synced}])
            self.assertEqual(len({id(widget) for widget in widgets}), len(names))

    def test_restore_repairs_only_broken_agent_widgets_and_keeps_shot_sync_local(self):
        names = ["HMB_AGENT_UI", "output_language", *(f"HMB_AGENT_SHOT_ROW_{i}" for i in range(1, 6))]
        fields = [self.node.get_parameter_by_name(name) for name in names]

        def widgets(field):
            return field.find_elements_by_type(hmb.Widget, find_recursively=False)

        def states():
            return [[entry["trait_state"] for entry in field.trait_states() if entry["trait_name"] == "Widget"]
                    for field in fields]

        self.node.set_parameter_value("output_language", "ko")
        original = states()
        valid = [widgets(field)[0] for field in fields]
        for field in fields[:3]:
            field.remove_trait(widgets(field)[0])
        fields[1].ui_options = {**fields[1].ui_options, "synced_parameters": ["tools"]}
        fields[3].add_trait(hmb.Widget(name="obsolete", library="other"))
        widgets(fields[4])[0].apply_state({"synced_parameters": ["tools"]})
        widgets(fields[5])[0].apply_state({"name": "obsolete", "library": "other"})
        self.assertNotEqual(states(), original)

        with mock.patch("_hmb_shot_routing.schedule_post_hydration_reconcile", return_value=False):
            self.node.after_deserialize()
            repaired = [widgets(field)[0] for field in fields]
            self.assertIs(repaired[3], valid[3])
            self.assertIs(repaired[6], valid[6])
            self.assertEqual(states(), original)
            self.node.after_deserialize()
        self.assertEqual(states(), original)
        self.assertEqual(self.node.get_parameter_value("output_language"), "ko")
        for name, field, widget in zip(names, fields, repaired):
            with self.subTest(parameter=name):
                self.assertIs(self.node.get_parameter_by_name(name), field)
                self.assertIs(widgets(field)[0], widget)
                synced = ["prompt", "additional_context", "output"] if name.startswith("HMB_AGENT_SHOT_ROW_") else []
                self.assertEqual(field.ui_options.get("synced_parameters", []), synced)

    def test_only_output_language_reaches_native_request_without_changing_the_prompt(self):
        self.node._clear_hmb_runtime_policy()
        self.node.set_parameter_value(hmb._AGENT_WIDGET_PARAMETER, {"execution_mode": "only"})
        root_names = [element.name for element in self.node.root_ui_element.children]
        language_index = root_names.index("output_language")
        self.assertEqual(root_names[language_index - 1:language_index + 2],
                         ["rulesets", "output_language", "output_schema"])
        options = self.node.root_ui_element.children[language_index].ui_options
        self.assertIs(options["expandable"], False)
        self.assertIs(options["resizable"], False)
        for key in ("height", "min_height", "max_height", "widget_height", "default_height",
                    "preferred_height", "initial_height"):
            self.assertEqual(options[key], 38)
        original_prompt = f"Keep @image1, @video1 and the exact literal {LITERAL}"
        self.values["prompt"] = original_prompt
        self.values["additional_context"] = None
        for language in ("en", "ko"):
            with self.subTest(language=language):
                self.captured.clear()
                self.node.set_parameter_value("output_language", language)
                with mock.patch.object(self.node, "_load_hmb_rules", side_effect=AssertionError("Shot policy accessed")):
                    asyncio.run(self.node.aprocess())
                self.assertEqual(len(self.captured), 1)
                request = self.captured[0]
                sent_prompt = [message["content"] for message in request["messages"] if message["role"] == "user"][-1]
                self.assertEqual(sent_prompt, original_prompt)
                instruction = hmb._agent_output_language_instruction(language)
                previous = hmb._agent_output_language_instruction("ko" if language == "en" else "en")
                body = json.dumps(request, ensure_ascii=False)
                self.assertEqual(body.count(json.dumps(instruction, ensure_ascii=False)[1:-1]), 1)
                self.assertNotIn(json.dumps(previous, ensure_ascii=False)[1:-1], body)
                self.assertIn("Keep caller-owned rule.", body)
                self.assertEqual(self.values["prompt"], original_prompt)
                self.assertNotIn("HMB final prose output language",
                                 str(self.node.parameter_output_values.get("agent")))

    def test_only_selection_replay_and_return_to_shot(self):
        node = hmb.HMBAgentLibrary(name="Replay Only")
        self.assertFalse(node._hmb_native_only_enabled())
        saved = {**node._hmb_widget_value(), "execution_mode":"only"}
        node.set_parameter_value(hmb._AGENT_WIDGET_PARAMETER, saved, initial_setup=True)
        self.assertTrue(node._hmb_native_only_enabled())
        self.assertFalse(node._hmb_shot_channel_subscription()["enabled"])
        node.set_parameter_value(hmb._AGENT_WIDGET_PARAMETER, {**saved,"execution_mode":"shot"})
        self.assertTrue(node._hmb_shot_manager_enabled())

    def test_current_structured_output_and_native_tools(self):
        self.values["output_schema"] = {"type": "object", "properties": {"instruction": {"type": "string"}},
            "required": ["instruction"], "additionalProperties": False}
        authored = deepcopy(self.values["output_schema"])
        result = self.run_native()
        self.assertEqual(result.output, {"instruction": FINAL})
        self.assertEqual(json.loads(self.node.parameter_output_values["output"]), result.output)
        # The installed Standard's StructuredDict assigns its default title;
        # all caller-authored schema fields still reach its native output tool.
        self.assertEqual(self.values["output_schema"], {**authored, "title": "output"})
        self.assert_bound()

    def test_current_native_calculator_tool_executes_and_returns_to_same_model(self):
        self.call_tool = True
        result = self.run_native()
        self.assertEqual(result.output, FINAL)
        self.assertEqual(len(self.captured), 2)
        tool_returns = [item for item in self.captured[-1]["messages"] if item["role"] == "tool"]
        self.assertEqual(len(tool_returns), 1)
        self.assertEqual(tool_returns[0]["content"], "1")
        self.assertEqual([body["model"] for body in self.captured], [VISION_MODEL_CHOICES[0]] * 2)

    def test_legacy_two_argument_literal_processor_remains_compatible(self):
        from griptape.artifacts import TextArtifact
        from griptape.structures import Agent
        from griptape.drivers.prompt.griptape_cloud_prompt_driver import GriptapeCloudPromptDriver

        legacy = Agent(prompt_driver=GriptapeCloudPromptDriver(model=VISION_MODEL_CHOICES[0], api_key="offline"))
        calls = []
        def processor(structure, value):
            calls.append(value)
            structure._execution_args = (value,)
            self.assertEqual(structure.tasks[0].input.value, LITERAL)
            self.assertIsInstance(structure.tasks[0].input, TextArtifact)
            return structure
        self.assertIs(hmb._run_native_with_literal_hmb_input(processor, legacy, LITERAL), legacy)
        self.assertEqual(calls, [LITERAL])
        self.assertNotIn("_process_task_input", legacy.tasks[0].__dict__)

    def test_current_native_cancellation_uses_standard_runner(self):
        self.slow = True
        start = time.monotonic()
        self.assertIsNone(self.run_native())
        self.assertLess(time.monotonic() - start, 2)
        self.assertEqual(len(self.captured), 1)
        self.assertNotIn(FINAL, str(self.node.parameter_output_values))

    def test_unknown_native_endpoint_remains_text_only(self):
        self.values["model"] = ModelConfig(provider=ModelProvider.OPENAI_COMPATIBLE,
            model=VISION_MODEL_CHOICES[0], base_url="https://offline-fixture.invalid/v1", api_key="offline-never-sent")
        result = self.run_native()
        self.assertEqual(result.output, FINAL)
        self.assert_bound()

    def test_verified_shot_missing_image_keeps_text_inference(self):
        machine = self.node._hmb_runtime_prompt
        missing = str(Path(self.temporary.name) / "unavailable.png")
        self.snapshot["images"][0]["token"] = "@image1"
        self.snapshot["images"].append({"token": "@image2", "source": missing, "role": "character"})
        self.snapshot["registered_project_images"] = {"@image2": missing}
        subscription = {"channel_uuid": "fixture-channel", "shot_uuid": "fixture-shot"}
        document = {"schema": "hmb-prompt-shot-document", "version": 1, "subscription": subscription,
                    "visible_prompt": "human view", "machine_prompt": machine, "paired_snapshot": {"machine_prompt": machine},
                    "reference_media": self.snapshot}
        source = hmb._HMBAgentShotSource(self.source, document, subscription)
        setattr(self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, source)
        with mock.patch.object(media, "augment_prompt", side_effect=AssertionError("media access")):
            self.assertEqual(self.run_native().output, FINAL)
        self.assert_bound()

    def test_private_local_image_is_not_read_for_inference(self):
        private_image = Path(self.temporary.name) / "private-image.png"
        private_image.write_bytes(self.image.read_bytes())
        self.snapshot["images"][0]["source"] = str(private_image)
        with mock.patch.object(media, "augment_prompt", side_effect=AssertionError("media access")):
            self.assertEqual(self.run_native().output, FINAL)
        self.assert_bound()

    def test_untrusted_state_shape_cannot_activate_binary_transport(self):
        state = SimpleNamespace(model=ModelConfig(provider=ModelProvider.GRIPTAPE_CLOUD, model=VISION_MODEL_CHOICES[0]))
        self.assertFalse(media.driver_accepts_images(state))
        actual = AgentState(model=state.model)
        self.assertTrue(media.driver_accepts_images(actual))
        actual.model.base_url = "https://offline-fixture.invalid"
        self.assertFalse(media.driver_accepts_images(actual))


    def test_selected_analysis_is_private_context_for_agent_even_with_generator(self):
        from _hmb_analysis_delivery import analysis_delivery_context

        scope = {"enabled": True, "channel_uuid": "fixture-channel", "shot_uuid": "fixture-shot"}
        self.node._hmb_shot_channel_subscription = lambda: scope
        self.node._hmb_shot_generator = object()
        # This fixture exercises the model transport without a registered graph.
        # Production revalidation supplies the verified source at this boundary.
        self.node._hmb_revalidate_prompt_manager_owner = lambda: setattr(
            self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, self.source)
        raw = {
            "schema": "hmb-reference-analysis-context", "version": 1,
            "channel_uuid": scope["channel_uuid"], "shot_uuid": scope["shot_uuid"],
            "source_reference": "@video2", "source_id": "video:" + "a" * 64,
            "source_origin": "prompt", "analysis_status": "completed", "original_requested": True,
            "source_kind": "video", "items": [
                {"category": "effect_timing", "observation": "Isolated synthetic blue pulse",
                 "start": 0.25, "end": 0.75, "source": "PRIVATE-LOCAL-PATH"},
                {"category": "not-selected-or-supported", "observation": "REJECT-ME"},
            ],
        }
        with mock.patch("_hmb_analysis_delivery.get_analysis_context", return_value=raw) as getter:
            self.assertEqual(self.run_native().output, FINAL)
        getter.assert_called_once_with(self.source, channel_uuid="fixture-channel",
                                       shot_uuid="fixture-shot", destination="agent")
        self.assert_bound()
        serialized = json.dumps(self.captured[0], ensure_ascii=False)
        self.assertIn("Isolated synthetic blue pulse", serialized)
        self.assertIn("start_source_seconds", serialized)
        self.assertIn("source_reference", serialized)
        self.assertIn("@video2", serialized)
        self.assertIn("completed", serialized)
        self.assertIn("analysis_evidence", serialized)
        self.assertNotIn("PRIVATE-LOCAL-PATH", serialized)
        self.assertNotIn("REJECT-ME", serialized)
        self.assertEqual(self.values["prompt"], "human view")
        raw.update(source_reference="@video2\nPRIVATE-LOCAL-PATH", source_id="C:/private/source.mov",
                   original_requested=False)
        with mock.patch("_hmb_analysis_delivery.get_analysis_context", return_value=raw):
            bounded = analysis_delivery_context(self.source, channel_uuid="fixture-channel",
                                               shot_uuid="fixture-shot", destination="agent")
        self.assertNotIn("source_reference", bounded)
        self.assertNotIn("source_id", bounded)
        self.assertFalse(bounded["original_requested"])
        raw["shot_uuid"] = "different-shot"
        with mock.patch("_hmb_analysis_delivery.get_analysis_context", return_value=raw):
            self.assertEqual(analysis_delivery_context(self.source, channel_uuid="fixture-channel",
                                                       shot_uuid="fixture-shot", destination="agent"), {})

    def audio_original_fixture(self):
        scope = {"enabled": True, "channel_uuid": "fixture-channel", "shot_uuid": "fixture-shot"}
        self.node._hmb_shot_channel_subscription = lambda: scope
        self.node._hmb_shot_generator = object()
        self.node._hmb_revalidate_prompt_manager_owner = lambda: setattr(
            self.node, hmb._VERIFIED_PROMPT_SOURCE_ATTRIBUTE, self.source)
        path = Path(self.temporary.name) / "original.wav"
        with wave.open(str(path), "wb") as sound:
            sound.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            sound.writeframes(b"\x10\x00" * 16000)
        return {"kind": "audio", "path": str(path), "source_id": "fixture-audio", "start": .1, "end": .6}

    def test_analysis_audio_keeps_agent_text_only(self):
        original = self.audio_original_fixture()
        self.values["model"] = "gemini-2.5-flash"
        with mock.patch("_hmb_analysis_delivery.get_analysis_originals", return_value=[original]) as getter:
            self.assertEqual(self.run_native().output, FINAL)
        getter.assert_not_called()
        user = [msg for msg in self.captured[0]["messages"] if msg["role"] == "user"][-1]
        content = user["content"]
        self.assertTrue(isinstance(content, str) or all(p["type"] == "text" for p in content))
        self.assertNotIn(original["path"], str(user))


    def test_text_model_can_infer_without_analyzer_audio(self):
        original = self.audio_original_fixture()
        self.values["model"] = "claude-sonnet-5"
        with mock.patch("_hmb_analysis_delivery.get_analysis_originals", return_value=[original]) as getter:
            self.assertEqual(self.run_native().output, FINAL)
        getter.assert_not_called()
        user = [msg for msg in self.captured[0]["messages"] if msg["role"] == "user"][-1]
        content = user["content"]
        self.assertTrue(isinstance(content, str) or all(p["type"] == "text" for p in content))
        self.assertNotIn(original["path"], str(user))


if __name__ == "__main__":
    unittest.main(verbosity=2)
