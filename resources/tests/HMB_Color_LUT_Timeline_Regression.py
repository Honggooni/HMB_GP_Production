"""Local timeline encodes from original source frames, including repeated clips."""
from __future__ import annotations

import array
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = Path(os.environ.get("HMB_COLOR_LUT_TEST_ROOT", str(Path(__file__).resolve().parents[2])))
sys.path.insert(0, str(ROOT))
import _hmb_color_lut as lut


class TimelineRegression(unittest.TestCase):
    @classmethod
    def ff(cls, *args: str) -> bytes:
        p = subprocess.run([cls.ffmpeg, "-v", "error", "-nostdin", "-n", *args],
                           capture_output=True, timeout=60, cwd=cls.directory)
        if p.returncode:
            raise AssertionError(p.stderr.decode("utf-8", "replace"))
        return p.stdout

    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory(prefix="lut_timeline_", dir=os.environ.get("HMB_RUN_TEMP"))
        cls.addClassCleanup(work.cleanup)
        cls.directory = Path(work.name)
        cls.ffmpeg = lut._find_ffmpeg()
        cls.original = cls.directory / "원본 '1'.mp4"
        cls.portrait = cls.directory / "세로.mp4"
        cls.sound = cls.directory / "효과음.wav"
        cls.ff("-f", "lavfi", "-i", "testsrc2=s=96x64:r=24:d=1", "-f", "lavfi",
               "-i", "sine=frequency=440:sample_rate=44100:duration=1", "-c:v", "libx264",
               "-pix_fmt", "yuv420p", "-c:a", "aac", str(cls.original))
        cls.ff("-f", "lavfi", "-i", "color=c=blue:s=64x96:r=30:d=1", "-c:v", "libx264", str(cls.portrait))
        cls.ff("-f", "lavfi", "-i", "sine=frequency=800:sample_rate=48000:duration=0.25", str(cls.sound))

    @classmethod
    def audio(cls, path: Path) -> array.array:
        return array.array("h", cls.ff("-i", str(path), "-vn", "-ar", "48000", "-ac", "1", "-f", "s16le", "-"))

    def test_repeated_file_trim_and_lut_pixels(self):
        before = self.original.read_bytes()
        clips = [
            dict(path=self.original, b=19, e=24, g={"enabled": False, "exposure": 3}),
            dict(path=self.original, b=1, e=6, mute=True),
            dict(path=self.original, b=19, e=24, g={"enabled": True, "exposure": 2}),
        ]
        path = self.directory / "repeated.mkv"
        progress = []
        result = lut.export_timeline(clips, path, "ffv1", progress=progress.append)
        self.assertEqual(progress[-1], 1)
        self.assertEqual(result["frame_count"], 18)
        pixels = ("-pix_fmt", "gbrp16le", "-f", "rawvideo", "-")
        actual = self.ff("-i", str(path), "-an", *pixels)
        lut.write_cube(self.directory / "grade.cube", {})
        raw = self.ff("-i", str(self.original), "-an", "-vf", lut.build_color_filter(lut.probe_source(self.original), "ffv1"), *pixels)
        span = 96 * 64 * 6 * 6
        self.assertEqual(len(actual), 3 * span)
        self.assertEqual(actual[:span], raw[-span:])
        self.assertEqual(actual[span:2 * span], raw[:span])
        self.assertNotEqual(actual[2 * span:], raw[-span:])
        audio = self.audio(path)
        self.assertEqual(len(audio), 36000)
        self.assertGreater(max(audio[:12000]), 1000)
        self.assertEqual(max(map(abs, audio[12000:24000])), 0)
        self.assertGreater(max(audio[24000:]), 1000)
        self.assertEqual(before, self.original.read_bytes())

    def test_mixed_resolution_fps_and_silence(self):
        clips = [dict(path=self.original, b=1, e=6), dict(path=self.portrait, b=8, e=17),
                 dict(path=self.original, b=7, e=12, mute=True), dict(path=self.original, b=13, e=24)]
        for codec in ("hevc10", "prores"):
            with self.subTest(codec=codec):
                destination = self.directory / f"{codec}.mov"
                result = lut.export_timeline(clips, destination, codec)
                self.assertEqual((result["width"], result["height"], result["frame_rate"]), (96, 64, 24))
                # FFmpeg-only installs report times to hundredths of a second.
                self.assertAlmostEqual(result["duration"], 32 / 24, delta=.01)
                data = self.ff("-i", str(destination), "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
                self.assertEqual(len(data), 32 * 96 * 64 * 3)
                center = (8 * 96 * 64 + 32 * 96 + 48) * 3
                self.assertGreater(data[center + 2], 180)
                self.assertLess(data[center - 40 * 3 + 2], 20)
                audio = self.audio(destination)
                self.assertLess(max(map(abs, audio[14000:38000])), 20)
                self.assertGreater(max(audio[42000:62000]), 1000)

    def test_sound_library_track_on_sequence_clock(self):
        clips = [dict(path=self.original, b=1, e=12), dict(path=self.original, b=5, e=16)]
        path = self.directory / "sound.mov"
        track = dict(path=self.sound, start_seconds=.5, media_signature=hashlib.sha256(self.sound.read_bytes()).hexdigest())
        result = lut.export_timeline(clips, path, "prores", original_audio="mute", sound_tracks=[track])
        self.assertEqual(result["sound_tracks"][0]["media_signature"], track["media_signature"])
        self.assertNotIn("_stat", result["sound_tracks"][0])
        audio = self.audio(path)
        self.assertLess(max(map(abs, audio[:22000])), 20)
        self.assertGreater(max(audio[26000:34000]), 1000)
        self.assertLess(max(map(abs, audio[38000:])), 20)

    def test_single_frame_and_protected_destinations(self):
        one = [dict(path=self.original, b=24, e=24, mute=True)]
        path = self.directory / "one.mov"
        result = lut.export_timeline(one, path, "prores")
        self.assertEqual(result["frame_count"], 1)
        self.assertFalse(result["has_audio"])
        before = path.read_bytes()
        with self.assertRaises(lut.ColorLUTError):
            lut.export_timeline(one, path, "prores")
        self.assertEqual(before, path.read_bytes())
        bad = self.directory / "rejected.mov"
        for first, last in ((0, 2), (2, 1), (1, 25), (True, 1)):
            with self.assertRaises(lut.ColorLUTError):
                lut.export_timeline([dict(path=self.original, b=first, e=last)], bad)
        stop = threading.Event()
        stop.set()
        with self.assertRaisesRegex(lut.ColorLUTError, "cancelled"):
            lut.export_timeline(one, bad, cancel_event=stop)
        self.assertFalse(bad.exists())
        self.assertEqual(list(self.directory.glob("*.part.*")), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
