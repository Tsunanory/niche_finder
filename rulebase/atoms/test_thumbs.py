"""Tests for thumbs.py. Synthetic images only - no real thumbnails, titles or ids.
Run: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_thumbs.py' -v
"""
import io
import shutil
import unittest

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import thumbs


def solid(rgb, w=320, h=180):
    return Image.new("RGB", (w, h), rgb)


def halves(left, right, w=320, h=180):
    im = solid(left, w, h)
    im.paste(right, (w // 2, 0, w, h))
    return im


def pattern(seed, w=320, h=180):
    """Seeded blurred noise: a stand-in for a photo."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 256, (9, 16, 3), dtype=np.uint8)
    return Image.fromarray(small).resize((w, h), Image.BICUBIC)


def letterbox(im, w=480, h=360):
    """16:9 picture centred on black bars, like an hqdefault (480x360)."""
    bg = Image.new("RGB", (w, h), (0, 0, 0))
    inner = im.resize((w, w * 9 // 16))
    bg.paste(inner, (0, (h - inner.height) // 2))
    return bg


def jpeg(im, q=90):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=q)
    return b.getvalue()


class TestColour(unittest.TestCase):
    def test_red_square(self):
        a = thumbs.colour_atoms(solid((255, 0, 0)))
        self.assertGreater(a["red_share"], 0.99)
        self.assertGreater(a["warm_share"], 0.99)

    def test_half_red_half_blue(self):
        a = thumbs.colour_atoms(halves((255, 0, 0), (0, 0, 255)))
        self.assertAlmostEqual(a["red_share"], 0.5, delta=0.02)

    def test_grey_is_not_red(self):
        a = thumbs.colour_atoms(solid((128, 128, 128)))
        self.assertEqual(a["red_share"], 0)
        self.assertEqual(a["warm_share"], 0)
        self.assertEqual(a["sat_mean"], 0)
        self.assertAlmostEqual(a["val_mean"], 128 / 255, places=2)

    def test_orange_is_warm_not_red(self):
        a = thumbs.colour_atoms(solid((255, 140, 0)))
        self.assertGreater(a["warm_share"], 0.99)
        self.assertEqual(a["red_share"], 0)

    def test_green_is_neither(self):
        a = thumbs.colour_atoms(solid((0, 255, 0)))
        self.assertEqual(a["warm_share"], 0)

    def test_dark_red_below_value_floor(self):
        self.assertEqual(thumbs.colour_atoms(solid((50, 0, 0)))["red_share"], 0)  # V = 0.196 < 0.25

    def test_contrast(self):
        self.assertEqual(thumbs.colour_atoms(solid((90, 90, 90)))["contrast"], 0)
        bw = thumbs.colour_atoms(halves((0, 0, 0), (255, 255, 255)))["contrast"]
        self.assertAlmostEqual(bw, 0.5, delta=0.02)

    def test_palette(self):
        p = thumbs.colour_atoms(halves((255, 0, 0), (0, 0, 255)))["palette"].split(";")
        self.assertLessEqual(len(p), 5)
        self.assertTrue(all(len(c) == 7 and c[0] == "#" for c in p))
        r, b = int(p[0][1:3], 16), int(p[0][5:7], 16)
        self.assertTrue(r > 200 or b > 200)  # top colour is one of the two halves

    def test_letterbox_crops_and_measures_like_original(self):
        orig = pattern(1, 480, 270)
        boxed = letterbox(orig)
        self.assertEqual(thumbs.crop16x9(boxed).size, (480, 270))
        self.assertEqual(thumbs.crop16x9(orig).size, (480, 270))
        a, b = thumbs.colour_atoms(orig), thumbs.colour_atoms(thumbs.crop16x9(boxed))
        for k in ("red_share", "warm_share", "sat_mean", "val_mean", "contrast"):
            self.assertAlmostEqual(a[k], b[k], delta=0.01, msg=k)


if __name__ == "__main__":
    unittest.main()
