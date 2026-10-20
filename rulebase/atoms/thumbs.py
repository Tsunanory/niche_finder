#!/usr/bin/env python3
"""S2 thumbnail atoms (contracts 4.2, 4.5): palette/red/warm/text/layout/pHash, cover reuse, 3-auto-frame static proxy.

Public CDN i.ytimg.com only, anonymous, <= 2 req/s, one connection. Stops on 403/429 (writes DATA_DIR/YT_STOP).

NETWORK MODES (`run`, `wayback`) REFUSE (exit 3) unless RULEBASE_REMOTE_COLLECTOR=1 is set AND the hostname is not a home-network
name (owner rule 2026-10-21: no YouTube access of any kind - incl. i.ytimg.com and Wayback lookups of YouTube URLs - from the Mac or
any device on the home network; collect only from a remote server in another network). Denied hosts: MacBookAir.lan, tsunanory,
Ivans-Mac-mini.local, bee, and any *.lan / *.local (case-insensitive). Offline modes (`rebuild`, `report`) are not guarded.
On the remote collector point RULEBASE_ROOT at the copy of the inputs (uploads-2026-10-15.jsonl, classification-272.csv) and RULEBASE_DATA at the output dir.
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py run --max 100      # resumable
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py rebuild            # re-measure cached images, no network
  uv run --with pillow --with numpy python rulebase/atoms/thumbs.py report
  python3 rulebase/atoms/thumbs.py wayback -- <video_id> [...]                         # Wayback CDX counts (ids may start with "-")
Tests: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_thumbs.py' -v
"""
import argparse
import csv
import http.client
import io
import json
import os
import socket
import statistics
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from PIL import Image

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"))
ROOT = Path(os.environ.get("RULEBASE_ROOT", "/Users/tsunanory/Desktop/niche_finder"))  # read-only inputs: analysis_inputs/, docs/niche-analysis-2026-10-16/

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


# Calibrated by eye on 15 real local thumbnails (docs/niche-evidence-2026-10-13, 8 TP / 0 FP / 2 FN vs 640px: 2 FP): 960 px wide, psm 12.
# Stylised/cursive titles are missed, so text_share is a LOWER bound and has_text = 0 does not prove "no text".
OCR_WIDTH, OCR_MIN_CONF, OCR_MIN_ALNUM, OCR_PSM = 960, 60.0, 2, "12"   # words under 2 letters/digits ("I", "|") are noise
FLAT_EDGE = 0.5                                          # mean gradient (grey levels/px) below this = no layout


def text_atoms(im):
    """has_text / text_share from tesseract word boxes (conf >= 60). Any tesseract problem -> blanks (never 0)."""
    im = im.convert("RGB")
    if im.width > OCR_WIDTH:
        im = im.resize((OCR_WIDTH, round(im.height * OCR_WIDTH / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    try:
        r = subprocess.run(["tesseract", "stdin", "stdout", "--psm", OCR_PSM, "tsv"], input=buf.getvalue(),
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


# Owner rule 2026-10-21 (structural, tested): network modes only on a remote collector.
DENY_HOSTS = {"macbookair.lan", "tsunanory", "ivans-mac-mini.local", "bee"}


def network_refusal(env=None, hostname=None):
    """None if network access is allowed, else the reason. Allowed = RULEBASE_REMOTE_COLLECTOR == "1" AND hostname not in DENY_HOSTS
    and not *.lan / *.local (case-insensitive)."""
    env = os.environ if env is None else env
    host = (socket.gethostname() if hostname is None else hostname).strip().lower().rstrip(".")
    if env.get("RULEBASE_REMOTE_COLLECTOR") != "1":
        return "RULEBASE_REMOTE_COLLECTOR=1 is not set"
    if host in DENY_HOSTS or host.endswith(".lan") or host.endswith(".local"):
        return "host %r is a home-network name" % host
    return None


def require_remote_collector():
    """Exit 3 with a clear message unless this process runs on a remote collector (see module docstring)."""
    why = network_refusal()
    if why:
        print("REFUSED (%s): network modes run only on a remote server in another network - owner rule 2026-10-21, no YouTube access "
              "from this Mac or any home-network device. On that server set RULEBASE_REMOTE_COLLECTOR=1." % why, file=sys.stderr)
        raise SystemExit(3)


UA = "niche-finder-rulebase/1.0 (public thumbnails, <=2 req/s)"


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Stop(Exception):
    """YT_STOP exists or was just written: nobody touches YouTube/i.ytimg.com until the lead deletes the file."""


class Fetcher:
    """One keep-alive connection, >= gap seconds between request starts (0.5 s = 2 req/s), 5xx retried 2x.
    403/429 (or a redirect to a sorry/consent page) writes DATA_DIR/YT_STOP and raises Stop. 404 and other 4xx -> None."""

    def __init__(self, host="i.ytimg.com", port=443, tls=True, gap=0.5):
        if host == "i.ytimg.com":
            require_remote_collector()   # structural backstop: the real CDN is never reachable from a home-network device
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


# ---------------------------------------------------------------- video list (contracts 2-3)
AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)
ACCEPT = ("SgEckAFV-os", "XB-vj_VnfEA", "sDx0K-z6bHA", "CJMEJRYAFik", "tV2PAYcjgBQ")  # brief: LOSE CONTROL x3, OBSESSION / DON'T STOP
# Contracts section 3, "Expected values": reproduced by the lead and two reviewers on 2026-10-20.
EXPECTED = {"uploads": 12026, "eligible": 10924, "window": 4066, "hits": 633, "channels_with_window": 263, "lanes": 61,
            "premiere_window": 435, "premiere_hits": 82, "target_window": 3636, "target_hits": 525,
            "replicable_window": 2022, "replicable_hits": 294, "allcat_window": 4103, "allcat_hits": 648}


def video_flags(u):
    """One upload dict (jsonl shape) -> age_days (float), eligible, window, hit, premiere, window_anycat. Contracts 3."""
    pub = datetime.fromisoformat(u["published"].replace("Z", "+00:00"))
    age = (AS_OF - pub).total_seconds() / 86400
    eligible = u["category"] == "10" and u["duration"] >= 1200
    inwin = 7 <= age <= 30
    return {"age_days": age, "eligible": int(eligible), "window": int(eligible and inwin),
            "hit": int(u["views"] >= 10000) if eligible and inwin else "",
            "premiere": int(u.get("live") is not None), "window_anycat": int(u["duration"] >= 1200 and inwin)}


def load_videos():
    """All uploads of the 272 classified channels with lane/target/origin + flags. Read-only on ROOT inputs."""
    cls = {r["channel_id"]: r for r in csv.DictReader(
        open(ROOT / "docs/niche-analysis-2026-10-16/data/classification-272.csv", encoding="utf-8"))}
    vids = []
    for line in open(ROOT / "analysis_inputs/uploads-2026-10-15.jsonl", encoding="utf-8"):
        d = json.loads(line)
        c = cls.get(d["channel_id"])
        if c is None:
            continue
        for u in d["uploads"]:
            v = {"video_id": u["id"], "channel_id": d["channel_id"], "published": u["published"], "url": u["thumb"], "views": u["views"],
                 "lane": c["decision_group"], "target": c["target_status"], "origin": c["content_origin_label"]}
            v.update(video_flags(u))
            vids.append(v)
    return vids, cls


def expected_check(vids, cls):
    """Print the section-3 expected values next to the computed ones. Returns True when all match."""
    w = [v for v in vids if v["window"]]
    got = {"uploads": len(vids), "eligible": sum(v["eligible"] for v in vids), "window": len(w),
           "hits": sum(v["hit"] for v in w), "channels_with_window": len({v["channel_id"] for v in w}),
           "lanes": len({c["decision_group"] for c in cls.values()}),
           "premiere_window": sum(v["premiere"] for v in w), "premiere_hits": sum(v["premiere"] and v["hit"] for v in w),
           "target_window": sum(v["target"] == "target" for v in w), "target_hits": sum(v["target"] == "target" and v["hit"] for v in w),
           "replicable_window": sum(v["target"] == "target" and v["origin"] == "ai_original" for v in w),
           "replicable_hits": sum(v["target"] == "target" and v["origin"] == "ai_original" and v["hit"] for v in w),
           "allcat_window": sum(v["window_anycat"] for v in vids),
           "allcat_hits": sum(v["window_anycat"] and v["views"] >= 10000 for v in vids)}
    ok = True
    for k, e in EXPECTED.items():
        print("  %-22s got %6s  expected %6s  %s" % (k, got[k], e, "ok" if got[k] == e else "MISMATCH"))
        ok &= got[k] == e
    return ok


def work_list(vids, accept=ACCEPT):
    """Tier 1 acceptance ids, 2 window, 3 other eligible, 4 the rest; each tier by video_id. Auto-frames only for tiers 1-2."""
    tier = lambda v: 1 if v["video_id"] in accept else 2 if v["window"] else 3 if v["eligible"] else 4
    return sorted(({**v, "tier": tier(v)} for v in vids), key=lambda v: (v["tier"], v["video_id"]))


# ---------------------------------------------------------------- state: CSVs, cache, history
HISTORY_COLS = ["video_id", "fetched_at", "phash"]


def read_csv(path):
    path = Path(path)
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv_atomic(path, cols, rows):
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def thumb_changes(history):
    """history rows in append order -> [{video_id, from, to, dist, fetched_at}] for every id whose phash differs from its previous one.
    dist > REUSE_DIST means a different picture; <= REUSE_DIST is re-encoding noise."""
    last, out = {}, []
    for h in history:
        prev = last.get(h["video_id"])
        if prev and prev != h["phash"]:
            out.append({"video_id": h["video_id"], "from": prev, "to": h["phash"], "dist": hamming(prev, h["phash"]),
                        "fetched_at": h["fetched_at"]})
        last[h["video_id"]] = h["phash"]
    return out


def _cache(vid, suffix=""):
    return DATA_DIR / "thumbs" / ("%s%s.jpg" % (vid, suffix))


def _get_image(fetcher, force, path, cache):
    """-> (bytes|None, fetched_at|None). Cache first unless force; no fetcher = cache only."""
    if cache.exists() and not force:
        return cache.read_bytes(), datetime.fromtimestamp(cache.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if fetcher is None:
        return None, None
    data = fetcher.get(path)
    if data is None:
        return None, utcnow()
    tmp = Path(str(cache) + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, cache)
    return data, utcnow()


def _measure_or_stub(data, meta):
    try:
        if data is None:
            raise OSError("no image")
        return measure(data, meta)
    except OSError:
        row = {k: "" for k in THUMB_COLS}
        row.update(video_id=meta["video_id"], channel_id=meta["channel_id"], fetched_at=meta["fetched_at"])
        return row


def run_pipeline(items, fetcher, max_n, mode="run", workers=3, checkpoint=250):
    """items: dicts video_id, channel_id, published, url, tier (already ordered). Resumable: state = the output CSVs.
    mode run = only what is missing; refetch = download again (history + change report); rebuild = re-measure the cache, no network.
    A 404 / undecodable image becomes a blank stub row (counted as a failure, not retried). 403/429 -> YT_STOP, stop, keep rows."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "thumbs").mkdir(exist_ok=True)
    trows = {r["video_id"]: r for r in read_csv(DATA_DIR / "atoms_thumb.csv")}
    arows = {r["video_id"]: r for r in read_csv(DATA_DIR / "atoms_autoframes.csv")}
    hist = read_csv(DATA_DIR / "thumb_history.csv")
    pub = {it["video_id"]: it["published"] for it in items}
    st = {"processed": 0, "stopped": False, "changed": 0}
    pending = []

    def drain():
        for fut, old in pending:
            row = fut.result()
            trows[row["video_id"]] = row
            if row["phash"] and mode != "rebuild":
                hist.append({"video_id": row["video_id"], "fetched_at": row["fetched_at"], "phash": row["phash"]})
                if old and old.get("phash") and hamming(old["phash"], row["phash"]) > REUSE_DIST:
                    st["changed"] += 1
        pending.clear()

    def finalize():
        drain()
        for vid, (g, d) in reuse([{**r, "published": pub.get(r["video_id"], "")} for r in trows.values()]).items():
            trows[vid]["reuse_group"], trows[vid]["reuse_prev_dist"] = g, d
        write_csv_atomic(DATA_DIR / "atoms_thumb.csv", THUMB_COLS, [trows[k] for k in sorted(trows)])
        write_csv_atomic(DATA_DIR / "atoms_autoframes.csv", AUTO_COLS, [arows[k] for k in sorted(arows)])
        write_csv_atomic(DATA_DIR / "thumb_history.csv", HISTORY_COLS, hist)

    force = mode == "refetch"
    pool = ThreadPoolExecutor(workers)
    try:
        for it in items:
            vid = it["video_id"]
            fetchable = urlparse(it["url"]).hostname == "i.ytimg.com"
            need_t = vid not in trows if mode == "run" else True
            need_a = it["tier"] <= 2 and (vid not in arows if mode == "run" else True)
            if mode == "rebuild":
                need_t = need_t and _cache(vid).exists()
                need_a = need_a and all(_cache(vid, "_hq%d" % n).exists() for n in (1, 2, 3))
            if not (need_t or need_a):
                continue
            if st["processed"] >= max_n:
                break
            st["processed"] += 1
            if need_t:
                data, when = _get_image(fetcher if fetchable else None, force, urlparse(it["url"]).path, _cache(vid))
                meta = {"video_id": vid, "channel_id": it["channel_id"], "fetched_at": when or utcnow(), "url": it["url"]}
                pending.append((pool.submit(_measure_or_stub, data, meta), trows.get(vid)))
            if need_a:
                frames = [_get_image(fetcher, force, "/vi/%s/hq%d.jpg" % (vid, n), _cache(vid, "_hq%d" % n))[0] for n in (1, 2, 3)]
                arows[vid] = autoframe_row(frames, {"video_id": vid, "channel_id": it["channel_id"], "fetched_at": utcnow()})
            if st["processed"] % checkpoint == 0:
                finalize()
                print("[%s] processed %d" % (utcnow(), st["processed"]), flush=True)
    except Stop as e:
        st["stopped"] = True
        print("STOP:", e, flush=True)
    finally:
        pool.shutdown(wait=True)
        finalize()
    return st


# ---------------------------------------------------------------- wayback + report
def parse_cdx(text):
    """Wayback CDX json -> (captures, max distinct digests under one original URL). Distinct digests = distinct image files seen."""
    try:
        rows = json.loads(text)
    except ValueError:
        return 0, 0
    if not isinstance(rows, list) or len(rows) < 2:
        return 0, 0
    oi, di = rows[0].index("original"), rows[0].index("digest")
    seen = {}
    for r in rows[1:]:
        seen.setdefault(r[oi], set()).add(r[di])
    return len(rows) - 1, max(len(v) for v in seen.values())


def cdx_url(vid, name):
    return "http://web.archive.org/cdx/search/cdx?url=i.ytimg.com/vi/%s/%s&output=json&filter=statuscode:200" % (vid, name)


def _cdx(url):
    """CDX json text, or None after one retry on 5xx / timeout. 429 is re-raised (caller stops)."""
    import urllib.error
    import urllib.request
    require_remote_collector()
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise
            if e.code < 500:
                return None
        except OSError:
            pass
        time.sleep(5)
    return None


def cmd_wayback(a):
    """Two exact-URL public archive.org CDX queries per id (maxresdefault.jpg, hqdefault.jpg), 1 s apart; counts only, nothing is
    downloaded. Exact URLs because the brief's /vi/<id>/* prefix query takes ~60 s and often returns 504. Not YouTube: YT_STOP does not apply."""
    import urllib.error
    require_remote_collector()
    n = c1 = c2 = err = 0
    for vid in a.ids:
        try:
            texts = []
            for name in ("maxresdefault.jpg", "hqdefault.jpg"):
                texts.append(_cdx(cdx_url(vid, name)))
                time.sleep(1.0)
        except urllib.error.HTTPError as e:
            print("%s HTTP %s - stopping" % (vid, e.code))
            return 2
        if all(t is None for t in texts):
            err += 1
            print("%s error (archive.org did not answer)" % vid, flush=True)
            continue
        parsed = [parse_cdx(t) for t in texts if t]
        caps, digs = sum(p[0] for p in parsed), max(p[1] for p in parsed)
        n, c1, c2 = n + 1, c1 + (caps > 0), c2 + (digs > 1)
        print("%s captures=%d distinct_images_max=%d" % (vid, caps, digs), flush=True)
    print("answered %d (errors %d) | with >=1 capture %d | with >=2 distinct images under one URL %d" % (n, err, c1, c2))
    return 0


def _med(x):
    return round(statistics.median(x), 4) if x else None


def hit_vs_nonhit(rows):
    """rows: dicts lane, hit (0/1), value (float), reuse_group -> {lane|"ALL": counts and medians}.
    *_indep collapses each reuse group to ONE observation (mean) per hit class: a shared-asset bundle is one observation."""
    def indep(sel):
        groups, singles = {}, []
        for r in sel:
            (groups.setdefault(r["reuse_group"], []) if r["reuse_group"] else singles).append(r["value"])
        return singles + [statistics.mean(v) for v in groups.values()]
    out = {}
    for lane in sorted({r["lane"] for r in rows}) + ["ALL"]:
        d = {}
        for name, h in (("hit", 1), ("non", 0)):
            sel = [r for r in rows if r["hit"] == h and (lane == "ALL" or r["lane"] == lane)]
            ind = indep(sel)
            d.update({"n_" + name: len(sel), "med_" + name: _med([r["value"] for r in sel]),
                      "n_%s_indep" % name: len(ind), "med_%s_indep" % name: _med(ind)})
        out[lane] = d
    return out


def share_by_lane(rows):
    """rows: dicts lane, value (0/1) -> {lane|"ALL": {n, share}}."""
    out = {}
    for lane in sorted({r["lane"] for r in rows}) + ["ALL"] * bool(rows):
        v = [r["value"] for r in rows if lane == "ALL" or r["lane"] == lane]
        out[lane] = {"n": len(v), "share": round(sum(v) / len(v), 4)}
    return out


def group_stats(rows):
    """rows with reuse_group, channel_id, phash -> groups biggest first: n, distinct channels, diameter (max pairwise Hamming;
    diameter > REUSE_DIST means single linkage chained covers that are not all the same picture)."""
    g = {}
    for r in rows:
        if r["reuse_group"]:
            g.setdefault(r["reuse_group"], []).append(r)
    out = []
    for name, m in g.items():
        diam = max((hamming(a["phash"], b["phash"]) for i, a in enumerate(m) for b in m[i + 1:]), default=0)
        out.append({"group": name, "n": len(m), "channels": len({r["channel_id"] for r in m}), "diameter": diam,
                    "video_ids": sorted(r["video_id"] for r in m)})
    return sorted(out, key=lambda x: (-x["n"], x["group"]))


def _fnum(x):
    return float(x) if x not in ("", None) else None


def _gate():
    """Load the video list and print the section-3 expected values; exit 1 (no request, no report) if any differs."""
    vids, cls = load_videos()
    print("contracts section 3 expected values:")
    if not expected_check(vids, cls):
        sys.exit("expected values differ - stopping before any request or report")
    return vids, cls


def cmd_report(a):
    vids, cls = _gate()
    by = {v["video_id"]: v for v in vids}
    trows = {r["video_id"]: r for r in read_csv(DATA_DIR / "atoms_thumb.csv")}
    arows = {r["video_id"]: r for r in read_csv(DATA_DIR / "atoms_autoframes.csv")}
    win = [v for v in vids if v["window"]]
    meas = {k: r for k, r in trows.items() if r["phash"]}
    print("# S2 numbers (generated by thumbs.py report; AS_OF 2026-10-15T13:30Z)\n")
    print("## Coverage")
    print("- window videos: %d | in atoms_thumb.csv %d (measured %d, blank stubs %d) | in atoms_autoframes.csv %d (static_proxy filled %d)" % (
        len(win), sum(v["video_id"] in trows for v in win), sum(v["video_id"] in meas for v in win),
        sum(v["video_id"] in trows and v["video_id"] not in meas for v in win), sum(v["video_id"] in arows for v in win),
        sum(v["video_id"] in arows and arows[v["video_id"]]["static_proxy"] != "" for v in win)))
    print("- all rows: thumb %d (measured %d, stubs %d) | autoframes %d (filled %d) | eligible measured %d of %d | all uploads measured %d of %d" % (
        len(trows), len(meas), len(trows) - len(meas), len(arows), sum(r["static_proxy"] != "" for r in arows.values()),
        sum(v["eligible"] and v["video_id"] in meas for v in vids), sum(v["eligible"] for v in vids), len(meas), len(vids)))
    print("- acceptance ids present:", {i: (i in trows, i in arows) for i in ACCEPT})
    print("- thumbnail res:", dict(Counter(r["thumb_res"] for r in meas.values())))

    print("\n## Acceptance check (same-cover evidence)")
    lose = [i for i in ACCEPT[:3] if i in meas]
    if len(lose) == 3:
        print("- LOSE CONTROL x3: pairwise Hamming %s | reuse_group %s" % (
            [hamming(meas[x]["phash"], meas[y]["phash"]) for i, x in enumerate(lose) for y in lose[i + 1:]], [meas[i]["reuse_group"] for i in lose]))
    if all(i in meas for i in ACCEPT[3:]):
        d = hamming(meas[ACCEPT[3]]["phash"], meas[ACCEPT[4]]["phash"])
        print("- OBSESSION / DON'T STOP (same base photo, different captions): Hamming %d -> %s at <= %d | reuse_group %s / %s" % (
            d, "groups" if d <= REUSE_DIST else "does NOT group", REUSE_DIST, meas[ACCEPT[3]]["reuse_group"] or "-", meas[ACCEPT[4]]["reuse_group"] or "-"))

    print("\n## Reuse")
    gs = group_stats(list(meas.values()))
    inside = [r for r in meas.values() if r["reuse_prev_dist"] != "" and int(r["reuse_prev_dist"]) <= REUSE_DIST]
    cross = [r for r in meas.values() if r["reuse_group"] and len({m["channel_id"] for m in meas.values() if m["reuse_group"] == r["reuse_group"]}) > 1]
    print("- measured %d | in a reuse group %d (%d groups) | same-channel repeat of previous cover (reuse_prev_dist <= 8) %d | in a group spanning >= 2 channels %d" % (
        len(meas), sum(g["n"] for g in gs), len(gs), len(inside), len(cross)))
    print("- 5 largest groups (diameter = max pairwise Hamming inside; > 8 means the group chains covers):")
    for g in gs[:5]:
        chans = sorted({cls[by[v]["channel_id"]]["title"] for v in g["video_ids"] if v in by})
        lanes = sorted({by[v]["lane"] for v in g["video_ids"] if v in by})
        print("  - %s: n=%d videos, %d channels, diameter %d, lanes %s, channels %s | sample ids %s" % (
            g["group"], g["n"], g["channels"], g["diameter"], lanes, chans[:6], g["video_ids"][:3]))

    def rep(title, sel):
        print("\n## %s - red_share median, hit vs non-hit, window videos (views-based proxy for CTR; CTR itself is creator-only)" % title)
        rows = [{"lane": v["lane"], "hit": v["hit"], "value": _fnum(meas[v["video_id"]]["red_share"]), "reuse_group": meas[v["video_id"]]["reuse_group"]}
                for v in win if sel(v) and v["video_id"] in meas]
        print("| lane | n hit | med hit | n non | med non | n hit indep | med hit indep | n non indep | med non indep |\n|---|---|---|---|---|---|---|---|---|")
        for lane, d in hit_vs_nonhit(rows).items():
            thin = " (thin: n<10)" if min(d["n_hit"], d["n_non"]) < 10 else ""
            print("| %s%s | %d | %s | %d | %s | %d | %s | %d | %s |" % (lane, thin, d["n_hit"], d["med_hit"], d["n_non"], d["med_non"],
                  d["n_hit_indep"], d["med_hit_indep"], d["n_non_indep"], d["med_non_indep"]))
    rep("Replicable (target + ai_original)", lambda v: v["target"] == "target" and v["origin"] == "ai_original")
    rep("All 272 channels", lambda v: True)

    print("\n## static_proxy = 1 share per lane, window videos with the three auto-frames (PROXY: 3 frames; blind to loops and small motion)")
    rows = [{"lane": v["lane"], "value": int(arows[v["video_id"]]["static_proxy"])} for v in win
            if v["video_id"] in arows and arows[v["video_id"]]["static_proxy"] != ""]
    print("| lane | n | static_proxy=1 share |\n|---|---|---|")
    for lane, d in share_by_lane(rows).items():
        print("| %s | %d | %s |" % (lane, d["n"], d["share"]))
    ht = [meas[v["video_id"]] for v in win if v["video_id"] in meas]
    filled = [r for r in ht if r["has_text"] != ""]
    print("\n## Other atoms, window videos (n=%d measured): has_text share %s (of %d with OCR result) | layout %s" % (
        len(ht), round(sum(r["has_text"] == "1" for r in filled) / len(filled), 4) if filled else None, len(filled),
        dict(Counter(r["layout"] for r in ht))))
    return 0


def cmd_run(a):
    mode = "rebuild" if a.cmd == "rebuild" else "refetch" if a.refetch else "run"
    if mode != "rebuild":
        require_remote_collector()
    vids, cls = _gate()
    st = run_pipeline(work_list(vids), None if mode == "rebuild" else Fetcher(), a.max, mode=mode)
    print("done:", st, "| thumbnail changes seen in history:", len(thumb_changes(read_csv(DATA_DIR / "thumb_history.csv"))))
    return 2 if st["stopped"] else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="NETWORK (remote collector only, exit 3 otherwise): fetch + measure what is missing (resumable); stops on YT_STOP / 403 / 429")
    r.add_argument("--max", type=int, required=True, help="process at most N videos in this call")
    r.add_argument("--refetch", action="store_true", help="download again even if cached/measured (history shows changes)")
    b = sub.add_parser("rebuild", help="re-measure every cached image, no network")
    b.add_argument("--max", type=int, default=10**9)
    sub.add_parser("report", help="print counts, acceptance check, reuse groups, red_share hits vs non-hits, static proxy per lane")
    w = sub.add_parser("wayback", help="NETWORK (remote collector only, exit 3 otherwise): Wayback CDX capture counts for video ids (public archive.org API, 1 req/s)")
    w.add_argument("ids", nargs="+")
    a = ap.parse_args(argv)
    return {"run": cmd_run, "rebuild": cmd_run, "report": cmd_report, "wayback": cmd_wayback}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
