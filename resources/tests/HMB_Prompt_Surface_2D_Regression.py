from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest


ROOT = Path(os.environ.get("HMB_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2]))


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


prompt = load("_hmb_surface_prompt", "HMBPromptLibrary.py")
agent = load("_hmb_surface_agent", "HMBAgentLibrary.py")


def character(uid="hero", enabled=False):
    return {
        "present": True, "label": uid, "asset_source_uid": uid,
        "image_main_type": "Character", "image_sub_type": "Full Appearance",
        "owner": uid, "surface_2d": enabled,
        "color_picks": ["Red", "Green", "Blue"], "binding_video_slots": [1, 2, 3],
    }


def state_for(images):
    return prompt._normalize_state({
        "images": images,
        "videos": [{"present": True, "label": f"clip-{i}",
                    "video_main_type": "Maya Preview / Playblast", "video_sub_type": "Original Preview"}
                   for i in range(3)],
        "text": {"SCENE_CONTEXT": "Keep the approved forest.", "PRESERVED_TEXT": "[Dialogue] 안녕!"},
    })


def job(state):
    return json.loads(prompt._build_data_only_prompt_package(state).splitlines()[2])


class Surface2DTests(unittest.TestCase):
    def test_timed_and_full_length_bindings_on_the_same_sheet(self):
        machine = prompt._build_data_only_prompt_package(state_for([character(enabled=True), character("other")]))
        job_data, _ = agent._paired_prompt_directions(machine)
        segments = [{"start_frame": 0, "end_frame": 8}]
        job_data["frame_ranges"] = [dict(image="@image1", video="@video1", marker_color="Red",
                                         enabled=True, segments=segments)]
        job_data["images"][0]["bindings"].append(dict(video="@video1", marker_color="Video-wide"))
        lines = machine.split("\n")
        lines[lines.index("HMB JOB DATA (JSON):") + 1] = json.dumps(job_data)
        selected = agent._shot_surface_2d_selections("\n".join(lines))
        self.assertEqual([s["image"] for s in selected], ["@image1"])
        self.assertEqual([(r["video"], r["marker_color"], r["segments"]) for r in selected[0]["ranges"]],
                         [("@video1", "Red", segments), ("@video2", "Green", []), ("@video3", "Blue", [])])

    def test_default_off_is_not_a_3d_instruction(self):
        implicit = character()
        del implicit["surface_2d"]
        original = state_for([implicit])
        explicit = state_for([character(enabled=False)])
        self.assertEqual(prompt._build_data_only_prompt_package(original), prompt._build_data_only_prompt_package(explicit))
        self.assertNotIn("2DSurface", prompt._build_user_readable_prompt_package(original))
        self.assertNotIn("surface_2d", job(original)["images"][0])

    def test_sw_analysis_only_never_broadens_an_addressed_mouth(self):
        row = character("hero", True)
        row.update(asset_managed=True, color_picks=["Green"], binding_video_slots=[1])
        state = state_for([row])
        state["images"][0]["asset_managed"] = True
        state["image_asset"].update(enabled=True, project_id="superwings12")
        target = state["images"][0]
        target["frame_range_enabled"] = True
        segments = [dict(start=0, end=3), dict(start=18, end=20)]
        target["frame_range_intent"] = dict(
            version=1, enabled=True, start_frame=0, end_frame=144, ranges=segments, selected_index=0)
        target["frame_range_bindings"] = {
            "@video1::Green": dict(video_slot="@video1", color_pick="Green", origin="manual", ranges=segments)
        }

        def selected(excluded):
            record = prompt._public_job_data_contract(
                state, [target], state["videos"], [], excluded)["images"][0]
            return record.get("surface_2d") is True and bool(record.get("surface_2d_instruction"))

        self.assertTrue(selected(set()))
        self.assertFalse(selected({1}))
        self.assertTrue(target["surface_2d"])
        self.assertTrue(selected(set()))
        target.update(color_picks=["Green", "Blue"], binding_video_slots=[1, 2])
        self.assertTrue(selected({1}))
        self.assertFalse(selected({1, 2}))
        target.update(color_picks=[""], binding_video_slots=[1])
        self.assertFalse(selected({1}))
        target["frame_range_intent"]["enabled"] = False
        target["frame_range_enabled"] = False
        self.assertTrue(selected({1}))

    def test_connected_sw_uses_only_sheet_lines_and_preserves_inactive_targets(self):
        state = state_for([character("hero", True), character("partner")])
        for row in state["images"][:2]:
            row["asset_managed"] = True
        state["image_asset"].update(enabled=True, project_id="superwings12")
        legacy = prompt._surface_2d_instruction(state["images"][0])
        def published():
            rows, _, excluded = prompt._normal_prompt_visual_rows(state)
            payload = prompt._public_job_data_contract(state, rows, [], [], excluded)
            self.assertNotIn("surface_2d_instruction", payload["images"][1])
            return payload["images"][0].get("surface_2d_instruction")

        checked = published()
        self.assertIn("Apply explicit shot edits to shape, color and linework first", checked)
        self.assertIn("match the sheet, keeping unlined edges unlined", checked)
        self.assertIn("one flat color texture", checked)
        self.assertNotIn("Animate a thin drawn", checked)
        state["image_asset"]["project_id"] = "SuperWings12"
        self.assertEqual(checked, published())
        state["image_asset"]["project_id"] = ""
        self.assertEqual(legacy, published())
        state["image_asset"]["project_id"] = "Katuri8"
        self.assertEqual(legacy, published())
        state["image_asset"].update(enabled=False, project_id="superwings12")
        self.assertEqual(legacy, published())
        state["image_asset"]["enabled"] = True
        state["images"][0]["surface_2d"] = False
        self.assertIsNone(published())

    def test_exact_scoped_prompt_and_no_other_authority_changes(self):
        off = state_for([character("hero"), character("partner")])
        on = copy.deepcopy(off)
        on["images"][0]["surface_2d"] = True
        off_job, on_job = job(off), job(on)
        record = on_job["images"][0]
        self.assertTrue(record.pop("surface_2d"))
        instruction = record.pop("surface_2d_instruction")
        for fragment in ("@image1", 'Target "hero"', "surface-conforming graphic mouth only",
                         "curved 3D facial surface", "shared scene-lighting response", "recessed oral depth",
                         "lip-sync authority", "explicit mouth hold", "At all other times", "not other targets"):
            self.assertIn(fragment, instruction)
        self.assertNotIn("do not freeze the mouth", instruction)
        self.assertEqual(off_job, on_job)
        visible = prompt._build_user_readable_prompt_package(on)
        self.assertNotIn(instruction, visible)
        self.assertIn("2D표현: 사용", visible)
        self.assertEqual(visible.count("2D표현: 사용"), 1)
        self.assertEqual(off["text"], on["text"])

    def test_summary_language_does_not_change_machine_instructions(self):
        state = state_for([character(enabled=True), character("partner")])
        korean_machine = prompt._build_data_only_prompt_package(state)
        korean_visible = prompt._build_user_readable_prompt_package(state)
        state["ui"]["language"] = "en"
        english_visible = prompt._build_user_readable_prompt_package(state)
        self.assertIn("2DSurface: On", english_visible)
        self.assertEqual(english_visible.count("2DSurface: On"), 1)
        self.assertEqual(korean_machine, prompt._build_data_only_prompt_package(state))
        for visible in (korean_visible, english_visible):
            for detailed in ("User-selected 2DSurface", "graphic mouth", "Custom:",
                             "Custom Type:", "Custom Role:", "Keep Out:", "TARGET GENERATOR:"):
                self.assertNotIn(detailed, visible)
        state["images"][0]["surface_2d"] = False
        self.assertNotIn("2DSurface", prompt._build_user_readable_prompt_package(state))

    def test_no_stale_instruction_after_uncheck_or_main_type_change(self):
        for main in prompt.IMAGE_MAIN_TYPE_CHOICES:
            row = character(enabled=True)
            row["image_main_type"] = main
            state = state_for([row])
            expected = main == "Character"
            self.assertEqual(state["images"][0]["surface_2d"], expected)
            self.assertEqual(bool(job(state)["images"][0].get("surface_2d_instruction")), expected)
        row = character(enabled=True)
        row["surface_2d"] = False
        self.assertNotIn("surface_2d_instruction", job(state_for([row]))["images"][0])
        for raw in ("false", "true", 1, None):
            row["surface_2d"] = raw
            self.assertFalse(state_for([row])["images"][0]["surface_2d"])

    def test_optional_subtype_and_empty_target_do_not_block(self):
        row = character(enabled=True)
        row.update(image_sub_type="", owner="")
        record = job(state_for([row]))["images"][0]
        self.assertIn("@image1, its assigned character", record["surface_2d_instruction"])
        self.assertEqual(record["target_id"], "")

    def test_roundtrip_reorder_and_five_shot_drafts(self):
        for shot in range(1, 6):
            state = state_for([character("hero", shot % 2 == 1), character("partner")])
            state["shot"]["number"] = shot
            for _ in range(20):
                state = prompt._normalize_state(json.loads(json.dumps(state)))
            source = copy.deepcopy(state)
            source[prompt.SOURCE_SYNC_REVISION_KEY] = 9
            state[prompt.UI_EDIT_REVISION_KEY] = 8
            source["images"] = list(reversed(source["images"]))
            for row in source["images"]:
                row["surface_2d"] = False
            merged = prompt._merge_prompt_revision_axes(source, state)
            rows = {row["asset_source_uid"]: row for row in merged["images"] if row.get("asset_source_uid")}
            self.assertEqual(rows["hero"]["surface_2d"], shot % 2 == 1)
            self.assertFalse(rows["partner"]["surface_2d"])
            self.assertEqual(rows["hero"]["color_picks"], ["Red", "Green", "Blue"])
            self.assertEqual(rows["hero"]["binding_video_slots"], [1, 2, 3])

    def test_manual_context_retains_checked_and_unchecked(self):
        state = state_for([character(enabled=True), character("partner")])
        snapshot = prompt._manual_video_context_snapshot(state)
        restored = prompt._normalize_manual_video_context_snapshot(json.loads(json.dumps(snapshot)))
        self.assertEqual([r["fields"]["surface_2d"] for r in restored["images"][:2]], [True, False])

    def test_asset_reconnect_and_reorder_keep_only_user_selection(self):
        def payload(order):
            return {
                "schema": "hmb-image-asset-library-binding", "mode": "image_asset", "project_uid": "surface-test",
                "ordered_images": [{"order_key": uid, "source_uid": uid, "image_name": uid} for uid in order],
                "verified_assets": [{
                    "order_key": uid, "source_uid": uid, "selection_order": index + 1,
                    "verified_asset": True, "source_kind": "project", "binding_mode": "verified_asset",
                    "asset_id": uid, "asset_library_id": f"lib-{uid}", "image_main_type": "Character",
                    "image_sub_type": "Full Appearance", "surface_2d": True,
                } for index, uid in enumerate(order)],
            }
        state = prompt._apply_image_asset_payload(prompt._default_widget_state(), payload(["hero", "partner"]), connected=True)
        self.assertFalse(state["images"][0]["surface_2d"], "Incoming asset metadata must not auto-enable this Prompt option.")
        state["images"][0]["surface_2d"] = True
        for _ in range(5):
            state = prompt._apply_image_asset_payload(state, payload(["partner", "hero"]), connected=True)
            self.assertEqual([row["surface_2d"] for row in state["images"][:2]], [False, True])
            state = prompt._apply_image_asset_payload(state, {}, connected=False)
            state = prompt._apply_image_asset_payload(state, payload(["hero", "partner"]), connected=True)
            self.assertEqual([row["surface_2d"] for row in state["images"][:2]], [True, False])

    def test_performance_roles_are_unchanged(self):
        for main, sub in prompt.VIDEO_TAXONOMY_WIRE_MAP:
            state = state_for([character()])
            state["videos"][0].update(video_main_type=main, video_sub_type=sub)
            before = job(state)["videos"]
            state["images"][0]["surface_2d"] = True
            self.assertEqual(before, job(state)["videos"])

    def test_exact_opaque_agent_transport(self):
        state = state_for([character(enabled=True)])
        visible = prompt._build_user_readable_prompt_package(state)
        machine = prompt._build_data_only_prompt_package(state)
        snapshot = {
            "schema": "hmb-prompt-paired-snapshot", "version": 1, "generation": 1,
            "visible_sha256": hashlib.sha256(visible.encode()).hexdigest(),
            "machine_sha256": hashlib.sha256(machine.encode()).hexdigest(),
            "machine_prompt": machine,
        }
        source = SimpleNamespace(_hmb_agent_prompt_snapshot=lambda _: dict(snapshot))
        self.assertEqual(agent._paired_machine_prompt(
            SimpleNamespace(_hmb_verified_prompt_source_node=source), visible), machine)


if __name__ == "__main__":
    unittest.main(verbosity=2)
