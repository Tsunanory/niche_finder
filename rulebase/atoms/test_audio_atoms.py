"""Tests for audio_atoms.py. Transcripts are synthetic; marker words make any leak detectable.
Run: uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_audio_atoms.py' -v
The click-track test needs librosa (run it under `uv run --python 3.13 --with librosa --with torch --with 'transformers>=5' ...`).
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
import wave

import numpy as np

import audio_atoms as aa


def seg(text, nsp=0.1):
    return {"text": text, "no_speech_prob": nsp}


LOVE = [seg("I love you baby"), seg("you are my darling"), seg("kiss me my love")]  # 12 words, 5 love hits


class FoldBpm(unittest.TestCase):
    def test_cases(self):
        for args, want in [((140, "R&B"), (70.0, 1)), ((70, "R&B"), (70.0, 0)), ((190, "soul"), (95.0, 1)),
                           ((35, "R&B"), (70.0, 1)), ((55, "R&B"), (55.0, 0)), ((120, "jazz"), (60.0, 1)),
                           ((140, None), (140.0, 0)), ((160, "lo-fi hip hop"), (80.0, 1)), ((140, "rock"), (140.0, 0))]:
            self.assertEqual(aa.fold_bpm(*args), want, args)


class Lyrics(unittest.TestCase):
    def test_vocals_theme_wpm(self):
        r = aa.lyric_features(LOVE, "en", 45)
        self.assertEqual((r["vocals"], r["lyrics_lang"], r["lyrics_theme"]), (1, "en", "love"))
        self.assertEqual(r["words_per_min"], round(12 / 0.75, 1))

    def test_no_speech_segments_dropped(self):
        r = aa.lyric_features([seg(s["text"], 0.7) for s in LOVE], "en", 45)
        self.assertEqual(r, {"vocals": 0, "lyrics_lang": "", "lyrics_theme": "", "rhyme_scheme": "", "words_per_min": ""})

    def test_seven_words_is_not_vocal(self):
        self.assertEqual(aa.lyric_features([seg("one two three four five six seven")], "en", 45)["vocals"], 0)

    def test_theme_choice(self):
        heart = [seg("goodbye my tears keep falling"), seg("the pain and I cry"), seg("broken and alone tonight")]
        self.assertEqual(aa.lyric_features(heart, "en", 45)["lyrics_theme"], "heartbreak")
        plain = [seg("the table and the chair are here"), seg("a window by the door and a lamp")]
        self.assertEqual(aa.lyric_features(plain, "en", 45)["lyrics_theme"], "none")  # vocal, no theme words

    def test_returns_no_text(self):
        r = aa.lyric_features([seg("zxqmarkerone zxqmarkertwo love love love baby darling kiss")], "en", 45)
        self.assertNotIn("zxqmarker", json.dumps(r))


class Rhyme(unittest.TestCase):
    def test_schemes(self):
        for lines, want in [(["in the night", "oh so light", "come what may", "stay away"], "AABB"),
                            (["in the night", "come what may", "oh so light", "stay away"], "ABAB"),
                            (["we are one", "in the night", "just us two", "in the light"], "ABCB"),
                            (["a cat", "the sun", "my hand", "your name"], "free"),
                            (["in the night", "oh so light", "come what may"], ""),
                            (["in the night", "oh so light", "come what may", "stay away"] * 2, "AABB")]:
            self.assertEqual(aa.rhyme_scheme(lines), want, lines)

    def test_silent_e_rhymes(self):
        self.assertEqual(aa.rhyme_scheme(["I fall in love", "from high above", "take my hand", "understand"]), "AABB")


class Row(unittest.TestCase):
    ident = {"video_id": "v1", "channel_id": "c1", "fetched_at": "2026-10-21T10:00:00Z", "clip_at_s": 60, "clip_reason": "60s"}

    def test_row(self):
        ac = {"bpm": 140.0, "key": "A minor", "key_confidence": 0.8, "genre": ["R&B", "soul"], "mood": ["sad"],
              "instruments": ["piano", "bass guitar", "strings"]}
        r = aa.clip_row(self.ident, ac, aa.lyric_features(LOVE, "en", 45))
        self.assertEqual(list(r), aa.AUDIO_COLS)
        self.assertEqual((r["bpm"], r["bpm_octave_flag"], r["key"], r["vocals"]), (70.0, 1, "A minor", 1))
        self.assertEqual((r["genre_tags"], r["instrument_tags"]), ("R&B;soul", "piano;bass guitar;strings"))

    def test_low_key_conf_and_missing(self):
        ac = {"bpm": 90.0, "key": "C major", "key_confidence": 0.4, "genre": [], "mood": [], "instruments": []}
        r = aa.clip_row(self.ident, ac, aa.lyric_features([], None, 45))
        self.assertEqual((r["key"], r["key_conf"], r["genre_tags"], r["lyrics_theme"], r["words_per_min"]), ("", 0.4, "", "", ""))
        self.assertEqual(aa.clip_row(self.ident, None, aa.lyric_features([], None, 45))["bpm"], "")


class Privacy(unittest.TestCase):
    def test_analyze_clip_leaks_no_transcript(self):
        class Fake(aa.Analyzer):
            def __init__(self):
                pass

            def _acoustic(self, clip, tmp):
                return {"bpm": 80.0, "key": "A minor", "key_confidence": 0.9, "genre": ["R&B"], "mood": [], "instruments": []}

            def _transcribe(self, clip, tmp):
                return "en", [seg("zxqmarkerone zxqmarkertwo love you baby darling kiss me tonight")]

        out, err = io.StringIO(), io.StringIO()
        tmp = tempfile.mkdtemp()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                ac, lyr = Fake().analyze_clip("x.webm", tmp, 45)
            row = aa.clip_row(TestIdent.ident, ac, lyr)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        blob = json.dumps([ac, lyr, row]) + out.getvalue() + err.getvalue()
        self.assertNotIn("zxqmarker", blob)
        self.assertEqual(lyr["vocals"], 1)


class TestIdent:
    ident = Row.ident


@unittest.skipUnless(importlib.util.find_spec("librosa"), "librosa not installed in this env")
class ClickTrack(unittest.TestCase):
    def test_bpm_of_click_track(self):
        tmp = tempfile.mkdtemp(prefix="s4click-")
        try:
            sr, bpm = 22050, 85
            y = np.zeros(sr * 25)
            for t in np.arange(0, 25, 60 / bpm):
                i = int(t * sr)
                y[i:i + 400] += np.sin(2 * np.pi * 1000 * np.arange(400) / sr) * np.exp(-np.arange(400) / 80)
            path = os.path.join(tmp, "click.wav")
            with wave.open(path, "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
                w.writeframes((y * 20000).astype("<i2").tobytes())
            ac = aa.Analyzer(tags=False)._acoustic(path, tmp)
            print("\nclick track 85 BPM -> raw", ac["bpm"], "key", ac["key"], ac["key_confidence"])
            self.assertTrue(any(abs(ac["bpm"] - want) <= 3 for want in (85, 170, 42.5)), ac)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
