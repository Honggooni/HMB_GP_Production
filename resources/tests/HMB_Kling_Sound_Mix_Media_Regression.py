"""Offline codec and waveform checks for Kling MOVs with local Sound tracks."""

from array import array
from hashlib import sha256
import math
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import _hmb_kling_publication_media as media
from _hmb_color_lut import ColorLUTError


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
        media.export_kling_mov(source, output, include_audio=include_audio, sound_tracks=tracks)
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
        review = media.build_publication_media(output, self.work / "audio-review")
        self.assertTrue(review["thumbnail"].is_file())
        preview_samples = self.decoded_audio(review["preview"])
        self.assertGreater(self.amplitude(preview_samples, 880, .34), .02)

    def test_no_local_selection_and_audio_off_exports_a_silent_mov(self):
        output = self.work / "no-audio.mov"
        media.export_kling_mov(self.raw, output, include_audio=False, sound_tracks=[])
        video, audio, container = media._probe_movie(self.ffprobe, output)
        source_video, source_audio, source_container = media._probe_movie(self.ffprobe, self.raw)
        self.assertTrue(source_audio)
        self.assertEqual(audio, [])
        self.assertTrue(media._is_main10(video))
        self.assertEqual(media._video_duration(video, container), media._video_duration(source_video, source_container))

    def test_hlg_review_preserves_gray_steps_and_highlight_detail_in_sdr(self):
        hlg = {"color_primaries": "bt2020", "color_transfer": "arib-std-b67",
               "color_space": "bt2020nc", "color_range": "tv"}
        # Limited-range 10-bit HLG bars at 50%, 75%, and 100% signal.
        bars = ("nullsrc=s=48x16:r=1,format=yuv420p10le,"
                "geq=lum='if(lt(X,W/3),502,if(lt(X,2*W/3),721,940))':cb=512:cr=512,"
                "setparams=range=limited:color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc")
        pixels = array("H", self.run_ffmpeg("-f", "lavfi", "-i", bars, "-vf", media._rec709_filter(hlg),
                                            "-frames:v", "1", "-threads", "1", "-f", "rawvideo", "-"))
        middle, highlight, peak = (pixels[8 * 48 + x] for x in (8, 24, 40))
        self.assertTrue(290 <= middle <= 350, middle)
        self.assertTrue(475 <= highlight <= 565, highlight)
        self.assertTrue(930 <= peak <= 950, peak)
        self.assertTrue(all(abs(chroma - 512) <= 1 for chroma in pixels[48 * 16:]))

    def test_hlg_and_pq_are_converted_to_rec709_instead_of_retagged(self):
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
                review = media.build_publication_media(native, self.work / f"{transfer}-review")
                proxy, _, _ = media._probe_movie(self.ffprobe, review["preview"])
                self.assertEqual(proxy["color_transfer"], "bt709")
                self.assertTrue(review["thumbnail"].is_file())

    def test_off_excludes_provider_audio_but_keeps_looping_bed_and_remuxes_main10_frames(self):
        master = self.work / "main10.mov"
        media.export_kling_mov(self.raw, master, include_audio=True)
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
            media.export_kling_mov(self.raw, destination, include_audio=False, sound_tracks=[track])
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
            media.export_kling_mov(self.raw, destination, include_audio=False, sound_tracks=[track])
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
