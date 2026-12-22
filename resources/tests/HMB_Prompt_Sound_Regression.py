"""Prompt Sound contract fixtures; no application, provider, media submission or network."""
from __future__ import annotations
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import HMBPromptLibrary as prompt
import HMBImageAssetLibrary as image_node
import HMBSoundLibrary as sound_node
import _hmb_sound as sound
import _hmb_shot_routing as routing

CHANNEL = "11111111-1111-4111-8111-111111111111"
SHOTS = [{"channel_uuid": CHANNEL, "shot_uuid": f"22222222-2222-4222-8222-{i:012d}",
          "number": i, "name": f"Shot {i}", "selected_source_uids": []} for i in range(1, 3)]


class PromptSoundRegression(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="hmb-prompt-sound-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve() / "superwings12" / "Ai_Ct_audio"
        (self.root / "Dialogue").mkdir(parents=True)
        self.audio = self.root / "Dialogue" / "Hero.wav"
        self.audio.write_bytes(b"fixture audio identity only; no listening claim")
        self.snapshot = {"schema": sound.SCHEMA, "version": 1, "project_id": "superwings12", "project_root": str(self.root),
            "project_uid": sound.project_uid(self.root), "channel_uuid": CHANNEL, "revision": 3, "tracks": []}
        for index, shot in enumerate([SHOTS[0], SHOTS[0], SHOTS[1]], 1):
            self.snapshot["tracks"].append({"instance_id": f"track-{index}", "source_uid": sound.source_uid(self.root, "Dialogue/Hero.wav"),
                "relative_path": "Dialogue/Hero.wav", "path": str(self.audio), "media_signature": sound.media_signature(self.audio),
                "name": "Hero", "role": "Dialogue", "purpose": "both", "transcript": "  원본 대사 {0}\nOFF  ",
                "target": "Hero", "in_seconds": 0, "out_seconds": None, "start_seconds": index - 1, "gain_db": 0,
                "enabled": True, "loop": False, "lipsync": False, "duration_seconds": 8,
                "channel_uuid": CHANNEL, "shot_uuid": shot["shot_uuid"]})
        self.snapshot = sound.normalize_sound_snapshot(self.snapshot)
        self.state = prompt._normalize_state({**prompt._default_widget_state(), "multi_shot_enabled": True,
            "shot": SHOTS[0], "image_asset": {"project_id": "superwings12", "shot_catalog": SHOTS,
                "shot_catalog_routing": {"publisher_instance_uuid": CHANNEL, "channel_uuid": CHANNEL,
                    "generation": 1, "metadata_sha256": "a" * 64}}})
        self.node = prompt.HMBPromptLibrary(name="Prompt Sound fixture")
        self.node._current_state = lambda: deepcopy(self.state)
        self.source = SimpleNamespace(_hmb_sound_snapshot_for=lambda **_kwargs: deepcopy(self.snapshot))

    def test_sound_analysis_reads_verify_originals_without_enabling_the_mix(self):
        from _hmb_analysis_delivery import _prompt_analysis_originals

        # Keep the normal execution snapshot silent while projecting an original.
        track = self.snapshot["tracks"][0]
        track["enabled"] = False
        selected = {"kind": "audio", "selector": track["instance_id"], "source_id": "audio:test",
                    "path": track["path"], "start_seconds": 0., "end_seconds": 1.}
        document = {"analysis_sources": [selected], "_analysis_sound": self.snapshot,
                    "_analysis_project": "superwings12"}
        scope = dict(channel_uuid=CHANNEL, shot_uuid=track["shot_uuid"])
        with patch.object(self.node, "_hmb_prompt_shot_document", return_value=document):
            row, = self.node._hmb_analysis_originals_for(**scope)
            self.assertEqual(row["path"], track["path"])
            self.assertNotIn("selector", row)
            self.assertFalse(track["enabled"])
            self.audio.write_bytes(b"changed")
            public, = self.node._hmb_analysis_sources_for(**scope)
            self.assertNotIn("path", public)
            self.assertNotIn("selector", public)
            self.assertEqual(self.node._hmb_analysis_reference_for(kind="audio", source_id="missing", **scope), {})
            for method in (self.node._hmb_analysis_reference_for, self.node._hmb_analysis_upstream_reference_for):
                with self.assertRaises(sound.SoundError) as blocked:
                    method(kind="audio", source_id="audio:test", **scope)
                self.assertEqual(blocked.exception.code, "SOUND_SOURCE_CHANGED")
            with self.assertRaises(sound.SoundError) as blocked:
                _prompt_analysis_originals(self.node, CHANNEL, track["shot_uuid"], preview=False)
            self.assertEqual(blocked.exception.code, "SOUND_SOURCE_CHANGED")
            self.assertFalse(track["enabled"])


    def test_duplicate_analysis_tracks_share_one_current_signature_read(self):
        track = self.snapshot["tracks"][0]
        duplicate = dict(track, instance_id="duplicate")
        self.snapshot["tracks"].append(duplicate)
        sources = [{"kind": "audio", "source_id": "audio:" + it["instance_id"],
                    "selector": it["instance_id"], "path": it["path"]} for it in (track, duplicate)]
        document = {"analysis_sources": sources, "_analysis_sound": self.snapshot,
                    "_analysis_project": "superwings12"}
        scope = dict(channel_uuid=CHANNEL, shot_uuid=track["shot_uuid"])
        with patch.object(self.node, "_hmb_prompt_shot_document", return_value=document):
            with patch.object(sound, "media_signature", wraps=sound.media_signature) as verify:
                self.assertEqual(len(self.node._hmb_analysis_originals_for(**scope)), 2)
                self.assertEqual(verify.call_count, 1)
                self.assertEqual(len(self.node._hmb_analysis_originals_for(**scope)), 2)
                self.assertEqual(verify.call_count, 2)
            duplicate["media_signature"] = "f" * 64
            with self.assertRaises(sound.SoundError) as blocked:
                self.node._hmb_analysis_originals_for(**scope)
            self.assertEqual(blocked.exception.code, "SOUND_SOURCE_CHANGED")

    def test_no_sound_output_remains_unchanged_and_authored_fields_stay_five(self):
        state = prompt._default_widget_state()
        original = prompt._build_data_only_prompt_package(state)
        self.assertNotIn('"audios"', original)
        self.assertNotIn('"sound_direction"', original)
        self.assertEqual(prompt.TEXT_FIELD_NAMES,
            ["PROJECT_STYLE_LOOK", "SCENE_CONTEXT", "EMOTION_INTENT", "VIDEO_VFX", "PRESERVED_TEXT"])
        with patch.object(self.node, "_registered_sound_source", return_value=None):
            projected = self.node._apply_sound_source(prompt._normalize_state({**state, "sound_sources": [{"instance_id": "forged", "path": "C:/private.wav"}]}))
        self.assertEqual(prompt._build_data_only_prompt_package(projected), original)

    def test_unconfigured_sound_first_drag_is_optional_until_project_selection(self):
        state = prompt._normalize_state(prompt._default_widget_state())
        for index, field in enumerate(prompt.TEXT_FIELD_NAMES):
            state["text"][field] = f"  exact {index} {{0}} OFF\n  "
        baseline = prompt._build_data_only_prompt_package(state)
        current = {"value": {}}
        source = SimpleNamespace(_hmb_sound_snapshot_for=lambda **_kwargs: deepcopy(current["value"]))
        with patch.object(self.node, "_registered_sound_source", return_value=source):
            empty = self.node._apply_sound_source(deepcopy(state))
            self.assertEqual(prompt._build_data_only_prompt_package(empty), baseline)
            self.assertEqual(empty["text"], state["text"])
            self.assertEqual(empty["sound_sources"], [])
            self.assertEqual(self.node._hmb_current_sound_snapshot, {})
            configured = deepcopy(self.snapshot)
            configured["channel_uuid"] = ""
            configured["tracks"] = [dict(configured["tracks"][0], channel_uuid="", shot_uuid="")]
            current["value"] = configured
            ready = self.node._apply_sound_source(deepcopy(empty))
            self.assertEqual(len(ready["sound_sources"]), 1)
            self.assertEqual(ready["text"], state["text"])
            self.assertIn('"audios"', prompt._build_data_only_prompt_package(ready))
            current["value"] = {}
            cleared = self.node._apply_sound_source(deepcopy(ready))
            self.assertEqual(prompt._build_data_only_prompt_package(cleared), baseline)
            current["value"] = None
            with self.assertRaises(sound.SoundError):
                self.node._apply_sound_source(deepcopy(empty))

    def test_scoped_sound_matches_full_selection_without_rebuilding_media_or_storing_pages(self):
        archived = prompt._select_prompt_shot_document(deepcopy(self.state), SHOTS[1])
        archived["sound_overlays"] = {"track-3": {"transcript": "  archived OFF  ", "gain_db": -3}}
        self.state["shot_documents"] = prompt._store_prompt_shot_document(archived)["shot_documents"]
        self.state["sound_overlays"] = {"track-1": {"enabled": False}}
        before = deepcopy(self.state)
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            for shot in SHOTS:
                with self.subTest(shot=shot["number"]):
                    previous = prompt._select_prompt_shot_document(prompt._normalize_state(deepcopy(self.state)), shot)
                    expected = self.node._sound_snapshot_for_state(previous)
                    with (patch.object(prompt, "_normalize_state", side_effect=AssertionError("rebuilt editor")),
                          patch.object(prompt, "_normalize_image_item", side_effect=AssertionError("rebuilt image")),
                          patch.object(prompt, "_store_prompt_shot_document", side_effect=AssertionError("stored page"))):
                        actual = self.node._hmb_sound_snapshot_for(CHANNEL, shot["shot_uuid"])
                    self.assertEqual(actual, expected)
                    self.assertEqual(self.state, before)
            with self.assertRaises(sound.SoundError) as mismatch:
                self.node._hmb_sound_snapshot_for(CHANNEL, "missing")
            self.assertEqual(mismatch.exception.code, "SOUND_SHOT_MISMATCH")

    def test_scoped_sound_rechecks_archived_project_edits_and_live_sources_without_clock_changes(self):
        key = prompt._prompt_document_key(SHOTS[1])
        clips = [dict(in_seconds=0, out_seconds=1, start_seconds=0)]
        archived = {"image_asset": {"project_id": " superwings12 "},
                    "sound_overlays": {"track-3": {"ranges": clips, "range_enabled": True}},
                    "sound_direction": "@audio1 1번 구간을 0.5초 늦게 시작", "sound_prompt": ""}
        self.state["shot_documents"][key] = archived
        def read():
            return self.node._hmb_sound_snapshot_for(CHANNEL, SHOTS[1]["shot_uuid"])["tracks"][2]
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            first = read()
            self.assertEqual(first["ranges"][0]["start_seconds"], 0)
            first["ranges"][0]["start_seconds"] = 42
            archived.pop("sound_prompt")
            self.assertEqual(read()["ranges"][0]["start_seconds"], 0.5)
            archived["sound_overlays"]["track-3"]["range_enabled"] = False
            self.snapshot["tracks"][2]["transcript"] = "  latest OFF  "
            latest = read()
            self.assertNotIn("ranges", latest)
            self.assertEqual(latest["transcript"], "  latest OFF  ")
            archived["image_asset"]["project_id"] = "other"
            with self.assertRaises(sound.SoundError) as mismatch:
                read()
            self.assertEqual(mismatch.exception.code, "SOUND_PROJECT_MISMATCH")
            archived["image_asset"]["project_id"] = "superwings12"
            self.snapshot["preparing"] = True
            with self.assertRaises(sound.SoundPreparingError):
                read()

    def test_scoped_sound_preserves_unbound_adoption_and_rejects_wrong_owners(self):
        self.state["shot"] = {}
        self.state["sound_overlays"] = {"track-1": {"transcript": "First chosen Shot"}}
        def read():
            return self.node._hmb_sound_snapshot_for(CHANNEL, SHOTS[0]["shot_uuid"])["tracks"][0]
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            self.assertEqual(read()["transcript"], "First chosen Shot")
            self.state["shot_documents"]["__unbound__"] = "{}"
            self.assertEqual(read()["transcript"], "First chosen Shot")
            self.state["shot_documents"][prompt._prompt_document_key(SHOTS[1])] = "{}"
            self.assertEqual(read()["transcript"], self.snapshot["tracks"][0]["transcript"])
            self.state["multi_shot_enabled"] = False
            with self.assertRaisesRegex(RuntimeError, "Legacy"):
                read()
            self.state["shot"] = SHOTS[0]
            self.assertEqual(read()["transcript"], "First chosen Shot")
            self.state["image_asset"]["shot_catalog_routing"]["metadata_sha256"] = "invalid"
            with self.assertRaises(sound.SoundError) as mismatch:
                read()
            self.assertEqual(mismatch.exception.code, "SOUND_SHOT_MISMATCH")
            for name, value in (("_hmb_node_deleted", True), ("_hmb_manual_rebind", {})):
                with patch.object(self.node, name, value, create=True), self.assertRaisesRegex(RuntimeError, "no longer bound"):
                    read()

    def test_exact_scope_instance_overlays_and_literal_public_directions(self):
        self.state["text"]["EMOTION_INTENT"] = "keep performance 0 OFF"
        self.state["text"]["VIDEO_VFX"] = "keep VFX {unchanged}"
        self.state["sound_direction"] = "  짧게, {정확한 대사}\n0 OFF  "
        self.state["sound_overlays"] = {
            "track-1": {"start_seconds": 0, "gain_db": 0, "loop": False, "lipsync": True, "transcript": "  안녕 {0}\nOFF  "},
            "track-2": {"start_seconds": 2, "enabled": False},
            "track-3": {"transcript": "must not cross the Shot boundary"},
        }
        before = deepcopy(self.snapshot)
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(deepcopy(self.state))
            snapshot = self.node._hmb_sound_snapshot_for(CHANNEL, SHOTS[0]["shot_uuid"])
        self.assertEqual(self.snapshot, before)
        self.assertEqual(len(snapshot["tracks"]), 3, "immutable transport keeps the complete source snapshot")
        self.assertEqual(snapshot["tracks"][0]["transcript"], "  안녕 {0}\nOFF  ")
        self.assertEqual(snapshot["tracks"][2]["transcript"], before["tracks"][2]["transcript"])
        self.assertEqual(len(state["sound_sources"]), 2)
        machine = prompt._build_data_only_prompt_package(state)
        lines = machine.splitlines()
        job = json.loads(lines[lines.index(prompt.PUBLIC_JOB_CONTRACT_HEADER) + 1])
        self.assertEqual(len(job["audios"]), 1)
        self.assertEqual(job["audios"][0]["audio"], "@audio1")
        self.assertEqual(job["audios"][0]["transcript"], "  안녕 {0}\nOFF  ")
        self.assertEqual(job["sound_direction"], self.state["sound_direction"])
        self.assertEqual(job["audios"][0]["start_seconds"], 0)
        self.assertEqual(job["audios"][0]["gain_db"], 0)
        self.assertIs(job["audios"][0]["loop"], False)
        self.assertNotIn(str(self.root), machine)
        self.assertNotIn("media_signature", machine)
        self.assertEqual(state["text"], self.state["text"])

    def test_invalid_connected_scope_project_and_timing_are_explicit(self):
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            changed = deepcopy(self.state)
            changed["image_asset"]["project_id"] = "Other"
            with self.assertRaisesRegex(sound.SoundError, "프로젝트"):
                self.node._sound_snapshot_for_state(changed)
            changed = deepcopy(self.state)
            changed["shot"]["channel_uuid"] = "other-channel"
            with self.assertRaisesRegex(sound.SoundError, "채널"):
                self.node._sound_snapshot_for_state(changed)
            changed = deepcopy(self.state)
            changed["sound_overlays"] = {"track-1": {"in_seconds": 3, "out_seconds": 1}}
            with self.assertRaises(sound.SoundError):
                self.node._sound_snapshot_for_state(changed)

    def test_pending_sound_add_is_typed_preparing_and_never_an_empty_ready_snapshot(self):
        preparing = deepcopy(self.snapshot)
        preparing["preparing"] = True
        source = SimpleNamespace(_hmb_sound_snapshot_for=lambda **_kwargs: deepcopy(preparing))
        with patch.object(self.node, "_registered_sound_source", return_value=source):
            with self.assertRaises(sound.SoundPreparingError) as result:
                self.node._sound_snapshot_for_state(deepcopy(self.state))
        self.assertIs(getattr(result.exception, "hmb_sound_preparing", False), True)
        self.assertEqual(result.exception.code, "SOUND_PREPARING")

    def test_range_cue_moves_only_numbered_clip_and_keeps_one_reference(self):
        clips = [dict(in_seconds=0, out_seconds=1.2, start_seconds=0),
                 dict(in_seconds=1.2, out_seconds=3.4, start_seconds=1.2)]
        self.state["sound_overlays"] = {"track-1": {"range_enabled": True, "ranges": clips}, "track-2": {"enabled": False}}
        self.state["sound_direction"] = "@audio1 2번 구간을 0.5초 늦게 시작"
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            for _ in range(2):
                projected = self.node._apply_sound_source(deepcopy(self.state))
                snapshot = self.node._hmb_current_sound_snapshot
                self.assertEqual(snapshot["tracks"][0]["ranges"][1], dict(clips[1], start_seconds=1.7))
                self.assertNotIn("ranges", snapshot["tracks"][2])
                job = json.loads(prompt._build_data_only_prompt_package(projected).split(prompt.PUBLIC_JOB_CONTRACT_HEADER + "\n")[1].splitlines()[0])
                self.assertEqual(len(job["audios"]), 1)
                self.assertEqual(job["audios"][0]["ranges"][1],
                                 dict(clips[1], range_number=2, start_seconds=1.7, speaker_reference=None))
            self.state["sound_overlays"]["track-1"]["range_enabled"] = False
            snapshot = self.node._sound_snapshot_for_state(self.state)
            self.assertNotIn("ranges", snapshot["tracks"][0])
            self.assertEqual(clips[1]["start_seconds"], 1.2)

    def test_mix_first_does_not_consume_dialogue_provider_audio_slot(self):
        self.snapshot["tracks"][0].update(purpose="mix", role="Music", name="BGM")
        self.snapshot["tracks"][1].update(purpose="both", role="Dialogue", name="Dialogue")
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(deepcopy(self.state))
        machine = prompt._build_data_only_prompt_package(state)
        lines = machine.splitlines()
        job = json.loads(lines[lines.index(prompt.PUBLIC_JOB_CONTRACT_HEADER) + 1])
        self.assertEqual([(row["name"], row["audio"]) for row in job["audios"]], [("BGM", "@mix1"), ("Dialogue", "@audio1")])
        self.assertNotIn("source_uid", json.dumps(job["audios"]))
        self.assertNotIn("media_signature", machine)
        self.assertNotIn(str(self.root), machine)

    def test_saved_lipsync_flag_is_effective_only_for_reference_dialogue(self):
        self.snapshot["tracks"][0].update(purpose="mix", lipsync=True, role="Dialogue", target="")
        self.snapshot["tracks"][1].update(purpose="reference", lipsync=True, role="SFX", target="", name="Boom")
        original = deepcopy(self.snapshot)
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            projected = self.node._apply_sound_source(deepcopy(self.state))
            private = self.node._hmb_sound_snapshot_for(CHANNEL, SHOTS[0]["shot_uuid"])
        self.assertEqual([row["lipsync"] for row in private["tracks"][:2]], [False, False])
        for row in projected["sound_sources"]:
            row["lipsync"] = True  # Restore a Prompt document from before the fix.
        data = self.job_data(projected)
        self.assertEqual([(row["audio"], row["lipsync"]) for row in data["audios"]], [("@mix1", False), ("@audio1", False)])
        self.assertEqual(self.snapshot, original)
        self.assertEqual(projected["text"]["VIDEO_VFX"], self.state["text"]["VIDEO_VFX"])

    def test_legacy_empty_reference_dialogue_uses_the_recording(self):
        for legacy in ("missing", None, "", False, True):
            with self.subTest(legacy=legacy):
                source = self.snapshot["tracks"][0]
                source["lipsync"] = legacy
                if legacy == "missing":
                    del source["lipsync"]
                original = deepcopy(self.snapshot)
                captured = sound.normalize_sound_snapshot(self.snapshot, for_execution=True)
                self.assertTrue(captured["tracks"][0]["lipsync"])
                with patch.object(self.node, "_registered_sound_source", return_value=self.source):
                    projected = self.node._apply_sound_source(deepcopy(self.state))
                    projected["sound_sources"][0].pop("lipsync", None)
                    self.assertTrue(self.job_data(projected)["audios"][0]["lipsync"])
                self.assertEqual(self.snapshot, original)

    def speaker_reference_state(self):
        state = deepcopy(self.state)
        sheet = {"label": "Hero sheet.png", "asset_source_uid": "sheet-id",
                 "asset_managed": True, "image_main_type": "Character", "image_sub_type": "Full Appearance"}
        preview = {"label": "Original preview.mov", "video_uid": "preview-id"}
        mask = {"label": "Color guide.mov", "video_uid": "mask-id", "picker_speaker_mask": True}
        state["images"] = [sheet, dict(sheet, asset_source_uid="other-shot")]
        state["videos"] = [preview, mask]
        state["image_asset"].update(enabled=True, ordered_source_uids=["sheet-id"])
        state["picker"].update(enabled=True, ordered_video_uids=["preview-id", "mask-id"], markers=[
            {"video_uid": "mask-id", "color": "Red", "asset_id": "Hero"},
            {"video_uid": "mask-id", "color": "Yellow", "asset_id": "Villain"},
            {"video_uid": "mask-id", "color": "Green", "asset_id": "Hero"},
            {"video_uid": "mask-id", "color": "Green", "asset_id": "Villain"},
            {"video_uid": "different-mask", "color": "Blue", "asset_id": "Hero"},
        ])
        state["sound_overlays"] = {
            "track-1": {"speaker_binding": {"kind": "image", "source_id": "sheet-id", "color": ""}},
            "track-2": {"speaker_binding": {"kind": "video", "source_id": "mask-id", "color": "Red"}},
        }
        return state

    @staticmethod
    def job_data(state):
        lines = prompt._build_data_only_prompt_package(state).splitlines()
        return json.loads(lines[lines.index(prompt.PUBLIC_JOB_CONTRACT_HEADER) + 1])

    def concat_tracks(self):
        return [dict(row, target="", transcript="", start_seconds=0) for row in self.snapshot["tracks"][:2]]

    def concat_plan(self, tracks):
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            return self.node._hmb_preflight_sound_concat(self.source, CHANNEL, SHOTS[0]["shot_uuid"], tracks)

    def test_concat_rebases_decoded_clips_and_keeps_prompt_speakers_on_one_new_reference(self):
        tracks = self.concat_tracks()
        tracks[0].update(_concat_duration_seconds=7.95, gain_db=-3)
        tracks[1].update(in_seconds=1, out_seconds=4)
        self.state = self.speaker_reference_state()
        first, second = self.state["sound_overlays"].values()
        first.update(prompt="  A 대사  ", gain_db=-5)
        second.update(gain_db=-2, ranges=[
            {"start_seconds": 9, "in_seconds": 1.1, "out_seconds": 2.1,
             "prompt": "B", "speaker_bindings": [second["speaker_binding"]]},
            {"start_seconds": 10, "in_seconds": 2.1, "out_seconds": 4, "speaker_bindings": [None]}])
        original = deepcopy((self.state, tracks))
        controls = self.concat_plan(tracks)
        self.assertEqual((self.state, tracks), original, "Preflight must not edit either node")
        self.assertEqual(controls["gain_db"], -2)
        self.assertEqual([r["start_seconds"] for r in controls["ranges"]], [0, 9, 10])
        self.assertAlmostEqual(controls["ranges"][1]["in_seconds"], 8.05)
        self.assertAlmostEqual(controls["ranges"][-1]["out_seconds"], 10.95)
        other = sound.normalize_sound_snapshot(self.snapshot, for_execution=True)["tracks"][2]
        joined = dict(tracks[0], instance_id="joined", duration_seconds=10.95, **controls)
        self.snapshot.update(tracks=[joined, other], revision=4)
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(prompt._normalize_state(self.state))
        self.assertEqual([row["instance_id"] for row in state["sound_sources"]], ["joined"])
        self.assertEqual(self.node._hmb_current_sound_snapshot["tracks"][1], other)
        restored = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
        audio, = self.job_data(restored)["audios"]
        self.assertEqual(audio["audio"], "@audio1")
        self.assertEqual([row.get("prompt") for row in audio["ranges"]], ["  A 대사  ", "B", None])
        self.assertEqual([row["speaker_reference"] for row in audio["ranges"]],
                         [{"source": "@image1"}, {"source": "@video2", "mask_color": "Red"}, None])
        self.assertNotIn("mask-id", json.dumps(audio))

    def test_concat_keeps_authored_clip_prompts_without_speaker_targets(self):
        from HMBAgentLibrary import _has_paired_authored_direction
        original = deepcopy(self.snapshot)
        for purpose in ("mix", "reference", "both"):
            with self.subTest(purpose=purpose):
                self.snapshot = deepcopy(original)
                tracks = [dict(row, purpose=purpose, role="Music", duration_seconds=2)
                          for row in self.concat_tracks()]
                directions = ["  첫 소절은 작게  ", "두 번째 소절부터 크게"]
                self.state["sound_overlays"] = {row["instance_id"]: {"prompt": text}
                                                for row, text in zip(tracks, directions)}
                controls = self.concat_plan(tracks)
                joined = dict(tracks[0], instance_id="joined", duration_seconds=4, **controls)
                self.snapshot.update(tracks=[joined, self.snapshot["tracks"][2]], revision=4)
                with patch.object(self.node, "_registered_sound_source", return_value=self.source):
                    state = self.node._apply_sound_source(prompt._normalize_state(self.state))
                restored = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
                audio, = self.job_data(restored)["audios"]
                self.assertEqual([r.get("prompt") for r in audio["ranges"]], directions)
                self.assertEqual([r["start_seconds"] for r in audio["ranges"]], [0, 2])
                self.assertTrue(_has_paired_authored_direction(prompt._build_data_only_prompt_package(restored)))
                if purpose == "mix":
                    self.assertTrue(all("speaker_reference" not in r and "speaker_references" not in r
                                        for r in audio["ranges"]))

    def test_concat_reads_the_requested_document_without_switching_and_checks_live_authority(self):
        tracks = self.concat_tracks()
        self.assertIsNone(self.concat_plan(tracks))
        self.state = self.speaker_reference_state()
        self.state = prompt._select_prompt_shot_document(self.state, SHOTS[1])
        self.state["sound_overlays"] = {"track-1": {"audio_sub_type": "Analysis"}}
        previous = deepcopy(self.state)
        plan = self.concat_plan(tracks)
        self.assertEqual([row["start_seconds"] for row in plan["ranges"]], [0, 8])
        self.assertEqual(self.state, previous)
        with self.assertRaises(sound.SoundError):
            self.concat_plan([tracks[0], self.snapshot["tracks"][2]])
        with patch.object(self.node, "_registered_sound_source", return_value=None), self.assertRaises(sound.SoundError):
            self.node._hmb_preflight_sound_concat(self.source, CHANNEL, SHOTS[0]["shot_uuid"], tracks)

    def test_concat_disabled_timing_plays_back_contiguously_and_reuses_track_speaker(self):
        self.state = self.speaker_reference_state()
        self.state["sound_overlays"]["track-2"].update(range_enabled=False, start_seconds=1,
            ranges=[{"start_seconds": 1, "in_seconds": 2, "out_seconds": 3, "speaker_bindings": [None]}])
        first, second = self.concat_plan(self.concat_tracks())["ranges"]
        self.assertEqual(first["start_seconds"], 0)
        self.assertEqual((second["start_seconds"], second["in_seconds"], second["out_seconds"]), (8, 8, 16))
        self.assertEqual(second["speaker_bindings"][0]["color"], "Red")

    def test_concat_off_respects_decoded_trim_and_compares_only_effective_lipsync(self):
        self.state = self.speaker_reference_state()
        tracks = self.concat_tracks()
        tracks[0].update(in_seconds=.25, out_seconds=1.5, _concat_duration_seconds=1.24)
        first, second = self.state["sound_overlays"].values()
        first.update(range_enabled=False, in_seconds=.5, out_seconds=1, lipsync=True)
        second.update(lipsync=False)
        for purpose in ("both", "mix"):
            for row in tracks:
                row.update(purpose=purpose, lipsync=False)
            original = deepcopy((self.state, tracks))
            plan = self.concat_plan(tracks)
            self.assertIs(plan["lipsync"], False)
            a, b = plan["ranges"]
            self.assertEqual((a["in_seconds"], a["out_seconds"], b["start_seconds"]), (0, 1.24, 1.24))
            self.assertEqual((self.state, tracks), original)
        second["lipsync"] = True
        self.assertIs(self.concat_plan(tracks)["lipsync"], True)

    def test_concat_at_overlay_capacity_leaves_room_for_a_new_edit_and_protects_live_rows(self):
        self.state = self.speaker_reference_state()
        # A previous shot's still-live ID precedes 61 older detached IDs.
        self.state["sound_overlays"] = {"track-3": {"purpose": "mix"},
            **{f"old-{i}": {"transcript": str(i)} for i in range(61)}, **self.state["sound_overlays"]}
        tracks = self.concat_tracks()
        controls = self.concat_plan(tracks)
        joined = dict(tracks[0], instance_id="new", duration_seconds=16, **controls)
        self.snapshot.update(tracks=[joined, self.snapshot["tracks"][2]], revision=4)
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(prompt._normalize_state(self.state))
            state["sound_overlays"]["new"] = {"role": "SFX", "gain_db": -4}
            updated = self.node._apply_sound_source(prompt._normalize_state(state))
        row, = updated["sound_sources"]
        self.assertEqual((row["role"], row["gain_db"]), ("SFX", -4))
        self.assertEqual([clip["speaker_bindings"][0]["source_id"] for clip in row["ranges"]], ["sheet-id", "mask-id"])
        self.assertEqual(set(self.state["sound_overlays"]) - set(updated["sound_overlays"]), {"old-0"})

    def test_concat_fails_closed_on_conflicting_prompt_controls_and_numbered_cues(self):
        tracks = self.concat_tracks()
        for overlay in [{"audio_sub_type": "Analysis"}, {"audio_sub_type": "Ignore"}, {"enabled": False},
                        {"purpose": "mix"}, {"role": "Music"}, {"gain_db": -2}, {"loop": True},
                        {"prompt": "@audio2 1번 구간을 0.5초 늦게 시작"},
                        {"ranges": [{"start_seconds": 1, "in_seconds": 0, "out_seconds": 2, "prompt": "@audio2를 사용"}]},
                        {"ranges": [{"start_seconds": 1, "in_seconds": 0, "out_seconds": 9}]}]:
            self.state["sound_overlays"] = {"track-2": overlay}
            with self.subTest(overlay=overlay), self.assertRaises(sound.SoundError):
                self.concat_plan(tracks)
        self.state["sound_overlays"] = {}
        self.state["sound_direction"] = "@audio2 speed up"
        with self.assertRaises(sound.SoundError):
            self.concat_plan(tracks)

    def test_speaker_reference_uses_exact_sources_and_colors_after_reordering(self):
        state = self.speaker_reference_state()
        state["sound_overlays"]["track-2"]["range_enabled"] = False
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(prompt._normalize_state(state))
        self.assertEqual([(r["kind"], r["is_mask"], r["colors"]) for r in state["speaker_sources"]],
                         [("image", False, []), ("video", False, []), ("video", True, ["Red", "Yellow"])])

        def audios(widget):
            return self.job_data(widget)["audios"]

        self.assertEqual([row["speaker_reference"] for row in audios(state)],
                         [{"source": "@image1"}, {"source": "@video2", "mask_color": "Red"}])
        self.assertIn("Speaker reference: @video2 / Mask color: Red", prompt._build_prompt_package(state))
        self.assertNotIn("speaker_binding", self.node._hmb_current_sound_snapshot["tracks"][0])
        state["videos"].reverse()
        self.assertEqual(audios(state)[1]["speaker_reference"], {"source": "@video1", "mask_color": "Red"})

        restored = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
        self.assertEqual(audios(restored)[1]["speaker_reference"], {"source": "@video1", "mask_color": "Red"})
        restored["sound_overlays"]["track-2"]["speaker_binding"]["color"] = "Green"
        self.assertNotIn("speaker_reference", audios(restored)[1])
        restored["sound_overlays"]["track-2"]["speaker_binding"] = {"kind": "video", "source_id": "preview-id"}
        self.assertEqual(audios(restored)[1]["speaker_reference"], {"source": "@video2"})
        restored["videos"][1]["video_sub_type"] = "Analysis"
        self.assertNotIn("speaker_reference", audios(restored)[1])
        restored["videos"][1]["video_sub_type"] = ""
        restored["sound_sources"][1]["purpose"] = "mix"
        self.assertNotIn("speaker_reference", audios(restored)[1])

    def test_all_selected_sheet_types_are_available_to_common_and_range_targets(self):
        state = self.speaker_reference_state()
        seed = state["images"][0]
        types = ["Character", "Character Prop", "Background Prop", "Environment / Background", "Custom / Context", ""]
        sheets = [dict(seed, asset_source_uid=f"sheet-{index}", label="Same sheet.png",
                       image_main_type=types[index % len(types)], image_sub_type="")
                  for index in range(prompt.MAX_IMAGES)]
        state["images"] = sheets
        ids = [sheet["asset_source_uid"] for sheet in sheets]
        state["image_asset"]["ordered_source_uids"] = ids
        normalized = prompt._normalize_state(state)
        options = [s for s in normalized["speaker_sources"] if s["kind"] == "image"]
        self.assertEqual([s["source_id"] for s in options], ids)
        self.assertEqual([s["reference"] for s in options], [f"@image{i}" for i in range(1, len(ids) + 1)])
        lookup = prompt._sound_speaker_lookup(normalized)
        binding = {"kind": "image", "source_id": ids[-1], "color": ""}
        track = {"instance_id": "track-1", "purpose": "both", "ranges": [{"speaker_bindings": [binding]}]}
        overlay = {"range_enabled": False, "speaker_bindings": [binding]}
        normalized["sound_overlays"]["track-1"] = overlay
        self.assertEqual(prompt._resolved_sound_speakers(normalized, track, lookup), ([{"source": "@image50"}], []))
        overlay["range_enabled"] = True
        self.assertEqual(prompt._resolved_sound_speakers(normalized, track, lookup), ([], [[{"source": "@image50"}]]))

        # Changing a row's purpose must update both menus without renumbering the other slots.
        sheets[0].update(image_main_type="Look Reference", image_sub_type="Render Style")
        sheets[1]["image_sub_type"] = "Analysis"
        state["videos"].extend([
            {"video_uid": "lighting", "label": "Lighting.mov", "video_main_type": "Scene / Look Reference",
             "video_sub_type": "Lighting / Look"},
            {"video_uid": "analysis", "label": "Analysis.mov", "video_sub_type": "Analysis"},
            {"video_uid": "camera", "label": "Layout.mov", "video_main_type": "Scene / Look Reference",
             "video_sub_type": "Camera / Layout"},
        ])
        state["picker"]["ordered_video_uids"].extend(["lighting", "analysis", "camera"])
        restored = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
        self.assertEqual([(s["source_id"], s["reference"]) for s in restored["speaker_sources"]],
                         [(ids[i], f"@image{i+1}") for i in range(2, len(ids))]
                         + [("preview-id", "@video1"), ("mask-id", "@video2"), ("camera", "@video5")])

    def test_multiple_clip_speakers_are_scoped_ordered_and_private_until_resolved(self):
        state = self.speaker_reference_state()
        state["videos"][1]["video_sub_type"] = "Mask"
        sheet = {"kind": "image", "source_id": "sheet-id", "color": ""}
        preview = {"kind": "video", "source_id": "preview-id", "color": ""}
        red = {"kind": "video", "source_id": "mask-id", "color": "Red"}
        yellow = dict(red, color="Yellow")
        ambiguous = dict(red, color="Green")
        off_shot = dict(sheet, source_id="other-shot")
        clips = [dict(start_seconds=index, in_seconds=index, out_seconds=index + 1)
                 for index in range(5)]
        clips[0]["speaker_bindings"] = [red, None, sheet, yellow, sheet, red, off_shot, ambiguous]
        clips[2]["speaker_bindings"] = []
        clips[3]["speaker_binding"] = None
        clips[4]["speaker_binding"] = yellow
        state["sound_overlays"]["track-1"].update(
            range_enabled=True, ranges=clips, speaker_bindings=[sheet, preview, sheet])
        state["sound_overlays"]["track-2"]["enabled"] = False
        state = prompt._normalize_state(state)
        persisted = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
        self.assertEqual(persisted["sound_overlays"]["track-1"]["speaker_bindings"], [sheet, preview])
        original = deepcopy(self.snapshot)
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            projected = self.node._apply_sound_source(persisted)
            for_agent = self.node._hmb_current_sound_snapshot
            self.assertEqual(for_agent["tracks"][0]["ranges"][0]["speaker_bindings"],
                             [red, None, sheet, yellow, off_shot, ambiguous])
            self.assertNotIn("ranges", for_agent["tracks"][2])
            self.assertEqual(len(sound.resolve_sound_tracks(
                for_agent, channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"])), 1)

            job = self.job_data(projected)
            self.assertEqual(len(job["audios"]), 1)
            self.assertEqual([image["image"] for image in job["images"]].count("@image1"), 1)
            row = job["audios"][0]
            self.assertEqual(row["audio"], "@audio1")
            self.assertNotIn("speaker_reference", row)
            self.assertNotIn("speaker_references", row)
            self.assertEqual([item["range_number"] for item in row["ranges"]], [1, 2, 3, 4, 5])
            self.assertEqual(row["ranges"][0]["speaker_references"], [
                {"source": "@video2", "mask_color": "Red"},
                {"source": "@image1"},
                {"source": "@video2", "mask_color": "Yellow"},
            ])
            self.assertIsNone(row["ranges"][1]["speaker_reference"])
            self.assertIsNone(row["ranges"][2]["speaker_reference"])
            self.assertIsNone(row["ranges"][3]["speaker_reference"])
            self.assertEqual(row["ranges"][4]["speaker_reference"], {"source": "@video2", "mask_color": "Yellow"})
            mask_targets = job["videos"][1]["selected_mask_targets"]
            self.assertEqual([(target["marker_color"], target["reference"]) for target in mask_targets],
                             [("Red", "@audio1"), ("Yellow", "@audio1")])
            encoded = json.dumps(row)
            self.assertNotIn("speaker_binding", encoded)
            for source_id in ("sheet-id", "preview-id", "mask-id", "other-shot", "Green"):
                self.assertNotIn(source_id, encoded)
            self.assertIn("Range 1 speaker: @video2 / Mask color: Red", prompt._build_prompt_package(projected))

            overlay = persisted["sound_overlays"]["track-1"]
            moved = overlay["ranges"].pop(4)
            overlay["ranges"].insert(0, moved)
            overlay["ranges"][0]["start_seconds"] = 6.25
            overlay["ranges"].pop()  # Deleting a clip preserves the other occupants.
            persisted["videos"].reverse()
            reordered = self.job_data(self.node._apply_sound_source(deepcopy(persisted)))["audios"][0]
            self.assertEqual(reordered["ranges"][0]["speaker_reference"], {"source": "@video1", "mask_color": "Yellow"})
            self.assertEqual(reordered["ranges"][0]["start_seconds"], 6.25)
            self.assertEqual(reordered["ranges"][1]["speaker_references"][0], {"source": "@video1", "mask_color": "Red"})

            overlay["range_enabled"] = False
            without_clips = self.job_data(self.node._apply_sound_source(deepcopy(persisted)))["audios"][0]
            self.assertNotIn("ranges", without_clips)
            self.assertEqual(without_clips["speaker_references"],
                             [{"source": "@image1"}, {"source": "@video2"}])
        self.assertEqual(self.snapshot, original)

    def test_analysis_keeps_source_clock_and_disjoint_intervals(self):
        from HMBAnalysisAgent import _check_prompt_audio_intervals, _AnalysisStateError
        from _hmb_reference_analysis import AnalysisError
        state = deepcopy(self.state)
        overlay = {"audio_sub_type": "Analysis", "range_enabled": True}
        state["sound_overlays"] = {"track-1": overlay}
        first = dict(start_seconds=5, in_seconds=.25, out_seconds=1.5)
        second = dict(start_seconds=1, in_seconds=3, out_seconds=4)

        def read():
            with patch.object(self.node, "_registered_sound_source", return_value=self.source):
                view = self.node._apply_sound_source(prompt._normalize_state(state))
            rows = self.node._hmb_project_analysis_sources(view, [], [], self.node._hmb_current_sound_snapshot)
            self.assertEqual(len(rows), 1)
            return rows[0]

        overlay["ranges"] = [first]
        single = read()
        self.assertEqual((single["start_seconds"], single["end_seconds"]), (.25, 1.5))
        self.assertNotIn("time_ranges", single)
        binding = self.node._hmb_find_analysis_reference([single], "audio", single["source_id"])["source_binding"]
        overlay["ranges"] = [second, first]
        multiple = read()
        self.assertEqual(multiple["time_ranges"], [{"start": .25, "end": 1.5}, {"start": 3., "end": 4.}])
        self.assertEqual(self.node._hmb_find_analysis_reference([multiple], "audio", binding)["source_id"],
                         multiple["source_id"])
        from _hmb_analysis_delivery import _reference_tokens
        preview, = _reference_tokens([multiple])
        self.assertEqual((preview["start"], preview["end"]), (.25, 1.5))
        self.assertEqual(preview["time_ranges"], multiple["time_ranges"])
        self.assertNotEqual(multiple["source_id"], single["source_id"])
        overlay["ranges"] = [dict(first, out_seconds=1), second]
        self.assertNotEqual(read()["source_id"], multiple["source_id"])
        _check_prompt_audio_intervals(multiple, {"time_ranges": multiple["time_ranges"]})
        with self.assertRaises(_AnalysisStateError):
            _check_prompt_audio_intervals(multiple, {"start": .5, "end": 3.5})
        # A source interval may be reused on the output timeline by different speakers.
        overlay["ranges"] = [first, dict(second, in_seconds=1)]
        authored = deepcopy(overlay)
        overlap = read()
        self.assertEqual((overlap["start_seconds"], overlap["end_seconds"]), (.25, 4.))
        self.assertNotIn("time_ranges", overlap)
        self.assertEqual(overlay, authored)
        from _hmb_reference_analysis import normalize_analysis_ranges

        with self.assertRaises(AnalysisError):
            normalize_analysis_ranges([{"start": .25, "end": 1.5}, {"start": 1, "end": 4}], kind="audio")
        overlay["ranges"] = [second, dict(first, in_seconds=1, out_seconds=2), first, deepcopy(first)]
        self.assertEqual(read()["time_ranges"], [{"start": .25, "end": 2.}, {"start": 3., "end": 4.}])
        overlay["ranges"] = [first, dict(second, in_seconds=1.5)]
        self.assertEqual(read()["time_ranges"], [{"start": .25, "end": 1.5}, {"start": 1.5, "end": 4.}])
        overlay["ranges"] = [dict(first, in_seconds=i / 2, out_seconds=i / 2 + .25) for i in range(9)]
        with self.assertRaises(AnalysisError):
            read()
        self.snapshot["tracks"][0]["duration_seconds"] = 32
        overlay["ranges"] = [dict(first, in_seconds=0, out_seconds=16), dict(second, in_seconds=15, out_seconds=31)]
        with self.assertRaises(AnalysisError):
            read()
        self.snapshot["tracks"][0]["duration_seconds"] = 8
        overlay["ranges"] = [first, dict(second, in_seconds=1)]
        overlay["range_enabled"] = False
        full = read()
        self.assertEqual((full["start_seconds"], full["end_seconds"]), (0, 8))
        self.assertNotIn("time_ranges", full)

    def test_single_trim_keeps_track_speaker_until_real_clips_take_ownership(self):
        state = self.speaker_reference_state()
        raw = self.snapshot["tracks"][0]
        raw.update(in_seconds=.25, out_seconds=1.5, start_seconds=.75)
        overlay = state["sound_overlays"]["track-1"]
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            for timing in ({}, {"in_seconds": 0, "out_seconds": .5, "start_seconds": 0}):
                overlay.update(timing)
                saved = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
                projected = self.node._apply_sound_source(saved)
                audio = self.job_data(projected)["audios"][0]
                self.assertEqual(audio["speaker_reference"], {"source": "@image1"})
                self.assertIn("Speaker reference: @image1", prompt._build_prompt_package(projected))
                for row in (audio, self.node._hmb_current_sound_snapshot["tracks"][0]):
                    self.assertEqual(row["target"], "Hero")
                    self.assertNotIn("ranges", row)
                    for field in ("in_seconds", "out_seconds", "start_seconds"):
                        self.assertEqual(row[field], timing.get(field, raw[field]))
            overlay["ranges"] = [dict(start_seconds=1, in_seconds=0, out_seconds=.5)]
            projected = self.node._apply_sound_source(prompt._normalize_state(state))
            audio = self.job_data(projected)["audios"][0]
            self.assertNotIn("speaker_reference", audio)
            self.assertEqual(audio["target"], "")
            self.assertIsNone(audio["ranges"][0]["speaker_reference"])
            projected["sound_overlays"]["track-1"]["range_enabled"] = False
            for view in (projected, self.node._apply_sound_source(deepcopy(projected))):
                audio = self.job_data(view)["audios"][0]
                self.assertNotIn("ranges", audio)
                self.assertEqual(audio["speaker_reference"], {"source": "@image1"})
                self.assertEqual((audio["start_seconds"], audio["in_seconds"], audio["out_seconds"]), (0, 0, None))
                self.assertEqual(view["sound_overlays"]["track-1"]["ranges"], overlay["ranges"])

    def test_disabled_ranges_do_not_block_contiguous_join_or_override_track_speaker(self):
        self.state = self.speaker_reference_state()
        second = self.state["sound_overlays"]["track-2"]
        second.update(range_enabled=False, pending_range_speaker_bindings=[second["speaker_binding"]],
                      ranges=[dict(start_seconds=1, in_seconds=0, out_seconds=.5, prompt="@audio2")])
        before = deepcopy(self.state)
        tracks = self.concat_tracks()
        tracks[0].update(in_seconds=.25, out_seconds=1.5)
        first, last = self.concat_plan(tracks)["ranges"]
        self.assertEqual((first["start_seconds"], first["in_seconds"], first["out_seconds"]), (0, 0, 1.25))
        self.assertEqual(first["speaker_bindings"][0]["source_id"], "sheet-id")
        self.assertEqual((last["start_seconds"], last["in_seconds"], last["out_seconds"]), (1.25, 1.25, 9.25))
        self.assertEqual(last["speaker_bindings"][0]["color"], "Red")
        self.assertNotIn("prompt", last)
        self.assertEqual(self.state, before)

    def test_duplicate_common_targets_and_draft_first_range_never_leak_across_modes(self):
        state = self.speaker_reference_state()
        sheet = {"kind": "image", "source_id": "sheet-id", "color": ""}
        red = {"kind": "video", "source_id": "mask-id", "color": "Red"}
        state["sound_overlays"] = {"track-1": {"range_enabled": False, "speaker_bindings": [sheet] * 5,
                                              "target": "common-only"}, "track-2": {"enabled": False}}

        def projection():
            saved = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
            projected = self.node._apply_sound_source(saved)
            return saved["sound_overlays"]["track-1"], self.job_data(projected)["audios"][0], self.node._hmb_current_sound_snapshot["tracks"][0]

        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            author = state["sound_overlays"]["track-1"]
            _, audio, _ = projection()
            self.assertEqual(audio["speaker_reference"], {"source": "@image1"})
            self.assertEqual(audio["target"], "common-only")
            author.update(range_enabled=True, ranges=[])
            for pending in ([], [red]):
                author["pending_range_speaker_bindings"] = pending
                saved, audio, snapshot = projection()
                self.assertEqual(saved["pending_range_speaker_bindings"], pending)
                self.assertEqual(saved["speaker_bindings"], [sheet])
                self.assertNotIn("ranges", audio)
                self.assertNotIn("speaker_reference", audio)
                self.assertNotIn("speaker_references", audio)
                self.assertNotIn("pending_range_speaker_bindings", snapshot)
                self.assertEqual((audio["target"], snapshot["target"]), ("", ""))
            clip = dict(start_seconds=0, in_seconds=0, out_seconds=1)
            author["ranges"] = [clip]
            _, audio, _ = projection()
            self.assertIsNone(audio["ranges"][0]["speaker_reference"])
            author["ranges"] = [dict(clip, speaker_bindings=author.pop("pending_range_speaker_bindings"))]
            _, audio, snapshot = projection()
            self.assertEqual(audio["ranges"][0]["speaker_reference"], {"source": "@video2", "mask_color": "Red"})
            self.assertEqual(snapshot["ranges"][0]["speaker_bindings"], [red])
            author["range_enabled"] = False
            saved, audio, snapshot = projection()
            self.assertEqual(saved["ranges"], author["ranges"])
            self.assertNotIn("ranges", snapshot)
            self.assertNotIn("ranges", audio)
            self.assertEqual(audio["speaker_reference"], {"source": "@image1"})
            self.assertEqual(snapshot["target"], "common-only")
            # Previously serialized ranges have no explicit mode flag.
            del author["range_enabled"]
            _, audio, _ = projection()
            self.assertNotIn("speaker_references", audio)
            self.assertEqual(audio["ranges"][0]["speaker_reference"], {"source": "@video2", "mask_color": "Red"})

    def test_sheet_target_uniqueness_is_local_to_each_audio_range(self):
        state = self.speaker_reference_state()
        source = state["images"][0]
        ids = ["sheet-id", "sheet-mini", "sheet-mini-booster-off"]
        state["images"] = [dict(source, asset_source_uid=uid) for uid in ids]
        state["image_asset"]["ordered_source_uids"] = ids
        first, second, third = [
            {"kind": "image", "source_id": uid, "color": ""} for uid in ids
        ]
        clips = [
            dict(start_seconds=0, in_seconds=0, out_seconds=1,
                 speaker_bindings=[first, first, second, third, second, third, first]),
            dict(start_seconds=1, in_seconds=1, out_seconds=2,
                 speaker_bindings=[first, first]),
        ]
        state["sound_overlays"] = {
            "track-1": {"range_enabled": True, "ranges": clips, "speaker_bindings": [third, third]},
            "track-2": {"enabled": False},
        }
        saved = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
        overlay = saved["sound_overlays"]["track-1"]
        self.assertEqual(overlay["speaker_bindings"], [third])
        self.assertEqual([clip["speaker_bindings"] for clip in overlay["ranges"]],
                         [[first, second, third], [first]])
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            audio = self.job_data(self.node._apply_sound_source(saved))["audios"][0]
        self.assertEqual(audio["ranges"][0]["speaker_references"], [
            {"source": "@image1"}, {"source": "@image2"}, {"source": "@image3"},
        ])
        self.assertEqual(audio["ranges"][1]["speaker_reference"], {"source": "@image1"})

    def test_timed_sound_prose_attaches_to_exact_overlapping_ranges(self):
        from HMBAgentLibrary import _has_paired_authored_direction

        state = self.speaker_reference_state()
        state["images"][1]["label"] = "Dizzy sheet.png"
        state["image_asset"]["ordered_source_uids"].append("other-shot")
        jett = {"kind": "image", "source_id": "sheet-id", "color": ""}
        dizzy = {"kind": "image", "source_id": "other-shot", "color": ""}
        state["sound_overlays"] = {"track-1": {
            "range_enabled": True, "lipsync": False,
            "prompt": ('제트가 2초부터 4초까지 말한다. 디지가 3초부터 4초까지 대답한다.\n'
                       '작게 말한다. “2초부터 4초까지”는 대사 예시다.'),
            "ranges": [dict(start_seconds=2, in_seconds=0, out_seconds=2, speaker_bindings=[jett], prompt="차분하게."),
                       dict(start_seconds=3, in_seconds=2, out_seconds=3, speaker_bindings=[dizzy])],
        }}
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            saved = prompt._normalize_state(json.loads(prompt._json_dumps(state)))
            projected = self.node._apply_sound_source(saved)
            audio = self.job_data(projected)["audios"][0]
            self.assertTrue(audio["lipsync"], "A legacy unchecked box must not suppress recorded speech.")
            self.assertEqual(audio["prompt"], '작게 말한다. “2초부터 4초까지”는 대사 예시다.')
            with_lipsync = deepcopy(saved)
            with_lipsync["sound_overlays"]["track-1"]["lipsync"] = True
            on_audio = self.job_data(self.node._apply_sound_source(with_lipsync))["audios"][0]
            self.assertTrue(on_audio["lipsync"])
            self.assertEqual(on_audio["ranges"], audio["ranges"])
            self.assertEqual([(clip["start_seconds"], clip["start_seconds"] + clip["out_seconds"] - clip["in_seconds"])
                              for clip in on_audio["ranges"]], [(2, 4), (3, 4)])
            first, second = audio["ranges"]
            self.assertEqual(first["speaker_reference"], {"source": "@image1"})
            self.assertEqual(first["prompt"], "차분하게.")
            self.assertEqual(first["timed_directions"], ["제트가 2초부터 4초까지 말한다."])
            self.assertEqual(second["speaker_reference"], {"source": "@image2"})
            self.assertEqual(second["timed_directions"], ["디지가 3초부터 4초까지 대답한다."])
            self.assertEqual([first["start_seconds"], second["start_seconds"]], [2, 3])
            silent_jett = deepcopy(saved)
            silent_jett["sound_overlays"]["track-1"].update(
                prompt="제트 2-4초 대사 안함. 디지 3-4초 대답한다.", transcript="준비됐어!")
            exception = self.job_data(self.node._apply_sound_source(silent_jett))["audios"][0]
            self.assertTrue(exception["lipsync"])
            self.assertEqual(exception["transcript"], "준비됐어!")
            self.assertEqual([(r["speaker_reference"], r["timed_directions"]) for r in exception["ranges"]],
                             [({"source": "@image1"}, ["제트 2-4초 대사 안함."]),
                              ({"source": "@image2"}, ["디지 3-4초 대답한다."])])
            self.assertEqual([(r["in_seconds"], r["out_seconds"], r["start_seconds"]) for r in exception["ranges"]],
                             [(0, 2, 2), (2, 3, 3)])
            range_only = deepcopy(projected)
            range_only["sound_sources"] = [deepcopy(projected["sound_sources"][0])]
            range_only["sound_sources"][0]["prompt"] = "제트가 2–4초에 말한다."
            range_only["sound_sources"][0]["ranges"][0].pop("prompt")
            machine = prompt._build_data_only_prompt_package(range_only)
            self.assertTrue(_has_paired_authored_direction(machine))
            self.assertNotIn("prompt", self.job_data(range_only)["audios"][0])
            duplicate = deepcopy(state)
            duplicate["sound_overlays"]["track-1"]["ranges"].append(deepcopy(first))
            duplicate_audio = self.job_data(self.node._apply_sound_source(duplicate))["audios"][0]
            self.assertIn("제트가 2초부터 4초까지 말한다.", duplicate_audio["prompt"])
            self.assertNotIn("timed_directions", duplicate_audio["ranges"][0])
            state["sound_overlays"]["track-1"]["range_enabled"] = False
            disabled = self.job_data(self.node._apply_sound_source(state))["audios"][0]
            self.assertNotIn("ranges", disabled)
            self.assertIn("디지가 3초부터 4초까지 대답한다.", disabled["prompt"])

    def test_adjacent_timed_directions_respect_decimals_dialogue_and_ambiguous_lists(self):
        left = "제트가 2.5초부터 4초까지 말한다"
        right = "디지는 3초부터 4초까지 대답한다."
        literal = '“2.5~4초,3~4초.대사”는 그대로.'
        ranges = [dict(start_seconds=2.5, in_seconds=0, out_seconds=1.5),
                  dict(start_seconds=3, in_seconds=2, out_seconds=3)]
        for sep in (".", "。", "!", "?", ",", ", ", "，"):
            with self.subTest(sep=sep):
                row = dict(prompt=left + sep + right + "\n" + literal, ranges=deepcopy(ranges))
                prompt._bind_timed_sound_directions(row)
                self.assertEqual(row["prompt"], literal)
                self.assertEqual(row["ranges"][0]["timed_directions"], [(left + sep).strip()])
                self.assertEqual(row["ranges"][1]["timed_directions"], [right])
        for text in ("2.5~4초, 3~4초 구간이 겹친다.", "원본 2.5~4초 대사, 3~4초 동작.",
                     "제트가 2.5~4초 또는 3~4초에 말한다.", literal):
            row = dict(prompt=text, ranges=deepcopy(ranges))
            prompt._bind_timed_sound_directions(row)
            self.assertEqual(row, dict(prompt=text, ranges=ranges))

    def test_merged_sound_prompts_keep_literals_separate_and_preserve_explicit_clears(self):
        state = deepcopy(self.state)
        state["sound_direction"] = "  old timing and delivery  "
        state["sound_overlays"] = {"track-2": {"prompt": "  second track direction\nOFF  "}}
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            model = self.job_data(self.node._apply_sound_source(deepcopy(state)))
            self.assertEqual(model["sound_direction"], state["sound_direction"])
            self.assertEqual(model["audios"][0]["transcript"], self.snapshot["tracks"][0]["transcript"])
            self.assertNotIn("prompt", model["audios"][0])
            self.assertEqual(model["audios"][1]["prompt"], "  second track direction\nOFF  ")
            self.assertEqual(model["audios"][1]["transcript"], self.snapshot["tracks"][1]["transcript"])

            self.snapshot["tracks"].reverse()
            state["sound_overlays"]["track-1"] = {"prompt": ""}
            model = self.job_data(self.node._apply_sound_source(deepcopy(state)))
            self.assertNotIn("sound_direction", model)
            self.assertEqual(model["audios"][1]["prompt"], "")
            self.assertNotIn("transcript", model["audios"][1])
            state["sound_overlays"]["track-1"]["transcript"] = "교정된 원문"
            self.assertEqual(self.job_data(self.node._apply_sound_source(deepcopy(state)))["audios"][1]["transcript"],
                             "교정된 원문")

            state["sound_prompt"] = "  Shot direction {0}\n"
            state["sound_overlays"].pop("track-1")
            model = self.job_data(self.node._apply_sound_source(deepcopy(state)))
            self.assertEqual(model["sound_prompt"], state["sound_prompt"])
            self.assertNotIn("sound_direction", model)
            self.assertEqual(model["audios"][1]["transcript"], self.snapshot["tracks"][2]["transcript"])

            state["sound_overlays"]["track-1"] = {"prompt": "  Replaces shared instruction  "}
            model = self.job_data(self.node._apply_sound_source(deepcopy(state)))
            self.assertNotIn("sound_prompt", model)
            self.assertNotIn("sound_direction", model)
            self.assertEqual(model["audios"][1]["prompt"], "  Replaces shared instruction  ")
            self.assertEqual(state["sound_prompt"], "  Shot direction {0}\n")
            state["sound_overlays"]["track-1"]["prompt"] = ""
            model = self.job_data(self.node._apply_sound_source(deepcopy(state)))
            self.assertNotIn("sound_prompt", model)
            self.assertEqual(model["audios"][1]["prompt"], "")

            state["sound_overlays"].pop("track-1")
            state["sound_prompt"] = ""
            saved = prompt._normalize_state(json.loads(prompt._json_dumps(prompt._store_prompt_shot_document(state))))
            other = prompt._select_prompt_shot_document(saved, SHOTS[1])
            self.assertNotIn("sound_prompt", other)
            reopened = prompt._select_prompt_shot_document(other, SHOTS[0])
            self.assertIn("sound_prompt", reopened)
            self.assertEqual(reopened["sound_prompt"], "")
            self.assertEqual(reopened["sound_direction"], "  old timing and delivery  ")
            clear_model = self.job_data(self.node._apply_sound_source(reopened))
            self.assertEqual(clear_model["sound_prompt"], "")
            self.assertNotIn("sound_direction", clear_model)

    def test_track_prompt_range_cue_is_limited_to_its_own_clip(self):
        state = deepcopy(self.state)
        clips = [dict(start_seconds=0, in_seconds=0, out_seconds=1),
                 dict(start_seconds=1, in_seconds=1, out_seconds=2,
                      speaker_binding={"kind": "image", "source_id": "track-own"})]
        state["sound_direction"] = "@audio2 1번 구간을 0.5초 늦게 시작"
        state["sound_overlays"] = {
            "track-1": {"range_enabled": True, "ranges": clips, "prompt": "2번 구간을 0.5초 늦게 시작"},
            "track-2": {"range_enabled": True, "ranges": clips},
        }
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            for _ in range(2):
                self.node._apply_sound_source(deepcopy(state))
                first, second = self.node._hmb_current_sound_snapshot["tracks"][:2]
                self.assertEqual(first["ranges"][1], dict(clips[1], start_seconds=1.5,
                    speaker_binding={"kind": "image", "source_id": "track-own", "color": ""}))
                self.assertEqual(second["ranges"][0]["start_seconds"], 0)
            state["sound_overlays"]["track-1"]["prompt"] = "@audio2 2번 구간을 0.5초 늦게 시작"
            with self.assertRaisesRegex(sound.SoundError, "같은 음원"):
                self.node._apply_sound_source(deepcopy(state))

    def test_missing_or_new_sound_type_starts_as_dialogue(self):
        effects_folder = self.root / "SFX"
        effects_folder.mkdir()
        (effects_folder / "impact.wav").write_bytes(b"synthetic media")
        with patch.object(sound, "_prepared_sound_info", return_value={"duration_seconds": 4}):
            self.assertEqual(sound.make_sound_track(self.root, "SFX/impact.wav")["role"], "Dialogue")
        self.snapshot["tracks"][0].pop("role")
        self.snapshot["tracks"][1]["role"] = "Music"
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(deepcopy(self.state))
            self.snapshot["tracks"][1]["role"] = "SFX"
            saved_effect = self.node._apply_sound_source(deepcopy(self.state))
        self.assertEqual([row["role"] for row in state["sound_sources"]], ["Dialogue", "Music"])
        self.assertEqual([row["role"] for row in self.job_data(state)["audios"]], ["Dialogue", "Music"])
        self.assertEqual(self.job_data(saved_effect)["audios"][1]["role"], "SFX")

    def test_audio_subtypes_keep_only_apply_in_normal_sound_and_only_analysis_in_picker(self):
        self.snapshot["tracks"].append(dict(self.snapshot["tracks"][0], instance_id="track-4", enabled=False))
        state = deepcopy(self.state)
        state["sound_overlays"] = {
            "track-1": {"audio_sub_type": "Analysis", "enabled": False, "in_seconds": 1, "out_seconds": 4},
            "track-2": {"audio_sub_type": "Ignore", "enabled": True, "purpose": "mix"},
            "track-4": {"audio_sub_type": "Apply", "enabled": False, "start_seconds": 0},
        }
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(prompt._normalize_state(state))
            snapshot = self.node._hmb_current_sound_snapshot
        self.assertEqual([(row["instance_id"], row["audio_sub_type"], row["enabled"], row["audio"])
                          for row in state["sound_sources"]],
            [("track-1", "Analysis", False, ""), ("track-2", "Ignore", False, ""),
             ("track-4", "Apply", True, "@audio1")])
        self.assertEqual([(row["instance_id"], row["enabled"]) for row in snapshot["tracks"]],
            [("track-1", False), ("track-2", False), ("track-3", True), ("track-4", True)])
        self.assertTrue(all("audio_sub_type" not in row for row in snapshot["tracks"]))
        self.assertEqual([row["instance_id"] for row in sound.resolve_sound_tracks(snapshot,
            channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"])], ["track-4"])
        candidates = self.node._hmb_project_analysis_sources(state, [], [], snapshot)
        self.assertEqual([(row["selector"], row["start_seconds"], row["end_seconds"]) for row in candidates],
            [("track-1", 1, 4)])
        machine = prompt._build_data_only_prompt_package(state)
        job = json.loads(machine.splitlines()[machine.splitlines().index(prompt.PUBLIC_JOB_CONTRACT_HEADER) + 1])
        self.assertEqual([row["audio"] for row in job["audios"]], ["@audio1"])
        self.assertTrue(all("audio_sub_type" not in row for row in job["audios"]))

    def test_failed_sound_add_is_explicit_nonretry_error(self):
        failed = deepcopy(self.snapshot)
        failed["preparation_error"] = "SOUND_PREPARATION_FAILED"
        source = SimpleNamespace(_hmb_sound_snapshot_for=lambda **_kwargs: deepcopy(failed))
        with patch.object(self.node, "_registered_sound_source", return_value=source):
            with self.assertRaises(sound.SoundError) as result:
                self.node._sound_snapshot_for_state(deepcopy(self.state))
        self.assertEqual(result.exception.code, "SOUND_PREPARATION_FAILED")
        self.assertFalse(getattr(result.exception, "hmb_sound_preparing", False))

    def test_agent_sound_snapshot_requires_current_machine_pair(self):
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            state = self.node._apply_sound_source(deepcopy(self.state))
            machine = prompt._build_data_only_prompt_package(state)
            with patch.object(self.node, "_compile_current_prompt_pair", return_value=(state, "visible", machine, "fingerprint")):
                self.assertEqual(self.node._hmb_agent_sound_snapshot(machine), self.node._hmb_current_sound_snapshot)
                with self.assertRaisesRegex(sound.SoundError, "Prompt"):
                    self.node._hmb_agent_sound_snapshot(machine + "stale")

    def test_shot_documents_and_crossed_revision_merge_retain_sound_authoring(self):
        state = deepcopy(self.state)
        for index, shot in enumerate(SHOTS):
            state = prompt._select_prompt_shot_document(state, shot)
            state["sound_overlays"] = {"track-1": {"gain_db": 0, "lipsync": index == 0, "transcript": f"exact {index}  ",
                "audio_sub_type": ("Analysis", "Ignore")[index]}}
            state["sound_direction"] = f"direction {index}\n0 OFF  "
            prompt._store_prompt_shot_document(state)
        for index, shot in enumerate(SHOTS):
            restored = prompt._select_prompt_shot_document(deepcopy(state), shot)
            self.assertEqual(restored["sound_direction"], f"direction {index}\n0 OFF  ")
            self.assertEqual(restored["sound_overlays"]["track-1"]["transcript"], f"exact {index}  ")
            self.assertEqual(restored["sound_overlays"]["track-1"]["audio_sub_type"], ("Analysis", "Ignore")[index])
        source = prompt._select_prompt_shot_document(deepcopy(state), SHOTS[0])
        ui = deepcopy(source)
        ui["sound_direction"] = "latest literal"
        ui["sound_overlays"]["track-1"]["lipsync"] = False
        merged = prompt._merge_prompt_revision_axes(source, ui)
        self.assertEqual(merged["sound_direction"], "latest literal")
        self.assertIs(merged["sound_overlays"]["track-1"]["lipsync"], False)

    def test_new_default_height_and_saved_user_geometry(self):
        self.assertEqual(prompt.GROUP_START_HEIGHTS["soundSources"], 260)
        self.assertEqual(prompt.PROMPT_START_HEIGHT, 1750)
        self.assertEqual(prompt._prompt_start_metadata({})["size"], {"width": 1600, "height": 1750})
        saved = {"size": {"width": 1234, "height": 987}, "position": {"x": 0, "y": 1}}
        self.assertEqual(prompt._prompt_start_metadata(saved), saved)

    def test_immutable_shot_document_contains_full_audio_snapshot_without_ui_mutation(self):
        image_state = image_node._default_state()
        image_state["project_id"] = "superwings12"
        image_state["shot_routing"]["channel_uuid"] = CHANNEL
        image_state["shot_routing"]["shots"] = [{**shot, "revision": 1} for shot in SHOTS]
        image_state["shot_routing"]["active_shot_uuid"] = SHOTS[0]["shot_uuid"]
        image_snapshot = image_node._build_shot_routing_snapshot(image_state, normalized=True)
        catalog = prompt._compact_catalog_from_snapshot(image_snapshot)
        self.state["image_asset"]["shot_catalog_routing"] = prompt._catalog_routing_projection(catalog)
        self.state["sound_overlays"] = {"track-1": {"transcript": "  immutable exact {0}  ", "lipsync": True}}
        self.node._hmb_connected_source_nodes = {prompt.SHOT_ASSET_INPUT_PARAMETER_NAME: SimpleNamespace(
            _hmb_shot_routing_snapshot=lambda **_kwargs: deepcopy(image_snapshot),
            _hmb_project_identity=lambda: {"project_id": "superwings12", "project_name": "슈퍼윙즈12"})}
        before = deepcopy(self.state)
        outputs = deepcopy(dict(self.node.parameter_output_values))
        with patch.object(self.node, "_registered_sound_source", return_value=self.source):
            document = self.node._hmb_prompt_shot_document(channel_uuid=CHANNEL, shot_uuid=SHOTS[0]["shot_uuid"])
        self.assertEqual(document["audio_sources"]["schema"], sound.SCHEMA)
        self.assertEqual(len(document["audio_sources"]["tracks"]), 3)
        self.assertEqual(document["audio_sources"]["tracks"][0]["transcript"], "  immutable exact {0}  ")
        self.assertNotIn(str(self.root), document["machine_prompt"])
        document["audio_sources"]["tracks"][0]["transcript"] = "mutated consumer copy"
        self.assertEqual(self.state, before)
        self.assertEqual(dict(self.node.parameter_output_values), outputs)
        self.assertNotEqual(self.snapshot["tracks"][0]["transcript"], "mutated consumer copy")

    def test_physical_edge_registration_and_source_file_proof(self):
        source = sound_node.HMBSoundLibrary.__new__(sound_node.HMBSoundLibrary)
        source.name = "Sounds"
        source.metadata = {"library": "HMB_GP_Production", "node_type": "HMBSoundLibrary"}
        source._hmb_node_deleted = False
        self.node._hmb_connected_source_nodes[prompt.SOUND_INPUT_PARAMETER_NAME] = source
        self.node._hmb_sound_connected = True
        edge = SimpleNamespace(target_parameter_name="SOUND_IN", source_parameter_name="SHOT_SOUND_OUT", source_node_name="Sounds")
        class Success:
            incoming_connections = [edge]
        native = ModuleType("griptape_nodes.retained_mode.griptape_nodes")
        manager = SimpleNamespace(get_node_by_name=lambda name: source if name == "Sounds" else self.node)
        native.GriptapeNodes = SimpleNamespace(NodeManager=lambda: manager, handle_request=lambda _request: Success())
        events = ModuleType("griptape_nodes.retained_mode.events.connection_events")
        events.ListConnectionsForNodeResultSuccess = Success
        events.ListConnectionsForNodeRequest = lambda **_kwargs: None
        engine = ModuleType("griptape_nodes.retained_mode.engine")
        engine.has_current_engine = lambda: True
        with patch.dict(sys.modules, {native.__name__: native, events.__name__: events, engine.__name__: engine}), \
             patch.object(routing, "_same_flow_nodes", return_value=("Flow", [self.node, source])):
            self.assertIs(self.node._registered_sound_source(), source)
            Success.incoming_connections = [edge, edge]
            with self.assertRaises(sound.SoundError):
                self.node._registered_sound_source()
            Success.incoming_connections = [edge]
            edge.source_parameter_name = "forged-output"
            with self.assertRaises(sound.SoundError):
                self.node._registered_sound_source()
            edge.source_parameter_name = "SHOT_SOUND_OUT"
            source._hmb_node_deleted = True
            with self.assertRaises(sound.SoundError):
                self.node._registered_sound_source()
            source._hmb_node_deleted = False
            Success.incoming_connections = []
            self.assertIsNone(self.node._registered_sound_source(), "disconnected serialized data has no source authority")


if __name__ == "__main__":
    unittest.main(verbosity=2)
