#!/usr/bin/env python3
"""S2 thumbnail atoms (contracts 4.2, 4.5): palette/red/warm/text/layout/pHash, cover reuse, 3-auto-frame static proxy.

Public CDN i.ytimg.com only, anonymous, <= 2 req/s, one connection. Stops on 403/429 (writes DATA_DIR/YT_STOP).
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py run --max 100      # resumable
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py rebuild            # re-measure cached images, no network
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py report
  python3 rulebase/atoms/thumbs.py wayback <video_id> [...]                            # Wayback CDX, no Pillow needed at call time
Tests: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_thumbs.py' -v
"""
import os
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
