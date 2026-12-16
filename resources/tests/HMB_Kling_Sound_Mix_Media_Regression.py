"""Offline Kling delivery, Sound mix and post-save publication checks."""

from array import array
import asyncio
import base64
from functools import partial
from hashlib import sha256
from io import BytesIO
import math
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
from urllib.error import HTTPError

from PIL import Image


ROOT = Path(os.environ.get("HMB_TEST_LIBRARY_ROOT", Path(__file__).resolve().parents[2])).resolve(strict=True)
sys.path.insert(0, str(ROOT))

import _hmb_video_delivery as media
import _hmb_kling_generation as kling
import _hmb_local_render_report as report
from _hmb_kling_publication_media import build_publication_media
from _hmb_color_lut import ColorLUTError

assert Path(kling.__file__).resolve().parent == ROOT
assert Path(report.__file__).resolve().parent == ROOT


class KlingSourcePublicationRegression(unittest.TestCase):
    server = "https://fixture.invalid/gateway"
    task_id = "job-" + "b" * 32
    generation = "kling-synthetic"
    shot = {"number": 2, "shot_uuid": "11111111-1111-4111-8111-111111111111",
            "channel_uuid": "22222222-2222-4222-8222-222222222222",
            "source_node_instance_id": "33333333-3333-4333-8333-333333333333"}

    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="hmb-kling-card-"))).resolve()
        self.saved = self.work / "saved.mov"
        self.key = report.event_key_for_generation("kling-4.0", self.generation)
        self.event = self.work / (self.key + ".json")
        self.node = kling.KlingGenerationMixin()
        self.node.get_parameter_value = {"broker_server_url": self.server}.get
        self.node._only_review_shot_name = lambda name: {"name": name}
        self.bridge = mock.MagicMock(server_url=self.server)
        self.bridge._reference_principal_scope.return_value.__enter__.return_value = "a" * 64
        self.bridge._load_access_token.return_value = "fixture-session"
        self.bridge._opener.open.side_effect = self.respond
        self.seal = mock.Mock(return_value=b"sealed-fixture")
        sealed_payloads = {}

        def protect_fixture(data, *, protect):
            if not protect:
                return sealed_payloads[data]
            digest = sha256(data).digest()
            sealed_payloads[digest] = data
            return digest

        self.enterContext(mock.patch("_hmb_broker_transport._broker_dpapi", protect_fixture))
        # Drive both workers synchronously, retaining the actual journals, account
        # checks, multipart metadata, receipt lookup, PUT and response validation.
        self.enterContext(mock.patch.multiple(report, _sessions={}, _sealed_session=self.seal,
            _HMBAIBrokerBridge=mock.Mock(return_value=self.bridge), _broker_load_token=self.bridge._load_access_token,
            load_broker_base_url=lambda: self.server, _outbox=lambda: self.work,
            resume_pending_reports=mock.Mock(), _wake_source_job=report._source_job))
        self.requests = []
        self.receipt = {"schema": "hmb-local-generation-event-result", "version": 1, "status": "completed",
                        "settlement_eligible": False, "generation_id": self.generation, "task_id": self.task_id,
                        "publication_status": "published", "export_sha256": sha256(b"saved movie").hexdigest()}
        task_url = self.server + "/api/v1/reviews/tasks/" + self.task_id
        self.card_url = task_url + "/casecard"
        self.prompt_url = task_url + "/local-prompt"
        self.remote = {"schema": "hmb-local-generation-prompt-result", "version": 1,
                       "task_id": self.task_id, "generation_id": self.generation, "project_id": "superwings12",
                       "export_sha256": self.receipt["export_sha256"], "sources": "missing",
                       "prompt": "missing", "prompt_sha256": None}
        self.put_status = 201
        self.change_observation = False

    def respond(self, request, *, timeout):
        self.requests.append(request)
        reply = self.receipt
        if request.full_url == self.prompt_url:
            if request.method == "PUT":
                self.remote.update(prompt="recorded", prompt_sha256=json.loads(request.data)["prompt_sha256"])
            reply = self.remote
        elif request.method == "PUT":
            if self.put_status == 409:
                raise HTTPError(request.full_url, 409, "conflict", {}, BytesIO())
            card = json.loads(request.data)
            self.remote["sources"] = "recorded" if card["references"] else "empty"
            if self.change_observation:
                card["agent_observation"]["status"] = "unexpected"
            reply = {"created": self.put_status == 201, "task_id": self.task_id, "casecard": card}
        response = BytesIO(json.dumps(reply).encode())
        response.status = self.put_status if request.method == "PUT" else 200
        response.geturl = lambda: request.full_url
        return response

    def queue_saved_render(self, *, only=False, audio_name="mix.wav", unverified_video=False):
        checkpoint = {"sound_mix": [{"path": "private/" + audio_name, "media_signature": "c" * 64},
                                    {"path": "private/off.wav", "enabled": False, "media_signature": "d" * 64}]}
        self.node._pin_local_kling_report(checkpoint, {"project_id": "superwings12"},
                                          "e201s001c001__", {} if only else self.shot)
        image = BytesIO()
        Image.new("RGB", (256, 180), "blue").save(image, format="PNG")
        encoded = base64.b64encode(image.getvalue()).decode()
        clip = b"\x00\x00\x00\x20ftypisom-test-clip"
        url = "https://fixture.invalid/clip.mp4?private"
        payload = {"contents": [{"type": "prompt", "text": "private prompt"},
                                {"type": "refer_image", "id": "image_1", "url": encoded},
                                {"type": "base_video", "id": "video_1", "url": url}],
                   "settings": {"duration": 5, "aspect_ratio": "16:9"}}
        if unverified_video:
            payload["contents"].append({"type": "feature_video", "id": "video_2", "url": url + "-unverified"})
        submit = mock.AsyncMock(return_value=self.generation)
        native = SimpleNamespace(get_parameter_value={"model_name": "kling-4.0"}.get,
                                 _reference_image_inputs=lambda: ["private/frame.png"], _submit_generation=submit)

        class VideoHelper:
            _node = native
            gtc_file_path = Path("private/clip.mp4")

            def _get_url_to_publish(self):
                return self.gtc_file_path

            async def _run_off_loop(self, call):
                return call()

        def upload_file(**kwargs):
            return url

        async def run():
            helper = native._public_video_url_parameter = VideoHelper()
            with kling._observe_kling_sources(native, checkpoint, captured):
                await helper._run_off_loop(partial(upload_file, path=helper.gtc_file_path, file_content=clip))
                await native._submit_generation(payload, {}, "kling-4.0")

        captured = {}
        asyncio.run(run())
        submit.assert_awaited_once_with(payload, {}, "kling-4.0")
        self.assertIs(native._submit_generation, submit)
        self.bridge._request_json.assert_not_called()
        self.bridge._load_access_token.assert_not_called()
        self.assertEqual(self.requests, [])
        self.saved.write_bytes(b"saved movie")
        checkpoint["saved_output_sha256"] = self.receipt["export_sha256"]
        queued = self.node._enqueue_local_kling_report(checkpoint, self.generation, self.saved, captured.get(self.generation))
        if not queued:
            self.assertIsNone(queued)
            self.assertEqual(checkpoint["report_unavailable_reason"], "report_account_unverified")
            self.assertFalse(self.event.exists())
            return
        self.assertEqual(report.source_report_status(self.key)["state"], "pending")
        self.assertEqual(self.requests, [])
        folder = self.event.with_suffix(".media")
        folder.mkdir()
        (folder / "preview.mp4").write_bytes(b"preview")
        (folder / "thumbnail.jpg").write_bytes(b"thumbnail")
        self.expected = [("image", "frame.png", sha256(image.getvalue()).hexdigest()),
                         ("video", "clip.mp4", sha256(clip).hexdigest()), ("audio", "mix.wav", "c" * 64)]
        self.encoded = encoded

    def check_exchange(self, *, card=True, prompt=True):
        event_url = self.server + report._EVENT_PATH
        expected = [("POST", event_url), ("GET", event_url + "/" + self.key), ("GET", self.prompt_url)]
        if card:
            expected.append(("PUT", self.card_url))
        if prompt:
            expected.extend([("PUT", self.prompt_url), ("GET", self.prompt_url)])
        self.assertEqual([(r.method, r.full_url) for r in self.requests], expected)
        post = self.requests[0]
        self.assertIn(b'"version":2', post.data.metadata_part)
        self.assertNotIn(b"references", post.data.metadata_part)
        self.assertNotIn(b"private prompt", post.data.metadata_part)
        for req in self.requests:
            if req.method == "PUT":
                self.assertEqual(req.get_header("Idempotency-key"), sha256(req.data).hexdigest())
        if prompt:
            self.assertEqual(json.loads(self.requests[-2].data), {
                "schema": "hmb-local-generation-prompt", "version": 1, "project_id": "superwings12",
                "generation_id": self.generation, "export_sha256": self.receipt["export_sha256"],
                "prompt": "private prompt", "prompt_sha256": sha256(b"private prompt").hexdigest(),
            })

    def check_delivery(self, *, only=False, state="sent", reason=""):
        self.queue_saved_render(only=only)
        self.assertIsNone(report._attempt(self.event))
        self.assertIsNone(report._attempt(self.event))
        self.assertEqual(report.source_report_status(self.key), {"state": state, "reason": reason})
        self.assertEqual(report._read_journal(self.event)["state"], "sent")
        self.assertEqual(self.saved.read_bytes(), b"saved movie")
        self.check_exchange(prompt=state == "sent")
        put = self.requests[3]
        card = json.loads(put.data)
        self.assertEqual((card["schema"], card["version"]), ("hmb-generation-casecard", 1))
        self.assertEqual(card["shot"]["name"], "e201s001c001__")
        self.assertEqual(card["shot"].get("shot_uuid"), "" if only else self.shot["shot_uuid"])
        self.assertEqual(card["client_prompt_sha256"], sha256(b"private prompt").hexdigest())
        self.assertEqual([(r["role"], r["file_name"], r["content_sha256"]) for r in card["references"]], self.expected)
        poster = base64.b64decode(card["references"][0]["thumbnail_jpeg"], validate=True)
        self.assertLessEqual(len(poster), 8192)
        with Image.open(BytesIO(poster)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertLessEqual(max(image.size), 160)
        for value in (b"private", b"https:", b"fixture-session", self.encoded.encode(), b"off.wav"):
            self.assertNotIn(value, put.data)

    def test_shot_source_card_after_publication(self):
        self.check_delivery()

    def test_only_source_card_accepts_identical_receipt(self):
        self.put_status = 200
        self.check_delivery(only=True)

    def test_unverified_feature_video_never_writes_an_incomplete_card(self):
        self.queue_saved_render(unverified_video=True)
        self.assertIsNone(report._attempt(self.event))
        self.assertEqual(report._read_journal(self.event)["state"], "sent")
        self.assertEqual(report.source_report_status(self.key), {"state": "held", "reason": "sources_unavailable"})
        self.check_exchange(card=False)
        self.assertEqual(self.remote["sources"], "missing")

    def test_aiff_local_name_and_compatible_v1_audio_evidence(self):
        self.queue_saved_render(audio_name="dialogue.AIFF")
        local = report._read_journal(report._source_path(self.event))["evidence"]
        self.assertEqual(local["references"][-1]["file_name"], "dialogue.AIFF")
        self.assertIsNone(report._attempt(self.event))
        self.assertEqual(report.source_report_status(self.key)["state"], "sent")
        self.check_exchange()
        wire = json.loads(self.requests[3].data)["references"]
        self.assertEqual(wire[:-1], local["references"][:-1])
        self.assertEqual(wire[-1], {k: v for k, v in local["references"][-1].items() if k != "file_name"})
        self.assertEqual((wire[-1]["role"], wire[-1]["content_sha256"]), ("audio", "c" * 64))

    def test_conflict_holds_sources_without_replacing_or_reposting_video(self):
        self.put_status = 409
        self.check_delivery(state="held", reason="sources_conflict")

    def test_nonempty_observation_in_receipt_is_rejected(self):
        self.change_observation = True
        self.check_delivery(state="held", reason="sources_invalid_card")

    def test_source_card_cannot_move_to_another_project_generation_or_shot(self):
        self.queue_saved_render()
        metadata = report._read_journal(self.event)["metadata"]
        card = report._read_journal(report._source_path(self.event))["evidence"]
        for change in ({"project_id": "katuri8"}, {"generation_id": "other"},
                       {"hmb_shot": {**metadata["hmb_shot"], "number": 3}}):
            with self.subTest(change=change), self.assertRaises(report._ReportFailure):
                report._source_body(card, metadata | change)
        self.assertEqual(self.requests, [])

    def test_unreadable_local_session_still_allows_submission_and_save(self):
        self.seal.side_effect = PermissionError("fixture")
        with self.assertLogs(kling.logger, level="WARNING"):
            self.queue_saved_render()
        self.assertEqual(self.saved.read_bytes(), b"saved movie")
        self.assertFalse(self.event.exists())
        self.assertEqual(self.requests, [])

    def test_changed_session_before_publication_never_contacts_broker(self):
        self.queue_saved_render()
        self.seal.return_value = b"changed"
        report._attempt(self.event)
        self.assertEqual(report._read_journal(self.event)["last_error"], "report_account_changed")
        self.assertEqual(self.saved.read_bytes(), b"saved movie")
        self.bridge._request_json.assert_not_called()
        self.assertEqual(self.requests, [])

    def test_account_switch_after_video_blocks_source_transfer(self):
        self.queue_saved_render()
        self.bridge._reference_principal_scope.return_value.__enter__.side_effect = ["a" * 64, "b" * 64]
        self.assertIsNone(report._attempt(self.event))
        self.assertEqual(report._read_journal(self.event)["state"], "sent")
        self.assertEqual(report.source_report_status(self.key), {"state": "held", "reason": "report_account_changed"})
        self.assertEqual([r.method for r in self.requests], ["POST"])


class KlingSoundMixMediaRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = Path(cls.enterClassContext(tempfile.TemporaryDirectory(prefix="hmb-kling-sound-")))
        cls.ffmpeg = media._find_ffmpeg()
        _, cls.ffprobe = media._review_media_tools()
        cls.raw = cls.work / "provider.mp4"
        cls.bed = cls.work / "bed.wav"
        cls.run_ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=1.5",
                       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
                       "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-c:a", "aac",
                       "-output_ts_offset", "0.25", str(cls.raw))
        cls.run_ffmpeg("-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1",
                       "-c:a", "pcm_s16le", str(cls.bed))
        cls.raw_sha = sha256(cls.raw.read_bytes()).hexdigest()
        cls.bed_sha = sha256(cls.bed.read_bytes()).hexdigest()

    @classmethod
    def run_ffmpeg(cls, *arguments):
        completed = subprocess.run([cls.ffmpeg, "-nostdin", "-v", "error", *arguments],
                                   capture_output=True, check=False, timeout=60)
        if completed.returncode:
            raise AssertionError(completed.stderr.decode(errors="replace"))
        return completed.stdout

    def sound_track(self):
        return {
            "path": str(self.bed), "gain_db": -6, "loop": False, "media_signature": self.bed_sha,
            "ranges": [
                {"in_seconds": .1, "out_seconds": .35, "start_seconds": .25},
                {"in_seconds": .5, "out_seconds": .8, "start_seconds": .85},
            ],
        }

    def mix(self, name, *, include_audio, tracks, source=None):
        source = source or self.raw
        output = self.work / f"{name}.mov"
        media.export_delivery_mov(source, output, include_audio=include_audio, sound_tracks=tracks)
        video, audio, container = media._probe_movie(self.ffprobe, output)
        source_video, _, source_container = media._probe_movie(self.ffprobe, source)
        self.assertTrue(media._is_main10(video))
        self.assertEqual(video["codec_tag_string"], "hvc1")
        self.assertEqual(container["tags"]["major_brand"], "qt  ")
        self.assertEqual((video["width"], video["height"], video["nb_frames"]),
                         (source_video["width"], source_video["height"], source_video["nb_frames"]))
        self.assertEqual(media._video_duration(video, container), media._video_duration(source_video, source_container))
        self.assertEqual(len(audio), 1)
        self.assertEqual((audio[0]["codec_name"], audio[0]["channels"], audio[0]["sample_rate"]), ("aac", 2, "48000"))
        self.assertAlmostEqual(float(audio[0]["duration"]), 1.5, delta=.05)
        self.assertAlmostEqual(float(audio[0]["start_time"]), float(video["start_time"]), delta=.05)
        self.assertEqual(sha256(self.raw.read_bytes()).hexdigest(), self.raw_sha)
        self.assertEqual(sha256(self.bed.read_bytes()).hexdigest(), self.bed_sha)
        return output

    def decoded_audio(self, output):
        return array("h", self.run_ffmpeg("-i", str(output), "-map", "0:a:0", "-ac", "1", "-ar", "48000",
                                          "-f", "s16le", "-"))

    @staticmethod
    def amplitude(samples, frequency, start):
        start_sample = round(start * 48000)
        window = samples[start_sample:start_sample + 4800]
        scale = math.tau * frequency / 48000
        cosine = sum(sample * math.cos(index * scale) for index, sample in enumerate(window))
        sine = sum(sample * math.sin(index * scale) for index, sample in enumerate(window))
        return 2 * math.hypot(cosine, sine) / (32768 * len(window))

    def test_native_audio_and_local_bed_are_preserved_on_disjoint_ranges(self):
        output = self.mix("native-and-bed", include_audio=True, tracks=[self.sound_track()])
        samples = self.decoded_audio(output)
        for start in (.08, .31, .65, .92, 1.30):
            self.assertGreater(self.amplitude(samples, 440, start), .03)
        for start in (.31, .92):
            self.assertGreater(self.amplitude(samples, 880, start), .025)
        for start in (.08, .65, 1.30):
            self.assertLess(self.amplitude(samples, 880, start), .005)
        review = build_publication_media(output, self.work / "audio-review")
        self.assertTrue(review["thumbnail"].is_file())
        preview_samples = self.decoded_audio(review["preview"])
        self.assertGreater(self.amplitude(preview_samples, 880, .34), .02)

    def test_mux_and_probe_work_when_output_denies_temporary_directories(self):
        share = self.work / "folder allowing files only"
        share.mkdir()
        original = tempfile.mkdtemp
        def files_only(*args, **kwargs):
            parent = kwargs.get("dir", args[2] if len(args) > 2 else None)
            if parent and Path(parent).is_relative_to(share):
                raise OSError("UNC temporary directory creation denied")
            return original(*args, **kwargs)
        with (mock.patch.object(tempfile, "mkdtemp", side_effect=files_only),
              mock.patch.object(media, "_probe_movie", wraps=media._probe_movie) as probe):
            path = media.export_delivery_mov(self.raw, share / "delivery.mov", include_audio=False)
        self.assertTrue(path.is_file())
        self.assertTrue(all(not call.args[1].is_relative_to(share) for call in probe.call_args_list))
        self.assertEqual(list(share.iterdir()), [path])

    def test_no_local_selection_and_audio_off_exports_a_silent_mov(self):
        output = self.work / "no-audio.mov"
        media.export_delivery_mov(self.raw, output, include_audio=False, sound_tracks=[])
        video, audio, container = media._probe_movie(self.ffprobe, output)
        source_video, source_audio, source_container = media._probe_movie(self.ffprobe, self.raw)
        self.assertTrue(source_audio)
        self.assertEqual(audio, [])
        self.assertTrue(media._is_main10(video))
        self.assertEqual(media._video_duration(video, container), media._video_duration(source_video, source_container))

    def test_hlg_and_pq_are_tone_mapped_to_rec709_instead_of_retagged(self):
        for transfer in ("arib-std-b67", "smpte2084"):
            with self.subTest(transfer=transfer):
                source = self.work / f"{transfer}.mp4"
                output = self.work / f"{transfer}-sdr.mov"
                self.run_ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=0.25",
                                "-pix_fmt", "yuv420p10le", "-c:v", "libx265",
                                "-x265-params", f"log-level=error:pools=2:colorprim=bt2020:transfer={transfer}:colormatrix=bt2020nc",
                                str(source))
                fixture, _, _ = media._probe_movie(self.ffprobe, source)
                self.assertEqual(fixture["color_transfer"], transfer)
                original = source.read_bytes()
                media.export_delivery_mov(source, output)
                video, _, container = media._probe_movie(self.ffprobe, output)
                self.assertTrue(media.is_delivery_mov(video, container))
                frames = [array("H", self.run_ffmpeg("-i", str(path), "-frames:v", "1", "-pix_fmt", "yuv420p10le",
                                                    "-f", "rawvideo", "-")) for path in (source, output)]
                differences = sum(abs(before - after) for before, after in zip(*frames)) / len(frames[0])
                self.assertGreater(differences, 10)
                self.assertEqual(source.read_bytes(), original)

                native = self.work / f"{transfer}-native.mov"
                media.export_delivery_mov(source, native, preserve_hdr=True)
                native_video, _, native_container = media._probe_movie(self.ffprobe, native)
                self.assertTrue(media.is_native_hdr(native_video))
                self.assertEqual(media._container_extension(native_container), "mov")
                self.assertEqual(native_video["codec_tag_string"], fixture["codec_tag_string"])
                self.assertEqual(native_video["color_transfer"], transfer)
                self.assertEqual(native_video["extradata_hash"], fixture["extradata_hash"])
                self.assertEqual(media._packet_signatures(self.ffprobe, source, [fixture]),
                                 media._packet_signatures(self.ffprobe, native, [native_video]))
                source_digest, native_digest = [self.run_ffmpeg("-i", str(path), "-map", "0:v:0", "-c:v", "copy",
                    "-f", "streamhash", "-") for path in (source, native)]
                self.assertEqual(source_digest, native_digest)
                source_frames, native_frames = [self.run_ffmpeg("-i", str(path), "-map", "0:v:0",
                    "-pix_fmt", "yuv420p10le", "-threads", "1", "-f", "streamhash", "-") for path in (source, native)]
                self.assertEqual(source_frames, native_frames)

                private_mov = self.work / f"{transfer}-private.mov"
                media.remux_private_video_to_mov(source, private_mov)
                private_video, _, private_container = media._probe_movie(self.ffprobe, private_mov)
                self.assertEqual(media._container_extension(private_container), "mov")
                self.assertEqual({key: fixture[key] for key in media._COLOR_FLAGS},
                                 {key: private_video[key] for key in media._COLOR_FLAGS})
                self.assertEqual(source_digest, self.run_ffmpeg("-i", str(private_mov), "-map", "0:v:0",
                    "-c:v", "copy", "-f", "streamhash", "-"))
                native_mov = self.work / f"{transfer}-native-copy.mov"
                media.export_delivery_mov(private_mov, native_mov, preserve_hdr=True)
                self.assertEqual(native_mov.read_bytes(), private_mov.read_bytes())

                if transfer == "arib-std-b67":
                    with_audio = self.work / "hlg-with-provider-audio.mp4"
                    kept_audio = self.work / "hlg-kept-provider-audio.mov"
                    self.run_ffmpeg("-i", str(source), "-i", str(self.bed), "-map", "0:v:0", "-map", "1:a:0",
                                    "-c:v", "copy", "-c:a", "aac", "-shortest", str(with_audio))
                    media.export_delivery_mov(with_audio, kept_audio, preserve_hdr=True)
                    before_video, before_audio, _ = media._probe_movie(self.ffprobe, with_audio)
                    after_video, after_audio, _ = media._probe_movie(self.ffprobe, kept_audio)
                    self.assertEqual((len(before_audio), len(after_audio)), (1, 1))
                    self.assertEqual(media._packet_signatures(self.ffprobe, with_audio, [before_video, *before_audio]),
                                     media._packet_signatures(self.ffprobe, kept_audio, [after_video, *after_audio]))

                    mixed = self.work / "hlg-mixed.mov"
                    track = self.sound_track()
                    track["ranges"] = [{"in_seconds": 0, "out_seconds": .2, "start_seconds": 0}]
                    media.export_delivery_mov(source, mixed, preserve_hdr=True, sound_tracks=[track])
                    mixed_video, mixed_audio, mixed_container = media._probe_movie(self.ffprobe, mixed)
                    self.assertEqual(media._container_extension(mixed_container), "mov")
                    self.assertEqual(mixed_video["color_transfer"], transfer)
                    self.assertEqual(len(mixed_audio), 1)
                    self.assertEqual(source_digest, self.run_ffmpeg("-i", str(mixed), "-map", "0:v:0",
                        "-c:v", "copy", "-f", "streamhash", "-"))
                review = build_publication_media(native, self.work / f"{transfer}-review")
                proxy, _, _ = media._probe_movie(self.ffprobe, review["preview"])
                self.assertEqual(proxy["color_transfer"], "bt709")
                self.assertTrue(review["thumbnail"].is_file())

    def test_off_excludes_provider_audio_but_keeps_looping_bed_and_remuxes_main10_frames(self):
        master = self.work / "main10.mov"
        media.export_delivery_mov(self.raw, master, include_audio=True)
        track = self.sound_track()
        track.pop("ranges")
        track.update(in_seconds=.1, out_seconds=.3, start_seconds=.25, loop=True)
        output = self.mix("off-with-bed", include_audio=False, tracks=[track], source=master)
        samples = self.decoded_audio(output)
        for start in (.08, .35, .9, 1.30):
            self.assertLess(self.amplitude(samples, 440, start), .004)
        self.assertLess(self.amplitude(samples, 880, .08), .004)
        for start in (.35, .9, 1.30):
            self.assertGreater(self.amplitude(samples, 880, start), .025)
        reference_video = self.run_ffmpeg("-i", str(master), "-map", "0:v:0", "-f", "framemd5", "-")
        output_video = self.run_ffmpeg("-i", str(output), "-map", "0:v:0", "-f", "framemd5", "-")
        self.assertEqual(reference_video, output_video)

    def test_wrong_selected_sound_digest_prevents_publish(self):
        destination = self.work / "unpublished.mov"
        track = self.sound_track()
        track["media_signature"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "selected bytes"):
            media.export_delivery_mov(self.raw, destination, include_audio=False, sound_tracks=[track])
        self.assertFalse(destination.exists())

    def test_mixed_audio_stops_at_video_end_and_rejects_a_start_outside_video(self):
        track = self.sound_track()
        track["ranges"] = [{"in_seconds": .1, "out_seconds": .6, "start_seconds": 1.3}]
        output = self.mix("clipped-at-video-end", include_audio=False, tracks=[track])
        samples = self.decoded_audio(output)
        self.assertLess(self.amplitude(samples, 880, 1.10), .005)
        self.assertGreater(self.amplitude(samples, 880, 1.34), .025)

        track["ranges"][0]["start_seconds"] = 1.5
        destination = self.work / "start-at-video-end.mov"
        with self.assertRaises(ColorLUTError):
            media.export_delivery_mov(self.raw, destination, include_audio=False, sound_tracks=[track])
        self.assertFalse(destination.exists())
        self.assertEqual(sha256(self.raw.read_bytes()).hexdigest(), self.raw_sha)

    def test_team_render_previously_held_by_assignment_publishes_to_its_saved_shot(self):
        import _hmb_cgt as cgt
        import _hmb_local_render_report as report

        work = self.work / "team-report"
        work.mkdir()
        files = {role: work / role for role in ("original", "preview", "thumbnail")}
        for file in files.values():
            file.write_bytes(b"Local media fixture")
        generation_id = "team-kling-result"
        key = report.event_key_for_generation("kling-4.0", generation_id)
        event_path = work / f"{key}.json"
        identity = {role: report._identity(file.stat()) for role, file in files.items()}
        original_hash = sha256(files["original"].read_bytes()).hexdigest()
        shot = {"name": "e202_s075c001__", "number": 1}
        event = {"schema": 1, "event_key": key, "broker_url": "https://fixture.invalid", "actor": "a" * 64,
                 "state": "held", "last_error": "report_shot_not_assigned", "attempts": 1, "next_attempt": 100,
                 "bundle_identity": identity, "metadata": {"version": 2, "provider": "griptape_cloud",
                     "model": "kling-4.0", "generation_id": generation_id, "project_id": "superwings12",
                     "hmb_shot": shot, "export_sha256": original_hash, "output_format": "mov",
                     "artifacts": {role: {"bytes": info[2], "sha256": original_hash} for role, info in identity.items()}}}
        event_path.write_text(json.dumps(event), encoding="utf-8")
        receipt = {"schema": "hmb-local-generation-event-result", "version": 1, "status": "completed",
                   "settlement_eligible": False, "generation_id": generation_id, "export_sha256": original_hash,
                   "task_id": "job-" + "b" * 32, "publication_status": "published"}
        with (mock.patch.object(cgt, "catalog", side_effect=AssertionError("No CGT account check for team publishing")),
              mock.patch.object(report, "_verified_broker", return_value=(object(), "fixture-token", event["actor"])) as auth,
              mock.patch.object(report, "_bundle_paths", return_value=(work, files)),
              mock.patch.object(report, "_release_derivatives"),
              mock.patch.object(report, "_request", side_effect=[None, receipt]) as request):
            self.assertIsNone(report._attempt(event_path))
            self.assertIsNone(report._attempt(event_path))
            auth.assert_called_once_with(event["broker_url"], event["actor"])
            self.assertEqual(request.call_count, 2)
            post = request.call_args.kwargs["body"]
            self.assertIn(b'"project_id":"superwings12"', post.metadata_part)
            self.assertIn(b'"name":"e202_s075c001__"', post.metadata_part)
            self.assertEqual(len(post.parts), 3)
        self.assertEqual(json.loads(event_path.read_text("utf-8"))["receipt"]["publication_status"], "published")


if __name__ == "__main__":
    unittest.main()
