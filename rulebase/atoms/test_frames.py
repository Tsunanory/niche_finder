"""Tests for frames.py. Videos are synthetic (numpy -> ffmpeg), read back without a browser.
Run: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_frames.py' -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

import frames

W, H = 128, 72  # test video size; the analysis downsizes to 64x36


def base(seed):
    """Stable, non-flat still: 8x8 grid of seeded random gray blocks."""
    blocks = np.random.RandomState(seed).randint(40, 215, size=(8, 8)).astype(np.uint8)
    return np.kron(blocks, np.ones((H // 8, W // 8), np.uint8))


def encode(seq, path):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "1",
                    "-i", "-", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(path)],
                   input=b"".join(f.tobytes() for f in seq), check=True)


def square_seq(n=60, period=8):
    seq = []
    for t in range(n):
        f = base(1).copy()
        x = 8 + 14 * (t % period)
        f[30:35, x:x + 5] = 255  # 5x5 px moving square
        seq.append(f)
    return seq


def bar_seq(period, n=60):
    seq = []
    for t in range(n):
        f = base(1).copy()
        x = int((t % period) / period * W)
        cols = [(x + k) % W for k in range(12)]
        f[:, cols] = 255
        seq.append(f)
    return seq


def pan_seq(n=60, step=4):
    """Camera pan over a wide random-block texture: every pixel changes, the picture keeps changing."""
    wide = np.kron(np.random.RandomState(7).randint(30, 225, size=(9, 60)).astype(np.uint8), np.ones((8, 8), np.uint8))
    return [wide[:, step * t: step * t + W] for t in range(n)]


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class FramesOnVideos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="s4frames-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_kind(self, name, seq):
        p = os.path.join(self.tmp, name + ".mp4")
        encode(seq, p)
        got = frames.read_gray_ffmpeg(p, 0, 60, 1)
        self.assertEqual(len(got), len(seq))
        self.assertEqual(got[0].shape, (36, 64))
        r = frames.analyze([got])
        print(f"\n[{name}] motion_mean={r['motion_mean']} kind={r['visual_kind']} loop_s={r['loop_s']} cuts/min={r['cuts_per_min']}")
        return r

    def test_still(self):
        r = self.run_kind("still", [base(1)] * 60)
        self.assertEqual((r["visual_kind"], r["static"], r["animated"]), ("still", 1, 0))
        self.assertEqual((r["loop_s"], r["cuts_per_min"], r["probes"]), ("", 0, 1))

    def test_subtle_loop(self):
        r = self.run_kind("subtle", square_seq())
        self.assertEqual((r["visual_kind"], r["static"], r["animated"]), ("subtle_loop", 0, 1))
        self.assertIn(r["loop_s"], (7, 8, 9))
        self.assertGreater(r["motion_mean"], 2 * frames.T_MOTION)  # margin over the threshold

    def test_slideshow(self):
        r = self.run_kind("slides", [base(1 + (t // 10) % 3) for t in range(60)])
        self.assertEqual((r["visual_kind"], r["static"], r["animated"]), ("slideshow", 0, 0))
        self.assertTrue(4.5 <= r["cuts_per_min"] <= 6.5, r["cuts_per_min"])

    def test_loop_30s(self):
        r = self.run_kind("bar30", bar_seq(30))
        self.assertEqual(r["animated"], 1)
        self.assertIn(r["loop_s"], (29, 30, 31))

    def test_full_motion(self):
        r = self.run_kind("pan", pan_seq())
        self.assertEqual((r["visual_kind"], r["static"], r["animated"]), ("full_motion", 0, 1))
        self.assertEqual(r["loop_s"], "")

    def test_loop_longer_than_window_is_blank(self):
        r = self.run_kind("bar70", bar_seq(70))
        self.assertEqual(r["loop_s"], "")  # ponytail ceiling: periods > 30 s are invisible in a 60 s probe


class FramesUnits(unittest.TestCase):
    def test_phash_identical_and_distinct(self):
        self.assertEqual(frames.hamming(frames.phash(base(1)[::2, ::2]), frames.phash(base(1)[::2, ::2])), 0)
        a, b = base(1)[::2, ::2], base(2)[::2, ::2]
        self.assertGreater(frames.hamming(frames.phash(a), frames.phash(b)), 20)

    def test_flat_frames_hash_equal_despite_noise(self):
        r = np.random.RandomState(0)
        flat = lambda: np.clip(128 + r.normal(0, 0.5, (36, 64)), 0, 255).astype(np.uint8)
        self.assertEqual(frames.phash(flat()), frames.phash(flat()))

    def test_all_cut_pairs_give_blank_motion(self):
        seq = [base(1 + t % 2)[::2, ::2] for t in range(6)]
        r = frames.analyze([seq])
        self.assertEqual(r["motion_mean"], "")
        self.assertEqual(r["visual_kind"], "slideshow")
        self.assertGreater(r["cuts_per_min"], 0)

    def test_short_or_empty_probes_do_not_crash(self):
        self.assertEqual(frames.analyze([[base(1)[::2, ::2]]])["probes"], 0)
        self.assertEqual(frames.analyze([])["visual_kind"], "")

    def test_png_to_gray(self):
        import io
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (320, 180), (200, 100, 50)).save(buf, "PNG")
        g = frames.gray_from_png(buf.getvalue())
        self.assertEqual(g.shape, (36, 64))
        self.assertTrue(abs(int(g[0, 0]) - round(0.299 * 200 + 0.587 * 100 + 0.114 * 50)) <= 1)


if __name__ == "__main__":
    unittest.main()
