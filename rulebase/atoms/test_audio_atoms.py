"""Tests for audio_atoms.py. Transcripts are synthetic; marker words make any leak detectable.
Run: uv run --with pillow --with numpy --with playwright python -m unittest discover -s rulebase/atoms -p 'test_audio_atoms.py' -v
analyze.py is never imported here: the subprocess is patched with canned JSON; one real click-track test runs
`uv run rulebase/atoms/analyze_rb.py` for real (skipped without uv).
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

import analyze_rb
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


REPORT = [  # what analyze.py writes with --no-lyrics: one dict per clip, in input order
    {"clip": "c0.webm", "bpm": 140.0, "key": "A minor", "key_confidence": 0.9, "loudness_dbfs": -12.0, "brightness_hz": 900,
     "seconds": 3.0, "tags": {"genre": [["R&B", 0.6], ["soul", 0.2]], "mood": [["sad", 0.5], ["calm", 0.2]],
                              "instruments": [["piano", 0.4], ["bass guitar", 0.2], ["strings", 0.1]],
                              "vocals": [["no vocals", 0.5]], "production": [["lo-fi", 0.3]]}},
    {"clip": "c1.webm", "bpm": 90.0, "key": "C major", "key_confidence": 0.3, "loudness_dbfs": -14.0, "brightness_hz": 700,
     "seconds": 3.0, "tags": {"genre": [["jazz", 0.7], ["blues", 0.1]], "mood": [["calm", 0.6], ["dreamy", 0.1]],
                              "instruments": [["piano", 0.5], ["upright bass", 0.2], ["brushed drums", 0.1]],
                              "vocals": [["no vocals", 0.8]], "production": [["warm and analog", 0.4]]}},
]
TRANSCRIPT = {"language": "en", "segments": [{"text": "zxqmarkerone zxqmarkertwo love you baby darling kiss me tonight", "no_speech_prob": 0.1}]}


def fake_run(cmd, **kw):
    """Stands in for ffmpeg, `uv run analyze_rb.py` and `whisper`; writes the files the real tools would."""
    cmd = [str(c) for c in cmd]
    exe = Path(cmd[0]).name
    if exe == "uv":
        assert "--no-lyrics" in cmd and cmd[2].endswith("analyze_rb.py"), cmd
        n = len([c for c in cmd[3:] if c.endswith(".webm")])
        Path(cmd[cmd.index("--json") + 1]).write_text(json.dumps(REPORT[:n]))
    elif exe == "whisper":
        assert "--temperature_increment_on_fallback" in cmd and "--output_format" in cmd, cmd
        out = Path(cmd[cmd.index("--output_dir") + 1])
        for w in [c for c in cmd if c.endswith(".wav")]:
            (out / (Path(w).stem + ".json")).write_text(json.dumps(TRANSCRIPT))
    return subprocess.CompletedProcess(cmd, 0, b"", b"")


class Batch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="s4audio-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        p = mock.patch.object(aa.subprocess, "run", side_effect=fake_run)
        self.run_mock = p.start()
        self.addCleanup(p.stop)
        w = mock.patch.object(aa.shutil, "which", side_effect=lambda x: "/usr/bin/" + x)
        w.start()
        self.addCleanup(w.stop)

    def test_acoustic_batch_maps_the_report(self):
        got = aa.acoustic_batch(["c0.webm", "c1.webm"], self.tmp)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0], {"bpm": 140.0, "key": "A minor", "key_confidence": 0.9, "genre": ["R&B", "soul"],
                                  "mood": ["sad", "calm"], "instruments": ["piano", "bass guitar", "strings"]})
        self.assertEqual(os.listdir(self.tmp), [])  # r.json removed
        cmd = [str(c) for c in self.run_mock.call_args[0][0]]
        self.assertEqual([Path(cmd[0]).name, cmd[1]], ["uv", "run"])
        self.assertNotIn("--no-tags", cmd)
        aa.acoustic_batch(["c0.webm"], self.tmp, tags=False)
        self.assertIn("--no-tags", [str(c) for c in self.run_mock.call_args[0][0]])

    def test_one_uv_call_and_one_whisper_call_per_batch(self):
        aa.analyze_clips(["c0.webm", "c1.webm"], self.tmp, 45)
        names = [Path(str(c.args[0][0])).name for c in self.run_mock.call_args_list]
        self.assertEqual(names.count("uv"), 1)
        self.assertEqual(names.count("whisper"), 1)
        self.assertEqual(names.count("ffmpeg"), 2)

    def test_analyze_clips_leaks_no_transcript(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            res = aa.analyze_clips(["c0.webm", "c1.webm"], self.tmp, 45)
        ident = {"video_id": "v", "channel_id": "c", "fetched_at": "t", "clip_at_s": 0, "clip_reason": "60s"}
        rows = [aa.clip_row(ident, ac, lyr) for ac, lyr in res]
        blob = json.dumps([res, rows]) + out.getvalue() + err.getvalue()
        self.assertNotIn("zxqmarker", blob)
        self.assertEqual([r["vocals"] for r in rows], [1, 1])
        self.assertEqual(rows[0]["lyrics_theme"], "love")
        self.assertEqual((rows[0]["bpm"], rows[0]["bpm_octave_flag"]), (70.0, 1))  # 140 folded by the R&B window
        self.assertEqual((rows[1]["bpm"], rows[1]["key"]), (90.0, ""))  # jazz window 55-110 fits; key_conf 0.3 -> blank
        # whisper's own JSON files (they hold the transcript) are deleted right after reading
        self.assertEqual([f for f in os.listdir(self.tmp) if f.endswith(".json")], [])


class MissingTool(unittest.TestCase):
    def test_missing_tool_is_a_runtime_error_not_a_system_exit(self):
        with mock.patch.object(aa.shutil, "which", return_value=None):
            with self.assertRaises(RuntimeError) as cm:
                aa.analyze_clips(["c0.webm"], tempfile.gettempdir(), 45)
        self.assertIn("not found on PATH", str(cm.exception))


class AnalyzeRb(unittest.TestCase):
    def test_extra_labels_shape(self):
        self.assertTrue(set(analyze_rb.EXTRA_LABELS) <= {"genre", "mood", "instruments"})
        flat = [x for v in analyze_rb.EXTRA_LABELS.values() for x in v]
        self.assertEqual(len(flat), len(set(flat)))
        self.assertIn("bedroom R&B", analyze_rb.EXTRA_LABELS["genre"])

    def test_window_labels_are_known_labels(self):
        known = set(analyze_rb.EXTRA_LABELS["genre"]) | {"R&B", "dark R&B", "neo-soul", "trap soul", "soul", "lo-fi hip hop", "jazz",
                                                         "smooth jazz", "blues"}  # last group: analyze.GROUPS["genre"] (checked by hand)
        for labels, _ in aa.WINDOWS:
            self.assertTrue(labels <= known, labels - known)


@unittest.skipUnless(shutil.which("uv"), "uv not installed")
class ClickTrack(unittest.TestCase):
    def test_bpm_of_click_track_through_the_real_subprocess(self):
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
            ac = aa.acoustic_batch([path], tmp, tags=False)[0]
            print("\nclick track 85 BPM -> raw", ac["bpm"], "key", ac["key"], ac["key_confidence"])
            self.assertTrue(any(abs(ac["bpm"] - want) <= 3 for want in (85, 170, 42.5)), ac)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
