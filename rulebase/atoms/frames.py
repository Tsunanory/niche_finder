"""Frame atoms (contract 02-contracts.md §4.4): motion, static / subtle loop / slideshow / full motion, loop length, cut rate.

Input = probes: lists of 64x36 grayscale frames sampled at 1 frame/s (S4 takes 3 probes x 60 s). Frames live in memory only.
Thresholds (calibration knobs, see the S4 report):
  T_MOTION  mean absolute gray difference (0-255) between consecutive frames inside one shot; UNCALIBRATED on real YouTube.
  CUT       phash Hamming distance >= 20 between consecutive frames = a cut (contract).
  STEADY_D  frames are "steady" (phash barely moves) when the median non-cut distance is <= 4 and <= 5 % of non-cut pairs
            exceed 2*STEADY_D (a 5x5 px change flips 4-6 bits because some DCT coefficients sit at the median).
"""
import io
import subprocess

import numpy as np
from PIL import Image

W, H = 64, 36
T_MOTION = 0.30
CUT, STEADY_D, STEADY_FRAC = 20, 4, 0.05

_N = 32
_COS = np.cos(np.pi * (2 * np.arange(_N)[None, :] + 1) * np.arange(_N)[:, None] / (2 * _N))  # DCT-II basis [k, n]


def gray_from_png(png):
    """PNG bytes -> (36, 64) uint8 grayscale, box-filtered."""
    return np.array(Image.open(io.BytesIO(png)).convert("L").resize((W, H), Image.BOX), dtype=np.uint8)


def phash(g):
    """64-bit DCT pHash of a gray frame (resized to 32x32). Flat frames (luma std < 1) hash to 0, not to noise."""
    if g.std() < 1.0:
        return 0
    im = np.asarray(Image.fromarray(g).resize((_N, _N), Image.BILINEAR), dtype=np.float64)
    d = (_COS @ im @ _COS.T)[:8, :8].ravel()
    bits = d > np.median(d[1:])
    return sum(1 << i for i, b in enumerate(bits) if b)


def hamming(a, b):
    return bin(a ^ b).count("1")


def loop_period(seq, t_motion=T_MOTION):
    """Smallest period P (seconds at 1 fps) after which frames repeat, else None.
    s(P) = mean abs diff between frames i and i+P. The first P >= 2 whose s(P) falls to <= max(0.15*M, 0.5*T), where M is the
    largest s at shorter lags (and M >= T), is the loop. A still has M ~ 0, so it never has a loop.
    ponytail: only periods <= len/2 (30 s for a 60 s probe) are visible; longer loops return None."""
    n = len(seq)
    if n < 8:
        return None
    a = np.stack(seq).astype(np.float32).reshape(n, -1)
    s = [float(np.abs(a[p:] - a[:-p]).mean()) for p in range(1, n // 2 + 1)]
    m = s[0]
    for p in range(2, n // 2 + 1):
        if m >= t_motion and s[p - 1] <= max(0.15 * m, 0.5 * t_motion):
            while p < n // 2 and s[p] < s[p - 1]:  # settle on the local minimum (a hard-cut loop is 1 s off at the first hit)
                p += 1
            return p
        m = max(m, s[p - 1])
    return None


def analyze(probes, t_motion=T_MOTION):
    """Probes -> the atoms_frames columns (without video_id, channel_id, fetched_at). Missing = ""."""
    probes = [p for p in probes if len(p) >= 2]
    if not probes:
        return {"probes": 0, "motion_mean": "", "static": "", "animated": "", "visual_kind": "", "loop_s": "",
                "cuts_per_min": "", "mascot_hint": ""}
    dist, mot, loops, cuts, pairs = [], [], [], 0, 0
    for p in probes:
        h = [phash(g) for g in p]
        for i in range(len(p) - 1):
            pairs += 1
            d = hamming(h[i], h[i + 1])
            if d >= CUT:
                cuts += 1  # frames across a cut are excluded from motion
                continue
            dist.append(d)
            mot.append(float(np.abs(p[i + 1].astype(np.int16) - p[i].astype(np.int16)).mean()))
        lp = loop_period(p, t_motion)
        if lp:
            loops.append(lp)
    motion = float(np.mean(mot)) if mot else None
    animated = motion is not None and motion >= t_motion
    steady = not dist or (float(np.median(dist)) <= STEADY_D and np.mean(np.array(dist) > 2 * STEADY_D) <= STEADY_FRAC)
    if animated:
        kind = "subtle_loop" if steady else "full_motion"
    elif cuts:
        kind = "slideshow"
    else:
        kind = "still"
    return {"probes": len(probes), "motion_mean": "" if motion is None else round(motion, 3),
            "static": int(kind == "still"), "animated": int(animated), "visual_kind": kind,
            "loop_s": int(round(float(np.median(loops)))) if loops else "",
            "cuts_per_min": round(cuts / pairs * 60, 2), "mascot_hint": ""}


def read_gray_ffmpeg(path, ss=0, t=60, fps=1):
    """Read a local video as 64x36 gray frames via ffmpeg (tests / offline use; the browser path uses gray_from_png)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(ss), "-t", str(t), "-i", str(path), "-vf",
                          f"fps={fps},scale={W}:{H}:flags=area", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (W * H)
    return [np.frombuffer(raw, np.uint8, W * H, i * W * H).reshape(H, W).copy() for i in range(n)]
