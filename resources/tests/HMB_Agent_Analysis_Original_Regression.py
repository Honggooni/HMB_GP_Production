"""Pure, provider-free Agent analysis source routing regression."""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import _hmb_agent_media as media


class AgentAnalysisOriginal(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"schema": "hmb-agent-reference-media", "version": 1,
                         "machine_sha256": "a" * 64,
                         "images": [{"token": "@image1", "source": "C:/shot/normal.png"}],
                         "videos": []}

    def test_one_verified_original_and_ordinary_sources_are_preserved(self):
        before = copy.deepcopy(self.snapshot)
        original = {"kind": "image", "path": "C:/shot/analysis.png", "source_id": "uid-1"}
        routed = media.merge_analysis_original(self.snapshot, original)
        self.assertEqual(self.snapshot, before)
        self.assertEqual(len(routed["images"]), 2)
        self.assertEqual(routed["images"][1]["token"], "@analysis_original")
        self.assertEqual(routed["images"][1]["identity"]["source_uid"], "uid-1")
        self.assertEqual(media.merge_analysis_original(routed, original), routed)

    def test_normal_source_prevents_duplicate_original(self):
        original = {"kind": "image", "path": "C:/shot/normal.png", "source_id": "uid-1"}
        routed = media.merge_analysis_original(self.snapshot, original)
        self.assertEqual(len(routed["images"]), 1)
        self.assertEqual(routed["images"][0]["token"], "@image1")
        self.assertTrue(routed["images"][0]["_hmb_verified_analysis_original"])
        self.assertEqual(media._label(routed["images"][0], "image")["reference_usage"], "analysis_reference")

    def test_video_range_samples_only_selected_interval(self):
        original = {"kind": "video", "path": "C:/shot/analysis.mov", "source_id": "uid-2",
                    "start": 4.0, "end": 8.0}
        routed = media.merge_analysis_original(self.snapshot, original)
        self.assertEqual(len(routed["videos"]), 1)
        samples = media._sample_plan(routed["videos"], 10.0)
        self.assertEqual([row["seek"] for row in samples], [4.0, 6.0, 7.9])

    def test_duplicate_sound_instances_keep_all_selected_windows_in_one_attachment(self):
        from _hmb_analysis_delivery import _reference_tokens

        first = {"kind": "audio", "path": "C:/shot/dialogue.wav", "source_id": "audio:track-a",
                 "start_seconds": 1, "end_seconds": 7,
                 "time_ranges": [{"start": 1, "end": 2}, {"start": 6, "end": 7}]}
        second = {"kind": "audio", "path": first["path"], "source_id": "audio:track-b",
                  "start_seconds": .5, "end_seconds": 1.5}
        direct = {"kind": "audio", "path": first["path"], "source_id": "direct",
                  "start_seconds": 0, "end_seconds": 8}
        rows = [first, second, direct]
        copy_before = copy.deepcopy(rows)
        for originals in (rows, [second, first, direct]):
            token, = _reference_tokens(originals)
            self.assertEqual((token["start"], token["end"]), (.5, 2))
            self.assertEqual((token["start_seconds"], token["end_seconds"]), (.5, 7))
            self.assertEqual(token["time_ranges"], [{"start": .5, "end": 2}, {"start": 6, "end": 7}])
            record, = media.merge_analysis_originals(self.snapshot, [token])["audios"]
            self.assertEqual(media._audio_excerpts(record), [(8000, 32000), (96000, 112000)])
        self.assertEqual(rows, copy_before)
        self.assertEqual(_reference_tokens([first, direct]), _reference_tokens([first]))
        self.assertEqual(_reference_tokens([second, second]), _reference_tokens([second]))
        separate = dict(second, path="C:/shot/music.wav")
        self.assertEqual(len(_reference_tokens([first, separate])), 2)

    def test_duplicate_sound_windows_keep_total_limits(self):
        from types import SimpleNamespace
        from _hmb_analysis_delivery import _prompt_analysis_originals, _reference_tokens
        from _hmb_reference_analysis import AnalysisError

        track = {"kind": "audio", "path": "C:/shot/dialogue.wav", "source_id": "audio:a",
                 "start_seconds": 0, "end_seconds": 20}
        with self.assertRaises(AnalysisError):
            _reference_tokens([track, dict(track, source_id="audio:b", start_seconds=15, end_seconds=31)])
        with self.assertRaises(AnalysisError):
            _reference_tokens([dict(track, source_id=f"audio:{i}", start_seconds=i, end_seconds=i + .5)
                               for i in range(9)])

        def invalid_selection(**_):
            raise AnalysisError("ANALYSIS_INVALID_RANGE", "Invalid range")
        owner = SimpleNamespace(_hmb_analysis_originals_for=invalid_selection,
                                _hmb_analysis_preview_sources_for=invalid_selection)
        self.assertEqual(_prompt_analysis_originals(owner, "channel", "shot", preview=True), [])
        with self.assertRaises(AnalysisError):
            _prompt_analysis_originals(owner, "channel", "shot", preview=False)

    def test_audio_is_exact_one_source_and_unselected_is_noop(self):
        original = {"kind": "audio", "path": "C:/shot/dialogue.wav", "source_id": "uid-3"}
        routed = media.merge_analysis_original(self.snapshot, original)
        self.assertEqual(routed["audios"][0]["token"], "@analysis_original")
        self.assertIs(media.merge_analysis_original(self.snapshot, {}), self.snapshot)
        self.assertEqual(media.merge_analysis_original({}, original), {})

    def test_analysis_audio_excerpts_retain_short_intervals_and_bound_long_ones(self):
        original = {"kind": "audio", "path": "C:/shot/dialogue.wav", "source_id": "uid-3",
                    "time_ranges": [{"start": 0, "end": 8}, {"start": 10, "end": 11}, {"start": 20, "end": 28}]}
        routed = media.merge_analysis_original(self.snapshot, original)
        record, = media.merge_analysis_original(routed, original)["audios"]
        self.assertEqual(media._audio_excerpts(record), [(0, 72000), (160000, 176000), (320000, 392000)])
        self.assertEqual(media._audio_excerpts({}), [])
        with self.assertRaises(ValueError):
            media._audio_excerpts(original)
        for intervals in ([], [{"start": 1, "end": 1}], [{"start": 0, "end": 2}, {"start": 1, "end": 3}]):
            with self.assertRaises(ValueError):
                media._audio_excerpts(dict(record, time_ranges=intervals))

    def test_analysis_audio_wav_joins_only_selected_samples(self):
        import io
        import shutil
        import tempfile
        import time
        import wave
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            self.skipTest("local FFmpeg required")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / "voice.wav"
            with wave.open(str(path), "wb") as output:
                output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                output.writeframes(b"\x01\x01" * 16000 + b"\x02\x02" * 16000 + b"\x03\x03" * 16000)
            source = {"kind": "audio", "path": str(path), "source_id": "selected",
                      "time_ranges": [{"start": .25, "end": .75}, {"start": 2., "end": 2.25}]}
            record, = media.merge_analysis_original(self.snapshot, source)["audios"]
            # Keep any cold SDK imports outside the per-attachment budget.
            media._source(record["source"], "audio", allow_verified_network=True)
            blob = media._audio_clip(record, Path(ffmpeg), time.monotonic() + 8)
            with wave.open(io.BytesIO(blob)) as result:
                self.assertEqual(result.readframes(16000), b"\x01\x01" * 8000 + b"\x03\x03" * 4000)
            long_path = path.with_name("long.wav")
            with wave.open(str(long_path), "wb") as output:
                output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
                output.writeframes(b"\x04\x04" * 128000 + b"\x05\x05" * 32000 + b"\x06\x06" * 128000)
            long = dict(record, source=str(long_path), time_ranges=[{"start": 0, "end": 8}, {"start": 10, "end": 18}])
            sample = media._audio_clip(long, Path(ffmpeg), time.monotonic() + 8)
            with wave.open(io.BytesIO(sample)) as result:
                self.assertEqual(result.readframes(180000), b"\x04\x04" * 80000 + b"\x06\x06" * 80000)
            with self.assertRaises(TimeoutError):
                media._audio_clip(record, Path(ffmpeg), time.monotonic() - 1)

    def test_multiple_originals_keep_distinct_verified_tokens(self):
        originals = [
            {"kind": "video", "path": "C:/shot/camera.mov", "source_id": "video-1",
             "shot_reference": "@video3"},
            {"kind": "audio", "path": "C:/shot/dialogue.wav", "source_id": "audio-1",
             "shot_reference": "@analysis_original_audio_2"},
            {"kind": "image", "path": "C:/shot/pose.png", "source_id": "image-1",
             "shot_reference": "@analysis_original_image_3"},
        ]
        routed = media.merge_analysis_originals(self.snapshot, originals)
        self.assertEqual(routed["videos"][0]["token"], "@video3")
        self.assertEqual(routed["audios"][0]["token"], "@analysis_original_audio_2")
        self.assertEqual(routed["images"][1]["token"], "@analysis_original_image_3")
        for kind, key in (("video", "videos"), ("audio", "audios"), ("image", "images")):
            record = next(row for row in routed[key] if row["source"] == next(
                original["path"] for original in originals if original["kind"] == kind))
            self.assertEqual(media._token(record), record["token"])
        self.assertEqual(self.snapshot["videos"], [])

    def test_generator_reference_mapping_keeps_identity_after_filter_and_reorder(self):
        from _hmb_analysis_delivery import analysis_video_reference_bindings, route_analysis_media

        first, second = "C:/reference/a.mov", "C:/reference/b.mov"
        originals = [{"kind": "video", "path": second, "shot_reference": "@video2"}]
        routed, bindings = route_analysis_media("video", [first, second], [first, second], originals)
        self.assertEqual(routed, [second])
        self.assertEqual(analysis_video_reference_bindings(routed, originals, bindings), [
            {"shot_reference": "@video2", "provider_reference": "@video1", "usage": "analysis_reference"}])
        self.assertEqual(analysis_video_reference_bindings([], originals, bindings), [])
        self.assertEqual(analysis_video_reference_bindings(routed, originals * 2, bindings),
                         analysis_video_reference_bindings(routed, originals, bindings))
        direct = [{"kind": "video", "path": second, "shot_reference": "@analysis_original_video_2"}]
        self.assertEqual(analysis_video_reference_bindings([first, second], direct, [])[0]["provider_reference"], "@video2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
