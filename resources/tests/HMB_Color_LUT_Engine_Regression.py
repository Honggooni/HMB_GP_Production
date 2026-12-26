from __future__ import annotations

"""Pure LUT checks and real tiny-video encodes; no installed-library mutation."""

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(os.environ.get("HMB_COLOR_LUT_TEST_ROOT", str(Path(__file__).resolve().parents[2])))
sys.path.insert(0, str(ROOT))
import _hmb_color_lut as target


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ColorLUTRegression(unittest.TestCase):
    def test_uppercase_alpha_mov_remains_readable_and_preview_uses_separate_file(self):
        with tempfile.TemporaryDirectory(dir=self.root) as work:
            directory = Path(work)
            original = directory / "원본.MOV"
            self.run_ffmpeg("-f", "lavfi", "-i", "color=red:s=96x64:d=0.25", "-c:v", "qtrle",
                            "-pix_fmt", "argb", str(original))
            before = digest(original)
            with self.assertRaises(target.UnsupportedGrade) as rejected:
                target.probe_source(original)
            media = rejected.exception.media
            self.assertTrue(original.samefile(media["path"]))
            self.assertIn("ALPHA_UNSUPPORTED", media["grade_unavailable"])
            preview = target.make_mov_preview(original, media, directory, threading.Event())
            self.assertFalse(original.samefile(preview))
            self.assertEqual(target.probe_source(preview)["video_codec"], "h264")
            self.assertEqual(digest(original), before)

    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory(prefix="hmb_lut_regression_")
        cls.root = Path(cls.workspace.name)
        cls.ffmpeg = target._find_ffmpeg()
        cls.source = cls.root / "original 한글 ' quoted.mp4"
        cls.run_ffmpeg("-f", "lavfi", "-i", "testsrc2=size=96x64:rate=12:duration=0.5", "-f", "lavfi", "-i",
                       "sine=frequency=440:sample_rate=48000:duration=0.5", "-c:v", "libx264", "-crf", "12",
                       "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                       "-color_range", "tv", "-c:a", "aac", "-shortest", str(cls.source))
        cls.original_hash = digest(cls.source)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    @classmethod
    def run_ffmpeg(cls, *arguments: str, cwd: Path | None = None) -> bytes:
        completed = subprocess.run([cls.ffmpeg, "-hide_banner", "-v", "error", "-nostdin", "-n", *arguments],
                                   cwd=cwd, capture_output=True, timeout=90)
        if completed.returncode:
            raise AssertionError(completed.stderr.decode("utf-8", errors="replace"))
        return completed.stdout

    def test_settings_and_identity(self) -> None:
        self.assertEqual(target.default_settings(), dict(enabled=False, precision_version=2, exposure=0, temperature=0, contrast=0,
                                                        saturation=0, shadows=0, highlights=0))
        for enabled in (False, True):
            for color in ((0, 0, 0), (1, 1, 1), (0.08, 0.5, 0.9)):
                for actual, expected in zip(target.transform_rgb(*color, {"enabled": enabled}), color):
                    self.assertAlmostEqual(actual, expected, places=14)
        normalized = target.normalize_settings({"enabled": "true", "exposure": 90, "contrast": -99,
                                               "temperature": -1.9, "saturation": float("inf"), "highlights": None})
        self.assertFalse(normalized["enabled"])
        self.assertEqual((normalized["exposure"], normalized["contrast"], normalized["temperature"], normalized["saturation"]),
                         (3, -3, -1, 0))
        self.assertEqual(target.transform_rgb(0.2, 0.4, 0.6, {"enabled": False, "contrast": 3}), (0.2, 0.4, 0.6))
        self.assertGreater(target.transform_rgb(0.3, 0.3, 0.3, {"enabled": True, "exposure": 1})[0], 0.3)
        warm = target.transform_rgb(0.3, 0.3, 0.3, {"enabled": True, "temperature": 1})
        self.assertGreater(warm[0], warm[2])
        with self.assertRaises(target.ColorLUTError):
            target.transform_rgb(float("nan"), 0, 0, {})

    def test_review_media_preserves_the_video_clock_and_audio_and_is_ready_for_playback(self):
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            poster, preview = target.make_review_media(
                self.source, Path(folder), threading.Event(), expected_sha256=self.original_hash)
            self.assertTrue(poster.read_bytes().startswith(bytes.fromhex("ffd8")))
            jpeg = target._color_details(poster)
            self.assertEqual((jpeg["width"], jpeg["height"]), (640, 360))
            actual, original = target._color_details(preview), target._color_details(self.source)
            self.assertEqual((actual["codec_name"], actual["pix_fmt"], actual["width"], actual["height"]),
                             ("h264", "yuv420p", 96, 64))
            self.assertEqual(actual["audio_streams"][0]["codec_name"], "aac")
            if actual["probe_backend"] == "ffprobe":
                self.assertEqual(actual["audio_streams"][0]["channels"], 2)
                self.assertEqual(actual["nb_frames"], original["nb_frames"])
            self.assertAlmostEqual(float(actual["duration"]), float(original["duration"]), delta=0.001)
            data = preview.read_bytes()
            self.assertTrue(0 < data.index(b"moov") < data.index(b"mdat"))
            self.run_ffmpeg("-xerror", "-i", str(preview), "-f", "null", "-")
            self.assertEqual(digest(self.source), self.original_hash)

    def test_review_media_cancellation_and_wrong_source_hash_discard_the_pair(self):
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            directory = Path(folder)
            cancelled = threading.Event()
            cancelled.set()
            with mock.patch.object(target, "_color_details", side_effect=AssertionError("started encoding")):
                with self.assertRaisesRegex(target.ColorLUTError, "cancelled"):
                    target.make_review_media(self.source, directory, cancelled, expected_sha256=self.original_hash)
            cancelled.clear()
            with self.assertRaisesRegex(target.ColorLUTError, "changed"):
                target.make_review_media(self.source, directory, cancelled, expected_sha256="0" * 64)
            self.assertEqual(list(directory.iterdir()), [])
            self.assertEqual(digest(self.source), self.original_hash)

    @unittest.skipUnless(os.name == "nt", "Windows x64 release utilities")
    def test_review_media_runs_from_the_installation_with_empty_path(self):
        with tempfile.TemporaryDirectory(dir=self.root) as folder, mock.patch.dict(
            os.environ, {"PATH": "", "IMAGEIO_FFMPEG_EXE": "unused-ffmpeg.exe"}
        ), mock.patch.object(target, "_find_ffmpeg", side_effect=AssertionError("global encoder used")):
            expected = ROOT.resolve() / "resources" / "media-tools" / "win64"
            self.assertEqual(tuple(map(Path, target._review_media_tools())),
                             (expected / "ffmpeg.exe", expected / "ffprobe.exe"))
            poster, preview = target.make_review_media(
                self.source, Path(folder), threading.Event(), expected_sha256=self.original_hash)
            self.assertTrue(poster.read_bytes().startswith(bytes.fromhex("ffd8")))
            details = target._color_details(preview, review_tools=target._review_media_tools())
            self.assertEqual((details["codec_name"], details["audio_streams"][0]["codec_name"]), ("h264", "aac"))

    def test_review_media_detects_webm_and_m4v_under_downloaded_mov_names(self):
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            directory = Path(folder)
            for extension, encoder, container in (("webm", "libvpx", "webm"), ("webm", "libvpx-vp9", "webm"),
                                                  ("m4v", "libx264", "mp4"), ("m4v", "mpeg4", "m4v")):
                with self.subTest(encoder=encoder):
                    source = directory / f"{encoder}.{extension}"
                    args = ["-f", "lavfi", "-i", "testsrc2=s=96x64:r=12:d=0.5"]
                    if container == "webm":
                        args += ["-f", "lavfi", "-i", "sine=frequency=440:duration=0.5", "-c:a", "libopus"]
                    self.run_ffmpeg(*args, "-c:v", encoder, "-threads", "1", "-f", container, str(source))
                    downloaded = directory / "source.mov"
                    shutil.copyfile(source, downloaded)
                    for candidate in (source, downloaded):
                        poster, preview = target.make_review_media(
                            candidate, directory, threading.Event(), expected_sha256=digest(candidate))
                        info = target._color_details(preview, review_tools=target._review_media_tools())
                        self.assertEqual((info["codec_name"], info["width"], info["height"]), ("h264", 96, 64))
                        self.assertEqual(info.get("nb_frames", "6"), "6")
                        self.assertTrue(poster.read_bytes().startswith(bytes.fromhex("ffd8")))
                        if container == "webm":
                            self.assertEqual(info["audio_streams"][0]["codec_name"], "aac")

    def test_review_media_preserves_variable_frame_times_including_the_last_sample(self):
        ffprobe = target._find_ffprobe(self.ffmpeg)
        if not ffprobe:
            self.skipTest("Checking individual sample durations requires ffprobe.")
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            directory = Path(folder)
            source = directory / "variable.MOV"
            self.run_ffmpeg("-f", "lavfi", "-i", "testsrc2=s=96x64:r=24:d=0.25",
                            "-vf", "setpts=(N+floor(N/2))/(24*TB)", "-fps_mode", "passthrough", "-bf", "0",
                            "-c:v", "libx264", "-enc_time_base:v", "1:24000",
                            "-bsf:v", r"setts=duration=if(eq(NEXT_PTS\,NOPTS)\,3000\,DURATION)",
                            "-video_track_timescale", "24000", str(source))
            _, preview = target.make_review_media(source, directory, threading.Event(), expected_sha256=digest(source))
            def packets(path):
                output = subprocess.check_output([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_packets",
                    "-show_entries", "packet=pts_time,duration_time", "-of", "json", str(path)], timeout=30)
                return json.loads(output)["packets"]
            original = packets(source)
            self.assertGreater(len({packet["duration_time"] for packet in original}), 1)
            self.assertEqual(packets(preview), original)

    def test_cube_is_deterministic_and_red_fastest(self) -> None:
        first, second = self.root / "identity.cube", self.root / "identity2.cube"
        target.write_cube(first, {})
        target.write_cube(second, {})
        self.assertEqual(first.read_bytes(), second.read_bytes())
        entries = [tuple(map(float, line.split())) for line in first.read_text().splitlines()
                   if line and (line[0].isdigit() or line[0] == "-")]
        self.assertEqual(len(entries), 33**3)
        self.assertEqual(entries[0], (0, 0, 0))
        self.assertEqual(entries[1], (1 / 32, 0, 0))
        self.assertEqual(entries[33], (0, 1 / 32, 0))
        self.assertEqual(entries[-1], (1, 1, 1))
        self.assertEqual(target._cube_component(.0009765625), .000976563)
        before = digest(first)
        with self.assertRaises(target.ColorLUTError):
            target.write_cube(first, {"enabled": True, "exposure": 3})
        self.assertEqual(digest(first), before)

    def test_twelve_steps_and_legacy_presets(self) -> None:
        for key in target.STEP_KEYS:
            colors = set()
            for step in range(-12, 13):
                settings = {**target.default_settings(), "enabled": True, key: step / 4}
                normalized = target.normalize_settings(settings)
                self.assertEqual(normalized, settings)
                self.assertEqual(target.normalize_settings(normalized), normalized)
                color = target.transform_rgb(.2, .4, .6, settings)
                colors.add(color)
                if step % 4 == 0:
                    legacy = {"enabled": True, key: step // 4}
                    self.assertEqual(target.transform_rgb(.2, .4, .6, legacy), color)
            self.assertEqual(len(colors), 25, key)
        self.assertEqual(target.normalize_settings({"precision_version":2, "exposure":-.125})["exposure"], 0)
        self.assertEqual(target.normalize_settings({"precision_version":2, "exposure":.125})["exposure"], .25)

    def test_real_export_modes_preserve_source_and_geometry(self) -> None:
        settings = {**target.default_settings(), "enabled": True, "exposure": .25, "temperature": .75, "contrast": 1.25, "shadows": -1.75, "highlights": 2.75}
        for codec, extension in target.CODEC_EXTENSIONS.items():
            with self.subTest(codec=codec):
                output = self.root / ("graded_" + codec + extension)
                progress = []
                result = target.export_video(self.source, output, settings, codec, progress=progress.append)
                self.assertEqual((result["width"], result["height"]), (96, 64))
                self.assertAlmostEqual(result["frame_rate"], 12, places=4)
                self.assertTrue(result["has_audio"])
                self.assertEqual(result["audio_mode"], "copy")
                self.assertEqual(result["encoding_lossless"], codec == "ffv1")
                self.assertEqual(progress[-1], 1.0)
                self.assertEqual(digest(self.source), self.original_hash)
                self.assertFalse(list(self.root.glob(".*.part*")))
                details = target._color_details(output)
                self.assertEqual(details["color_primaries"], "bt709")
                self.assertEqual(details["color_transfer"], "iec61966-2-1" if codec == "ffv1" else "bt709")
                before = digest(output)
                with self.assertRaises(target.ColorLUTError):
                    target.export_video(self.source, output, {}, codec)
                self.assertEqual(digest(output), before)

    def test_ffv1_preserves_encoder_input_pixels(self) -> None:
        settings = {**target.default_settings(), "enabled": True, "exposure": .25, "saturation": -1.75, "shadows": 2.25}
        output = self.root / "exact_rgb.mkv"
        target.export_video(self.source, output, settings, "ffv1")
        # Independent raw encoding branch evaluates the same filter once without
        # a video encoder; decoded FFV1 must match every 16-bit channel exactly.
        with tempfile.TemporaryDirectory(prefix="hmb_lut_pixels_") as temporary:
            work = Path(temporary)
            target.write_cube(work / "grade.cube", settings)
            expected = self.run_ffmpeg("-i", str(self.source), "-an", "-vf",
                                       target.build_color_filter(target.probe_source(self.source), "ffv1"),
                                       "-pix_fmt", "gbrp16le", "-f", "rawvideo", "pipe:1", cwd=work)
        actual = self.run_ffmpeg("-i", str(output), "-an", "-pix_fmt", "gbrp16le", "-f", "rawvideo", "pipe:1")
        self.assertEqual(len(actual), 6 * 96 * 64 * 3 * 2)
        self.assertEqual(actual, expected)

    def test_review_cancel_after_ffmpeg_start_reaps_process_and_cleans_pair(self):
        cancel = threading.Event()
        launched = []
        spawn = subprocess.Popen

        def running(command, *args, **kwargs):
            child = spawn(command, *args, **kwargs)
            if any(str(arg).endswith(".jpg") for arg in command):
                launched.append(child)
                cancel.set()
            return child

        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            directory = Path(folder)
            keep = directory / "prior.mov"
            keep.write_bytes(b"previous output")
            with mock.patch.object(subprocess, "Popen", side_effect=running):
                with self.assertRaisesRegex(target.ColorLUTError, "cancelled"):
                    target.make_review_media(self.source, directory, cancel, expected_sha256=self.original_hash)
            self.assertEqual(len(launched), 1)
            self.assertIsNotNone(launched[0].poll())
            self.assertEqual(list(directory.iterdir()), [keep])
            self.assertEqual(keep.read_bytes(), b"previous output")
            self.assertEqual(digest(self.source), self.original_hash)

    def test_cached_default_grids_keep_exact_values_and_distinct_looks(self):
        target._export_cube_rows.cache_clear()
        self.addCleanup(target._export_cube_rows.cache_clear)
        look = {"precision_version":2, "enabled":True, "exposure":.25}
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            paths = [Path(folder) / f"cached{i}.cube" for i in range(3)]
            for path, settings in zip(paths, (look, dict(look, exposure=.5), look)):
                target.write_cube(path, settings)
            self.assertEqual(target._export_cube_rows.cache_info().hits, 1)
            self.assertEqual(paths[0].read_bytes(), paths[2].read_bytes())
            self.assertNotEqual(paths[0].read_bytes(), paths[1].read_bytes())

    def test_encoded_master_must_actually_be_ten_bit(self):
        for codec in ("hevc10", "prores"):
            with self.subTest(codec=codec):
                with self.assertRaisesRegex(target.ColorLUTError, "10-bit"):
                    target._verify_encoded_depth(codec, {"pixel_format":"yuv420p"})

    def test_cancellation_cleans_only_own_staging(self) -> None:
        event = threading.Event()
        event.set()
        output = self.root / "cancelled.mov"
        with self.assertRaisesRegex(target.ColorLUTError, "cancelled"):
            target.export_video(self.source, output, {}, cancel_event=event)
        self.assertFalse(output.exists())
        sentinel = self.root / "unrelated.part.mov"
        sentinel.write_bytes(b"keep")
        event.clear()
        # Cancel after FFmpeg has actually started; _notify(0) before startup
        # deliberately does not cancel until the polling progress callback.
        calls = []
        def cancel_when_running(value: float) -> None:
            calls.append(value)
            if len(calls) > 1:
                event.set()
        with self.assertRaisesRegex(target.ColorLUTError, "cancelled"):
            target.export_video(self.source, output, {"enabled": True, "exposure": 1}, progress=cancel_when_running,
                                cancel_event=event)
        self.assertFalse(output.exists())
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertEqual(digest(self.source), self.original_hash)
        self.assertEqual(list(self.root.glob(".*.part*")), [])

    def test_hdr_and_unsafe_source_are_rejected(self) -> None:
        basic = {"pixel_format": "yuv420p10le"}
        with self.assertRaisesRegex(target.ColorLUTError, "HDR_UNSUPPORTED"):
            target._color_contract(basic, {"color_transfer": "smpte2084", "color_primaries": "bt2020"})
        with self.assertRaisesRegex(target.ColorLUTError, "HDR_UNSUPPORTED"):
            target._color_contract(basic, {"color_transfer": "arib-std-b67"})
        with self.assertRaisesRegex(target.ColorLUTError, "COLORSPACE_UNSUPPORTED"):
            target._color_contract(basic, {"color_transfer": "bt709", "color_primaries": "bt2020"})
        with self.assertRaisesRegex(target.ColorLUTError, "ALPHA_UNSUPPORTED"):
            target._color_contract({"pixel_format": "rgba"}, {})
        with self.assertRaises(target.ColorLUTError):
            target.export_video(self.source, self.source, {})
        with self.assertRaises(target.ColorLUTError):
            target.resolve_source("https://example.com/video.mp4")

    def test_ffmpeg_fallback_preserves_hdr_evidence(self) -> None:
        with mock.patch.object(target, "_find_ffprobe", return_value=""):
            source = target.probe_source(self.source)
        self.assertEqual((source["width"], source["height"]), (96, 64))
        self.assertEqual(source["probe_backend"], "ffmpeg")
        self.assertEqual(source["color_primaries"], "bt709")
        self.assertEqual(source["color_range"], "tv")
        self.assertEqual(source["audio_streams"][0]["codec_name"], "aac")

    def test_real_fallback_header_ignores_hex_ids_and_exports_main10_mov(self) -> None:
        header = subprocess.run([self.ffmpeg, "-hide_banner", "-i", str(self.source)], capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=30)
        line = next(line for line in header.stderr.splitlines() if "Video:" in line)
        # Prove the old matcher reads the real MP4 stream ID or codec tag as
        # geometry before checking the fixed fallback and actual encoder.
        old = re.search(r"\b(\d+)x(\d+)\b", line)
        self.assertIsNotNone(old)
        self.assertEqual(int(old.group(1)), 0)
        ffprobe = target._find_ffprobe(self.ffmpeg)
        self.assertTrue(ffprobe, "Independent MOV metadata verification requires ffprobe")
        output = self.root / "fallback_main10.mov"
        with mock.patch.object(target, "_find_ffprobe", return_value=""):
            source = target.probe_source(self.source)
            result = target.export_video(self.source, output, {"enabled": True, "exposure": .25})
        self.assertEqual((source["width"], source["height"]), (96, 64))
        self.assertEqual((result["width"], result["height"]), (96, 64))
        self.assertEqual(result["probe_backend"], "ffmpeg")
        self.assertEqual(result["audio_mode"], "copy")
        details = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(output)],
                                 capture_output=True, text=True, encoding="utf-8", check=True, timeout=30)
        payload = json.loads(details.stdout)
        video = next(stream for stream in payload["streams"] if stream["codec_type"] == "video")
        audio = next(stream for stream in payload["streams"] if stream["codec_type"] == "audio")
        self.assertEqual(payload["format"]["tags"]["major_brand"].strip(), "qt")
        self.assertEqual((video["codec_name"], video["codec_tag_string"], video["profile"], video["pix_fmt"]),
                         ("hevc", "hvc1", "Main 10", "yuv420p10le"))
        self.assertEqual((video["width"], video["height"], int(video["nb_frames"])), (96, 64, 6))
        self.assertAlmostEqual(float(video["duration"]), .5, delta=.0011)
        self.assertAlmostEqual(float(video["start_time"]), 0, delta=.0011)
        self.assertEqual((audio["codec_name"], int(audio["sample_rate"])), ("aac", 48000))
        self.run_ffmpeg("-i", str(output), "-f", "null", "-")
        decoded_audio = self.run_ffmpeg("-i", str(output), "-map", "0:a:0", "-f", "s16le", "pipe:1")
        self.assertGreater(len(decoded_audio), 0)
        self.assertEqual(digest(self.source), self.original_hash)

    def test_invalid_dimensions_fail_instead_of_using_hex_tokens(self) -> None:
        for width, height in ((0, 64), (96, 0), (-1, 64), (None, None)):
            with self.subTest(width=width, height=height), self.assertRaisesRegex(target.ColorLUTError, "positive video dimensions"):
                target._basic_probe(self.source, {"width": width, "height": height})
        header = "Stream #0:0[0x1]: Video: h264 (avc1 / 0x31637661), yuv420p, 0x64, 12 fps"
        with mock.patch.object(target, "_find_ffprobe", return_value=""), \
                mock.patch.object(target.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", header)), \
                self.assertRaisesRegex(target.ColorLUTError, "positive video dimensions"):
            target._color_details(self.source)

    def test_genuine_odd_source_keeps_exact_geometry_with_ffv1(self) -> None:
        source = self.root / "genuine_odd.mkv"
        self.run_ffmpeg("-f", "lavfi", "-i", "testsrc=size=97x65:rate=12:duration=0.25", "-c:v", "ffv1",
                        "-pix_fmt", "gbrp16le", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
                        "-colorspace", "rgb", "-color_range", "pc", str(source))
        before = digest(source)
        with mock.patch.object(target, "_find_ffprobe", return_value=""):
            probe = target.probe_source(source)
            self.assertEqual((probe["width"], probe["height"]), (97, 65))
            for codec in ("hevc10", "prores"):
                with self.subTest(codec=codec), self.assertRaisesRegex(target.ColorLUTError, "97x65.*FFV1 is already available"):
                    target.export_video(source, self.root / ("odd_rejected_" + codec + ".mov"), {}, codec)
            output = self.root / "genuine_odd_graded.mkv"
            result = target.export_video(source, output, {}, "ffv1")
        self.assertEqual((result["width"], result["height"]), (97, 65))
        with tempfile.TemporaryDirectory(prefix="hmb_lut_odd_pixels_") as temporary:
            work = Path(temporary)
            target.write_cube(work / "grade.cube", {})
            expected = self.run_ffmpeg("-i", str(source), "-vf", target.build_color_filter(probe, "ffv1"),
                                       "-pix_fmt", "gbrp16le", "-f", "rawvideo", "pipe:1", cwd=work)
        actual = self.run_ffmpeg("-i", str(output), "-pix_fmt", "gbrp16le", "-f", "rawvideo", "pipe:1")
        self.assertEqual(len(actual), 3 * 97 * 65 * 3 * 2)
        self.assertEqual(actual, expected)
        self.assertEqual(digest(source), before)

    def test_nonzero_variable_frame_timestamps_are_preserved(self) -> None:
        ffprobe = target._find_ffprobe(self.ffmpeg)
        if not ffprobe:
            self.skipTest("Per-frame timestamp inspection requires ffprobe.")
        source = self.root / "variable_pts.mkv"
        self.run_ffmpeg("-f", "lavfi", "-i", "testsrc2=size=96x64:rate=12:duration=0.5", "-vf",
                        "setpts=5/TB+(N+floor(N/2))/(12*TB)", "-fps_mode", "passthrough", "-c:v", "ffv1", str(source))
        def frame_times(path: Path) -> list[float]:
            result = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_frames",
                                     "-show_entries", "frame=best_effort_timestamp_time", "-of", "json", str(path)],
                                    capture_output=True, encoding="utf-8", check=True, timeout=30)
            return [float(frame["best_effort_timestamp_time"]) for frame in json.loads(result.stdout)["frames"]]
        expected = frame_times(source)
        self.assertEqual(len(expected), 6)
        self.assertGreater(expected[0], 4.9)
        for codec, extension in target.CODEC_EXTENSIONS.items():
            with self.subTest(codec=codec):
                output = self.root / ("variable_" + codec + extension)
                target.export_video(source, output, {}, codec)
                actual = frame_times(output)
                self.assertEqual(len(actual), len(expected))
                for received, original in zip(actual, expected):
                    self.assertAlmostEqual(received, original, delta=0.0011)

    def test_pcm_audio_is_copied_or_explicitly_encoded(self) -> None:
        source = self.root / "pcm_source.mkv"
        self.run_ffmpeg("-i", str(self.source), "-c:v", "copy", "-c:a", "pcm_s24le", str(source))
        for codec, extension in target.CODEC_EXTENSIONS.items():
            with self.subTest(codec=codec):
                result = target.export_video(source, self.root / ("pcm_" + codec + extension), {}, codec)
                self.assertEqual(result["audio_mode"], "aac_320k" if codec == "hevc10" else "copy")
                self.assertEqual(result["audio_codec"], "aac" if codec == "hevc10" else "pcm_s24le")
                self.assertEqual(result["audio_sample_rate"], 48000)

    def test_late_output_collision_does_not_overwrite(self) -> None:
        output = self.root / "late_collision.mov"
        calls = []
        def concurrent_writer(value: float) -> None:
            calls.append(value)
            if len(calls) == 2:
                output.write_bytes(b"someone else's new output")
        with self.assertRaisesRegex(target.ColorLUTError, "already exists"):
            target.export_video(self.source, output, {}, progress=concurrent_writer)
        self.assertEqual(output.read_bytes(), b"someone else's new output")
        self.assertEqual(list(self.root.glob(".*.part*")), [])

    def test_browser_and_python_cube_values_match(self) -> None:
        node = shutil.which("node")
        widget = ROOT / "widgets" / "HMBColorLUTLibraryWidget.js"
        if not node or not widget.is_file():
            self.skipTest("Browser cross-language parity needs Node and the widget source.")
        cases = [{}, {"enabled": True}, {"enabled": True, "temperature": -1.9, "contrast": 1.9},
                 {"enabled": True, "exposure": -3, "temperature": 2, "contrast": -1, "saturation": 3, "shadows": -2, "highlights": 1},
                 {"enabled": True, "exposure": 2, "temperature": -3, "contrast": 3, "saturation": -2, "shadows": 1, "highlights": -3}]
        cases.extend({**target.default_settings(), "enabled":True, key:step/4}
                     for key in target.STEP_KEYS for step in range(-12, 13))
        cases.extend({**target.default_settings(), "enabled":True, "exposure":value, "shadows":-value}
                     for value in (.125, -.125, 1.9, -1.9))
        script = """import {createHash} from 'node:crypto';
const t=await import(process.argv[1]);
const cases=JSON.parse(process.argv[2]);
console.log(JSON.stringify(cases.map(s=>({settings:t.hmbColorLUTSettings(s),
hash:createHash('sha256').update(Buffer.from(t.hmbColorLUTCube(s).buffer)).digest('hex')}))));"""
        completed = subprocess.run([node, "--input-type=module", "-e", script, widget.as_uri(), json.dumps(cases)],
                                   capture_output=True, encoding="utf-8", timeout=30, check=True)
        browser = json.loads(completed.stdout)
        for settings, actual in zip(cases, browser):
            normalized = target.normalize_settings(settings)
            self.assertEqual(actual["settings"], normalized)
            content = bytearray()
            for blue in range(33):
                for green in range(33):
                    for red in range(33):
                        rgb = target._transform(red / 32, green / 32, blue / 32, normalized)
                        content.extend(struct.pack("<fff", *(target._cube_component(channel) for channel in rgb)))
            if hashlib.sha256(content).hexdigest() != actual["hash"]:
                dump = "const t=await import(process.argv[1]); console.log(Buffer.from(t.hmbColorLUTCube(JSON.parse(process.argv[2])).buffer).toString('base64'));"
                import base64
                decoded = subprocess.run([node, "--input-type=module", "-e", dump, widget.as_uri(), json.dumps(settings)],
                                         capture_output=True, encoding="utf-8", timeout=30, check=True)
                preview_bytes = base64.b64decode(decoded.stdout)
                pairs = list(zip(struct.iter_unpack("<f", content), struct.iter_unpack("<f", preview_bytes)))
                mismatches = [(index, a[0], b[0]) for index, (a, b) in enumerate(pairs) if a != b]
                self.fail(f"{settings}: mismatches={len(mismatches)}; max_abs={max(abs(a-b) for _,a,b in mismatches)}; first={mismatches[:5]}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
