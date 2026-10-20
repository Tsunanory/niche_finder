"""Tests for thumbs.py. Synthetic images only - no real thumbnails, titles or ids.
Run: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_thumbs.py' -v
"""
import io
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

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


def row(vid, ch, pub, h):
    return {"video_id": vid, "channel_id": ch, "published": pub, "phash": h}


class TestPhashReuse(unittest.TestCase):
    def test_darker_reencoded_copy_is_near(self):
        im = pattern(1, 640, 360)
        dark = Image.open(io.BytesIO(jpeg(im.point(lambda v: int(v * 0.9)), q=70)))
        self.assertLessEqual(thumbs.hamming(thumbs.phash(im), thumbs.phash(dark)), 8)

    def test_unrelated_images_are_far(self):
        d = thumbs.hamming(thumbs.phash(pattern(1)), thumbs.phash(pattern(2)))
        self.assertGreater(d, 20)

    def test_letterboxed_copy_joins_original(self):
        orig = pattern(3, 480, 270)
        boxed = thumbs.crop16x9(letterbox(orig))
        self.assertLessEqual(thumbs.hamming(thumbs.phash(orig), thumbs.phash(boxed)), 8)

    def test_hash_shape(self):
        h = thumbs.phash(pattern(4))
        self.assertEqual(len(h), 16)
        int(h, 16)

    def test_groups_across_channels_and_singletons(self):
        a = "0f0f0f0f0f0f0f0f"
        a2 = "0f0f0f0f0f0f0f0e"          # distance 1
        a3 = "0f0f0f0f0f0f0f00"          # distance 4 from a
        b = "f0f0f0f0f0f0f0f0"           # far from a
        out = thumbs.reuse([
            row("v1", "c1", "2026-10-01T00:00:00Z", a),
            row("v2", "c2", "2026-10-02T00:00:00Z", a2),
            row("v3", "c3", "2026-10-03T00:00:00Z", b),
            row("v4", "c2", "2026-10-04T00:00:00Z", a3),
        ])
        self.assertEqual(out["v1"][0], "g1")
        self.assertEqual({out["v2"][0], out["v4"][0]}, {"g1"})
        self.assertEqual(out["v3"][0], "")

    def test_prev_dist_per_channel_by_publish_time(self):
        a, b = "0000000000000000", "00000000000000ff"   # distance 8
        out = thumbs.reuse([
            row("v9", "c1", "2026-10-05T00:00:00Z", b),   # published later, smaller sort key than v1? no: time decides
            row("v1", "c1", "2026-10-01T00:00:00Z", a),
            row("x1", "c2", "2026-10-01T00:00:00Z", b),
        ])
        self.assertEqual(out["v1"][1], "")
        self.assertEqual(out["v9"][1], 8)
        self.assertEqual(out["x1"][1], "")          # first of its channel, whatever other channels hold

    def test_rows_without_phash_are_skipped(self):
        out = thumbs.reuse([row("v1", "c1", "2026-10-01T00:00:00Z", ""),
                            row("v2", "c1", "2026-10-02T00:00:00Z", "0000000000000000")])
        self.assertNotIn("v1", out)
        self.assertEqual(out["v2"], ("", ""))

    def test_single_linkage_chains_into_one_group(self):
        a = 0
        b = (1 << 8) - 1                 # 8 bits from a
        c = (1 << 16) - 1                # 8 bits from b, 16 from a
        out = thumbs.reuse([row(v, "c" + v, "2026-10-01T00:00:00Z", "%016x" % x) for v, x in (("a", a), ("b", b), ("c", c))])
        self.assertEqual({out[v][0] for v in "abc"}, {"g1"})

    def test_group_numbering_biggest_first(self):
        rows = [row("a1", "c1", "2026-10-01T00:00:00Z", "%016x" % 0), row("a2", "c2", "2026-10-01T00:00:00Z", "%016x" % 1),
                row("b1", "c3", "2026-10-01T00:00:00Z", "%016x" % (0xffffffff << 20)),
                row("b2", "c4", "2026-10-01T00:00:00Z", "%016x" % ((0xffffffff << 20) | 1)),
                row("b3", "c5", "2026-10-01T00:00:00Z", "%016x" % ((0xffffffff << 20) | 3))]
        out = thumbs.reuse(rows)
        self.assertEqual(out["b1"][0], "g1")   # 3 members
        self.assertEqual(out["a1"][0], "g2")   # 2 members


def canvas(draw_fn, bg=(0, 0, 0), w=640, h=360):
    im = Image.new("RGB", (w, h), bg)
    draw_fn(ImageDraw.Draw(im), w, h)
    return im


def box_at(cx, w_frac=0.14):
    """White outlined box (lots of edges) centred at x = cx * width."""
    def f(d, w, h):
        half = int(w * w_frac / 2)
        d.rectangle((int(cx * w) - half, h // 4, int(cx * w) + half, 3 * h // 4), outline=(255, 255, 255), width=6)
    return f


@unittest.skipUnless(shutil.which("tesseract"), "tesseract not installed")
class TestText(unittest.TestCase):
    def test_big_text_is_found(self):
        def f(d, w, h):
            d.text((30, 120), "LOSE CONTROL", fill=(0, 0, 0), font=ImageFont.load_default(size=70))
        a = thumbs.text_atoms(canvas(f, bg=(255, 255, 255)))
        self.assertEqual(a["has_text"], 1)
        self.assertTrue(0.02 < a["text_share"] < 0.6, a)

    def test_plain_gradient_has_no_text(self):
        g = np.tile(np.linspace(0, 255, 640, dtype=np.uint8), (360, 1))
        a = thumbs.text_atoms(Image.fromarray(g).convert("RGB"))
        self.assertEqual((a["has_text"], a["text_share"]), (0, 0))


class TestLayout(unittest.TestCase):
    def test_centre_box(self):
        self.assertEqual(thumbs.layout(canvas(box_at(0.5))), "center")

    def test_left_third_box(self):
        self.assertEqual(thumbs.layout(canvas(box_at(1 / 6))), "thirds")

    def test_right_third_box(self):
        self.assertEqual(thumbs.layout(canvas(box_at(5 / 6))), "thirds")

    def test_two_boxes_split(self):
        def f(d, w, h):
            box_at(1 / 6)(d, w, h)
            box_at(5 / 6)(d, w, h)
        self.assertEqual(thumbs.layout(canvas(f)), "split")

    def test_detail_everywhere_is_full_bleed(self):
        rng = np.random.default_rng(0)
        im = Image.fromarray(rng.integers(0, 256, (360, 640, 3), dtype=np.uint8))
        self.assertEqual(thumbs.layout(im), "full-bleed")

    def test_flat_colour_has_no_layout(self):
        self.assertEqual(thumbs.layout(solid((10, 20, 30), 640, 360)), "")


META = {"video_id": "vid1", "channel_id": "ch1", "fetched_at": "2026-10-20T12:00:00Z"}


class TestRows(unittest.TestCase):
    def test_measure_maxres_row_has_every_column(self):
        r = thumbs.measure(jpeg(pattern(5, 1280, 720)), dict(META, url="https://i.ytimg.com/vi/vid1/maxresdefault.jpg"))
        self.assertEqual(list(r), thumbs.THUMB_COLS)
        self.assertEqual((r["thumb_res"], r["w"], r["h"]), ("maxres", 1280, 720))
        self.assertEqual(len(r["phash"]), 16)
        self.assertEqual(r["face_count"], "")
        self.assertEqual((r["reuse_group"], r["reuse_prev_dist"]), ("", ""))
        self.assertIn(r["layout"], ("center", "thirds", "full-bleed", "split"))

    def test_measure_hq_is_cropped_before_measuring(self):
        orig = pattern(6, 480, 270)
        a = thumbs.measure(jpeg(orig, 95), dict(META, url="https://i.ytimg.com/vi/vid1/maxresdefault.jpg"))
        b = thumbs.measure(jpeg(letterbox(orig), 95), dict(META, url="https://i.ytimg.com/vi/vid1/hqdefault.jpg"))
        self.assertEqual((b["thumb_res"], b["w"], b["h"]), ("hq", 480, 360))
        self.assertLessEqual(thumbs.hamming(a["phash"], b["phash"]), 8)
        for k in ("red_share", "warm_share", "sat_mean", "val_mean", "contrast"):
            self.assertAlmostEqual(a[k], b[k], delta=0.02, msg=k)

    def test_autoframes_identical_is_static(self):
        f = jpeg(letterbox(pattern(7, 480, 270)))
        r = thumbs.autoframe_row([f, f, f], META)
        self.assertEqual(list(r), thumbs.AUTO_COLS)
        self.assertEqual((r["d12"], r["d23"], r["d13"], r["static_proxy"]), (0, 0, 0, 1))

    def test_autoframes_one_changed_is_not_static(self):
        f, g = jpeg(letterbox(pattern(7, 480, 270))), jpeg(letterbox(pattern(8, 480, 270)))
        r = thumbs.autoframe_row([f, g, f], META)
        self.assertEqual(r["static_proxy"], 0)
        self.assertEqual(r["d13"], 0)
        self.assertGreater(r["d12"], 4)
        self.assertGreater(r["d23"], 4)

    def test_autoframes_missing_frame_is_blank_not_zero(self):
        f = jpeg(letterbox(pattern(7, 480, 270)))
        r = thumbs.autoframe_row([f, None, f], META)
        self.assertEqual((r["d12"], r["d23"], r["d13"], r["static_proxy"]), ("", "", "", ""))


class FakeCdn:
    """Local stand-in for i.ytimg.com. routes: path -> list of (status, body, headers) served in order (last one repeats)."""
    def __init__(self, routes):
        self.routes, self.hits = routes, {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.hits[self.path] = outer.hits.get(self.path, 0) + 1
                seq = outer.routes.get(self.path, [(404, b"", {})])
                st, body, hd = seq[min(outer.hits[self.path], len(seq)) - 1]
                self.send_response(st)
                for k, v in hd.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def total(self):
        return sum(self.hits.values())

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class FetcherCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        p = mock.patch.object(thumbs, "DATA_DIR", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def cdn(self, routes):
        c = FakeCdn(routes)
        self.addCleanup(c.close)
        return c, thumbs.Fetcher(host="127.0.0.1", port=c.port, tls=False, gap=0)


class TestFetcher(FetcherCase):
    def test_200_body(self):
        c, f = self.cdn({"/a": [(200, b"IMG", {})]})
        self.assertEqual(f.get("/a"), b"IMG")

    def test_404_is_none_and_not_a_stop(self):
        c, f = self.cdn({})
        self.assertIsNone(f.get("/missing"))
        self.assertFalse((self.tmp / "YT_STOP").exists())

    def test_retries_5xx_twice(self):
        c, f = self.cdn({"/a": [(500, b"", {}), (503, b"", {}), (200, b"OK", {})]})
        self.assertEqual(f.get("/a"), b"OK")
        self.assertEqual(c.hits["/a"], 3)

    def test_gives_up_after_three_5xx(self):
        c, f = self.cdn({"/a": [(500, b"", {})]})
        self.assertIsNone(f.get("/a"))
        self.assertEqual(c.hits["/a"], 3)
        self.assertFalse((self.tmp / "YT_STOP").exists())

    def test_429_writes_yt_stop_and_raises(self):
        c, f = self.cdn({"/a": [(429, b"", {})]})
        with self.assertRaises(thumbs.Stop):
            f.get("/a")
        line = (self.tmp / "YT_STOP").read_text()
        self.assertEqual(len(line.strip().splitlines()), 1)
        self.assertIn("S2", line)
        self.assertIn("429", line)
        self.assertIn("/a", line)

    def test_403_stops(self):
        c, f = self.cdn({"/a": [(403, b"", {})]})
        with self.assertRaises(thumbs.Stop):
            f.get("/a")
        self.assertTrue((self.tmp / "YT_STOP").exists())

    def test_existing_yt_stop_blocks_before_any_request(self):
        (self.tmp / "YT_STOP").write_text("lead 2026-10-20 x 429\n")
        c, f = self.cdn({"/a": [(200, b"IMG", {})]})
        with self.assertRaises(thumbs.Stop):
            f.get("/a")
        self.assertEqual(c.total(), 0)

    def test_redirect_to_sorry_page_stops(self):
        c, f = self.cdn({"/a": [(302, b"", {"Location": "https://www.google.com/sorry/index?continue=x"})]})
        with self.assertRaises(thumbs.Stop):
            f.get("/a")
        self.assertIn("302", (self.tmp / "YT_STOP").read_text())

    def test_rate_is_limited(self):
        c, f = self.cdn({"/a": [(200, b"x", {})]})
        f.gap = 0.2
        t0 = thumbs.time.monotonic()
        for _ in range(4):
            f.get("/a")
        self.assertGreaterEqual(thumbs.time.monotonic() - t0, 0.55)   # 3 gaps of 0.2 s


if __name__ == "__main__":
    unittest.main()
