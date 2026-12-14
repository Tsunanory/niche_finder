"""Run the finder once with the crawl unbounded, so it spends the day's whole quota: 100 searches, then the
10,000 non-search units on featured links, playlists and channel checks, until the API refuses or the queue empties."""
import re
import sys
from pathlib import Path

RUN = Path(__file__).resolve().parents[2] / "niche_finder_run"
sys.path.insert(0, str(RUN))

DROPPED_TAGS = ("South Korea", "Japan")  # not a target audience at all: their blocks leave the white list
white = RUN / "tags_white.txt"
text = white.read_text(encoding="utf-8")
for tag in DROPPED_TAGS:
    text = re.sub(r"(?ms)^\[%s\]\n.*?(?=^\[|\Z)" % re.escape(tag), "", text)
white.write_text(text.rstrip("\n") + "\n", encoding="utf-8")

import finder

finder.UNITS_PER_RUN = 10000  # the whole daily bucket; a quota refusal ends the walk
finder.CRAWL_MINUTES = 0      # no time limit
finder.CRAWL_DRY = 0          # no dry-streak stop
finder.CRAWL_DEPTH = 8        # walk further out so the queue does not run dry
finder.PLAYLIST_CAP = 0       # read every playlist of a channel
finder.RUN_EVERY_HOURS = 0  # a restart after a crash or a VM pause must not be refused as "recent"
finder.main()
