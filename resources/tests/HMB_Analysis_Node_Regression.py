from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(os.environ.get("HMB_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve()
sys.path.insert(0, str(ROOT))

import HMBAnalysisAgent as analysis
import _hmb_analysis_delivery as delivery


class PromptFixture:
    def __init__(self, path):
        self.path = path
        self.source_id = "video:sample"
        self.reference = "@video2"

    def _hmb_analysis_catalog(self):
        return {"channel_uuid": "channel", "shots": [
            {"number": i, "shot_uuid": f"shot-{i}", "name": f"Shot {i}"} for i in range(1, 6)]}

    def _hmb_analysis_sources_for(self, *, channel_uuid, shot_uuid):
        return [{"kind": "video", "source_id": self.source_id, "name": "example.mov"}]

    def _hmb_analysis_reference_for(self, *, channel_uuid, shot_uuid, kind, source_id):
        if channel_uuid == "channel" and shot_uuid in {"shot-1", "shot-2"} and kind == "video" and source_id == self.source_id:
            return {"kind": kind, "source_id": source_id, "name": "example.mov", "path": str(self.path),
                    "shot_reference": self.reference}
        return {}

    _hmb_analysis_upstream_sources_for = _hmb_analysis_sources_for
    _hmb_analysis_upstream_reference_for = _hmb_analysis_reference_for

    def _hmb_analysis_originals_for(self, *, channel_uuid, shot_uuid):
        if channel_uuid != "channel" or shot_uuid not in {"shot-1", "shot-2"}:
            return []
        return [
            {"kind": "video", "path": str(self.path), "source_id": self.source_id,
             "shot_reference": "@video2", "name": "example.mov"},
            {"kind": "audio", "path": str(self.path.with_suffix(".wav")), "source_id": "audio:fixture",
             "name": "example.wav", "start_seconds": 1, "end_seconds": 3},
        ]


class AnalysisNodeRegression(unittest.TestCase):
    def setUp(self):
        working = tempfile.TemporaryDirectory()
        self.addCleanup(working.cleanup)
        self.path = Path(working.name) / "sample.mov"
        self.path.write_bytes(b"synthetic path for the scope fixture")
        self.prompt = PromptFixture(self.path)
        self.prompt._hmb_apply_analysis_fields = mock.Mock(return_value=True)
        self.node = self.make_node()
        self.nodes = [self.prompt, self.node]
        registry = {"HMBPromptLibrary": PromptFixture, "HMBAnalysisAgent": analysis.HMBAnalysisAgent}
        for patch in (
            mock.patch.object(delivery, "_registered_node_class", side_effect=registry.get),
            mock.patch.object(delivery, "_same_flow_nodes", side_effect=lambda node: ("flow", self.nodes) if node in self.nodes else ("", [])),
            mock.patch.object(analysis, "_registered_node_class", side_effect=registry.get),
            mock.patch.object(analysis, "_same_flow_nodes", side_effect=lambda node: ("flow", self.nodes) if node in self.nodes else ("", [])),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_absent_optional_analyzer_preserves_prompt_originals_and_does_not_load_its_class(self):
        self.nodes.remove(self.node)
        sources = [
            {"kind": "image", "path": str(self.path.with_name(f"ref-{i}.png")), "shot_reference": f"@image{i}"}
            for i in range(1, 8)
        ]
        scope = {"channel_uuid": "channel", "shot_uuid": "shot-1"}
        def registered(name):
            self.assertEqual(name, "HMBPromptLibrary")
            return PromptFixture

        with (mock.patch.dict(sys.modules, {"HMBAnalysisAgent": None}),
              mock.patch.object(delivery, "_registered_node_class", side_effect=registered),
              mock.patch.object(self.prompt, "_hmb_analysis_originals_for", return_value=sources)):
            for role in ("before", "after"):
                asyncio.run(delivery.prepare_analysis_for_run(self.prompt, **scope, role=role))
            delivery.schedule_analysis_refresh(self.prompt)
            self.assertEqual(delivery.analysis_render_input_preview(self.prompt, **scope), {})
            self.assertEqual(delivery.analysis_delivery_context(self.prompt, **scope, destination="agent"), {})
            self.assertFalse(delivery.analysis_results_only(self.prompt, **scope))
            originals = delivery.analysis_originals(self.prompt, **scope)
            self.assertEqual([(r["path"], r["shot_reference"]) for r in originals],
                             [(r["path"], r["shot_reference"]) for r in sources])

    @staticmethod
    def make_node():
        node = object.__new__(analysis.HMBAnalysisAgent)
        node.name = f"Fixture Analysis {id(node)}"
        node._lock = threading.RLock()
        node._active = ("", "")
        node._slots = {}
        node._retired_slots = {}
        node._hmb_analysis_receipts = {}
        node._revision = 0
        node._job = None
        node._model_choices = {}
        node._sources = []
        node._selected_source = {}
        node._preview_request = None
        node._preview_task = None
        node._hmb_node_deleted = False
        node._syncing = False
        node._publish = mock.Mock()
        node._hmb_schedule_analysis_refresh = mock.Mock()
        return node

    def pick(self, shot="shot-1", guidance=""):
        return self.node._hmb_pick_prompt_reference(self.prompt, channel_uuid="channel", shot_uuid=shot,
            kind="video", source_id=self.prompt.source_id, guidance=guidance)

    def command(self, action, **fields):
        self.node._run_command({"action": action, "channel_uuid": "channel", "shot_uuid": "shot-1",
            "revision": self.node._revision, **fields})

    def send(self, node=None, *, shot="shot-1", **fields):
        node = self.node if node is None else node
        slot = node._slots[analysis._scope("channel", shot)]
        node._run_command({"action": "send", "channel_uuid": "channel", "shot_uuid": shot,
            "revision": node._revision, "role": analysis._analysis_role(node), "source_id": slot["source_id"],
            "cache_key": slot["result"]["cache_key"], "categories": slot["categories"], **fields})

    def context(self, destination, shot="shot-1"):
        return analysis.get_analysis_context(self.prompt, channel_uuid="channel", shot_uuid=shot, destination=destination)

    def set_fixture_result(self, node=None):
        key = analysis._scope("channel", "shot-1")
        node = self.node if node is None else node
        node._slots[key].update(result=analysis._result({"kind": "video", "cache_key": "a" * 64,
            "source_digest": hashlib.sha256(self.path.read_bytes()).hexdigest(),
            "model": "gemini-2.5-flash", "range": {"start": 0, "end": 1},
            "observations": {
                "camera": [{"observation": "Fixture camera", "start": 0}],
                "effect_shape": [{"observation": "Fixture effect"}],
                "effect_timing": [{"observation": "Fixture timing", "start": 0.1, "end": 0.8}],
            }}, "video"),
            stamp=analysis._source_stamp(self.prompt._hmb_analysis_reference_for(channel_uuid="channel",
                shot_uuid="shot-1", kind="video", source_id=self.prompt.source_id)))

    def test_unsent_preview_cannot_be_delivered_by_stage_reopen_or_stale_button(self):
        from HMBPromptLibrary import HMBPromptLibrary

        scope = dict(channel_uuid="channel", shot_uuid="shot-1")
        key = analysis._scope("channel", "shot-1")
        before = self.make_node()
        before._role = "before"
        self.nodes.append(before)
        for node in (before, self.node):
            self.assertTrue(node._hmb_pick_prompt_reference(self.prompt, **scope, kind="video",
                source_id=self.prompt.source_id))
            self.set_fixture_result(node)
            role = analysis._analysis_role(node)
            node._run_command(dict(action="delivery", **scope, revision=node._revision, categories=["camera"]))
            slot = node._slots[key] = analysis._normalize_slot(node._slots[key])
            self.assertFalse(slot["applied"] or slot["prompt_applied"] or slot["send_agent"])
            self.assertTrue(slot["result"])
            sent = dict(action="send", **scope, revision=node._revision, role=role,
                        source_id=slot["source_id"], cache_key=slot["result"]["cache_key"])
            saved = copy.deepcopy(slot)
            for field, value in (("role", "after" if role == "before" else "before"),
                                 ("source_id", "video:other"), ("cache_key", "0" * 64),
                                 ("shot_uuid", "shot-2"), ("channel_uuid", "other"), ("revision", -1)):
                with self.subTest(role=role, stale=field), self.assertRaises(analysis._AnalysisStateError):
                    node._run_command({**sent, field: value})
            for field in ("role", "source_id", "cache_key"):
                with self.subTest(role=role, missing=field), self.assertRaises(analysis._AnalysisStateError):
                    node._run_command({k: v for k, v in sent.items() if k != field})
            self.assertEqual(node._slots[key], saved)
        self.assertEqual(self.context("agent"), {})
        self.assertEqual(delivery.active_analysis_routes(self.prompt, "channel", "shot-1"), {})
        self.assertEqual(delivery.analysis_render_input_preview(self.prompt, **scope), {})
        with mock.patch("_hmb_reference_analysis.reference_source_digest") as read, \
             mock.patch("_hmb_reference_analysis.analyze_reference") as analyze:
            asyncio.run(HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope, for_agent=True))
            read.assert_not_called()
            analyze.assert_not_called()
        self.prompt._hmb_apply_analysis_fields.assert_not_called()

    def test_rejected_send_preserves_preview_and_previous_delivery(self):
        self.node._role = "before"
        self.assertTrue(self.pick())
        self.set_fixture_result()
        key = analysis._scope("channel", "shot-1")
        self.send()
        self.command("set_field", field="PRESERVED_TEXT", text="New line")
        snapshot = copy.deepcopy(self.node._slots[key])
        self.prompt._hmb_apply_analysis_fields.reset_mock()
        self.prompt._hmb_apply_analysis_fields.return_value = False
        with self.assertRaises(analysis._AnalysisStateError):
            self.send()
        self.prompt._hmb_apply_analysis_fields.assert_called_once()
        self.assertEqual(self.node._slots[key], snapshot)
        self.assertNotEqual(snapshot["field_overrides"], snapshot["delivered"]["field_overrides"])
        self.prompt._hmb_apply_analysis_fields.return_value = True
        self.path.write_bytes(self.path.read_bytes()[::-1])
        with mock.patch.object(analysis, "_source_stamp", return_value=snapshot["stamp"]), \
             self.assertRaises(analysis._AnalysisStateError):
            self.send()
        self.prompt._hmb_apply_analysis_fields.assert_called_once()
        self.assertEqual(self.node._slots[key], snapshot)

    def test_send_rechecks_picker_binding_after_reading_original(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        previous = copy.deepcopy(self.node._slots)

        def replace_binding(path, kind):
            self.prompt.source_id = "video:replacement"
            return hashlib.sha256(self.path.read_bytes()).hexdigest()

        with mock.patch("_hmb_reference_analysis.reference_source_digest", side_effect=replace_binding), \
             self.assertRaises(analysis._AnalysisStateError):
            self.send()
        self.assertEqual(self.node._slots, previous)
        self.assertEqual(self.context("agent"), {})

    def test_new_guidance_or_range_keeps_last_sent_result_until_reviewed(self):
        self.assertTrue(self.pick(guidance="first"))
        self.set_fixture_result()
        self.send(categories=["camera"])
        scope = dict(channel_uuid="channel", shot_uuid="shot-1")
        key = analysis._scope("channel", "shot-1")
        sent = self.context("agent")
        preview = analysis.analysis_render_input_preview(self.prompt, **scope)
        self.command("configure", guidance="second", frame_ranges=[{"start": 3, "end": 7}])
        self.assertFalse(self.node._slots[key]["result"])
        self.node._slots[key] = analysis._normalize_slot(self.node._slots[key])
        self.assertEqual(self.context("agent"), sent)
        self.assertEqual(analysis.analysis_render_input_preview(self.prompt, **scope), preview)
        self.set_fixture_result()
        self.assertFalse(analysis._preview_sent(self.node._slots[key], "after"))
        self.assertEqual(self.context("agent"), sent)
        self.send(categories=["effect_shape"])
        self.assertEqual(self.context("agent")["items"][0]["category"], "effect_shape")

    def test_pair_assigns_free_role_and_rejects_duplicate_role_change(self):
        self.node._role = None
        other = self.make_node()
        other._role = None
        self.nodes.append(other)
        self.node._ensure_registered_role()
        other._ensure_registered_role()
        self.assertEqual(self.node._role_options(), ("after", ["after"], False))
        self.assertEqual(other._role_options(), ("before", ["before"], False))
        with self.assertRaises(analysis._AnalysisStateError):
            other._run_command({"action": "set_role", "role": "after", "revision": other._revision})
        self.assertEqual(other._role, "before")

    def test_after_analysis_check_requires_current_text_and_rejects_originals(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.send(categories=["camera"], results_only=False)
        scope = {"channel_uuid": "channel", "shot_uuid": "shot-1"}
        agent = mock.Mock()
        agent._hmb_manager_prompt_owner.return_value = self.prompt
        self.prompt._hmb_connected_shot_agents = lambda: [agent]
        context, originals, receipt = delivery.read_analysis_for_agent(self.prompt, **scope)
        self.assertTrue(context)
        self.assertEqual(originals, [])
        generator_originals = self.prompt._hmb_analysis_originals_for(**scope)
        self.assertTrue(generator_originals)
        self.assertIsNotNone(receipt)
        request = dict(scope, agent=agent, analysis=context, originals=originals, receipt=receipt)
        self.assertFalse(self.node._hmb_analysis_shot_received("after","channel","shot-1"))
        for wrong in ({"agent": object()}, {"shot_uuid": "shot-2"},
                      {"originals": generator_originals}, {"analysis": {}}):
            self.assertFalse(delivery.acknowledge_analysis_for_agent(self.prompt, **{**request, **wrong}))
        self.assertTrue(delivery.acknowledge_analysis_for_agent(self.prompt, **request))
        before = self.node._publish.call_count
        self.assertTrue(delivery.acknowledge_analysis_for_agent(self.prompt, **request))
        self.assertEqual(self.node._publish.call_count, before)
        self.assertTrue(self.node._hmb_analysis_shot_received("after","channel","shot-1"))
        self.assertFalse(self.node._hmb_analysis_shot_received("after","channel","shot-2"))
        self.command("delivery", categories=["effect_shape"])
        self.assertEqual(self.context("agent")["items"][0]["category"], "camera")
        self.send()
        self.assertFalse(delivery.acknowledge_analysis_for_agent(self.prompt, **request))
        self.assertFalse(self.node._hmb_analysis_shot_received("after","channel","shot-1"))

    def test_page_switch_uses_prepared_exact_shot_without_original_io(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        saved = copy.deepcopy(self.node._slots)
        prepared = self.prompt._hmb_analysis_originals_for(channel_uuid="channel", shot_uuid="shot-1")
        for role, getter in (("after", "_hmb_analysis_preview_sources_for"),
                             ("before", "_hmb_analysis_upstream_preview_sources_for")):
            self.node._role = role
            with mock.patch.object(self.prompt, getter, create=True, return_value=prepared) as display, \
                 mock.patch.object(self.node, "_resolve_source", side_effect=AssertionError("page hydrated originals")), \
                 mock.patch.object(analysis, "_source_stamp", side_effect=AssertionError("page performed file IO")), \
                 mock.patch.object(self.node, "_queue_preview"):
                self.command("select_shot")
                display.assert_called_once_with(channel_uuid="channel", shot_uuid="shot-1")
                self.assertEqual(self.node._selected_source["source_id"], self.prompt.source_id)
                self.assertEqual(self.node._slots, saved)

    def test_missing_prepared_page_does_not_destroy_saved_result(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        saved = copy.deepcopy(self.node._slots)
        with mock.patch.object(self.prompt, "_hmb_analysis_preview_sources_for", create=True, return_value=[]), \
             mock.patch.object(self.node, "_resolve_source", side_effect=AssertionError("page hydrated originals")):
            self.command("select_shot")
        self.assertEqual(self.node._selected_source, {})
        self.assertEqual(self.node._slots, saved)

    def test_preview_cache_is_exact_role_path_stamp_and_range(self):
        self.assertTrue(self.pick())
        slot = self.node._slots[analysis._scope("channel", "shot-1")]
        prepared = self.prompt._hmb_analysis_originals_for(channel_uuid="channel", shot_uuid="shot-1")
        self.node._role = "after"
        identity = (("channel", "shot-1"), "after", "video", self.prompt.source_id, str(self.path),
                    tuple(slot["stamp"] or slot["original_stamp"]), slot["start"], slot["end"])
        self.node._preview_cache = {identity: {"preview_url": "fixture.mp4", "frame_count": 240, "frame_rate": 24}}
        with mock.patch.object(self.prompt, "_hmb_analysis_preview_sources_for", create=True, return_value=prepared), \
             mock.patch.object(self.node, "_queue_preview") as queue:
            self.command("select_shot")
            queue.assert_not_called()
            self.assertEqual(self.node._selected_source["frame_count"], 240)
            # A replaced original at the same path must never reuse the preview.
            slot["stamp"] = ["changed"]
            self.command("select_shot")
            queue.assert_called_once()

    def test_prepared_page_never_authorizes_missing_original_analysis(self):
        self.assertTrue(self.pick())
        prepared = self.prompt._hmb_analysis_originals_for(channel_uuid="channel", shot_uuid="shot-1")
        with mock.patch.object(self.prompt, "_hmb_analysis_preview_sources_for", create=True, return_value=prepared), \
             mock.patch.object(self.prompt, "_hmb_analysis_reference_for", return_value={}), \
             mock.patch.object(self.node, "_start_analysis") as start:
            self.command("select_shot")
            with self.assertRaises(analysis._AnalysisStateError):
                self.command("analyze", confirmed_paid=True)
            start.assert_not_called()

    def test_prompt_classification_is_shared_by_all_projects_and_display_pages(self):
        expected = {
            "PROJECT_STYLE_LOOK": {"lighting_reference", "color_look"},
            "SCENE_CONTEXT": {"composition", "appearance", "camera", "motion", "cut_timing",
                              "audio_content", "audio_effects", "audio_rhythm", "audio_timing"},
            "EMOTION_INTENT": {"character_pose", "audio_delivery"},
            "PRESERVED_TEXT": set(),
            "VIDEO_VFX": {"effect_shape", "effect_timing"},
        }
        self.assertEqual(set().union(*expected.values()), set().union(*analysis.ANALYSIS_CATEGORIES.values()))
        for kind, keys in analysis.ANALYSIS_CATEGORIES.items():
            slot = {**analysis._default_slot(), "kind": kind, "result": {"observations": {
                k: [{"observation": f"<{k}>", "interpretation": f"guess-{k}"}] for k in keys}}}
            for profile in ("default", "superwings12", "Katuri8", "Dinoster5", "other"):
                page = self.node._public_slot(slot, "before", profile)
                self.assertEqual(page["fields"], analysis._prompt_result_fields(slot))
                for field, assigned in expected.items():
                    self.assertEqual({k for k in keys if f"<{k}>" in page["fields"][field]}, assigned & set(keys))
                    self.assertEqual({k for k, v in page["category_fields"].items() if v == field}, assigned & set(keys))
                self.assertEqual(page["fields"]["PRESERVED_TEXT"], "")
                self.assertNotIn("guess-", page["fields"]["SCENE_CONTEXT"])
                self.assertNotIn("fields", self.node._public_slot(slot, "after", profile))
            slot["categories"] = [keys[0]]
            slot["field_overrides"] = {"PRESERVED_TEXT": "  [Dialogue] Keep this!  "}
            fields = analysis._prompt_result_fields(slot)
            self.assertEqual(fields["PRESERVED_TEXT"], "  [Dialogue] Keep this!  ")
            self.assertFalse(any(f"<{k}>" in str(fields) for k in keys[1:]))

    def test_long_camera_notes_keep_motion_and_last_cut_in_scene(self):
        slot = {**analysis._default_slot(), "kind": "video", "result": {"observations": {
            key: [{"observation": f"{key}-{i} " + "x" * 450, "interpretation": "", "start_frame": i}
                  for i in range(12)] for key in ("camera", "motion", "cut_timing")}}}
        fields = analysis._prompt_result_fields(slot)
        self.assertLessEqual(len(fields["SCENE_CONTEXT"]), 6000)
        self.assertIn("camera-0 ", fields["SCENE_CONTEXT"])
        self.assertIn("motion-11 ", fields["SCENE_CONTEXT"])
        self.assertIn("cut_timing-11 ", fields["SCENE_CONTEXT"])
        self.assertEqual(fields["VIDEO_VFX"], "")

    def test_before_cached_analysis_and_field_edits_require_send_and_keep_after_delivery(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.send(results_only=True, categories=["camera"])
        before = self.make_node()
        before._role = "before"
        self.nodes.append(before)
        self.assertTrue(before._hmb_pick_prompt_reference(self.prompt, channel_uuid="channel",
            shot_uuid="shot-1", kind="video", source_id=self.prompt.source_id))
        self.set_fixture_result(before)
        key = analysis._scope("channel", "shot-1")
        slot = before._slots[key]
        slot["model"] = slot["result"]["model"] = "gemini-4-argon"
        before._start_analysis(self.prompt, "channel", "shot-1", copy.deepcopy(slot),
            before._resolve_source(self.prompt, "channel", "shot-1", slot), {"confirmed_paid": True})
        self.prompt._hmb_apply_analysis_fields.assert_not_called()
        self.assertFalse(before._slots[key]["prompt_applied"])
        self.send(before)
        channel, shot, fields = self.prompt._hmb_apply_analysis_fields.call_args.args
        self.assertEqual((channel, shot), ("channel", "shot-1"))
        self.assertIn("Fixture camera", fields["SCENE_CONTEXT"])
        self.assertNotIn("Fixture camera", fields["VIDEO_VFX"])
        self.assertIn("Fixture effect", fields["VIDEO_VFX"])
        self.assertEqual(fields["PRESERVED_TEXT"], "")
        restored = analysis._normalize_slot(before._slots[key])
        self.assertTrue(analysis._preview_sent(restored, "before"))
        restored["delivered"].pop("prompt_fields_sha256")
        self.assertFalse(analysis._preview_sent(analysis._normalize_slot(restored), "before"))
        self.assertTrue(before._slots[key]["prompt_applied"])  # Legacy host accepted the explicit send.
        self.assertFalse(before._hmb_analysis_shot_received("before", channel, shot))
        legacy_view = before._public_slot(restored, "before", "default")
        self.assertFalse(legacy_view["sent"])
        self.assertIn("수신 확인을 지원하지", legacy_view["prompt_feedback"])
        self.prompt._hmb_analysis_fields_sha256 = mock.Mock(
            return_value=delivery.analysis_payload_sha256({k: v for k, v in fields.items() if v}))
        self.send(before)
        self.assertTrue(before._hmb_analysis_shot_received("before", channel, shot))
        self.prompt._hmb_analysis_fields_sha256.return_value = "changed"
        self.assertFalse(before._hmb_analysis_shot_received("before", channel, shot))
        authored = "[Dialogue]  Exact punctuation!  "
        prior_calls = self.prompt._hmb_apply_analysis_fields.call_count
        before._run_command({"action": "set_field", "field": "PRESERVED_TEXT", "text": authored,
            "channel_uuid": channel, "shot_uuid": shot, "revision": before._revision})
        self.assertEqual(self.prompt._hmb_apply_analysis_fields.call_count, prior_calls)
        self.send(before)
        self.assertEqual(self.prompt._hmb_apply_analysis_fields.call_args.args[-1]["PRESERVED_TEXT"], authored)
        restored = analysis._normalize_slot(before._slots[key])
        self.assertEqual(restored["field_overrides"]["PRESERVED_TEXT"], authored)
        self.send(before, field="PRESERVED_TEXT", text=authored + "edited")
        self.assertEqual(self.prompt._hmb_apply_analysis_fields.call_args.args[-1]["PRESERVED_TEXT"], authored + "edited")
        self.assertEqual([row["category"] for row in self.context("agent")["items"]], ["camera"])
        self.assertEqual(analysis.get_analysis_originals(self.prompt, channel_uuid=channel, shot_uuid=shot), [])
        self.nodes.remove(self.node)
        self.assertEqual(self.context("agent"), {})
        self.assertEqual(len(analysis.get_analysis_originals(self.prompt, channel_uuid=channel, shot_uuid=shot)), 2)

    def test_legacy_hydration_and_conflict_recovery_preserve_saved_slots(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.send()
        legacy = self.make_node()
        legacy._role = "before"
        payload = {"schema": analysis._SCHEMA, "version": 1, "active": ["channel", "shot-1"],
                   "slots": copy.deepcopy(self.node._slots)}
        key = analysis._scope("channel", "shot-1")
        payload["slots"][key].pop("delivered")
        with mock.patch.object(analysis.DataNode, "set_parameter_value"):
            legacy.set_parameter_value(analysis.STATE, payload, initial_setup=True)
        self.assertEqual(legacy._role, "after")
        self.assertTrue(legacy._slots[key]["result"])
        self.assertFalse(legacy._slots[key]["send_agent"] or legacy._slots[key]["applied"])
        self.nodes.append(legacy)
        self.assertEqual(legacy._role_options(), ("after", ["after", "before"], True))
        self.assertEqual(self.context("agent"), {})
        saved = copy.deepcopy(legacy._slots)
        legacy._run_command({"action": "set_role", "role": "before", "revision": legacy._revision})
        self.assertEqual(legacy._slots, saved)
        self.assertTrue(self.context("agent"))
        self.prompt._hmb_apply_analysis_fields.assert_not_called()

    def test_before_source_result_survives_switch_to_after_catalog_without_that_source(self):
        self.node._role = "before"
        self.assertTrue(self.pick())
        self.set_fixture_result()
        saved = copy.deepcopy(self.node._slots)
        with mock.patch.object(self.prompt, "_hmb_analysis_reference_for", return_value={}):
            self.node._run_command({"action": "set_role", "role": "after", "revision": self.node._revision})
            self.node._refresh_sources()
            self.assertEqual(self.context("agent"), {})
        self.assertEqual(self.node._slots, saved)

    def test_model_helpers_follow_live_sdk_registration_across_agent_reload(self):
        name = "test_dynamic_shot_agent"
        fallback = SimpleNamespace()
        with mock.patch.dict(sys.modules, {"HMBAgentLibrary": fallback}):
            self.assertIs(analysis._shot_agent_module(), fallback)
            for _ in range(2):
                agent = type("HMBAgentLibrary", (), {"__module__": name})
                module = SimpleNamespace(HMBAgentLibrary=agent)
                sys.modules[name] = module
                with mock.patch.object(analysis, "_registered_node_class", return_value=agent):
                    self.assertIs(analysis._shot_agent_module(), module)
                    sys.modules[name] = SimpleNamespace(HMBAgentLibrary=object)
                    self.assertIs(analysis._shot_agent_module(), fallback)

    def test_new_analysis_defaults_to_carbon_and_preserves_selected_model(self):
        self.assertTrue(self.pick())
        key = analysis._scope("channel", "shot-1")
        self.assertEqual(self.node._slots[key]["model"], "gemini-4-carbon")
        with mock.patch.object(self.node, "_start_analysis") as start:
            self.command("analyze", confirmed_paid=True, full_video=True)
            self.assertEqual(start.call_args.args[3]["model"], "gemini-4-carbon")
        for model in ("gemini-4-argon", ""):
            self.command("configure", model=model, full_video=True)
            self.command("configure", guidance="Preserve selection", full_video=True)
            slot = self.node._slots[key]
            self.assertEqual(slot["model"], model)
            self.assertEqual(analysis._normalize_slot(slot)["model"], model)

    def test_retired_explicit_model_restores_as_default_without_losing_result(self):
        self.assertTrue(self.pick(guidance="Saved instructions"))
        self.set_fixture_result()
        slot = self.node._slots[analysis._scope("channel", "shot-1")]
        slot["model"] = "gemini-2.5-flash"
        normalized = analysis._normalize_slot(slot)
        self.assertEqual(normalized["model"], "")
        self.assertEqual(normalized["result"], slot["result"])
        self.assertEqual(normalized["stamp"], slot["stamp"])
        self.assertEqual(normalized["guidance"], "Saved instructions")
        self.assertFalse(normalized["applied"])

    def test_exact_shot_and_selected_destinations(self):
        self.assertTrue(self.pick(guidance="Use only the effect cues"))
        self.set_fixture_result()
        self.assertEqual(self.context("agent"), {})
        self.send()
        self.assertEqual([item["category"] for item in self.context("agent")["items"]],
                         ["camera", "effect_shape", "effect_timing"])
        self.command("delivery", categories=["effect_shape", "effect_timing"])
        self.assertEqual(len(self.context("agent")["items"]), 3)
        self.send()
        agent = self.context("agent")
        self.assertEqual([item["category"] for item in agent["items"]], ["effect_shape", "effect_timing"])
        self.assertEqual(agent["items"][1]["start"], 0.1)
        self.assertNotIn("guidance", agent)
        self.assertNotIn("path", agent)
        self.assertEqual(agent["source_reference"], "@video2")
        self.assertEqual(agent["source_id"], self.prompt.source_id)
        self.assertEqual(agent["analysis_status"], "completed")
        self.assertEqual(self.context("generator"), {})
        self.assertEqual(self.context("agent", "shot-2"), {})
        self.send(categories=["camera"])
        self.assertEqual(self.context("agent")["items"][0]["start"], 0)
        self.assertEqual(self.context("generator"), {})
        self.command("apply", send_original=True, send_agent=False)
        self.assertTrue(analysis.get_analysis_original(self.prompt, channel_uuid="channel", shot_uuid="shot-1"))
        slot = self.node._slots[analysis._scope("channel", "shot-1")]
        old_generator_only = dict(slot, send_agent=False, send_original=False, send_generator=True)
        old_generator_only.pop("delivered", None)
        migrated = analysis._normalize_slot(old_generator_only)
        self.assertFalse(migrated["applied"])
        self.assertEqual(migrated["result"], slot["result"])
        self.command("unapply")
        self.assertEqual(self.context("agent"), {})
        self.assertFalse(analysis.get_analysis_original(self.prompt, channel_uuid="channel", shot_uuid="shot-1"))

    def test_edit_selected_results_and_clear_selection(self):
        from _hmb_analysis_delivery import analysis_delivery_context

        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.command("delivery", categories=["camera"], result_text_categories=["effect_shape"],
                     result_text="Revised effect\nSecond line")
        self.assertEqual(self.context("agent"), {})
        self.send()
        self.assertEqual(self.context("agent")["items"][0]["category"], "camera")
        self.command("delivery", categories=["effect_shape"])
        slot = self.node._slots[analysis._scope("channel", "shot-1")]
        self.assertEqual(analysis._normalize_slot(slot), slot)
        self.assertEqual(analysis._result_editor_text(slot), "Revised effect\nSecond line")
        self.assertNotIn("edited_result", self.context("agent"))
        self.send()
        context = analysis_delivery_context(self.prompt, channel_uuid="channel", shot_uuid="shot-1", destination="agent")
        self.assertEqual(context["edited_result"], "Revised effect\nSecond line")
        self.assertNotIn("items", context)
        self.send(categories=[])
        self.assertEqual(len(self.context("agent")["items"]), 3)
        self.send(categories=["effect_shape"])
        self.assertEqual(self.context("agent")["edited_result"], "Revised effect\nSecond line")
        self.send(categories=["effect_shape"], result_text="", result_text_categories=["effect_shape"])
        self.assertEqual(self.context("agent")["items"][0]["observation"], "Fixture effect")
        self.send(categories=["camera"], result_text_categories=["camera"], result_text="Final on click")
        self.assertEqual(self.context("agent")["edited_result"], "Final on click")

    def test_analysis_source_reference_follows_reorder_and_results_only(self):
        from _hmb_analysis_delivery import analysis_delivery_context

        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.send(categories=["camera"])
        self.prompt.reference = "@video1"
        context = analysis_delivery_context(self.prompt, channel_uuid="channel", shot_uuid="shot-1", destination="agent")
        self.assertEqual(context["source_reference"], "@video1")
        self.assertEqual(context["source_id"], self.prompt.source_id)
        self.assertEqual(context["reference_usage"], "analysis_evidence")
        self.assertTrue(context["original_requested"])
        self.send(results_only=True, categories=["camera"])
        context = analysis_delivery_context(self.prompt, channel_uuid="channel", shot_uuid="shot-1", destination="agent")
        self.assertFalse(context["original_requested"])
        self.assertEqual(context["analysis_status"], "completed")
        self.assertEqual(analysis.get_analysis_originals(self.prompt, channel_uuid="channel", shot_uuid="shot-1"), [])

    def test_results_only_policy_before_select_and_across_shots(self):
        from _hmb_analysis_delivery import analysis_originals, analysis_results_only, route_analysis_media

        def originals(shot):
            return analysis_originals(self.prompt, channel_uuid="channel", shot_uuid=shot)

        self.command("select_shot")
        expected = originals("shot-1")
        self.assertEqual([item["shot_reference"] for item in expected], ["@video2", "@analysis_original_audio_2"])
        self.assertEqual(expected[1]["start"], 1)
        self.nodes.remove(self.node)
        self.assertEqual(originals("shot-1"), expected)
        self.nodes.append(self.node)
        self.command("delivery", categories=[], results_only=True)
        self.assertTrue(analysis_results_only(self.prompt, channel_uuid="channel", shot_uuid="shot-1"))
        self.assertFalse(analysis_results_only(self.prompt, channel_uuid="channel", shot_uuid="shot-2"))
        self.assertEqual(originals("shot-1"), [])
        self.assertEqual(len(originals("shot-2")), 2)
        key = analysis._scope("channel", "shot-1")
        self.assertTrue(analysis._normalize_slot(self.node._slots[key])["results_only"])
        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.assertEqual(self.context("agent"), {})
        self.send()
        self.assertEqual(len(self.context("agent")["items"]), 3)
        self.assertEqual(originals("shot-1"), [])
        self.command("clear")
        self.assertEqual(originals("shot-1"), [])
        self.command("delivery", categories=[], results_only=False)
        self.assertEqual(originals("shot-1"), expected)
        with mock.patch.object(self.prompt, "_hmb_analysis_preview_sources_for", create=True,
                               return_value=self.prompt._hmb_analysis_originals_for(channel_uuid="channel", shot_uuid="shot-1")):
            with mock.patch.object(self.prompt, "_hmb_analysis_originals_for", side_effect=AssertionError("hydrated preview")):
                self.assertEqual(analysis_originals(self.prompt, channel_uuid="channel", shot_uuid="shot-1", preview=True),
                                 expected)
        ordinary = str(self.path.with_name("ordinary.mov"))
        original = str(self.path)
        self.assertEqual(route_analysis_media("video", [ordinary, original], [original], expected),
                         ([ordinary, original], []))
        self.assertEqual(route_analysis_media("video", [ordinary, original], [original], []),
                         ([ordinary], [{"shot_reference": "@video1", "provider_reference": "@video1"},
                                       {"shot_reference": "@video2", "provider_reference": None}]))
        self.assertEqual(route_analysis_media("video", [ordinary, original, original], [original], expected),
                         ([ordinary, original], [{"shot_reference": "@video1", "provider_reference": "@video1"},
                                                 {"shot_reference": "@video2", "provider_reference": "@video2"},
                                                 {"shot_reference": "@video3", "provider_reference": "@video2"}]))

    def test_delivery_switch_uses_display_notification_without_loading_sources(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        with mock.patch.object(self.node, "_resolve_source", side_effect=AssertionError("unexpected source hydration")):
            with mock.patch.object(self.prompt, "_hmb_notify_analysis_delivery_changed", create=True) as notify:
                self.command("delivery", categories=[], results_only=True)
        notify.assert_called_once_with(channel_uuid="channel", shot_uuid="shot-1")
        self.assertEqual(self.context("agent"), {})
        projected = analysis.analysis_render_input_preview(self.prompt, channel_uuid="channel", shot_uuid="shot-1")
        self.assertTrue(projected["after"]["results_only"])
        self.assertFalse({"edited", "cache_key", "manual_run_id", "categories"} & projected["after"].keys())
        self.send()
        self.assertEqual(len(self.context("agent")["items"]), 3)

    def test_video_frame_ranges_survive_restore_and_reach_agent(self):
        from _hmb_analysis_delivery import analysis_delivery_context

        self.assertTrue(self.pick())
        ranges = [{"start": 0, "end": 2}, {"start": 12, "end": 14}]
        self.command("configure", frame_ranges=ranges)
        key = analysis._scope("channel", "shot-1")
        slot = self.node._slots[key]
        self.assertEqual(slot["frame_ranges"], ranges)
        self.assertEqual(analysis._normalize_slot(slot), slot)
        self.set_fixture_result()
        slot["result"]["frame_ranges"] = ranges
        slot["result"]["observations"]["camera"][0].update(start_frame=0, end_frame=2)
        self.send()
        context = analysis_delivery_context(self.prompt, channel_uuid="channel", shot_uuid="shot-1", destination="agent")
        self.assertEqual(context["source_frame_ranges"], ranges)
        self.assertNotIn("source_range_seconds", context)
        self.assertEqual(context["items"][0]["start_source_frame"], 0)
        self.assertIn("0–2프레임", analysis._result_editor_text(slot))
        with self.assertRaises(analysis._AnalysisStateError):
            self.command("configure", time_ranges=[{"start": 0, "end": 1}])

    def test_whole_video_ignores_but_retains_authored_ranges(self):
        self.assertTrue(self.pick())
        key = analysis._scope("channel", "shot-1")
        ranges = [{"start": 1, "end": 8}]
        self.command("configure", frame_ranges=ranges)
        self.set_fixture_result()
        result = dict(self.node._slots[key]["result"], model="gemini-4-argon")
        self.node._slots[key]["model"] = "gemini-4-argon"
        result["frame_ranges"] = ranges
        self.node._slots[key]["result"] = result
        legacy = dict(self.node._slots[key])
        del legacy["full_video"]
        self.assertFalse(analysis._normalize_slot(legacy)["full_video"])
        source = self.prompt._hmb_analysis_reference_for(channel_uuid="channel", shot_uuid="shot-1",
            kind="video", source_id=self.prompt.source_id)
        full_result = {**result, "cache_key": "c" * 64, "range": {"start": 2.0, "end": 7.0}}
        del full_result["frame_ranges"]
        manager = mock.Mock()
        sdk = SimpleNamespace(GriptapeNodes=SimpleNamespace(EventManager=manager))
        with (
            mock.patch.object(self.node, "_resolve_source", return_value={**source, "start_seconds": 2, "end_seconds": 7}),
            mock.patch.dict(sys.modules, {"griptape_nodes.retained_mode.griptape_nodes": sdk}),
            mock.patch.object(asyncio, "run_coroutine_threadsafe", side_effect=lambda task, loop: asyncio.run(task)),
            mock.patch("_hmb_reference_analysis.analyze_reference", side_effect=[full_result, result]) as analyze,
        ):
            manager.return_value.event_loop.is_closed.return_value = False
            self.command("analyze", full_video=True, model="gemini-4-argon", confirmed_paid=True)
            slot = self.node._slots[key]
            self.assertTrue(slot["full_video"])
            self.assertEqual(slot["frame_ranges"], ranges)
            self.assertEqual(slot["result"]["cache_key"], "c" * 64)
            self.assertNotIn("frame_ranges", slot["result"])
            self.assertEqual(analysis._normalize_slot(slot), slot)
            self.assertEqual((analyze.call_args.kwargs["start"], analyze.call_args.kwargs["end"]), (2, 7))
            self.assertNotIn("frame_ranges", analyze.call_args.kwargs)

            self.command("analyze", full_video=False, frame_ranges=ranges, model="gemini-4-argon", confirmed_paid=True)
            slot = self.node._slots[key]
            self.assertFalse(slot["full_video"])
            self.assertEqual(slot["result"]["cache_key"], "a" * 64)
            self.assertEqual(analyze.call_args.kwargs["frame_ranges"], ranges)
            self.assertEqual(analyze.call_count, 2)

        self.command("configure", full_video=True, frame_ranges=[], model="gemini-4-argon")
        self.assertEqual(self.node._slots[key]["frame_ranges"], [])

    def test_original_is_independent_and_checks_current_exact_source(self):
        self.assertTrue(self.pick())
        self.command("apply", categories=[], send_agent=False, send_original=True)
        original = lambda shot: analysis.get_analysis_original(
            self.prompt, channel_uuid="channel", shot_uuid=shot)
        self.assertEqual(original("shot-1"), {"kind": "video", "path": str(self.path),
            "source_id": self.prompt.source_id, "start": None, "end": None, "shot_reference": "@video2"})
        self.assertEqual(original("shot-2"), {})
        self.assertEqual(self.context("agent"), {})
        self.assertEqual(self.context("generator"), {})
        slot = self.node._slots[analysis._scope("channel", "shot-1")]
        self.assertEqual(analysis._normalize_slot(slot), slot)
        legacy = dict(slot, send_original_to_generator=slot["send_original"])
        del legacy["send_original"]
        self.assertEqual(analysis._normalize_slot(legacy), slot)
        self.path.write_bytes(b"original changed after Apply")
        self.assertEqual(original("shot-1"), {})
        self.node._refresh_sources()
        self.assertFalse(slot["send_original"])

    def test_stale_sources_and_duplicates_fail_closed(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.send(categories=["effect_shape"])
        self.assertTrue(self.context("agent"))
        duplicate = object.__new__(analysis.HMBAnalysisAgent)
        duplicate._hmb_node_deleted = False
        self.nodes.append(duplicate)
        self.assertEqual(self.context("agent"), {})
        self.nodes.remove(duplicate)
        self.path.write_bytes(b"replaced original")
        self.assertEqual(self.context("agent"), {})
        self.assertTrue(self.pick())
        self.assertEqual(self.node._slots[analysis._scope("channel", "shot-1")]["result"], {})

    def test_explicit_paid_request_and_idempotent_repick(self):
        from types import SimpleNamespace
        from _hmb_reference_analysis import analysis_model_settings_digest

        self.assertTrue(self.pick(guidance="Keep this guidance"))
        self.command("configure", model="", guidance="Keep this guidance", full_video=True)
        self.set_fixture_result()
        self.command("delivery", categories=["camera"])
        config = SimpleNamespace(model="gemini-2.5-flash", to_wire=lambda: {"model": "gemini-2.5-flash"})
        self.node._slots[analysis._scope("channel", "shot-1")]["result"]["model_settings_sha256"] = (
            analysis_model_settings_digest(config))
        previous = copy.deepcopy(self.node._slots)
        self.assertTrue(self.pick())
        self.assertEqual(self.node._slots, previous)
        with self.assertRaises(analysis._AnalysisStateError):
            self.command("analyze", guidance="Keep this guidance")
        with self.assertRaises(analysis._AnalysisStateError):
            self.command("analyze", confirmed_paid=True, revision=-1, guidance="Keep this guidance")
        with mock.patch("HMBAgentLibrary.get_same_shot_analysis_model", return_value=config) as resolve:
            self.command("analyze", confirmed_paid=True, guidance="Keep this guidance")
        resolve.assert_called_once_with(self.prompt, channel_uuid="channel", shot_uuid="shot-1", kind="video")
        self.assertEqual(self.node._slots, previous)
        self.assertIn("재사용", self.node._status)
        self.assertEqual(self.context("agent"), {})

    def test_downstream_detects_changed_bytes_but_each_role_needs_manual_reanalysis_and_send(self):
        from HMBPromptLibrary import HMBPromptLibrary
        from _hmb_analysis_delivery import cached_file_sha256

        before = self.make_node()
        before._role = "before"
        self.nodes.append(before)
        scope = {"channel_uuid": "channel", "shot_uuid": "shot-1"}
        key = analysis._scope("channel", "shot-1")
        original = self.path.read_bytes()
        for node in (before, self.node):
            self.assertTrue(node._hmb_pick_prompt_reference(self.prompt, **scope,
                kind="video", source_id=self.prompt.source_id))
            self.set_fixture_result(node)
            slot = node._slots[key]
            slot["model"] = slot["result"]["model"] = "gemini-4-argon"
            self.send(node)
        self.prompt._hmb_apply_analysis_fields.reset_mock()
        initial_stamp = before._slots[key]["stamp"]
        template = copy.deepcopy(before._slots[key]["result"])
        calls = []
        full_reads = []

        def count_file_reads(path, *, read, **options):
            def record_read(stream):
                full_reads.append(path)
                return read(stream)
            return cached_file_sha256(path, read=record_read, **options)

        def analyze(node, **kwargs):
            role = analysis._analysis_role(node)
            self.assertTrue(kwargs["force_refresh"])
            calls.append(role)
            digest = hashlib.sha256(Path(kwargs["source"]).read_bytes()).hexdigest()
            return {**template, "source_digest": digest, "cache_key": digest,
                    "observations": {"camera": [{"observation": "refreshed " + role}]}}

        async def run():
            runtime = SimpleNamespace(GriptapeNodes=SimpleNamespace(
                EventManager=lambda: SimpleNamespace(event_loop=asyncio.get_running_loop())))
            with mock.patch.dict(sys.modules, {"griptape_nodes.retained_mode.griptape_nodes": runtime}), \
                 mock.patch("_hmb_reference_analysis.analyze_reference", side_effect=analyze), \
                 mock.patch("_hmb_analysis_delivery.cached_file_sha256", side_effect=count_file_reads), \
                 mock.patch.object(analysis, "_source_stamp", return_value=initial_stamp):
                async def prepare(for_agent):
                    await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope, for_agent=for_agent)

                async def reanalyze(node):
                    node._run_command(dict(action="analyze", **scope, model="gemini-4-argon", full_video=True,
                                           confirmed_paid=True, reanalyze=True, revision=node._revision))
                    return await asyncio.wrap_future(node._job_completion)

                class PickerPreparing(ValueError):
                    hmb_picker_media_preparing = True
                getter = self.prompt._hmb_analysis_upstream_reference_for
                reads = []
                def delayed(**kwargs):
                    reads.append(1)
                    if len(reads) == 1:
                        raise PickerPreparing()
                    return getter(**kwargs)
                with mock.patch.object(self.prompt, "_hmb_analysis_upstream_reference_for", side_effect=delayed):
                    await prepare(True)
                self.assertGreaterEqual(len(reads), 2)
                self.assertEqual(calls, [])
                self.prompt._hmb_apply_analysis_fields.assert_not_called()
                for suffix in (".png", ".wav"):
                    self.path.with_suffix(suffix).write_bytes(b"updated unrelated source")
                    self.node._refresh_sources()
                    before._refresh_sources()
                    await prepare(True)
                await HMBPromptLibrary._hmb_prepare_shot_analysis(
                    self.prompt, channel_uuid="channel", shot_uuid="shot-2", for_agent=True)
                self.assertEqual(calls, [])
                self.prompt._hmb_apply_analysis_fields.assert_not_called()
                full_reads.clear()
                original_stat = self.path.stat()
                self.path.write_bytes(original[::-1])  # previous stat identity deliberately retained
                os.utime(self.path, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
                failures = await asyncio.gather(prepare(True), prepare(True), return_exceptions=True)
                self.assertTrue(all(isinstance(exc, analysis._AnalysisStateError) for exc in failures), failures)
                self.assertTrue(full_reads)
                self.assertEqual(calls, [])
                self.prompt._hmb_apply_analysis_fields.assert_not_called()
                with mock.patch("_hmb_reference_analysis.analyze_reference", side_effect=analysis.AnalysisError(
                        "ANALYSIS_FAILED", "fixture upstream failure")):
                    self.assertIn("fixture upstream failure", await reanalyze(before))
                with self.assertRaises(analysis._AnalysisStateError):
                    await prepare(False)
                self.assertEqual(await reanalyze(before), "")
                self.prompt._hmb_apply_analysis_fields.assert_not_called()
                with self.assertRaises(analysis._AnalysisStateError):
                    await prepare(False)
                self.send(before)
                self.prompt._hmb_apply_analysis_fields.assert_called_once()
                await prepare(False)
                with self.assertRaises(analysis._AnalysisStateError):
                    await prepare(True)
                self.assertEqual(calls, ["before"])
                self.assertEqual(await reanalyze(self.node), "")
                with self.assertRaises(analysis._AnalysisStateError):
                    await prepare(True)
                self.send()
                self.assertEqual(self.context("agent")["items"][0]["observation"], "refreshed after")
                self.assertIn("refreshed before", self.prompt._hmb_apply_analysis_fields.call_args.args[2]["SCENE_CONTEXT"])
                await prepare(True)
                self.assertEqual(calls, ["before", "after"])
                self.prompt._hmb_apply_analysis_fields.assert_called_once()
                self.path.write_bytes(original)
                with self.assertRaises(analysis._AnalysisStateError):
                    await prepare(False)
                self.assertEqual(calls, ["before", "after"])
        asyncio.run(run())

    def test_manual_reanalysis_forces_one_new_result_on_its_selected_route(self):
        before = self.make_node()
        before._role = "before"
        self.nodes.append(before)
        scope = dict(channel_uuid="channel", shot_uuid="shot-1")
        key = analysis._scope("channel", "shot-1")
        runtime = SimpleNamespace(GriptapeNodes=SimpleNamespace(
            EventManager=lambda: SimpleNamespace(event_loop=asyncio.get_running_loop())))
        calls = []
        def analyze(node, **kwargs):
            self.assertTrue(kwargs["force_refresh"])
            role = analysis._analysis_role(node)
            calls.append(role)
            return {**node._slots[key]["result"], "observations": {"camera": [{"observation": "new " + role}]}}

        async def run():
            with mock.patch.dict(sys.modules, {"griptape_nodes.retained_mode.griptape_nodes": runtime}), \
                 mock.patch("_hmb_reference_analysis.analyze_reference", side_effect=analyze):
                for node in (before, self.node):
                    self.assertTrue(node._hmb_pick_prompt_reference(self.prompt, **scope, kind="video",
                        source_id=self.prompt.source_id))
                    self.set_fixture_result(node)
                    node._slots[key]["model"] = node._slots[key]["result"]["model"] = "gemini-4-argon"
                    self.send(node)
                    role = analysis._analysis_role(node)
                    prior = analysis.analysis_render_input_preview(self.prompt, **scope)[role]
                    applied = self.prompt._hmb_apply_analysis_fields.call_count
                    node._run_command(dict(action="analyze", **scope, model="gemini-4-argon", full_video=True,
                        confirmed_paid=True, reanalyze=True, revision=node._revision))
                    self.assertEqual(analysis.analysis_render_input_preview(self.prompt, **scope)[role], prior)
                    self.assertEqual(await asyncio.wrap_future(node._job_completion), "")
                    result = node._slots[key]["result"]
                    node._slots[key] = analysis._normalize_slot(node._slots[key])
                    self.assertEqual(node._slots[key]["result"], result)
                    self.assertEqual(analysis.analysis_render_input_preview(self.prompt, **scope)[role], prior)
                    self.assertEqual(self.prompt._hmb_apply_analysis_fields.call_count, applied)
                    if role == "after":
                        self.assertEqual(self.context("agent")["items"][0]["observation"], "Fixture camera")
                    self.send(node)
                    preview = analysis.analysis_render_input_preview(self.prompt, **scope)[role]
                    self.assertEqual(preview["manual_run_id"], result["manual_run_id"])
                    self.assertFalse(preview["analysis_pending"])
        asyncio.run(run())
        self.assertEqual(calls, ["before", "after"])
        self.assertIn("new before", self.prompt._hmb_apply_analysis_fields.call_args.args[2]["SCENE_CONTEXT"])
        self.assertEqual(self.context("agent")["items"][0]["observation"], "new after")

    def test_image_analysis_requires_a_registered_server_original(self):
        import HMBImageAssetLibrary as image_assets

        shared = self.path.parent / "Projects"
        project = shared / "Show" / "Ai_Ct_image"
        manifest = project / ".json" / image_assets.MANIFEST_NAMES[0]
        manifest.parent.mkdir(parents=True)
        registered = project / "sample.png"
        private = self.path.with_suffix(".png")
        for path in (registered, private):
            path.write_bytes(b"same bytes on a shared and private path")
        manifest.write_text(json.dumps({"assets": [{"path": registered.name}]}), encoding="utf-8")
        # Windows runners can put the temporary fixture under a DOS 8.3 alias.
        # The configured registry root must match the canonical source path.
        shared_registry_root = str(shared.resolve(strict=True))
        rows = {name: {"kind": "image", "source_id": name, "name": path.name, "path": str(path),
                       "shot_reference": "@image1"}
                for name, path in (("shared", registered), ("private", private))}
        self.node._role = "after"
        scope = {"channel_uuid": "channel", "shot_uuid": "shot-1"}
        result = {"kind": "image", "model": "gemini-4-argon", "cache_key": "a" * 64,
                  "source_digest": "b" * 64, "observations": {"composition": [{"observation": "fixture"}]}}

        async def run():
            runtime = SimpleNamespace(GriptapeNodes=SimpleNamespace(
                EventManager=lambda: SimpleNamespace(event_loop=asyncio.get_running_loop())))
            with (mock.patch.dict(sys.modules, {"griptape_nodes.retained_mode.griptape_nodes": runtime}),
                  mock.patch.object(image_assets, "PRODUCTION_PROJECTS_ROOT", shared_registry_root),
                  mock.patch.object(self.prompt, "_hmb_analysis_sources_for", return_value=list(rows.values())),
                  mock.patch.object(self.prompt, "_hmb_analysis_reference_for", side_effect=lambda source_id, **_: rows.get(source_id)),
                  mock.patch("_hmb_reference_analysis.analyze_reference", return_value=result) as analyzer):
                self.assertEqual(image_assets.require_registered_shared_image(rows["shared"]["path"]),
                                 registered.resolve(strict=True))
                self.assertTrue(self.node._hmb_pick_prompt_reference(self.prompt, **scope, kind="image", source_id="shared"))
                self.command("analyze", model="gemini-4-argon", confirmed_paid=True, reanalyze=True)
                self.assertEqual(await asyncio.wrap_future(self.node._job_completion), "")
                self.assertEqual(Path(analyzer.call_args.kwargs["source"]), registered.resolve())
                self.assertTrue(self.node._hmb_pick_prompt_reference(self.prompt, **scope, kind="image", source_id="private"))
                self.command("analyze", model="gemini-4-argon", confirmed_paid=True, reanalyze=True)
                self.assertIn("소스 누락", await asyncio.wrap_future(self.node._job_completion))
                self.assertEqual(self.node._error, "ANALYSIS_SOURCE_MISSING")
                self.assertEqual(analyzer.call_count, 1)
        asyncio.run(run())

    def test_rapid_same_size_same_timestamp_replacements_and_unversioned_file(self):
        import _hmb_analysis_delivery as delivery

        fixed = self.path.stat()
        with self.path.open("rb") as stream:
            journal = delivery._file_change_token(stream, os.fstat(stream.fileno()))
        with mock.patch.object(hashlib, "file_digest", wraps=hashlib.file_digest) as reads:
            for index in range(128):
                content = index.to_bytes(4, "big")
                self.path.write_bytes(content)
                os.utime(self.path, ns=(fixed.st_atime_ns, fixed.st_mtime_ns))
                expected = hashlib.sha256(content).hexdigest()
                for _ in range(2):
                    self.assertEqual(delivery.cached_file_sha256(self.path), expected)
            self.assertEqual(reads.call_count, 128 if journal else 256)
            reads.reset_mock()
            with mock.patch.object(delivery, "_file_change_token", return_value=0):
                for _ in range(3):
                    self.assertEqual(delivery.cached_file_sha256(self.path), expected)
            self.assertEqual(reads.call_count, 3)

    def test_passive_invalidation_persists_send_guard_and_original_only_never_starts_analysis(self):
        scope = {"channel_uuid": "channel", "shot_uuid": "shot-1"}
        self.assertTrue(self.pick())
        self.set_fixture_result()
        self.send()
        self.path.write_bytes(b"changed")
        self.node._refresh_sources()
        key = analysis._scope("channel", "shot-1")
        slot = self.node._slots[key] = analysis._normalize_slot(self.node._slots[key])
        self.assertTrue(slot["analysis_pending"])
        self.assertTrue(analysis.analysis_render_input_preview(self.prompt, **scope)["after"]["analysis_pending"])
        self.assertEqual(self.context("agent"), {})
        with mock.patch("_hmb_reference_analysis.analyze_reference") as analyze:
            with self.assertRaises(analysis._AnalysisStateError):
                asyncio.run(analysis.prepare_analysis_for_run(self.prompt, **scope, role="after"))
            analyze.assert_not_called()
        self.command("unapply")
        self.command("apply", send_agent=False, send_original=True)
        with mock.patch("_hmb_reference_analysis.reference_source_digest", side_effect=AssertionError("read original")):
            asyncio.run(analysis.prepare_analysis_for_run(self.prompt, **scope, role="after"))

    def test_replacement_follows_exact_picker_binding_after_old_source_id_disappears(self):
        from HMBPromptLibrary import HMBPromptLibrary

        row = {"kind": "video", "selector": "original-picker-item", "source_id": self.prompt.source_id,
               "path": str(self.path), "name": self.path.name}
        def lookup(*, kind, source_id, **_scope):
            return HMBPromptLibrary._hmb_find_analysis_reference([row], kind, source_id)

        with mock.patch.object(self.prompt, "_hmb_analysis_reference_for", side_effect=lookup):
            self.assertTrue(self.pick())
            self.set_fixture_result()
            self.send()
            slot = self.node._slots[analysis._scope("channel", "shot-1")]
            binding = slot["source_binding"]
            row["source_id"] = "updated-media"
            self.assertEqual(self.context("agent"), {})
            self.node._refresh_sources()
            self.assertTrue(slot["analysis_pending"])
            restored = analysis._normalize_slot(slot)
            self.assertEqual(restored["source_binding"], binding)
            self.assertEqual(self.node._resolve_source(self.prompt, "channel", "shot-1", restored)["source_id"], "updated-media")
            row["selector"] = "different-picker-item"
            self.assertEqual(self.node._resolve_source(self.prompt, "channel", "shot-1", restored), {})

    def reopen(self, node):
        state = {"schema": analysis._SCHEMA, "version": 1, "role": analysis._analysis_role(node),
                 "active": list(node._active), "slots": node._slots}
        restored = self.make_node()
        with mock.patch.object(analysis.DataNode, "set_parameter_value"):
            restored.set_parameter_value(analysis.STATE, json.loads(json.dumps(state)), initial_setup=True)
        self.nodes[self.nodes.index(node)] = restored
        if self.node is node:
            self.node = restored
        return restored

    def test_reselect_replacement_requires_send_but_transient_unavailability_does_not(self):
        from HMBPromptLibrary import HMBPromptLibrary

        scope = dict(channel_uuid="channel", shot_uuid="shot-1")
        row = {"kind": "video", "selector": "picker-item", "source_id": self.prompt.source_id,
               "path": str(self.path), "name": self.path.name}

        def lookup(*, kind, source_id, **_scope):
            return HMBPromptLibrary._hmb_find_analysis_reference([row], kind, source_id)

        with mock.patch.object(self.prompt, "_hmb_analysis_reference_for", side_effect=lookup):
            self.assertTrue(self.pick())
            self.set_fixture_result()
            self.send()
            with mock.patch.object(self.prompt, "_hmb_analysis_reference_for", return_value={}):
                self.node._refresh_sources()
                self.assertEqual(self.context("agent"), {})
                with self.assertRaises(analysis._AnalysisStateError):
                    asyncio.run(analysis.prepare_analysis_for_run(self.prompt, **scope, role="after"))
            self.reopen(self.node)
            asyncio.run(analysis.prepare_analysis_for_run(self.prompt, **scope, role="after"))
            self.assertTrue(self.context("agent"))
            row["source_id"] = self.prompt.source_id = "replacement"
            self.assertTrue(self.pick())
            self.reopen(self.node)
            with self.assertRaises(analysis._AnalysisStateError):
                asyncio.run(analysis.prepare_analysis_for_run(self.prompt, **scope, role="after"))
            self.command("clear")
            self.reopen(self.node)
            asyncio.run(analysis.prepare_analysis_for_run(self.prompt, **scope, role="after"))
            self.assertEqual(self.context("agent"), {})

    def test_changed_picker_reanalysis_requires_resend_across_repeated_reopen_in_each_role(self):
        from HMBPromptLibrary import HMBPromptLibrary

        scope = dict(channel_uuid="channel", shot_uuid="shot-1")
        other = dict(channel_uuid="channel", shot_uuid="shot-2")
        key = analysis._scope("channel", "shot-1")
        row = {"kind": "video", "selector": "picker-item", "source_id": self.prompt.source_id,
               "path": str(self.path), "name": self.path.name}
        original = row.copy()
        choices = [row]

        def lookup(*, shot_uuid, kind, source_id, **_scope):
            rows = choices if shot_uuid == "shot-1" else [original]
            return HMBPromptLibrary._hmb_find_analysis_reference(rows, kind, source_id)

        def reanalyze(node, **kwargs):
            digest = hashlib.sha256(Path(kwargs["source"]).read_bytes()).hexdigest()
            return {"kind": "video", "cache_key": digest, "source_digest": digest, "model": kwargs["model"],
                    "observations": {"camera": [{"observation": "replacement " + analysis._analysis_role(node)}]}}

        async def run():
            before = self.make_node()
            before._role = "before"
            self.nodes.append(before)
            for node in (before, self.node):
                self.assertTrue(node._hmb_pick_prompt_reference(self.prompt, **scope, kind="video",
                    source_id=row["source_id"]))
                self.set_fixture_result(node)
                self.send(node)
                node._slots[analysis._scope("channel", "shot-2")] = copy.deepcopy(node._slots[key])
                node = self.reopen(node)
                if node._role == "before":
                    before = node
                self.assertTrue(analysis._preview_sent(node._slots[key], node._role))
            await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope, for_agent=True)
            old_delivery = copy.deepcopy(self.node._slots[key]["delivered"])
            self.prompt._hmb_apply_analysis_fields.reset_mock()
            new_path = self.path.with_name("replacement.mov")
            new_path.write_bytes(b"changed media")
            row.update(source_id="replacement", path=str(new_path))
            extra = SimpleNamespace(GriptapeNodes=SimpleNamespace(
                EventManager=lambda: SimpleNamespace(event_loop=asyncio.get_running_loop())))
            with mock.patch.dict(sys.modules, {"griptape_nodes.retained_mode.griptape_nodes": extra}), \
                 mock.patch("_hmb_reference_analysis.analyze_reference", side_effect=reanalyze) as analyze:
                for node in (before, self.node):
                    node._refresh_sources()
                    with self.assertRaises(analysis._AnalysisStateError):
                        await analysis.prepare_analysis_for_run(self.prompt, **scope, role=node._role)
                    node._run_command(dict(action="analyze", **scope, confirmed_paid=True, full_video=True,
                                           reanalyze=True, revision=node._revision))
                    self.assertEqual(await asyncio.wrap_future(node._job_completion), "")
                # A save made by the previous version retained the incompatible delivery.
                legacy = copy.deepcopy(self.node._slots[key])
                legacy.pop("needs_resend", None)
                legacy["delivered"] = old_delivery
                self.node._slots[key] = analysis._normalize_slot(legacy)
                for _ in range(2):
                    before = self.reopen(before)
                    self.reopen(self.node)
                    for node in (before, self.node):
                        with self.assertRaises(analysis._AnalysisStateError):
                            await analysis.prepare_analysis_for_run(self.prompt, **scope, role=node._role)
                        self.assertFalse(node._hmb_analysis_delivery_token(key))
                        self.assertFalse(node._public_slot(node._slots[key], node._role, "default")["sent"])
                        self.assertFalse(node._hmb_analysis_shot_received(node._role, "channel", "shot-1"))
                        self.assertEqual(node._slots[key]["source_id"], "replacement")
                    self.assertEqual(self.context("agent"), {})
                    self.assertEqual(self.context("agent", "shot-2")["items"][0]["observation"], "Fixture camera")
                    await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **other, for_agent=True)
                    self.assertEqual(delivery.active_analysis_routes(self.prompt, "channel", "shot-1"),
                                     {"before": before, "after": self.node})
                    preview = delivery.analysis_render_input_preview(self.prompt, **scope)
                    self.assertEqual(set(preview), {"before", "after"})
                    self.assertNotIn("replacement before", str(preview))
                    self.assertNotIn("replacement after", str(preview))
                for wrong in ([dict(row, selector="other-picker")], [row, row]):
                    choices[:] = wrong
                    for node in (before, self.node):
                        with self.assertRaises(analysis._AnalysisStateError):
                            self.send(node)
                choices[:] = [row]
                for node in (before, self.node):
                    with self.assertRaises(analysis._AnalysisStateError):
                        self.send(node, source_id=original["source_id"])
                self.prompt._hmb_apply_analysis_fields.assert_not_called()
                # A rejected or unconfirmed merge must not release a changed-source guard.
                for digest, error in (("mismatch", "ANALYSIS_PROMPT_REVIEW_REQUIRED"),
                                      ("", "ANALYSIS_PROMPT_UNCONFIRMED")):
                    self.prompt._hmb_analysis_fields_sha256 = mock.Mock(return_value=digest)
                    self.send(before)
                    self.assertEqual(before._error, error)
                    self.assertFalse(before._slots[key]["prompt_applied"])
                    before = self.reopen(before)
                    with self.assertRaises(analysis._AnalysisStateError):
                        await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope)
                self.prompt._hmb_apply_analysis_fields.reset_mock()
                requested = analysis._prompt_result_fields(before._slots[key])
                self.prompt._hmb_analysis_fields_sha256.return_value = delivery.analysis_payload_sha256(
                    {field: text for field, text in requested.items() if text})
                self.send(before)
                await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope)
                with self.assertRaises(analysis._AnalysisStateError):
                    await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope, for_agent=True)
                self.send()
                self.reopen(before)
                self.reopen(self.node)
                await HMBPromptLibrary._hmb_prepare_shot_analysis(self.prompt, **scope, for_agent=True)
                self.assertEqual(self.context("agent")["items"][0]["observation"], "replacement after")
                self.prompt._hmb_apply_analysis_fields.assert_called_once()
                self.assertEqual(analyze.call_count, 2)

        with mock.patch.object(self.prompt, "_hmb_analysis_reference_for", side_effect=lookup), \
             mock.patch.object(self.prompt, "_hmb_analysis_upstream_reference_for", side_effect=lookup):
            asyncio.run(run())

    def test_prompt_receipt_reflects_protected_edits_and_partial_apply_across_reopen(self):
        import HMBPromptLibrary as prompt

        self.node._role = "before"
        self.assertTrue(self.pick())
        self.set_fixture_result()
        key = analysis._scope("channel", "shot-1")
        document = {"text": {name: "" for name in prompt.TEXT_FIELD_NAMES}}
        reader = object.__new__(prompt.HMBPromptLibrary)
        reader.get_parameter_value = lambda name: json.dumps({"shot_documents": {"channel/shot-1": document}})
        self.prompt._hmb_analysis_fields_sha256 = reader._hmb_analysis_fields_sha256
        self.prompt._hmb_analysis_field_receipt = reader._hmb_analysis_field_receipt

        def apply(channel, shot, fields):
            self.assertEqual((channel, shot), ("channel", "shot-1"))
            prompt._merge_analysis_generated_text(document, fields)
            return True

        self.prompt._hmb_apply_analysis_fields.side_effect = apply
        self.send(categories=["camera"])
        self.send()
        self.assertTrue(self.node._hmb_analysis_shot_received("before", "channel", "shot-1"))
        document["text"]["SCENE_CONTEXT"] = "Manually edited scene"
        for partial in (False, True):
            with self.subTest(partial=partial):
                self.send(categories=["camera", "effect_shape"] if partial else ["camera"],
                          field="SCENE_CONTEXT", text="Revised scene")
                self.assertEqual(document["text"]["SCENE_CONTEXT"], "Manually edited scene")
                self.assertEqual(bool(document["text"]["VIDEO_VFX"]), partial)
                self.assertFalse(self.node._hmb_analysis_shot_received("before", "channel", "shot-1"))
                self.assertEqual(self.node._error, "ANALYSIS_PROMPT_REVIEW_REQUIRED")
                self.assertNotIn("반영했습니다", self.node._status)
                if partial:
                    self.assertIn("일부", self.node._status)
                for _ in range(2):
                    slot = self.reopen(self.node)._slots[key]
                    public = self.node._public_slot(slot, "before", "default")
                    self.assertFalse(public["sent"] or slot["prompt_applied"])
                    self.assertEqual(public["fields"]["SCENE_CONTEXT"], "Revised scene")
        document["text"]["SCENE_CONTEXT"] = ""
        self.send()
        self.assertTrue(self.node._hmb_analysis_shot_received("before", "channel", "shot-1"))
        self.assertEqual(document["text"]["SCENE_CONTEXT"], "Revised scene")
        self.assertTrue(analysis._preview_sent(self.reopen(self.node)._slots[key], "before"))
        self.assertEqual(self.prompt._hmb_apply_analysis_fields.call_count, 5)

    def test_two_shots_do_not_join_or_send_manual_work_in_flight(self):
        self.assertTrue(self.pick())
        self.set_fixture_result()
        key = analysis._scope("channel", "shot-1")
        self.node._slots[key]["model"] = "gemini-4-argon"
        self.node._slots[analysis._scope("channel", "shot-2")] = copy.deepcopy(self.node._slots[key])
        template = copy.deepcopy(self.node._slots[key]["result"])
        entered, release = threading.Event(), threading.Event()
        calls = []

        def analyze(node, *, analysis_context, **kwargs):
            shot = analysis_context["shot_uuid"]
            calls.append(shot)
            entered.set()
            self.assertTrue(release.wait(5))
            return {**template, "model": kwargs["model"], "observations": {"camera": [{"observation": shot}]}}

        async def run():
            runtime = SimpleNamespace(GriptapeNodes=SimpleNamespace(
                EventManager=lambda: SimpleNamespace(event_loop=asyncio.get_running_loop())))
            with mock.patch.dict(sys.modules, {"griptape_nodes.retained_mode.griptape_nodes": runtime}), \
                 mock.patch("_hmb_reference_analysis.analyze_reference", side_effect=analyze):
                self.command("analyze", model="gemini-4-argon", reanalyze=True, confirmed_paid=True)
                try:
                    self.assertTrue(await asyncio.to_thread(entered.wait, 5))
                    with self.assertRaises(analysis._AnalysisStateError):
                        self.send()
                    self.command("select_shot", shot_uuid="shot-2")
                    await asyncio.wait_for(asyncio.gather(*(analysis.prepare_analysis_for_run(
                        self.prompt, channel_uuid="channel", shot_uuid=shot, role="after")
                        for shot in ("shot-1", "shot-2"))), timeout=2)
                    self.assertEqual(calls, ["shot-1"])
                finally:
                    release.set()
                self.assertEqual(await asyncio.wrap_future(self.node._job_completion), "")
                self.assertEqual(self.context("agent"), {})
                with self.assertRaises(analysis._AnalysisStateError):
                    self.send()  # Shot 1 is not the active page anymore.
                self.command("analyze", shot_uuid="shot-2", model="gemini-4-argon", reanalyze=True, confirmed_paid=True)
                self.assertEqual(await asyncio.wrap_future(self.node._job_completion), "")
                self.assertEqual(self.context("agent", "shot-2"), {})
                self.send(shot="shot-2")
                self.assertEqual(self.context("agent"), {})
                self.command("select_shot")
                self.send()
                self.assertEqual(calls, ["shot-1", "shot-2"])
                for shot in calls:
                    self.assertEqual(self.context("agent", shot)["items"][0]["observation"], shot)
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
