"""Audio atoms (contract 02-contracts.md §4.4): BPM (+octave flag), key, vocals, tags, lyric theme, rhyme, words/min.

Acoustics + CLAP tags come from ~/.claude/skills/browser-use/youtube-audio/analyze.py, imported by path (never edited).
Lyrics: we run the whisper CLI ourselves and keep only derived features; the transcript text is never returned, printed,
logged or saved (lyric_features is the only function that sees it).
Run anything that needs the Analyzer under:
  uv run --python 3.13 --with librosa --with numpy --with torch --with 'transformers>=5' --with pillow --with playwright python ...
"""
import importlib.util
import json
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

ANALYZE_PY = Path.home() / ".claude/skills/browser-use/youtube-audio/analyze.py"

AUDIO_COLS = ["video_id", "channel_id", "fetched_at", "clip_at_s", "clip_reason", "bpm", "bpm_octave_flag", "key", "key_conf",
              "vocals", "genre_tags", "mood_tags", "instrument_tags", "lyrics_lang", "lyrics_theme", "rhyme_scheme",
              "words_per_min"]

# Extra CLAP labels for the pilot lanes; appended to analyze.GROUPS before the tagger embeds its label text.
EXTRA_LABELS = {
    "genre": ["bedroom R&B", "sensual R&B", "alternative R&B", "contemporary R&B", "chillhop", "lo-fi beats", "cozy jazz",
              "night jazz", "coffee shop jazz", "jazz piano", "ambient piano", "neo-classical", "indie folk", "folk-pop"],
    "mood": ["cozy", "sultry", "late night", "warm"],
    "instruments": ["upright bass", "brushed drums", "soft piano", "fingerpicked guitar"],
}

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


class Analyzer:
    """BPM/key/CLAP via analyze.py (in-process) + whisper CLI. Needs librosa/torch/transformers (see module docstring)."""

    def __init__(self, whisper_model="small", tags=True):
        spec = importlib.util.spec_from_file_location("s4_analyze", ANALYZE_PY)
        self.a = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(self.a)
        except ModuleNotFoundError as e:
            raise SystemExit(f"audio deps missing ({e.name}); run under uv --python 3.13 --with librosa --with torch ...")
        for g, extra in EXTRA_LABELS.items():
            labels = self.a.GROUPS[g][1]
            labels.extend(x for x in extra if x not in labels)
        self.tagger = self.a.Tagger() if tags else None
        self.whisper_model = whisper_model

    def _acoustic(self, clip, tmp):
        a, tmp = self.a, Path(tmp)
        a.to_wav(clip, tmp / "a22.wav", 22050)
        y, sr = a.librosa.load(tmp / "a22.wav", sr=None)
        r = a.bpm_key(y, sr)
        ac = {"bpm": r["bpm"], "key": r["key"], "key_confidence": r["key_confidence"], "genre": [], "mood": [], "instruments": []}
        if self.tagger:
            a.to_wav(clip, tmp / "a48.wav", 48000)
            t = self.tagger.tags(a.librosa.load(tmp / "a48.wav", sr=None)[0])
            ac.update(genre=[l for l, _ in t["genre"]], mood=[l for l, _ in t["mood"]],
                      instruments=[l for l, _ in t["instruments"]])
        return ac

    def _transcribe(self, clip, tmp):
        """-> (language, segments), read in memory; whisper's JSON file is deleted at once."""
        tmp = Path(tmp)
        exe = shutil.which("whisper")
        if not exe:
            raise SystemExit("whisper CLI not found (brew install openai-whisper)")
        self.a.to_wav(clip, tmp / "a16.wav", 16000)
        # Same flags as analyze.py's lyrics() PLUS no temperature fallback: on instrumental audio the fallback re-decodes up to
        # 5x and took ~280 s per 45 s clip (17 s without; 20 s vs 21 s on speech) - measured 2026-10-20.
        subprocess.run([exe, str(tmp / "a16.wav"), "--model", self.whisper_model, "--output_format", "json", "--output_dir",
                        str(tmp), "--fp16", "False", "--condition_on_previous_text", "False", "--verbose", "False",
                        "--temperature_increment_on_fallback", "None"], check=True, capture_output=True)
        out = tmp / "a16.json"
        r = json.loads(out.read_text())
        out.unlink()
        return r.get("language"), r.get("segments", [])

    def analyze_clip(self, clip, tmp, clip_s=45):
        """-> (acoustic dict, lyric-feature dict). No transcript text leaves this method."""
        ac = self._acoustic(clip, tmp)
        lang, segs = self._transcribe(clip, tmp)
        return ac, lyric_features(segs, lang, clip_s)
