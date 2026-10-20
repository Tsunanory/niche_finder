# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["librosa>=0.10", "numpy", "torch", "transformers>=5"]
# ///
"""analyze.py with extra CLAP labels for the pilot lanes. Same CLI, same JSON:

  uv run rulebase/atoms/analyze_rb.py clip0.webm clip1.webm --no-lyrics --json out.json   (also: --selftest, --no-tags)

It loads ~/.claude/skills/browser-use/youtube-audio/analyze.py by path (never edited), appends EXTRA_LABELS to its GROUPS before
the CLAP tagger embeds the label text, then calls its main(). Run it only as a subprocess via `uv run`: analyze.py needs Python
< 3.14 and imports librosa/torch at the top, so audio_atoms.py never imports it in-process.
"""
import importlib.util
import sys
from pathlib import Path

ANALYZE_PY = Path.home() / ".claude/skills/browser-use/youtube-audio/analyze.py"

EXTRA_LABELS = {
    "genre": ["bedroom R&B", "sensual R&B", "alternative R&B", "contemporary R&B", "chillhop", "lo-fi beats", "cozy jazz",
              "night jazz", "coffee shop jazz", "jazz piano", "ambient piano", "neo-classical", "indie folk", "folk-pop"],
    "mood": ["cozy", "sultry", "late night", "warm"],
    "instruments": ["upright bass", "brushed drums", "soft piano", "fingerpicked guitar"],
}


def main():
    spec = importlib.util.spec_from_file_location("analyze", ANALYZE_PY)
    analyze = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(analyze)
    for group, extra in EXTRA_LABELS.items():
        labels = analyze.GROUPS[group][1]
        labels.extend(x for x in extra if x not in labels)
    return analyze.main()


if __name__ == "__main__":
    sys.exit(main())
