#!/usr/bin/env python3
"""S2 thumbnail atoms (contracts 4.2, 4.5): palette/red/warm/text/layout/pHash, cover reuse, 3-auto-frame static proxy.

Public CDN i.ytimg.com only, anonymous, <= 2 req/s, one connection. Stops on 403/429 (writes DATA_DIR/YT_STOP).
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py run --max 100      # resumable
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py rebuild            # re-measure cached images, no network
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py report
  python3 rulebase/atoms/thumbs.py wayback <video_id> [...]                            # Wayback CDX, no Pillow needed at call time
Tests: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_thumbs.py' -v
"""
import http.client
import io
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Desktop/niche_finder/analysis_inputs/rulebase"))
ROOT = Path("/Users/tsunanory/Desktop/niche_finder")

# Frozen measurement constants (see S2-plan.md "Measurement definitions").
MEASURE_MAX = (320, 180)  # measurements run on the 16:9 area shrunk to at most this
RED_HUE = (345.0, 15.0)   # degrees, wraps through 0
WARM_HUE = (345.0, 60.0)
MIN_SAT, MIN_VAL = 0.35, 0.25


def crop16x9(im):
    """4:3 images (hqdefault, auto-frames: 480x360 with 45 px bars) -> central 16:9; 16:9 and wider pass unchanged."""
    w, h = im.size
    want = w * 9 // 16
    if h * 16 <= w * 9 or want >= h:
        return im
    top = (h - want) // 2
    return im.crop((0, top, w, top + want))


def _small(im):
    im = im.convert("RGB")
    w, h = im.size
    f = min(MEASURE_MAX[0] / w, MEASURE_MAX[1] / h, 1.0)
    return im if f == 1.0 else im.resize((max(1, round(w * f)), max(1, round(h * f))), Image.BOX)


def _hsv(a):
    """a: float array (..,3) in 0..1 -> hue degrees, saturation, value."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    d = mx - mn
    safe = np.where(d > 0, d, 1.0)
    s = np.where(mx > 0, d / np.where(mx > 0, mx, 1.0), 0.0)
    h = np.where(mx == r, ((g - b) / safe) % 6, np.where(mx == g, (b - r) / safe + 2, (r - g) / safe + 4))
    return np.where(d > 0, h * 60.0, 0.0), s, mx


def _in_hue(h, lo, hi):  # arc from lo going up through 360/0 to hi
    return (h >= lo) | (h <= hi)


def colour_atoms(im):
    """palette, red_share, warm_share, sat_mean, val_mean, contrast on the (already 16:9) image."""
    sm = _small(im)
    a = np.asarray(sm, dtype=np.float64) / 255.0
    h, s, v = _hsv(a)
    ok = (s >= MIN_SAT) & (v >= MIN_VAL)
    luma = a @ np.array([0.299, 0.587, 0.114])
    q = sm.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    top = sorted(q.getcolors(), reverse=True)[:5]
    palette = ";".join("#%02x%02x%02x" % tuple(pal[i * 3:i * 3 + 3]) for _, i in top)
    return {
        "palette": palette,
        "red_share": round(float((ok & _in_hue(h, *RED_HUE)).mean()), 4),
        "warm_share": round(float((ok & _in_hue(h, *WARM_HUE)).mean()), 4),
        "sat_mean": round(float(s.mean()), 4),
        "val_mean": round(float(v.mean()), 4),
        "contrast": round(float(luma.std()), 4),
    }


REUSE_DIST = 8   # Hamming <= this = "same picture" (contracts 4.2)
_DCT = np.cos(np.pi * (np.arange(32)[None, :] * 2 + 1) * np.arange(32)[:, None] / 64)
_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def phash(im):
    """64-bit DCT pHash of the (already 16:9) image: 32x32 grey, 2-D DCT, 8x8 low block vs its median -> 16 hex chars."""
    g = np.asarray(im.convert("L").resize((32, 32), Image.LANCZOS), dtype=np.float64)
    low = (_DCT @ g @ _DCT.T)[:8, :8]
    bits = (low > np.median(low)).ravel()
    return "%016x" % int("".join("1" if b else "0" for b in bits), 2)


def hamming(a, b):
    return (int(a, 16) ^ int(b, 16)).bit_count()


def reuse(rows):
    """rows: dicts with video_id, channel_id, published, phash. -> {video_id: (reuse_group, reuse_prev_dist)}.
    Groups = single-linkage union-find at Hamming <= REUSE_DIST over ALL rows (across channels); can chain, the report checks.
    # ponytail: O(N^2) numpy xor, fine to ~30k hashes; switch to LSH buckets beyond that."""
    rows = [r for r in rows if r.get("phash")]
    n = len(rows)
    h = np.array([int(r["phash"], 16) for r in rows], dtype=np.uint64)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(n - 1):
        d = _POP[(h[i + 1:] ^ h[i]).view(np.uint8)].reshape(-1, 8).sum(axis=1)
        for j in np.nonzero(d <= REUSE_DIST)[0]:
            parent[find(i)] = find(i + 1 + int(j))
    comps = {}
    for i in range(n):
        comps.setdefault(find(i), []).append(rows[i]["video_id"])
    big = sorted((c for c in comps.values() if len(c) > 1), key=lambda c: (-len(c), min(c)))
    group = {v: "g%d" % (k + 1) for k, c in enumerate(big) for v in c}
    out, last = {}, {}
    for r in sorted(rows, key=lambda r: (r["published"], r["video_id"])):
        prev = last.get(r["channel_id"])
        out[r["video_id"]] = (group.get(r["video_id"], ""), hamming(prev, r["phash"]) if prev else "")
        last[r["channel_id"]] = r["phash"]
    return out


OCR_WIDTH, OCR_MIN_CONF, OCR_MIN_ALNUM = 640, 60.0, 2   # words under 2 letters/digits ("I", "|") are OCR noise on photos
FLAT_EDGE = 0.5                                          # mean gradient (grey levels/px) below this = no layout


def text_atoms(im):
    """has_text / text_share from tesseract word boxes (conf >= 60). Any tesseract problem -> blanks (never 0)."""
    im = im.convert("RGB")
    if im.width > OCR_WIDTH:
        im = im.resize((OCR_WIDTH, round(im.height * OCR_WIDTH / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    try:
        r = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11", "tsv"], input=buf.getvalue(),
                           capture_output=True, timeout=30, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    except (OSError, subprocess.TimeoutExpired):
        return {"has_text": "", "text_share": ""}
    if r.returncode:
        return {"has_text": "", "text_share": ""}
    area, words = 0, 0
    for line in r.stdout.decode("utf-8", "replace").splitlines()[1:]:
        f = line.split("\t")
        if len(f) < 12 or f[0] != "5":
            continue
        try:
            conf, w, h = float(f[10]), int(f[8]), int(f[9])
        except ValueError:
            continue
        if conf >= OCR_MIN_CONF and sum(c.isalnum() for c in f[11]) >= OCR_MIN_ALNUM:
            words += 1
            area += w * h
    return {"has_text": int(words > 0), "text_share": round(min(1.0, area / (im.width * im.height)), 4)}


def layout(im):
    """center | thirds | full-bleed | split from where gradient (edge) mass sits across vertical thirds L/C/R of the frame.
    split: L>=.33, R>=.33, C<=.25 (two blobs, empty middle); center: C>=.45; thirds: max(L,R)>=.45; else full-bleed.
    Flat image (mean gradient < FLAT_EDGE) -> "". Heuristic thresholds, labelled as such in the report."""
    g = np.asarray(im.convert("L").resize((160, 90), Image.BOX), dtype=np.float64)
    gy, gx = np.gradient(g)
    mag = np.hypot(gx, gy)
    if mag.mean() < FLAT_EDGE:
        return ""
    col = mag.sum(axis=0)
    lo, hi = len(col) // 3, 2 * len(col) // 3
    L, C, R = (col[:lo].sum() / col.sum(), col[lo:hi].sum() / col.sum(), col[hi:].sum() / col.sum())
    if L >= 0.33 and R >= 0.33 and C <= 0.25:
        return "split"
    if C >= 0.45:
        return "center"
    if max(L, R) >= 0.45:
        return "thirds"
    return "full-bleed"


THUMB_COLS = ("video_id,channel_id,fetched_at,thumb_res,w,h,phash,palette,red_share,warm_share,sat_mean,val_mean,"
              "contrast,has_text,text_share,face_count,layout,reuse_group,reuse_prev_dist").split(",")
AUTO_COLS = "video_id,channel_id,fetched_at,d12,d23,d13,static_proxy".split(",")
STATIC_DIST = 4   # all three auto-frame distances <= this -> static_proxy = 1 (contracts 4.5)


def measure(data, meta):
    """JPEG bytes -> one atoms_thumb row (reuse_* filled later by reuse()). meta: video_id, channel_id, fetched_at, url.
    Raises OSError on undecodable bytes (the caller records a stub row)."""
    raw = Image.open(io.BytesIO(data))
    raw.load()
    im = crop16x9(raw.convert("RGB"))
    row = {"video_id": meta["video_id"], "channel_id": meta["channel_id"], "fetched_at": meta["fetched_at"],
           "thumb_res": "maxres" if "maxresdefault" in meta["url"] else "hq", "w": raw.width, "h": raw.height,
           "phash": phash(im)}
    row.update(colour_atoms(im))
    row.update(text_atoms(im))
    row.update({"face_count": "", "layout": layout(im), "reuse_group": "", "reuse_prev_dist": ""})
    return {k: row[k] for k in THUMB_COLS}


def autoframe_row(frames, meta):
    """frames: [hq1, hq2, hq3] JPEG bytes (None = missing/undecodable) -> atoms_autoframes row. PROXY: three frames only."""
    row = {"video_id": meta["video_id"], "channel_id": meta["channel_id"], "fetched_at": meta["fetched_at"],
           "d12": "", "d23": "", "d13": "", "static_proxy": ""}
    try:
        hs = [phash(crop16x9(Image.open(io.BytesIO(f)).convert("RGB"))) for f in frames]
    except (OSError, TypeError):
        return row
    row.update(d12=hamming(hs[0], hs[1]), d23=hamming(hs[1], hs[2]), d13=hamming(hs[0], hs[2]))
    row["static_proxy"] = int(max(row["d12"], row["d23"], row["d13"]) <= STATIC_DIST)
    return row


UA = "niche-finder-rulebase/1.0 (public thumbnails, <=2 req/s)"


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Stop(Exception):
    """YT_STOP exists or was just written: nobody touches YouTube/i.ytimg.com until the lead deletes the file."""


class Fetcher:
    """One keep-alive connection, >= gap seconds between request starts (0.5 s = 2 req/s), 5xx retried 2x.
    403/429 (or a redirect to a sorry/consent page) writes DATA_DIR/YT_STOP and raises Stop. 404 and other 4xx -> None."""

    def __init__(self, host="i.ytimg.com", port=443, tls=True, gap=0.5):
        self.host, self.port, self.tls, self.gap = host, port, tls, gap
        self.conn, self.last = None, 0.0

    def _stop(self, path, status):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        url = "%s://%s%s" % ("https" if self.tls else "http", self.host, path)
        (DATA_DIR / "YT_STOP").write_text("S2 %s %s %s\n" % (utcnow(), url, status))
        raise Stop("%s -> %s; wrote %s" % (url, status, DATA_DIR / "YT_STOP"))

    def get(self, path):
        for _ in range(3):
            if (DATA_DIR / "YT_STOP").exists():
                raise Stop("YT_STOP present")
            wait = self.gap - (time.monotonic() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                if self.conn is None:
                    cls = http.client.HTTPSConnection if self.tls else http.client.HTTPConnection
                    self.conn = cls(self.host, self.port, timeout=20)
                self.conn.request("GET", path, headers={"User-Agent": UA})
                r = self.conn.getresponse()
                body = r.read()
            except (OSError, http.client.HTTPException):
                self.conn = None
                time.sleep(self.gap * 4)
                continue
            if r.status == 200:
                return body
            if r.status in (403, 429):
                self._stop(path, r.status)
            if 300 <= r.status < 400:
                loc = r.getheader("Location", "")
                if "sorry" in loc or "consent" in loc:
                    self._stop(path, r.status)
                return None
            if r.status >= 500:
                time.sleep(self.gap * 4)
                continue
            return None
        return None
