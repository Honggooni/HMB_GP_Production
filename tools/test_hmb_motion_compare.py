"""Run with python -X utf8 -B tools/test_hmb_motion_compare.py."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

if __package__:
    from . import hmb_motion_compare as mc
else:
    import hmb_motion_compare as mc


def encode(path, frames, fps):
    h, w = frames.shape[1:3]
    subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
                    "-video_size", f"{w}x{h}", "-framerate", str(fps), "-i", "pipe:0",
                    "-c:v", "ffv1", "-pix_fmt", "bgr0", str(path)],
                   input=frames.tobytes(), timeout=15, check=True)
    return str(path)


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        folder = Path(work.name)
        rng = np.random.default_rng(11)
        start = rng.integers(0, 256, size=(96, 128, 3), dtype="uint8")
        start[72:] = (50, 80, 100)
        # Independent background and subject windows, deliberately different motion.
        def sample(dx, dy, red):
            f = start.copy()
            f[:64, :64] = np.roll(start[:64, :64], dx, axis=1)
            f[:64, 64:] = np.roll(start[:64, 64:], dy, axis=0)
            f[72:, :, 0] = red
            return f
        cls.source = encode(folder/"원본.mkv", np.stack([start, sample(4, -5, 50)]), 10)
        cls.output = encode(folder/"결과.mkv", np.stack([start, start, sample(7, -3, 99)]), 20)
        cls.crop = encode(folder/"crop.mkv", np.stack([start[:, :96], start[:, :96]]), 10)
        cls.regions = ["--background", "0,0,.5,.625", "--subject", ".5,0,.5,.625",
                       "--look", "0,.75,1,.25"]

    def on(self, dest, pairs, *options):
        return mc.compare(mc.parser().parse_args([self.source, dest, *pairs, *self.regions, *options]))

    def test_fps_apparent_motion_and_color(self):
        first, last = self.on(self.output, ["--seconds", "0:0", ".1:.1"])["pairs"]
        self.assertEqual(first["frames"], [0, 0])
        self.assertEqual(last["frames"], [1, 2])
        self.assertEqual(last["pts"], [.1, .1])
        self.assertEqual([r["xy"] for r in last["background"]], [[4, 0], [7, 0]])
        self.assertEqual([r["xy"] for r in last["subject"]], [[0, -5], [0, -3]])
        self.assertEqual(last["mean_rgb8"], [[50, 80, 100], [99, 80, 100]])

    def test_same_video_matches_cli_json(self):
        data = subprocess.check_output([sys.executable, "-X", "utf8", "-B", mc.__file__, self.source,
                                        self.source, "--frames", "0:0", "1:1", *self.regions, "--json"],
                                       timeout=30)
        last = json.loads(data)["pairs"][-1]
        for key in ("subject", "background", "mean_rgb8"):
            self.assertEqual(last[key][0], last[key][1])

    def test_crops_must_match(self):
        pairs = ["--frames", "0:0", "1:1"]
        with self.assertRaisesRegex(ValueError, "비율"):
            self.on(self.crop, pairs)
        report = self.on(self.crop, pairs, "--source-view", "0,0,.75,1")
        self.assertEqual(report["grid"], (96, 96))
        self.assertEqual(report["pairs"][-1]["background"][1]["xy"], [0, 0])

    def test_unmatched_samples(self):
        for pairs in [["--frames", "0:0", "1:3"], ["--seconds", "0:0", ".03:.04"],
                      ["--seconds", "0:0", ".1:4"], ["--frames", "1:1", "0:0"]]:
            with self.subTest(pairs=pairs), self.assertRaises(ValueError):
                self.on(self.output, pairs)

    def test_different_spans_and_color_uncertainty_reported(self):
        report = self.on(self.output, ["--seconds", "0:0", ".1:.051"])
        self.assertEqual(report["pairs"][-1]["pts"], [.1, .05])
        notes = " ".join(report["notes"])
        self.assertIn("실제 길이가 다릅니다", notes)
        self.assertIn("고유색 비교 불가", notes)

    def test_replaced_file_rejected(self):
        with mock.patch.object(mc, "stamp", side_effect=[1, 2, 3]), self.assertRaisesRegex(ValueError, "교체"):
            self.on(self.output, ["--frames", "0:0", "1:1"])

    def test_missing_ambiguous_and_static_motion(self):
        a = np.random.default_rng(9).integers(0, 256, (64, 64, 3), dtype="uint8")
        solid = np.zeros_like(a)
        repeat = np.tile(a[:4, :4], (16, 16, 1))
        for ref, out in [(a, solid), (solid, a), (solid, solid), (repeat, repeat),
                         (a, np.roll(a, 16, axis=0)), (a, np.rot90(a))]:
            self.assertIn("unknown", mc.movement(ref, out))
        self.assertEqual(mc.movement(a, a)["xy"], [0, 0])

    def test_local_only(self):
        for url in ("https://example.invalid/no.mov", "//example.invalid/no.mov"):
            with self.assertRaisesRegex(ValueError, "로컬"):
                mc.probe(url, (0, 0, 1, 1))


if __name__ == "__main__":
    unittest.main()
