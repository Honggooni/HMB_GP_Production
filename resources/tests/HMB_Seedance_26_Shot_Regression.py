"""Offline Generator bound Shot routing, Prompt manifest and preflight parity.

The five-shot graph has synthetic ImageAsset/VideoPicker snapshots and WAVs
under HMB_RUN_TEMP. No Agent, uploads, server requests or renders are run.
"""
from __future__ import annotations

import base64
from copy import deepcopy
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import HMB_Seedance_Render_Preflight_Regression as fixture
import _hmb_sound as sound

hmb = fixture.t
INDEX = 1  # Deliberately exercise the second Shot, not the selected publisher row.
SHOT = fixture.SHOTS[INDEX]
ORIGIN = {"channel_uuid": fixture.CHANNEL, "shot_uuid": SHOT["shot_uuid"], "name": SHOT["name"],
          "number": SHOT["number"], "source_node_instance_id": "55555555-5555-4555-8555-555555555555"}
MODEL = "doubao-seedance-2-6-261215"
MODEL_25 = "doubao-seedance-2-5-260628"
TEXT, FRAME, REFERENCE = "Text Only", "First/Last Frame", "Reference to Video"
EDIT, EXTEND = "Video Editing", "Video Extension"
SEEDANCE_TASKS = [TEXT, FRAME, REFERENCE, EDIT, EXTEND]
KLING_TASKS = [TEXT, FRAME, REFERENCE, EDIT]


def audio_snapshot(folder):
    root = Path(folder) / fixture.PROJECT["project_id"] / "ai_ct_audio"
    root.mkdir(parents=True)
    tracks = []
    for name, shot, purpose in (("selected", SHOT, "reference"), ("mix", SHOT, "mix"),
                                ("other", fixture.SHOTS[0], "reference")):
        path = root / (name + ".wav")
        with wave.open(str(path), "wb") as output:
            output.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            output.writeframes(bytes((len(tracks), 0)) * 48000)
        track = sound.make_sound_track(root, path.name, channel_uuid=fixture.CHANNEL, shot_uuid=shot["shot_uuid"])
        tracks.append(dict(track, purpose=purpose))
    return dict(schema=sound.SCHEMA, version=sound.VERSION, project_id=fixture.PROJECT["project_id"],
                project_root=str(root), project_uid=sound.project_uid(root), channel_uuid=fixture.CHANNEL,
                revision=1, tracks=tracks)


def selected_images(count):
    snapshot = fixture.media_snapshot(count=max(1, count))
    # The first publisher row keeps its images even when the tested Shot is empty.
    snapshot["shots"][INDEX]["selected_source_uids"] = [f"2-{n}" for n in reversed(range(count))]
    for asset in snapshot["ordered_assets"]:
        asset["metadata"] = {"verified_asset": True, "source_kind": "project"}
    snapshot["metadata_sha256"] = fixture.digest({key: snapshot[key] for key in
        ("channel_uuid", "generation", "shots", "ordered_assets", "project_id")})
    return snapshot


class Seedance26ShotTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=os.environ["HMB_RUN_TEMP"], prefix="shot-26-")
        self.addCleanup(temp.cleanup)
        self.audio = audio_snapshot(temp.name)
        self.nodes, generators, self.source, self.edges = fixture.graph()
        self.node = node = generators[INDEX]
        for owner, name in ((socket, "create_connection"), (socket, "getaddrinfo"),
                            (hmb.urllib.request.OpenerDirector, "open"), (hmb._broker_transport, "_broker_load_token")):
            self.enterContext(patch.object(owner, name, side_effect=AssertionError("External call in Shot test")))
        self.enterContext(patch.object(hmb._shot_routing, "_same_flow_nodes",
                                      lambda _: ("offline", list(reversed(self.nodes)))))
        self.enterContext(patch.object(hmb.HMBSeedanceGeneration, "_hmb_preflight_kind",
                                      staticmethod(lambda source: source.metadata["node_type"])))
        node._capture_imageasset_project_selection = lambda: {
            "schema": hmb.PROJECT_SELECTION_SCHEMA, "project": deepcopy(fixture.PROJECT)}
        node._manual_agent_prompt_source = lambda: None
        node._hmb_sound_port_registered = True
        node._exact_incoming_source = self.incoming
        node.values.update(model_id="Seedance 2.6", resolution="720p", ratio="adaptive",
                           draft_action=hmb.DRAFT_ACTION_OFF, duration=-1, prompt="Edit or extend the red ball shot.")
        self.picker = SimpleNamespace(name="Picker", metadata={"node_type": "HMBVideoPickerLibrary"},
            _hmb_shot_channel_subscription=lambda: fixture.subscription(kind="video_picker"),
            _hmb_shot_routing_snapshot=lambda channel, **kw: deepcopy(self.videos))
        self.sound = SimpleNamespace(name="Sound", metadata={"node_type": "HMBSoundLibrary"},
                                     _hmb_sound_snapshot_for=self.read_audio)
        self.nodes.extend([self.picker, self.sound])

    def read_audio(self, *, channel_uuid, shot_uuid):
        self.assertEqual((channel_uuid, shot_uuid), (fixture.CHANNEL, SHOT["shot_uuid"]))
        return deepcopy(self.audio)

    def incoming(self, target, port, *, required=True):
        matches = [edge.source_node_name for edge in self.edges[self.node.name]
                   if edge.target_parameter_name == target and edge.source_parameter_name == port]
        if not matches and not required:
            return None
        self.assertEqual(len(matches), 1)
        return next(item for item in self.nodes if item.name == matches[0])

    def configure(self, task, images, video=False, audio=False, duration=-1):
        self.source.snapshot = selected_images(images)
        self.videos = fixture.media_snapshot(kind="video_picker", count=int(video))
        self.node.values.update(task=task, duration=duration)
        edges = self.edges[self.node.name]
        del edges[1:]
        edges.append(SimpleNamespace(source_node_name=self.picker.name, source_parameter_name="SHOT_PICKER_OUT",
                                     target_parameter_name=hmb.SHOT_PICKER_INPUT_PARAMETER))
        if audio:
            edges.append(SimpleNamespace(source_node_name=self.sound.name, source_parameter_name="SHOT_SOUND_OUT",
                                         target_parameter_name=hmb.SHOT_SOUND_INPUT_PARAMETER))

    def preflight(self):
        before = deepcopy(self.node.values)
        with patch.object(self.node, "_validate_parameters", wraps=self.node._validate_parameters) as validator:
            report = self.node._hmb_render_preflight_report()
        self.assertEqual(len(report["rows"]), 5, report)
        row = report["rows"][INDEX]
        self.assertEqual(row["shot_uuid"], SHOT["shot_uuid"])
        self.assertEqual(row["model"], self.node.values["model_id"])
        self.assertEqual(row["task"], self.node.values["task"])
        self.assertEqual(self.node.values, before)
        self.node._get_parameters.assert_not_called()
        self.node._process_generation.assert_not_called()
        self.node._prepare_media_reference.assert_not_called()
        validator.assert_called_once()
        return row, validator.call_args.args[0]

    def resolve(self, model=MODEL):
        # Authored Only slots must not bleed into a bound execution copy.
        params = dict(self.node.values, model_id=model, generate_audio=True, watermark=False,
                      _hmb_generation_origin=deepcopy(ORIGIN), _hmb_production_shot_code=SHOT["name"],
                      poll_interval_seconds=5, generation_timeout_seconds=600,
                      execution_expires_after=172800, priority=0, first_frame="manual-first",
                      last_frame="manual-last", reference_images=["manual-image"],
                      video_references=["manual-video"], video_reference_slots=["manual-slot"],
                      reference_audio=["manual-audio"])
        before = deepcopy(params)
        with patch.object(self.node, "_reconcile_shared_shot_routing", return_value={"ok": True}):
            resolved = self.node._resolve_exact_shot_generation_inputs(params)
        self.assertEqual(params, before)
        self.assertEqual(resolved["_hmb_generation_mode"], "shot")
        self.assertEqual(resolved["project_id"], fixture.PROJECT["project_id"])
        self.assertEqual(resolved["video_reference_slots"], [])
        return resolved

    def check_manifest(self, params, count):
        ids = [f"2-{n}" for n in reversed(range(count))]
        paths = [f"https://media.invalid/{uid}.png" for uid in ids]
        required = [{"source_uid": uid, "token": f"@image{n}", "source": path}
                    for n, (uid, path) in enumerate(zip(ids, paths), 1)]
        document = {"image_media": paths, "required_registered_images": required}
        self.node._assert_prompt_shot_image_parity(document, params)
        self.assertEqual([row["source_uid"] for row in params["_hmb_shot_image_sources"]], ids)
        if count:
            altered = deepcopy(document)
            altered["required_registered_images"][0]["source_uid"] = "1-0"
            with self.assertRaises(hmb._AgentResultUnavailable):
                self.node._assert_prompt_shot_image_parity(altered, params)
        return paths

    def test_exact_shot_media_and_preflight(self):
        for task, count, video, audio, duration in (
            (TEXT, 0, False, False, 5), (TEXT, 2, True, True, -1),
            (FRAME, 1, True, True, 5), (FRAME, 2, True, True, -1),
            (REFERENCE, 1, False, False, -1), (REFERENCE, 0, True, False, 5),
            (REFERENCE, 0, False, True, -1), (REFERENCE, 2, True, True, 5),
            (EDIT, 0, True, False, -1), (EDIT, 2, True, True, -1),
            (EXTEND, 0, True, False, 5), (EXTEND, 2, True, True, -1),
        ):
            with self.subTest(task=task, images=count, video=video, audio=audio, duration=duration):
                self.configure(task, count, video, audio, duration)
                row, check = self.preflight()
                self.assertNotEqual(row["status"], "error", row)
                result = self.resolve()
                images = self.check_manifest(result, count)
                multimodal = task in (REFERENCE, EDIT, EXTEND)
                visual = images if multimodal else []
                videos = ["https://media.invalid/2-0.mp4"] if multimodal and video else []
                tracks = [self.audio["tracks"][0]["path"]] if multimodal and audio else []
                frames = images if task == FRAME else []
                self.assertEqual(row["media"], {"images": len(visual) + len(frames),
                                                "videos": len(videos), "audio": len(tracks)})
                for values in (check, result):
                    self.assertEqual(values["task"], task)
                    self.assertEqual(values["duration"], duration)
                    self.assertEqual(values["first_frame"], frames[0] if frames else None)
                    self.assertEqual(values["last_frame"], frames[1] if len(frames) == 2 else None)
                    self.assertEqual(values["reference_images"], visual)
                    self.assertEqual(values["video_references"], videos)
                    self.assertEqual(values["reference_audio"], tracks)
                body = hmb.prepare_seedance_request(result)
                self.assertEqual(body["model"], MODEL)
                self.assertEqual(body["hmb_shot"], ORIGIN)
                self.assertEqual(body["project_selection_schema"], hmb.PROJECT_SELECTION_SCHEMA)
                self.assertEqual(body["hmb_generation_task"], task)
                self.assertEqual(body["duration_seconds"], duration)
                self.assertEqual(body.get("first_frame", []), frames[:1])
                self.assertEqual(body.get("last_frame", []), frames[1:])
                self.assertEqual(body.get("image_urls", []), visual)
                self.assertEqual(body.get("video_urls", []), videos)
                self.assertEqual(len(body.get("audio_urls", [])), len(tracks))
                if tracks:
                    header, data = body["audio_urls"][0].split(",", 1)
                    self.assertEqual(header, "data:audio/wav;base64")
                    self.assertEqual(base64.b64decode(data, validate=True), Path(tracks[0]).read_bytes())

    def test_seedance_25_keeps_bound_task_through_broker_serialization(self):
        # Older saves may have a fixed ratio and duration even for editing.
        self.node.values.update(model_id="Seedance 2.5", resolution="1080p", ratio="16:9")
        for task in SEEDANCE_TASKS:
            with self.subTest(task=task):
                duration = -1 if task == EDIT else 5
                self.configure(task, 2, video=True, audio=True, duration=5)
                row, check = self.preflight()
                self.assertNotEqual(row["status"], "error", row)
                result = self.resolve(MODEL_25)
                for name in ("task", "first_frame", "last_frame", "reference_images",
                             "video_references", "reference_audio", "duration", "ratio"):
                    self.assertEqual(check[name], result[name], name)
                self.assertEqual(result["input_mode"], hmb.TASK_INPUT_MODES[task])
                body = hmb.prepare_seedance_request(result)
                self.assertEqual(body["model"], MODEL_25)
                self.assertEqual(body["hmb_generation_task"], task)
                self.assertEqual(body["hmb_shot"], ORIGIN)
                self.assertEqual(body["duration_seconds"], duration)
                self.assertEqual(body["aspect_ratio"], "adaptive" if task in (FRAME, EDIT, EXTEND) else "16:9")
                self.assertEqual(body["input_mode"], hmb.TASK_INPUT_MODES[task])
                if task == TEXT:
                    self.assertFalse({"first_frame", "last_frame", "image_urls", "video_urls", "audio_urls"} & body.keys())
                elif task == FRAME:
                    self.assertEqual(body["first_frame"], ["https://media.invalid/2-1.png"])
                    self.assertEqual(body["last_frame"], ["https://media.invalid/2-0.png"])
                    self.assertFalse({"image_urls", "video_urls", "audio_urls"} & body.keys())
                else:
                    self.assertEqual(body["video_urls"], ["https://media.invalid/2-0.mp4"])
                    self.assertEqual(body["image_urls"], ["https://media.invalid/2-1.png", "https://media.invalid/2-0.png"])
                    self.assertEqual(len(body["audio_urls"]), 1)

    def test_bound_kling_projects_only_the_supported_task_media(self):
        self.node.values.update(model_id="Kling 4.0", resolution="1080p", ratio="16:9")
        for task in KLING_TASKS:
            with self.subTest(task=task):
                self.configure(task, 2, video=True, duration=5)
                result = self.resolve(hmb.KLING_4_MODEL_ID)
                self.assertEqual(result["task"], task)
                body = hmb.prepare_kling_request(result, private_destination=False)
                self.assertEqual(body["first_frame_image"], "https://media.invalid/2-1.png" if task == FRAME else None)
                self.assertEqual(body["end_frame_image"], "https://media.invalid/2-0.png" if task == FRAME else None)
                refs = task in (REFERENCE, EDIT)
                self.assertEqual(body["reference_video"], "https://media.invalid/2-0.mp4" if refs else None)
                self.assertEqual(len(body["reference_images"]), 2 if refs else 0)
                self.assertEqual(body["video_refer_type"], "base" if task == EDIT else "feature")

    def test_bound_kling_rejects_missing_frames_and_unsupported_extension(self):
        self.node.values.update(model_id="Kling 4.0", resolution="1080p", ratio="16:9")
        for task, count, message in ((FRAME, 0, "First/Last Frame"), (FRAME, 3, "First/Last Frame"),
                                     (EXTEND, 1, "does not support")):
            with self.subTest(task=task, count=count):
                self.configure(task, count, video=True, duration=5)
                row = self.node._hmb_render_preflight_report()["rows"][INDEX]
                self.assertEqual(row["status"], "error", row)
                with self.assertRaisesRegex(ValueError, message):
                    self.resolve(hmb.KLING_4_MODEL_ID)

    def test_unused_picker_selection_does_not_block_text_or_frame_task(self):
        for task in (TEXT, FRAME, REFERENCE):
            with self.subTest(task=task):
                self.configure(task, 1, video=True, duration=5)
                self.edges[self.node.name].pop()  # the selected clip has no Picker input wire
                row, check = self.preflight()
                issues = {issue["code"] for issue in row["issues"]}
                if task == REFERENCE:
                    self.assertEqual(row["status"], "error", row)
                    self.assertIn("picker_edge_missing", issues)
                    continue
                self.assertNotEqual(row["status"], "error", row)
                self.assertNotIn("picker_edge_missing", issues)
                for values in (check, self.resolve()):
                    self.assertEqual(values["task"], task)
                    self.assertEqual(values["video_references"], [])

    def test_saved_tasks_do_not_block_existing_id_lookup(self):
        for task in (TEXT, EDIT, EXTEND):
            with self.subTest(task=task):
                self.configure(task, 0)
                self.node.values["resume_generation_id"] = "job-" + "a" * 32
                before = deepcopy(self.node.values)
                report = self.node._hmb_render_preflight_report()
                self.assertEqual(report["scope"], "existing_task")
                row, = report["rows"]
                self.assertEqual(row["shot_uuid"], SHOT["shot_uuid"])
                self.assertNotEqual(row["status"], "error", row)
                self.assertIn("sparse_existing_task", {issue["code"] for issue in row["issues"]})
                self.assertEqual(self.node.values, before)

    def test_only_keeps_text_edit_and_extension(self):
        node = self.node
        node.subscription.update(enabled=False, channel_uuid="", shot_uuid="", shot_name="Only")
        self.nodes[:] = [node]
        self.edges[node.name].clear()
        node._capture_imageasset_project_selection = lambda: {
            "schema": hmb.ONLY_PROJECT_SELECTION_SCHEMA, "project": deepcopy(fixture.PROJECT)}
        videos = ["https://media.invalid/only.mp4"]
        for task, duration in ((TEXT, 5), (TEXT, -1), (EDIT, -1), (EXTEND, 5), (EXTEND, -1)):
            with self.subTest(task=task, duration=duration):
                node.values.update(task=task, duration=duration, VIDEO_REFERENCES=videos)
                before = deepcopy(node.values)
                report = node._hmb_render_preflight_report()
                self.assertTrue(report["ok"], report)
                self.assertEqual(report["scope"], "only")
                params = node._resolve_exact_shot_generation_inputs(node._hmb_preflight_parameters(bound=False))
                self.assertEqual(params["_hmb_generation_mode"], "only")
                self.assertEqual(params["task"], task)
                self.assertEqual(params["duration"], duration)
                self.assertEqual(params["video_references"], [] if task == TEXT else videos)
                self.assertEqual(node.values, before)
                node._reconcile_shared_shot_routing.assert_not_called()

    def test_saved_tasks_survive_replay_and_independent_only_shot_pages(self):
        # Model the host Options converter to catch a silent fallback to the
        # first option when a task arrives before its saved model.
        base_set = hmb.SuccessFailureNode.set_parameter_value

        def set_with_options(node, name, value, **kwargs):
            if name == "task":
                choices = node.get_parameter_by_name(name).ui_options["simple_dropdown"]
                if value not in choices:
                    value = choices[0]
            base_set(node, name, value, **kwargs)

        self.enterContext(patch.object(hmb.SuccessFailureNode, "set_parameter_value", set_with_options))
        self.enterContext(patch.object(hmb._shot_routing, "schedule_post_hydration_reconcile", return_value=False))
        for model, saved_task, only_task in (
            (MODEL, TEXT, EXTEND), (MODEL, EDIT, TEXT), (MODEL, EXTEND, EDIT),
            (MODEL_25, EDIT, EXTEND), (MODEL_25, EXTEND, TEXT), (MODEL_25, TEXT, EDIT),
            (hmb.KLING_4_MODEL_ID, EDIT, TEXT), (hmb.KLING_4_MODEL_ID, TEXT, EDIT),
        ):
            for model_first in (True, False):
                with self.subTest(model=model, saved_task=saved_task, model_first=model_first):
                    choices = KLING_TASKS if model == hmb.KLING_4_MODEL_ID else SEEDANCE_TASKS
                    node = hmb.HMBSeedanceGeneration(name="Offline generator")
                    self.assertEqual(node.get_parameter_value("task"), REFERENCE)
                    node._hmb_shot_catalog_snapshot = self.source._hmb_shot_routing_catalog()
                    node._hmb_available_seedance_shot_catalog = deepcopy
                    node._capture_imageasset_project_selection = self.node._capture_imageasset_project_selection
                    node._sync_seedance_shot_widget = lambda **kw: None
                    node._bind_video_history = lambda: None
                    node._claim_generation_recovery_journal = lambda value: value
                    node._restore_generation_recovery_preview = lambda: None

                    def select(shot):
                        node._hmb_commit_seedance_mode(shot)
                        node._apply_seedance_shot_selection(shot, fallback_to_available=False)
                        self.assertEqual(node._hmb_seedance_execution_mode(), "shot" if shot else "only")

                    def check(task):
                        self.assertEqual(node.get_parameter_value("task"), task)
                        options = node.get_parameter_by_name("task").ui_options
                        self.assertFalse(options["hide"])
                        self.assertEqual(options["simple_dropdown"], choices)
                        self.assertEqual(options["display_name"], "Task")

                    select("")
                    node.set_parameter_value("model_id", model, initial_setup=True)
                    node.set_parameter_value("task", only_task)
                    check(only_task)
                    select(SHOT["shot_uuid"])
                    self.assertEqual(node.get_parameter_value("task"), REFERENCE)
                    fields = [("model_id", model), ("task", saved_task)]
                    for name, value in (fields if model_first else reversed(fields)):
                        node.set_parameter_value(name, value, initial_setup=True)
                    node._update_parameter_visibility(preserve_saved_auto=True)
                    check(saved_task)
                    select("")
                    check(only_task)
                    select(SHOT["shot_uuid"])
                    check(saved_task)
                    node.set_parameter_value("task", REFERENCE)
                    check(REFERENCE)
                    select("")
                    check(only_task)

    def test_invalid_shot_inputs_fail_preflight_and_execution(self):
        for task, count in ((FRAME, 0), (FRAME, 3), (REFERENCE, 0), (EDIT, 1), (EXTEND, 1)):
            with self.subTest(task=task, count=count):
                self.configure(task, count)
                row, _ = self.preflight()
                self.assertEqual(row["status"], "error", row)
                self.assertIn("shot_frames" if count == 3 else "settings_invalid",
                              {issue["code"] for issue in row["issues"]})
                with self.assertRaises(ValueError):
                    hmb.prepare_seedance_request(self.resolve())


if __name__ == "__main__":
    unittest.main()
