"""Audio atoms (contract 02-contracts.md §4.4): BPM (+octave flag), key, vocals, tags, lyric theme, rhyme, words/min.

Acoustics + CLAP tags: `uv run rulebase/atoms/analyze_rb.py <clips> --no-lyrics --json r.json` as a subprocess (analyze.py needs
Python < 3.14; this module never imports it). Lyrics: the whisper CLI is run here and only derived features are kept; the
transcript text is never returned, printed, logged or saved (lyric_features is the only function that sees it).
"""
import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

AUDIO_COLS = ["video_id", "channel_id", "fetched_at", "clip_at_s", "clip_reason", "bpm", "bpm_octave_flag", "key", "key_conf",
              "vocals", "genre_tags", "mood_tags", "instrument_tags", "lyrics_lang", "lyrics_theme", "rhyme_scheme",
              "words_per_min"]

# Genre windows for folding a beat tracker's x2 / x0.5 error. Keyed by the TOP CLAP genre label (a classifier output).
_RNB = {"R&B", "dark R&B", "neo-soul", "trap soul", "soul", "bedroom R&B", "sensual R&B", "alternative R&B", "contemporary R&B"}
_LOFI = {"lo-fi hip hop", "chillhop", "lo-fi beats"}
_JAZZ = {"jazz", "smooth jazz", "blues", "cozy jazz", "night jazz", "coffee shop jazz", "jazz piano"}
WINDOWS = [(_RNB, (60, 95)), (_LOFI, (70, 90)), (_JAZZ, (55, 110))]


def fold_bpm(bpm, genre):
    """-> (bpm, octave_flag). Halve/double only when the result lands in the genre window; else raw, flag 0."""
    for labels, (lo, hi) in WINDOWS:
        if genre in labels:
            if lo <= bpm <= hi:
                break
            for c in (bpm / 2, bpm * 2):
                if lo <= c <= hi:
                    return round(c, 1), 1
            break
    return round(float(bpm), 1), 0


THEMES = {  # vocabulary order = tie-break order; word sets are disjoint; English only
    "love": "love loving loved lover lovers darling baby sweetheart forever kiss kisses heart hearts honey".split(),
    "heartbreak": "broken broke tears tear goodbye hurt hurts pain cry crying cried ex betrayed regret sorry".split(),
    "longing": "miss missing wish wishing waiting wait yearning longing lonely far distance apart".split(),
    "desire": "want need touch body bed skin lips closer burning craving hold desire".split(),
    "night": "night midnight moon moonlight stars dark neon sleep dream dreams".split(),
    "nostalgia": "remember memories memory yesterday childhood young old photograph".split(),
    "faith": "god lord heaven pray prayer angel angels grace faith believe church spirit amen".split(),
    "nature": "sky ocean sea river rain wind sun sunshine flowers trees mountains forest snow leaves garden birds".split(),
    "travel": "road highway driving drive car train miles city airport journey travel flying plane wheels street".split(),
    "party": "party dance dancing club drink drinks drinking shots friends loud floor".split(),
    "self_worth": "myself worth strong enough proud queen king free rise deserve confidence healing grow growing".split(),
}
_WORD_THEME = {w: t for t, ws in THEMES.items() for w in ws}
MIN_THEME_HITS = 2  # ponytail: keyword counting, not a classifier; 1 stray word does not make a theme


def lyrics_theme(words):
    c = Counter(_WORD_THEME[w] for w in words if w in _WORD_THEME)
    best = max(c.values(), default=0)
    if best < MIN_THEME_HITS:
        return "none"
    return next(t for t in THEMES if c.get(t) == best)


def _end(line):
    """Orthographic rhyme key of a line: last vowel group + trailing consonants, silent final e dropped.
    ponytail: spelling is not sound (you/true, me/free miss); upgrade = `pronouncing` via `uv run --with pronouncing`."""
    ws = re.findall(r"[a-z]+", line.lower())
    if not ws:
        return None
    w = re.sub(r"(?<=[^aeiouy])e$", "", ws[-1]) if len(ws[-1]) > 2 else ws[-1]
    m = re.search(r"[aeiouy]+[^aeiouy]*$", w)
    return m.group(0) if m else w


def _block(c):
    if c[0] == c[1] and c[2] == c[3]:
        return "AABB"
    if c[0] == c[2] and c[1] == c[3]:
        return "ABAB"
    if c[1] == c[3]:
        return "ABCB"
    return "free"


def rhyme_scheme(lines):
    """Majority pattern over consecutive 4-line blocks (>= 50 % of blocks), else free; < 4 lines -> ''."""
    ends = [e for e in map(_end, lines) if e]
    blocks = [ends[i:i + 4] for i in range(0, len(ends) - 3, 4)]
    if not blocks:
        return ""
    top, n = Counter(map(_block, blocks)).most_common(1)[0]
    return top if n * 2 >= len(blocks) else "free"


def lyric_features(segments, lang, clip_s):
    """Whisper segments -> derived lyric features. vocals = >= 8 words after dropping no_speech_prob >= 0.6 segments.
    Instrumental clip -> lang/theme/rhyme/wpm are "" (not applicable); vocal clip without theme words -> theme "none"."""
    lines = [s["text"].strip() for s in segments if s.get("no_speech_prob", 1) < 0.6 and s.get("text", "").strip()]
    words = re.findall(r"[^\W\d_]+", " ".join(lines).lower())
    if len(words) < 8:
        return {"vocals": 0, "lyrics_lang": "", "lyrics_theme": "", "rhyme_scheme": "", "words_per_min": ""}
    return {"vocals": 1, "lyrics_lang": lang or "", "lyrics_theme": lyrics_theme(words), "rhyme_scheme": rhyme_scheme(lines),
            "words_per_min": round(len(words) / (clip_s / 60), 1)}


def clip_row(ident, ac, lyr):
    """One atoms_audio row. ident = video_id, channel_id, fetched_at, clip_at_s, clip_reason; ac may be None (analysis failed)."""
    ac = ac or {}
    genre = (ac.get("genre") or [None])[0]
    bpm, flag = fold_bpm(ac["bpm"], genre) if ac.get("bpm") else ("", "")
    conf = ac.get("key_confidence", "")
    key = ac.get("key", "") if conf != "" and conf >= 0.5 else ""
    return {**{k: ident[k] for k in AUDIO_COLS[:5]}, "bpm": bpm, "bpm_octave_flag": flag, "key": key, "key_conf": conf,
            "vocals": lyr["vocals"], "genre_tags": ";".join(ac.get("genre") or []), "mood_tags": ";".join(ac.get("mood") or []),
            "instrument_tags": ";".join(ac.get("instruments") or []), "lyrics_lang": lyr["lyrics_lang"],
            "lyrics_theme": lyr["lyrics_theme"], "rhyme_scheme": lyr["rhyme_scheme"], "words_per_min": lyr["words_per_min"]}


ANALYZE_RB = Path(__file__).with_name("analyze_rb.py")


def _need(tool):
    exe = shutil.which(tool)
    if not exe:
        raise RuntimeError(f"{tool} not found on PATH")
    return exe


def acoustic_batch(clips, tmp, tags=True):
    """BPM / key / CLAP tags for all clips in ONE analyze_rb.py call (the CLAP model loads once). -> one dict per clip, in order:
    {bpm, key, key_confidence, genre, mood, instruments} (tag labels only, best first)."""
    out = Path(tmp) / "r.json"
    cmd = [_need("uv"), "run", str(ANALYZE_RB), *map(str, clips), "--no-lyrics", "--json", str(out)] + ([] if tags else ["--no-tags"])
    subprocess.run(cmd, check=True, capture_output=True)
    reports = json.loads(out.read_text())
    out.unlink()
    res = []
    for r in reports:
        t = r.get("tags") or {}
        res.append({"bpm": r["bpm"], "key": r["key"], "key_confidence": r["key_confidence"],
                    **{k: [label for label, _ in t.get(src, [])] for k, src in (("genre", "genre"), ("mood", "mood"),
                                                                                 ("instruments", "instruments"))}})
    return res


def transcribe_batch(clips, tmp, model="small"):
    """Whisper CLI on all clips in ONE call -> [(language, segments)] read in memory; whisper's JSON files are deleted at once.
    Same flags as analyze.py's lyrics() PLUS no temperature fallback: on instrumental audio the fallback re-decodes up to 5x and
    took ~280 s per 45 s clip (17 s without; 20 s vs 21 s on speech), measured 2026-10-20."""
    tmp, wavs = Path(tmp), []
    for i, clip in enumerate(clips):
        wav = tmp / f"w{i}.wav"
        subprocess.run([_need("ffmpeg"), "-v", "error", "-y", "-i", str(clip), "-ac", "1", "-ar", "16000", str(wav)], check=True)
        wavs.append(wav)
    subprocess.run([_need("whisper"), *map(str, wavs), "--model", model, "--output_format", "json", "--output_dir", str(tmp),
                    "--fp16", "False", "--condition_on_previous_text", "False", "--verbose", "False",
                    "--temperature_increment_on_fallback", "None"], check=True, capture_output=True)
    res = []
    for wav in wavs:
        j = wav.with_suffix(".json")
        r = json.loads(j.read_text())
        j.unlink()
        res.append((r.get("language"), r.get("segments", [])))
    return res


def analyze_clips(clips, tmp, clip_s=45, whisper_model="small", tags=True):
    """-> [(acoustic dict, lyric-feature dict)] per clip. No transcript text leaves this function."""
    acs = acoustic_batch(clips, tmp, tags)
    return [(ac, lyric_features(segs, lang, clip_s)) for ac, (lang, segs) in zip(acs, transcribe_batch(clips, tmp, whisper_model))]
