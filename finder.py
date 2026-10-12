"""Daily YouTube anomaly finder: music channels that already post videos of 20 minutes or longer, young ones (created
under 90 days ago) and old ones whose first long video is under 90 days old, ranked by subscribers per day per root of
their long videos, in four tabs by age and by how many long videos they have.

- Inputs: the API key in `.env` next to this script, as a line `YT_API_KEY=...`; search phrases in `keywords.txt`
  (one per line, `#` starts a comment); optional `blacklist.txt` (same format): a phrase containing one of its terms
  is not searched, a video whose title or channel name contains one is dropped and only counted.
- Pace: PAUSE (3 seconds) before every API call, searches included (the owner's pace). The one place every call goes
  through is `api()`.
  A call other than a search that fails for a reason that may pass (a 5xx, a dropped or cut connection, a timeout, a
  page that is not JSON) is made again, up to RETRIES times, after a longer pause; a search never is: it is paid for
  even when it fails.
- Search: each phrase keeps a cursor. A new phrase probes the 30 days ending 48 hours before the run (at most 2 pages);
  an unfinished probe restarts at its start with one-day windows. Later windows are sized for about 30 results, from
  1 to 7 days; overdue phrases catch up in windows of up to 8 days, and work older than 30 days is let go. The queue
  favors phrases that have waited longest, adjusted by key_score, and each run uses at most 100 search requests: the
  first pass gives every due phrase one page, and only then do second and later pages take what is left, in the
  order of the queue (a second page finds about a quarter of what a first one does; FIRST_PASS_PAGES).
  A non-probe window is wide when a completed window returns at least 45 videos per day, or a short window is sampled;
  the flag applies to its next visit. That visit reads one page first, then a second page may use spare quota, at most 15 times and
  only while the quota day (Google refills the 100 searches at midnight Pacific time, worked out by hand, see
  PACIFIC_QUOTA_DAY; the funnel is the ledger) has fewer than 80 searches including this run. Phrase matching
  estimates the on-topic result count after classification; it does not stop search reads. One new phrase bypasses
  the 20-hour pause. A small exhausted or estimated on-topic set with a fresh anomaly can be flagged as an arch-anomaly; its chance is displayed
  beside the flag.
- Long videos: what YouTube's "Videos" tab shows. Shorts never count, live streams neither. They are read from the
  channel's long-form playlist ("UULF" + the rest of its uploads playlist's id, undocumented), whose size is the
  channel's count of long videos: a channel with 270 or more does not fit. An old channel is rejected by one call, at
  the first long video that is 90 days old or older.
- Anomaly: a channel with 1000+ visible subscribers, not on the black list of TA, whose most viewed long video of 20+
  minutes in the music category (its "top video") does not have a black-listed word in its title, and that is young,
  or old with its first long video under 90 days old. The search stage and the crawl check a channel the same way.
- Score: subscribers / age in days / the square root of the long videos. The age is the channel's creation for a young
  channel and the date of its first long video for an old one (at least 1 day). A row of before v4 has no count of long
  videos and counts as 1. The column "*" right after it holds a "*" when the channel has more subscribers than its top
  video has views: its subscribers are most likely old, not earned by the new videos.
- Heat: five columns right after the "*"; Score and the order of the rows are never touched. "Охват": views of the top
  video per subscriber. "Разгон": subscribers gained a day since the channel's snapshot that is 20 hours to 7 days old,
  over its lifetime pace (subscribers / age), smoothed because the API rounds subscribers to 3 digits; 1.0 = as fast as
  always, empty on a first sight. "Просмотры за сутки": views a day the top video gained over the same span. "Heat" =
  Охват / 25 times Разгон, each kept between 1/4 and 4 (an empty Разгон counts as 1.0): under 1 the subscribers were not
  earned by views, over 2 the algorithm carries the channel. "Стабильность": the median views of the channel's long
  music uploads over the top video's (read with it, no extra call): near 1 every upload pulls, near 0 one hit carries it.
- Finds: the column "Найден фразами" (after "Дата добавления") names up to 3 phrases whose results held the channel
  (the table `finds`, one row per run, channel and phrase), each with its videos a day when the size of its result set
  is known and "архианомалия" when it was flagged: a small set holding a young channel is the live niche. A channel
  that only the crawl found has none.
- Views and likes: the last two columns. "Score по просмотрам" is the Score with the channel's total views in place of
  its subscribers, and "Лайков на 1000 просмотров" is the likes of its top video per 1000 views: both come from fields
  that channels.list and videos.list already return (no extra unit), stored in `snapshots`; older rows leave them empty.
- Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
  old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
  Each tab shows the newest run's channels that fit it. A channel is old when it was created 90 or more days before
  the run.
- Crawl: after the search, the "featured channels" graph (channelSections.list, one unit per channel, no search quota)
  is walked outward from the channels the search found, CRAWL_DEPTH steps far, until the day's units are gone. Channels
  it meets that fit as above are saved as anomalies too, with the channel
  that features them as their source ("Найден через"); a channel that does not fit is only walked on from (not when
  it hits the black list of TA or its top video's title is black-listed, nor when a young channel has no long videos).
  The white list of TA decides the order of the walk: its channels are opened first; among equals, the channels
  that were ever an anomaly come first, then those an anomaly links to,
  and the log says how many of each were opened and what they gave (CRAWL_HEAT = False: the plain order). A channel that fails
  with an error is skipped and counted.
  When the day's search quota is already spent and the database holds a channel to check again, the run does not
  stop: it checks the known channels again (young ones, and old ones with a recent first long video) and crawls
  from them.
  Playlists: a channel whose featured links bring no channel not met before is walked through its own playlists
  instead (playlists.list, then the first 50 videos of each of the first PLAYLIST_CAP (6)): the owners of those videos are checked like featured
  channels. The table `crawled` remembers every channel the walk queued and when its links and its playlists were
  read: neither is read again for REVISIT_DAYS (14) days, unread links go before playlists, and a channel the walk
  left unreached is picked up by the next run. No search quota is spent on any of it.
  The walk has no limit of time, of units or of dry channels (CRAWL_MINUTES = 0 and CRAWL_DRY = 0 are the switches for
  a time limit and a dry-streak limit, should they come back): a run may last the whole day's units (about 10,000 calls,
  PAUSE apart). It ends when the queue is empty; when YouTube says the day's units are gone (a 403 quotaExceeded: a
  normal end, one INFO line, no ERROR); after CRAWL_ERRORS_IN_A_ROW (5) errors in a row (the API or the net is down);
  after a 429 (loud, as before); or on the owner's command: Ctrl-C, or a file named `stop` (STOP_FILE) in the program
  folder, looked for before each channel and deleted when honoured. However it ends, what it found is saved and the run
  finishes as usual (workbook, Sheet); what it left in the queue waits in `crawled` for the next run.
- Loud refusals: a 429 or a quota error from the API is logged as an ERROR at once, naming the limit that refused
  (per minute: raise PAUSE; per day: the day's quota is spent), and repeated at the very end of the run; the crawl's
  403 quotaExceeded is its normal end and is not one of them. When none
  of the long-video playlists could be read and 5 or more were missing, that is an ERROR too: YouTube may have dropped
  them.
- Black list of TA (countries, languages and words of India, Pakistan, Indonesia, the Philippines and Nigeria): a
  phrase containing one of its words is not searched, a video or channel it matches is dropped and counted in the
  column "Чёрный список ЦА"; a channel any of whose long videos matches it is dropped too.
- White list of TA (the USA first, then Germany, France): it removes nothing, it ranks. A channel's rank is the first
  tag, in the order of the list, that its title, description, language or profile country, or one of its long videos,
  matches; the crawl opens the best ranks first, and a tab lists them first, with the tag in the column
  "Белый список ЦА".
- Black list of channels (`blacklist_channels.txt`, or the fifth column of the tab "Списки"): a channel on it, written
  as its url, `@handle` or id, never becomes an anomaly and is never walked from. Each handle is turned into the
  channel id once per run (one unit, right after the search stage); then the videos of such a channel count in the
  column "Чёрный список ключевиков", it is not checked again, and the crawl takes it for seen.
- Lists in a shared Google Sheet: with the lines `SHEETS_WEBHOOK_URL=...` and `SHEETS_WEBHOOK_TOKEN=...` in `.env`
  (see `sheets_webhook.gs`) every run mirrors its workbook there (the four tabs "Аномалии 1" to "Аномалии 4" = the
  newest run, then "Списки", "Фразы" and "Подсказки"; the older runs stay in the workbook only; the table is pushed once after the
  search and again after the crawl) and reads the phrases, their black list, the tags of the black and the white
  list of TA and the black list of channels from the tab "Списки" (the files are then only the fallback). The script
  finds each tab by a permanent key sent with it, so the tabs may be renamed. A tag such as "Индия" is a human word;
  what it stands for (countries, languages, words; format in the file) is in `tags_ta.txt` and `tags_white.txt` and is
  unrolled behind the scenes into rules. The order of the white column is the priority.
- Outputs: `аномалии.xlsx` (31-column sheet "Фразы" with each phrase's first-seen date, cumulative searches and
  videos, average and normalized views, key_score, its window and per-run search/new-anomaly/crawl figures, growth,
  and its yield: new anomalies per 100 searches and per 1000 videos, "Урожай ×" (that per search over the whole
  list's, smoothed with 5 pseudo-searches; 1.0 = an average phrase) and the channels per 100 videos of the visit;
  the four tabs of the newest run, then one sheet per run, newest first, with every channel's subscribers, age, long
  videos, score, most viewed 20+ minute music video as of that run, white-list tag, source, first-added date, and
  tabs), `finder.db` (snapshots, phrase visits, view metrics, and 30 days of suggestion hits), `finder.log` (with the
  API calls each run spent), `last_ok.txt` (the last successful run, for the 30-hour alarm).
- Suggestions: "Подсказки" ranks tag phrases shared by at least two anomaly channels over the last 14 days by how many
  times more often than the usual share their channels are anomalies ("Чаще обычного ×", smoothed with 10 pseudo-channels
  at the usual share, so a broad tag of 5 in 85 does not outrank 4 in 7), with the total matching channels, anomaly
  share, first-seen date retained for 30 days, and one example URL; the last column "В поиске с" holds the day an auto key
  (below) went to the search list. A tag that spells a phrase without spaces ("outlawcountry") is not offered. Each run logs its top five suggestions (or "нет") and the share of qualified videos
  carrying at least one usable tag.
- Auto keys: a saved run adds the hottest suggestions to the search list (table `auto_keys`; main() appends them to the
  owner's phrases, so the black lists drop them like any phrase). A term is added when at least 3 anomaly channels carry
  it, at least 3 times more often than usual, the median top video of those channels has 10,000+ views, no black list
  catches it, it is not a phrase nor holds one as whole words (case and ё/е ignored), it is not one glued word of over 8
  letters ("rebelsoul"), and half its anomaly channels are not those of an auto key; at most 3 a run and 30 in all (a
  key the owner black-lists does not count; AUTO_KEYS_*; AUTO_KEYS = False adds no more). The key is searched from the
  next full run as any new phrase (a probe of 30 days, up to 2 pages) but does not lift the 20-hour pause. "Подсказки"
  keeps it, with its date in "В поиске с"; each run logs one "Авто-ключи" line. To drop a key, put it in the black list
  of phrases. Nothing is written to the tab "Списки".
- Scorecard: `finder.log` includes the numbered "Итоги" lines for recent search results, topic coverage, small sets,
  key_score cohorts, channel growth/crawl counts, the phrases that took many searches without a new anomaly (Итоги 10),
  and (Итоги 11) the growth of channels with a high and a low reach.
- Window diagnostic: `check_windows.py` compares one multi-day search with separate daily searches; it prints a plan
  without API calls unless `--yes` is supplied.
- Search pages are kept: after every phrase the pages read so far go to `pending_search.json`. A run that dies before
  it saves them (a crash, a closed lid, a refusal in the next stage) leaves the file, and the next run uses those pages
  instead of buying the same windows again (PENDING_FILE = "" turns it off). A saved run deletes it. The pages count
  against the budget of the run that uses them only when they were bought on its quota day.
- A complete run (no search or channel-check error) is done at most once per 20 hours unless a phrase is new (not an auto key); an
  incomplete one does not count, so the next run carries on. The crawl comes after the run is saved and does not change that.
- The last lines of a run are its summary (with the channels per tab), the API calls it spent and the long-video
  playlists it read, and, if there were any, the refusals again.
- It calls no LLM, only the YouTube Data API.
"""
import heapq
import http.client
import itertools
import json
import logging
import math
import os
import random
import re
import signal
import sqlite3
import statistics
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

BASE = Path(__file__).resolve().parent
MIN_SUBS = 1000
MAX_VIDEOS = 270  # long videos (those of the "Videos" tab): a channel with this many or more does not fit
FEW_VIDEOS = 30  # the tabs 1 and 3 hold the channels with at most this many
MAX_AGE_DAYS = 90
MIN_DURATION = 1200  # 20 minutes; there is no upper limit
MUSIC_CATEGORY = "10"
SEARCH_BUDGET = 100        # search.list calls per run: the project's daily limit
INDEX_LAG_HOURS = 48       # a window ends this long before the run: YouTube indexes late (not measured; the safe side)
FIRST_WINDOW_DAYS = 30     # the window of a phrase never searched: the probe
PROBE_PAGES = 2            # the probe reads at most this many pages: a sample when the phrase is wider
MIN_WINDOW_DAYS = 1        # a later window holds about PAGE_FILL videos and is this many whole days ...
MAX_WINDOW_DAYS = 7        # ... from 1 to 7
MAX_SEARCH_PAGES = 5       # pages a window longer than a day may take to be read to the end
FIRST_PASS_PAGES = 1       # every due phrase gets this many pages before any phrase gets more: page 2 is worth a quarter of page 1 (owner's decision, 2026-10-10); 5 = the old order
PAGE_FILL = 30             # videos a window should hold: 60 % of a page, the rest is room for bursts
CATCH_UP_VIDEOS = 150      # a phrase that is behind reads windows of about this many videos (3 pages) ...
MAX_CATCH_UP_DAYS = 8      # ... and of at most this many days
MAX_LAG_DAYS = 30          # no phrase is read from further back than this (the depth of the probe): older days are let go
DUE_SLACK_HOURS = 4        # runs are at least RUN_EVERY_HOURS (20) apart, not 24: a window is due 4 hours early
SPLIT_DAYS = 1.25          # a longer window that was not read to the end is searched again from its start, short
WIDE_FOUND = 45            # a one-day window with this many videos, or not read to the end, marks a wide phrase
DEEP_PAGES = 2             # a wide phrase gets a page 2 when the budget allows (it also measures what page 1 misses) ...
DEEP_MAX, DEEP_UNTIL = 15, 80   # ... at most this many such searches a run, and only while the quota day (this run included) holds fewer than DEEP_UNTIL
PACIFIC_QUOTA_DAY = True   # the quota day starts at the last midnight Pacific time, when Google refills the searches; False = the last 24 hours
NEW_PRIORITY = 3.0         # a never-searched phrase ranks like one that has waited 3 days
WEIGHT_MIN, WEIGHT_MAX = 0.5, 2.0   # the order of the queue moves at most so much by key_score
SMALL_PER_DAY, SMALL_VIDEOS = 5, 50   # a small result set (archanomaly): at most this many videos a day, and this many in all
ARCH_CHANCE = 1.0          # archanomaly needs "by luck, at the usual rate, so many anomalies in a set this small" to happen in at most this share of cases: 1.0 = no such test
ARCH_PRIOR_RATE, ARCH_PRIOR_VIDEOS = 0.05, 100   # the usual rate (anomaly channels a video) starts as 0.05 worth 100 videos, then follows the data
ARCH_BASE_MIN = 0.01       # ... and is never taken lower than this
AGE_EDGES = (3, 5, 9, 16)  # days: the age classes of the views norm
MIN_REF = 30               # videos an age class needs before it has a norm
VIEW_CAP = 10              # one video counts at most 10 times the median of its age class
K_VIEWS, K_DAYS = 10, 3    # key_score: pseudo-videos at the norm, pseudo-days at the typical rate
MIN_SCORED = 3             # videos with a norm a phrase needs before its key_score leaves 1.00
SCORE_MAX = 10.0
HEAT_MIN_HOURS = 20        # Heat: a channel's trend is read against its oldest snapshot that is at least this old ...
HEAT_DAYS = 7              # ... and at most this many days old (0: no trend, "Разгон" stays empty and counts as 1.0)
HEAT_PRIOR_DAYS = 1.0      # the trend is smoothed with this many days at the channel's lifetime pace: the API rounds subscribers to 3 digits
REACH_NORM = 25.0          # views of the top video per subscriber that count as normal (the median of the first 91 anomalies was 28)
HEAT_CAP = 4.0             # each of the two factors of Heat stays between 1/4 and 4 (1.0: Heat is always 1.0)
FUNNEL_V5 = (("searches", "INTEGER"), ("window_from", "TEXT"), ("window_to", "TEXT"), ("probe", "INTEGER"),
             ("exhausted", "INTEGER"), ("let_go", "REAL"), ("on_topic", "INTEGER"),
             ("views_n", "INTEGER"), ("views_sum", "INTEGER"), ("ratio_n", "INTEGER"), ("ratio_sum", "REAL"),
             ("new_anomalies", "REAL"), ("crawl_anomalies", "REAL"), ("core", "INTEGER"), ("core_anomalies", "INTEGER"),
             ("core_fresh", "INTEGER"), ("arch", "INTEGER"), ("arch_luck", "REAL"), ("head_found", "INTEGER"),
             ("head_new", "INTEGER"), ("deep_new", "INTEGER"))
PHRASE_HEAD = ["Дата поиска", "Фраза", "Дата добавления", "Поисков всего", "Видео всего", "Видео с просмотрами", "Просмотров в среднем",
               "Просмотры к норме", "key_score", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
               "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано",
               "Поисков в запуске", "Окно с", "Окно по", "Выдача целиком", "Видео в сутки", "Новых аномалий",
               "Через обход", "Архианомалия", "Рост числа новых видео",
               "Новых на 100 поисков", "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"]
PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15,
                 13, 13, 10, 13]
YIELD_PRIOR_SEARCHES = 5   # "Урожай ×": every phrase starts with this many pseudo-searches at the average yield of the whole list (0: the raw yield)
ACTIVE_DAYS = 30           # the typical figures count the phrases visited in the last 30 days
NARROW_PER_DAY = 10        # the scorecard calls a phrase narrow at this many videos a day or fewer
DEAD_SEARCHES = 12         # the scorecard names a phrase that took this many searches in ACTIVE_DAYS days without one new anomaly; 0 = off
SUGGEST_TOP = 20
SUGGEST_MIN_CHANNELS = 2
SUGGEST_DAYS = 14
SUGGEST_KEEP_DAYS = 30
SUGGEST_SQL = "CREATE TABLE IF NOT EXISTS suggest_hits (run_at TEXT NOT NULL, term TEXT NOT NULL, channel_id TEXT NOT NULL, anomaly INTEGER NOT NULL, PRIMARY KEY (run_at, term, channel_id))"
SUGGEST_HEAD = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала",
                "Чаще обычного ×", "В поиске с"]
SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45, 14, 14]
SUGGEST_PRIOR = 10         # a tag starts with this many pseudo-channels at the usual anomaly share, so 2 of 2 does not outrank 4 of 7
SUGGEST_BY_LIFT = True     # rank by "Чаще обычного ×"; False: by the number of anomaly channels, then their share (as before)
SUGGEST_SQUASH = True  # a tag that spells a phrase without spaces or in another Unicode form is not offered; False = the plain substring test
AUTO_KEYS = True           # a saved run adds hot suggestions to the search list; False = adds no more (those added stay)
AUTO_KEYS_MIN_CHANNELS = 3  # a term is added only if this many anomaly channels carry it (last SUGGEST_DAYS days) ...
AUTO_KEYS_MIN_LIFT = 3.0   # ... at least this many times more often than usual ("Чаще обычного ×") ...
AUTO_KEYS_MIN_VIEWS = 10000  # ... and the median top video of those channels has this many views (else they are channels with old subscribers)
AUTO_KEYS_PER_RUN = 3      # at most this many a run: a new phrase costs a probe of up to PROBE_PAGES searches ...
AUTO_KEYS_MAX = 30         # ... and this many in all, a key on the black list not counted (68 phrases and 30 more need about 85 of the 100 daily searches for one page each)
AUTO_KEYS_GLUED = 8        # a term of one word longer than this is a hashtag glued from words ("rebelsoul"), not a phrase people type
AUTO_KEYS_OVERLAP = 0.5    # a term is skipped when this share of its anomaly channels already carries an auto key (added now or earlier)
AUTO_SQL = ("CREATE TABLE IF NOT EXISTS auto_keys (term TEXT PRIMARY KEY, added_at TEXT NOT NULL, "
            "anomaly_channels INTEGER NOT NULL, lift REAL NOT NULL, median_views INTEGER NOT NULL)")

_STOP_WORDS = frozenset((
    "music mix playlist songs song best top new full album hour hours hr live official video audio relaxing relax "
    "chill sleep study background vibes feat ft the and of for with to in a you your my"
).split())
API_TIME = "%Y-%m-%dT%H:%M:%SZ"
PAUSE = 3  # seconds before every API call, searches included (the owner's pace)
RETRIES = 2  # a call that fails for a reason that may pass (a 5xx, a dropped connection, a page that is not JSON) is made again this many times, after a longer pause; a search never; 0 turns it off
CRAWL_DEPTH = 4  # steps of "featured channels" away from the found channels; 0 turns the crawl off
CRAWL_MINUTES = 0  # the crawl also stops this many minutes after it began: PAUSE is fixed, so the calls set the pace; 0 = no limit (owner's decision 2026-10-12; it was 90)
CRAWL_DRY = 0  # ... and after this many opened channels in a row without a new anomaly; 0 = never (owner's decision 2026-10-12; it was 300)
REVISIT_DAYS = 14  # a channel's featured links, and its playlists, are read again only this many days after the last read
STOP_FILE = "stop"  # a file of this name in the program folder ends the crawl before its next channel (and is deleted)
CRAWL_ERRORS_IN_A_ROW = 5  # the crawl, and the check of the channels the search found, skip a channel that fails with an error, and stop after this many in a row; 1 = stop at the first error, as before
FROM_SEARCH = "поиск"  # the source of a channel the search phrases found (the other source is a channel's url)
MAX_RUN_SHEETS = 90
FINDS_SHOWN = 3  # phrases named in the column "Найден фразами" of a channel; 0 leaves the cell empty
STALE_HOURS = 30  # no successful run for longer than this is an error
RUN_EVERY_HOURS = 20  # at most one complete run per this many hours: the daily scheduler retries must not all search
TABLE = "аномалии.xlsx"
API_KEY: str | None = None  # set by main()
SHEETS_URL: str | None = None  # the shared Google Sheet's Apps Script web app and its token: both optional, set by main()
SHEETS_TOKEN: str | None = None
SHEETS_TIMEOUT = 300  # the script rewrites every missing tab, which can take a while on the first push
ANOMALY_TABS = (  # (key, name, most long videos, old): the Sheet finds a tab by its key, so people may rename it
    ("anomalies_1", "Аномалии 1", FEW_VIDEOS, False), ("anomalies_2", "Аномалии 2", MAX_VIDEOS - 1, False),
    ("anomalies_3", "Аномалии 3", FEW_VIDEOS, True), ("anomalies_4", "Аномалии 4", MAX_VIDEOS - 1, True))
LISTS_TAB = "Списки"  # the tab people edit: columns A to E, the phrases, their black list, both lists of TA, channels
LIST_KEYS = ("keywords", "blacklist", "ta", "white", "channels")  # in the column order; "ta" and "white" hold tag names
CHANNELS_FILE = "blacklist_channels.txt"  # the black list of channels (urls, @handles or ids), the fallback of column E
TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: its countries, languages and words
WHITE_TAGS_FILE = "tags_white.txt"  # the same for the white list of TA, whose tags are in priority order
LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
PENDING_FILE = "pending_search.json"  # the search pages of a run that has not saved them yet, for the next run to use; "" turns it off
CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
RETRIED = Counter()  # calls made again after a failure that may pass, by endpoint; said at the end of the run
LONG_PLAYLISTS = Counter()  # long-video playlists of this process: "read" (they exist) and "missing" (a 404)
REFUSALS: list[str] = []  # a note for every 429 or spent quota of this process, repeated at the end of the run
IN_CRAWL = False  # True while crawl() runs: the day's units gone is then its normal end, not a refusal to shout about
log = logging.getLogger("finder")
logging.addLevelName(logging.INFO, "ИНФО")
logging.addLevelName(logging.WARNING, "ВНИМАНИЕ")
logging.addLevelName(logging.ERROR, "ОШИБКА")

NETWORK_ERRORS = (OSError, http.client.HTTPException)  # HTTPError, timeouts, dropped or truncated responses
BAD_ITEM = (KeyError, TypeError, ValueError, AttributeError)  # a malformed API item is skipped, never fatal
# (AttributeError: .get() on a null parent, where subscripting would raise TypeError)


class BadAnswer(http.client.HTTPException, ValueError):
    """A whole answer that is not JSON (a proxy or a portal page): a network error, so the callers that survive a dropped
    connection survive it; a ValueError too, as json.load made it."""


DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
SCHEMA = """DROP TABLE IF EXISTS anomalies;
CREATE TABLE IF NOT EXISTS runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots (
  run_at TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  url TEXT NOT NULL,
  subs INTEGER NOT NULL,
  first_video_at TEXT NOT NULL,  -- the channel's creation (its oldest upload until 2026-10-08): a young channel's age
  top_views INTEGER,
  top_title TEXT,
  top_published_at TEXT,
  source TEXT,  -- FROM_SEARCH, or the url of the channel that features this one; NULL in rows of before the crawl
  white TEXT,  -- the title of the white-list tag it matched, or NULL
  videos INTEGER,  -- its long videos (the "Videos" tab: no Shorts, no live streams); NULL in rows of before v4
  oldest_at TEXT,  -- the date of its first long video: an old channel's age; NULL in rows of before v4
  median_views INTEGER,  -- the median views of its long music uploads (top_video reads them all anyway); NULL in older rows
  channel_views INTEGER,  -- the channel's total views (channels.list, Shorts included); NULL in older rows
  top_likes INTEGER,  -- the likes of its top video (NULL: hidden, or an older row)
  PRIMARY KEY (run_at, channel_id)
);
CREATE TABLE IF NOT EXISTS funnel (
  run_at TEXT NOT NULL,
  keyword TEXT NOT NULL,
  found INTEGER NOT NULL,
  blacklisted INTEGER NOT NULL,
  ta INTEGER NOT NULL,
  live_or_bad INTEGER NOT NULL,
  too_short INTEGER NOT NULL,
  qualified INTEGER NOT NULL,
  channels INTEGER NOT NULL,
  anomalies INTEGER NOT NULL,
  cut INTEGER NOT NULL,
  PRIMARY KEY (run_at, keyword)
);
CREATE TABLE IF NOT EXISTS crawled (channel_id TEXT PRIMARY KEY, url TEXT NOT NULL, rank INTEGER NOT NULL,
  young INTEGER NOT NULL, links_at TEXT, playlists_at TEXT);
CREATE TABLE IF NOT EXISTS video_views (run_at TEXT NOT NULL, video_id TEXT NOT NULL, age REAL NOT NULL, views INTEGER NOT NULL,
  full INTEGER NOT NULL, PRIMARY KEY (run_at, video_id));
CREATE TABLE IF NOT EXISTS finds (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, keyword TEXT NOT NULL,
  PRIMARY KEY (run_at, channel_id, keyword));  -- the phrases whose results held an anomaly channel, per run
"""


def prepare(con: sqlite3.Connection) -> None:
    """Create the tables, and give a snapshots table of an older layout the columns it lacks, keeping its rows."""
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
    for column, kind in (("source", "TEXT"), ("white", "TEXT"), ("videos", "INTEGER"), ("oldest_at", "TEXT"),
                         ("median_views", "INTEGER"), ("channel_views", "INTEGER"), ("top_likes", "INTEGER")):
        if column not in have:
            con.execute("ALTER TABLE snapshots ADD COLUMN %s %s" % (column, kind))
    have = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
    for column, kind in FUNNEL_V5:
        if column not in have:
            con.execute("ALTER TABLE funnel ADD COLUMN %s %s" % (column, kind))
    if "parent" not in {r[1] for r in con.execute("PRAGMA table_info(crawled)")}:
        con.execute("ALTER TABLE crawled ADD COLUMN parent TEXT")  # the channel whose links or playlists led here
    con.execute(SUGGEST_SQL)
    con.execute(AUTO_SQL)


def read_lines(path: Path) -> list[str]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def parse_duration(iso: str) -> int:
    m = DURATION.fullmatch(iso)
    if not m:
        return 0
    days, hours, minutes, seconds = (int(g or 0) for g in m.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def count(value) -> int | None:
    """A count of the API's statistics (a string of digits) as a number; None when it is missing or hidden."""
    return int(value) if str(value).isdigit() else None


def stamp(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def age_days(since: datetime, now: datetime) -> int:
    """Whole days since the channel's creation, at least 1: a younger channel (or a PC clock that runs behind) is 1."""
    return max(1, (now - since).days)


def score(subs: int, age: int, videos: int | None) -> float:
    """Subscribers per day of age per square root of the long videos; a row of before v4 has no count (NULL): 1."""
    return subs / age / math.sqrt(videos or 1)


def utc(text) -> datetime | None:
    """An API timestamp as an aware datetime; None when it is missing, unreadable or has no time zone."""
    try:
        when = datetime.fromisoformat(text)
    except BAD_ITEM:
        return None
    return when if when.tzinfo else None


def is_old(created: datetime, run_time: datetime) -> bool:
    """True for a channel created MAX_AGE_DAYS or more before the run: its age counts from its first long video."""
    return created <= run_time - timedelta(days=MAX_AGE_DAYS)


def tabs_of(created: datetime, videos: int | None, run_time: datetime) -> list[int]:
    """The indexes in ANOMALY_TABS of the tabs a snapshot belongs to: an old channel only to the old tabs, a young one
    only to the young, and only while its long videos are at most the tab's limit. A row of before v4 (no count) fits
    none."""
    old = is_old(created, run_time)
    return [n for n, (_, _, most, wants_old) in enumerate(ANOMALY_TABS)
            if wants_old == old and videos is not None and videos <= most]


def label(run_at: str) -> str:
    """A run's name in the workbook: its start in the PC's local time, which is the owner's wall clock."""
    return datetime.fromisoformat(run_at).astimezone().strftime("%Y-%m-%d %H.%M")


XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")  # not allowed in XML 1.0
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def xml_text(value) -> str:
    return escape(XML_BAD.sub("", str(value)), {'"': "&quot;"})


def xlsx_cell(ref: str, value) -> str:
    """One cell: a number, a clickable https link, or text (inline, so it is never run as a formula)."""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        return '<c r="%s"><v>%s</v></c>' % (ref, value)
    text = xml_text(value)
    if text.startswith("https://"):
        formula = xml_text('HYPERLINK("%s")' % str(value).replace('"', '""'))
        return '<c r="%s" t="str"><f>%s</f><v>%s</v></c>' % (ref, formula, text)
    return '<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, text)


def xlsx_column(number: int) -> str:
    """Excel column name for a one-based index."""
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def write_xlsx(path: Path, sheets: list[tuple[str, list[float], list[list]]], active: int = 0) -> None:
    """A minimal Excel workbook: per sheet (name, column widths, rows), the first row frozen as the header.

    Written to a temporary file first: a PermissionError (the file is open in Excel) leaves the old file intact.
    """
    numbers = range(1, len(sheets) + 1)
    types = (XML_HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
             + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" '
                       'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i
                       for i in numbers) + "</Types>")
    root_rels = (XML_HEAD + '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" '
                 'Target="xl/workbook.xml"/></Relationships>' % (PKG_NS, REL_NS))
    book = (XML_HEAD + '<workbook xmlns="%s" xmlns:r="%s"><bookViews><workbookView activeTab="%d"/></bookViews>'
            '<sheets>%s</sheets></workbook>'
            % (MAIN_NS, REL_NS, active, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (xml_text(name), i, i)
                                                for i, (name, _, _) in zip(numbers, sheets))))
    book_rels = (XML_HEAD + '<Relationships xmlns="%s">%s</Relationships>'
                 % (PKG_NS, "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>'
                                    % (i, REL_NS, i) for i in numbers)))
    tmp = path.with_name(path.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", types)
            z.writestr("_rels/.rels", root_rels)
            z.writestr("xl/workbook.xml", book)
            z.writestr("xl/_rels/workbook.xml.rels", book_rels)
            for i, (_, widths, rows) in zip(numbers, sheets):
                cols = "".join('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (c, c, w)
                               for c, w in enumerate(widths, 1))
                # T0-FIX: Excel columns 27+ require base-26 names; 27 phrase columns exposed the old '[' reference.
                data = "".join('<row r="%d">%s</row>' % (r, "".join(xlsx_cell("%s%d" % (xlsx_column(c + 1), r), v)
                                                                    for c, v in enumerate(row)))
                               for r, row in enumerate(rows, 1))
                selected = ' tabSelected="1"' if i - 1 == active else ""
                z.writestr("xl/worksheets/sheet%d.xml" % i,
                           XML_HEAD + '<worksheet xmlns="%s"><sheetViews><sheetView workbookViewId="0"%s>'
                           '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
                           '</sheetViews><cols>%s</cols><sheetData>%s</sheetData></worksheet>'
                           % (MAIN_NS, selected, cols, data))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def sheets_cell(value):
    """A cell for Google Sheets, which reads text like a typed entry: a link becomes a formula, text that would run
    as a formula (a video title like "=1+1") gets a leading apostrophe and stays text."""
    if value is None:
        return ""
    if isinstance(value, str):
        if value.startswith("https://"):
            return '=HYPERLINK("%s")' % value.replace('"', '""')
        if value[:1] in ("=", "+", "-", "@"):
            return "'" + value
    return value


def sheets_call(body: dict, failed: str) -> str | None:
    """POST to the Apps Script web app and return its answer; on a network error None and the warning `failed`."""
    body = {"token": SHEETS_TOKEN, **body}
    request = urllib.request.Request(SHEETS_URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:  # the 302 after the POST is followed as a GET: the script has already run, the answer is only fetched
        with urllib.request.urlopen(request, timeout=SHEETS_TIMEOUT) as response:
            return response.read().decode("utf-8", "replace").strip()
    except NETWORK_ERRORS as err:
        log.warning(failed, error_reason(err))
        return None


def push_sheets(sheets: list[tuple[str, list[float], list[list]]]) -> None:
    """Mirror the workbook into the shared Google Sheet through its Apps Script web app; never fatal.

    `sheets` is the workbook's: "Фразы", then the four anomaly tabs of the newest run, then the older runs, which stay
    in the workbook only. The tabs go: the four anomaly tabs (a visitor opens the first and wants the channels),
    "Списки" (people edit it, so the script only sets its place), "Фразы". Every tab carries a stable key besides its
    name, and the script finds a tab by it, so people may rename a tab. The script replaces the anomaly tabs and "Фразы"
    every time, so a push that failed, or that ran twice, is repaired by the next one.
    """
    if not (SHEETS_URL and SHEETS_TOKEN):
        return

    def tab(key, sheet, mode):
        name, widths, rows = sheet
        return {"key": key, "name": name, "mode": mode, "widths": widths,
                "rows": [[sheets_cell(v) for v in row] for row in rows]}

    phrases, suggestion, *rest = sheets
    tabs = [*(tab(key, sheet, "replace") for (key, *_), sheet in zip(ANOMALY_TABS, rest)),
            {"key": "lists", "name": LISTS_TAB, "mode": "keep"}, tab("phrases", phrases, "replace"),
            tab("suggest", suggestion, "replace")]
    answer = sheets_call({"sheets": tabs},
                         "Google-таблица не обновилась (%s): данные сохранены, следующий запуск её допишет")
    if answer is not None and not answer.startswith("ok"):
        log.warning("Google-таблица не обновилась (ответ: %s): проверьте токен и адрес в .env", answer[:40] or "пусто")


def tag_key(name: str) -> str:
    """A tag as people type it: case, spacing and ё/е do not matter."""
    return " ".join(name.split()).casefold().replace("ё", "е")


def read_tags(path: Path) -> dict[str, tuple[str, list[str]]]:
    """What each tag of the black list of TA stands for, by tag_key: (title, rule lines).

    A block starts with a [Title] line; comments, blank lines and anything before the first block are dropped.
    """
    tags: dict[str, tuple[str, list[str]]] = {}
    rules = None
    for line in path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            title = " ".join(line[1:-1].split())
            rules = tags.setdefault(tag_key(title), (title, []))[1] if title else None  # a repeated title goes on
        elif rules is not None:
            rules.append(line)
    return tags


def expand_tags(names: list[str], library: dict) -> tuple[list[str], list[str]]:
    """The rule lines behind the tags, each once and in order, and the tags that have no breakdown."""
    rules: dict[str, None] = {}
    unknown = []
    for name in names:
        if tag_key(name) in library:
            rules.update(dict.fromkeys(library[tag_key(name)][1]))
        else:
            unknown.append(name)
    return list(rules), unknown


def clean_cells(cells) -> list[str]:
    """The entries of a list: text, stripped, without blank cells and # comments."""
    texts = (str(c).strip() for c in cells if c is not None) if isinstance(cells, list) else ()
    return [t for t in texts if t and not t.startswith("#")]


def file_lists(folder: Path, library: dict, white_library: dict) -> dict[str, list[str]]:
    """The lists as the files have them; with no Sheet every tag of the two breakdown files is on."""
    def lines(name):
        return read_lines(folder / name) if (folder / name).exists() else []
    return {"keywords": lines("keywords.txt"), "blacklist": lines("blacklist.txt"),
            "ta": [title for title, _ in library.values()], "white": [title for title, _ in white_library.values()],
            "channels": lines(CHANNELS_FILE)}


def cached_lists(folder: Path) -> dict[str, list[str]] | None:
    """The lists of the last good read of the tab. A cache from before the white list or the black list of channels
    lacks that key (and so does this): the files then give it."""
    try:
        data = json.loads((folder / LISTS_CACHE).read_text(encoding="utf-8"))
        return {key: clean_cells(data[key]) for key in LIST_KEYS if key not in ("white", "channels") or key in data}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def pull_lists(seed: dict[str, list[str]], titles: list[str], white_titles: list[str]) -> dict[str, list[str]] | None:
    """The five lists as the "Списки" tab has them now, or None. A missing tab is created from `seed`; the script
    offers `titles` as the tags to pick in the column of the black list of TA and `white_titles` in that of the white
    list, and flags any other tag. A list the script's answer lacks (a deployment from before the white list answers
    only three columns, one from before the black list of channels four) keeps its value in `seed` instead of
    becoming empty."""
    choices = {"ta": titles, "white": white_titles}
    body = {"lists": [{"key": key, "lines": [sheets_cell(v) for v in seed[key]],
                       **({"choices": choices[key]} if key in choices else {})} for key in LIST_KEYS]}
    answer = sheets_call(body, "Списки из Google-таблицы не прочитаны (%s): беру прежние")
    if answer is None:
        return None
    try:
        remote = json.loads(answer)
        if not isinstance(remote, dict):
            raise ValueError
    except ValueError:
        log.warning("Списки из Google-таблицы не прочитаны (ответ: %s): проверьте токен и адрес в .env",
                    answer[:40] or "пусто")
        return None
    return {key: clean_cells(remote[key]) if key in remote else seed[key] for key in LIST_KEYS}


def pick_tags(names: list[str], library: dict) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """The tags of a list that have a breakdown, as (title, rule lines) in the order of the list, each once; and the
    names that have none."""
    picked: dict[str, tuple[str, list[str]]] = {}
    unknown = []
    for name in names:
        if tag_key(name) in library:
            picked.setdefault(tag_key(name), library[tag_key(name)])
        else:
            unknown.append(name)
    return list(picked.values()), unknown


CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")  # a channel id; its case matters
CHANNEL_HANDLE = re.compile(r"@[\w.\-]+")
CHANNEL_URL = re.compile(r"(?i:(?:https?://)?(?:www\.|m\.)?youtube\.com)/"
                         r"(@[\w.\-]+|channel/UC[A-Za-z0-9_-]{22})(?:[/?#].*)?")


def channel_key(entry: str) -> str | None:
    """A channel of the black list of channels as one key: "@handle" casefolded, or the channel id as it is. The entry
    may be a channel url (`youtube.com/@handle` or `youtube.com/channel/UC...`, with or without scheme, `www.` or
    `m.`, anything after the channel, percent-encoded or not), a bare `@handle` or a bare channel id; None for anything
    else (the old `/c/name` and `/user/name` urls included: they name no handle)."""
    text = urllib.parse.unquote(str(entry).strip())
    url = CHANNEL_URL.fullmatch(text)
    key = url.group(1).removeprefix("channel/") if url else text
    if CHANNEL_ID.fullmatch(key):
        return key
    return key.casefold() if CHANNEL_HANDLE.fullmatch(key) else None


def load_lists(folder: Path) -> dict:
    """The lists a run uses: the phrases, their black list, the rule lines behind the tags of the black list of TA, the
    white list of TA as (title, rule lines) in priority order, and the black list of channels as its raw entries.

    With the Sheet set up they are what its "Списки" tab holds now (an empty phrase column does not count: the previous
    phrases stay), else those of the last good read, else the files. Never fatal.
    """
    library = read_tags(folder / TAGS_FILE)
    white_library = read_tags(folder / WHITE_TAGS_FILE)
    lists = file_lists(folder, library, white_library)
    if SHEETS_URL and SHEETS_TOKEN:
        lists = {**lists, **(cached_lists(folder) or {})}  # a cache from before the white list leaves it to the files
        pulled = pull_lists(lists, [title for title, _ in library.values()],
                            [title for title, _ in white_library.values()])
        if pulled is not None:
            if not pulled["keywords"]:
                log.warning("На вкладке «%s» нет ни одной фразы: беру прежние", LISTS_TAB)
            lists = {**pulled, "keywords": pulled["keywords"] or lists["keywords"]}
            try:
                (folder / LISTS_CACHE).write_text(json.dumps(lists, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError as err:
                log.warning("Не удалось записать %s (%s): при сбое таблицы возьму файлы", LISTS_CACHE, error_reason(err))
            log.info("Списки из вкладки «%s»: фраз %d, чёрный список %d, тегов ЦА %d, тегов белого списка %d",
                     LISTS_TAB, len(lists["keywords"]), len(lists["blacklist"]), len(lists["ta"]), len(lists["white"]))
    rules, unknown = expand_tags(lists["ta"], library)
    if unknown:
        log.warning("Теги ЦА без разбора не действуют: %s. Опишите их в %s", ", ".join(unknown), TAGS_FILE)
    white, white_unknown = pick_tags(lists["white"], white_library)
    if white_unknown:
        log.warning("Теги белого списка без разбора не действуют: %s. Опишите их в %s", ", ".join(white_unknown),
                    WHITE_TAGS_FILE)
    for entry in lists["channels"]:
        if channel_key(entry) is None:
            log.warning("Не понял запись чёрного списка каналов: %s", entry)
    return {"keywords": lists["keywords"], "blacklist": lists["blacklist"], "ta": rules, "white": white,
            "channels": lists["channels"]}


def hours_since_ok(folder: Path, now: datetime) -> float:
    path = folder / "last_ok.txt"
    if not path.exists():
        path.write_text(stamp(now), encoding="utf-8")  # the first attempt starts the clock
        return 0.0
    return (now - datetime.fromisoformat(path.read_text(encoding="utf-8-sig").strip())).total_seconds() / 3600


def pacific_offset(at: datetime) -> int:
    """Hours Pacific time is behind UTC at `at` (aware): 7 in summer time, from the second Sunday of March 10:00 UTC to the
    first Sunday of November 09:00 UTC, else 8. Done by hand: Windows has no time zone database."""
    at = at.astimezone(timezone.utc)
    march = datetime(at.year, 3, 8, 10, tzinfo=timezone.utc)
    march += timedelta(days=(6 - march.weekday()) % 7)
    november = datetime(at.year, 11, 1, 9, tzinfo=timezone.utc)
    november += timedelta(days=(6 - november.weekday()) % 7)
    return 7 if march <= at < november else 8


def quota_day_start(now: datetime) -> datetime:
    """The last midnight Pacific time before `now`, in UTC: Google refills the 100 search calls then, not 24 hours after use."""
    now = now.astimezone(timezone.utc)
    start = (now - timedelta(hours=pacific_offset(now))).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=8)
    return start - timedelta(hours=1) if pacific_offset(start) == 7 else start  # the offset of that midnight, not of `now`


def searches_today(con: sqlite3.Connection, now: datetime) -> int:
    """Search calls that earlier runs made since the last midnight Pacific time, from the funnel (the last 24 hours when
    PACIFIC_QUOTA_DAY is off)."""
    after, since = (">=", quota_day_start(now)) if PACIFIC_QUOTA_DAY else (">", now - timedelta(hours=24))
    return con.execute("SELECT COALESCE(SUM(searches), 0) FROM funnel WHERE run_at %s ?" % after, (stamp(since),)).fetchone()[0]


def same_quota_day(at: str, now: datetime) -> bool:
    """True when search pages bought at `at` (a stamp; "" = unknown) use up the searches of the quota day of `now`."""
    if not at:
        return True
    then = datetime.fromisoformat(at)
    return quota_day_start(then) == quota_day_start(now) if PACIFIC_QUOTA_DAY else now - then < timedelta(hours=24)


def api(endpoint: str, **params) -> dict:
    """One YouTube Data API call, after the pause. The single place every call goes through, so a 429 or a spent quota
    is made loud here, whoever asked. A call that fails for a reason that may pass is made again (RETRIES): a 5xx, a
    dropped or cut connection, a timeout, a page that is not JSON. A search never is: it is paid for even when it fails."""
    url = "https://www.googleapis.com/youtube/v3/%s?%s" % (endpoint, urllib.parse.urlencode(params))
    request = urllib.request.Request(url, headers={"X-Goog-Api-Key": API_KEY})
    tries = 1 if endpoint == "search" else 1 + RETRIES
    for attempt in range(tries):
        time.sleep(PAUSE * (1 + attempt))  # the owner's pace; a repeat waits longer
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                answer = json.load(response)
        except urllib.error.HTTPError as err:
            note_refusal(endpoint, err)
            if err.code < 500 or attempt == tries - 1:  # a refusal or a client error will not pass by itself
                raise
        except ValueError as err:
            if attempt == tries - 1:
                raise BadAnswer("answer is not JSON: %s" % err) from err
        except NETWORK_ERRORS:
            if attempt == tries - 1:
                raise
        else:
            CALLS[endpoint] += 1  # only a whole answer counts: a refused or cut one spent no quota
            return answer
        RETRIED[endpoint] += 1


def is_refusal(err: Exception) -> bool:
    """True for a 429 or a quota error: the API refuses for now, and the next call would only be refused too."""
    return isinstance(err, urllib.error.HTTPError) and (err.code == 429 or "quota" in error_reason(err).casefold())


def units_gone(err: Exception) -> bool:
    """True when the API says the day's units are spent: a quota error that is no 429 and names no per-minute limit
    (the search bucket answers with a 429, so it never counts)."""
    return is_refusal(err) and err.code != 429 and "perminute" not in error_reason(err).casefold()


def note_refusal(endpoint: str, err: urllib.error.HTTPError) -> None:
    """A 429 or a quota error is an ERROR line now, naming the limit and what to do, and a note that log_spend() repeats
    at the end of the run. Any other HTTP error is left to its caller. Not the day's units gone during the crawl: that
    is where the crawl ends, and crawl() says so."""
    if not is_refusal(err) or (IN_CRAWL and units_gone(err)):
        return
    reason = error_reason(err)  # remembered on the exception, so the callers can still ask
    note = "%s: HTTP %d, %s; до отказа запросов: поисковых %d, остальных %d; пауза %d с" % (
        endpoint, err.code, reason, CALLS["search"], sum(CALLS.values()) - CALLS["search"], PAUSE)
    REFUSALS.append(note)
    if "perminute" in reason.casefold():
        advice = "Лимит в минуту: увеличьте PAUSE в finder.py"
    elif "perday" in reason.casefold():
        advice = "Лимит в сутки: квота на сегодня израсходована, продолжайте завтра"
    else:
        advice = "Какой это лимит, ответ не сказал"
    log.error("Отказ API: %s. %s", note, advice)


def error_reason(err: Exception) -> str:
    """Short reason code only, never message text: the API reason of an HTTPError, else its status or class name.

    An HTTP error body can be read only once, so the answer is remembered on the exception (run() and main() both ask).
    """
    if not hasattr(err, "reason_code"):
        try:
            body = json.load(err)["error"]
            err.reason_code = str(body["errors"][0]["reason"])
            limits = [d["metadata"]["quota_limit"] for d in body.get("details", [])
                      if isinstance(d, dict) and "quota_limit" in d.get("metadata", {})]
            if limits:  # which limit refused: per day or per minute
                err.reason_code += " " + str(limits[0])
        except Exception:  # not an HTTPError, or an unreadable or unexpected error body
            err.reason_code = str(getattr(err, "code", type(err).__name__))
    return err.reason_code


def search_page(keyword, published_after, published_before, page_token=None):
    params = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
              "maxResults": 50, "publishedAfter": published_after, "publishedBefore": published_before, "q": keyword,
              "videoCategoryId": MUSIC_CATEGORY, "regionCode": "US", "relevanceLanguage": "en"}
    if page_token:
        params["pageToken"] = page_token
    response = api("search", **params)
    ids = []
    for item in response.get("items", []):
        try:
            video_id = item["id"]["videoId"]
        except BAD_ITEM:
            continue  # not a video, or malformed: nothing to collect
        if not isinstance(video_id, str) or not video_id:
            continue  # T0-FIX: malformed ids cannot be used in later API requests
        ids.append(video_id)
    total = (response.get("pageInfo") or {}).get("totalResults")
    return ids, response.get("nextPageToken"), total if isinstance(total, int) else None


def keep_search(folder: Path, found_by: dict, windows: dict, stage: dict) -> None:
    """Write every search page read so far to PENDING_FILE, so a run that dies before it saves them (a crash, a closed lid, a
    refusal in the next stage) does not lose paid searches: the next run reads them back (load_search). Never fatal."""
    if not (PENDING_FILE and found_by):
        return
    visits = {k: {"from": windows[k][0].isoformat(), "to": windows[k][1].isoformat(), "probe": windows[k][2],
                  "pages": stage["pages"][k], "head": stage["head"].get(k, len(ids)), "ended": k in stage["exhausted"],
                  "cut": k in stage["cut"], "at": stage.get("at", {}).get(k, ""), "ids": list(ids)}
              for k, ids in found_by.items()}
    tmp = folder / (PENDING_FILE + ".tmp")
    try:
        tmp.write_text(json.dumps(visits, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, folder / PENDING_FILE)
    except OSError as err:
        log.info("Не удалось записать %s (%s): при сбое страницы поиска этого запуска пропадут", PENDING_FILE, error_reason(err))
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:  # Windows: a held .tmp must not kill the run; it is overwritten next time
            pass


def load_search(folder: Path, searched: list[str]) -> dict[str, dict]:
    """The visits a run that died left in PENDING_FILE, for the phrases that are still searched; {} when there is no
    usable file."""
    if not PENDING_FILE:
        return {}
    try:
        data = json.loads((folder / PENDING_FILE).read_text(encoding="utf-8"))
        return {k: {"from": datetime.fromisoformat(v["from"]), "to": datetime.fromisoformat(v["to"]),
                    "probe": bool(v["probe"]), "pages": int(v["pages"]), "head": int(v["head"]),
                    "ended": bool(v["ended"]), "cut": bool(v["cut"]), "at": str(v.get("at") or ""),
                    "ids": [str(i) for i in v["ids"]]}
                for k, v in data.items() if k in searched}
    except (OSError, *BAD_ITEM):
        return {}


# Devanagari, then Gurmukhi to Malayalam. Left out on purpose: Bengali (0980-09FF), and the signs all scripts share,
# the om sign (0950) and the dandas (0964-0965), which a meditation title or a Bengali title has.
INDIC = re.compile("[\u0900-\u094f\u0951-\u0963\u0966-\u097f\u0a00-\u0d7f]")
# The letters Urdu has and Arabic and Persian do not. Not 06BE: in Kurdish and Uyghur that is a plain h.
URDU = re.compile("[\u0679\u0688\u0691\u06ba\u06c1\u06d2]")
SCRIPTS = {"in": INDIC, "pk": URDU}  # a script counts only while its country is on the list



def next_window(found, days, exhausted):
    """Whole days the next window of a phrase should cover, from its last window (`found` videos in `days` days)."""
    if not exhausted or days <= 0:
        return MIN_WINDOW_DAYS
    if found == 0:
        return MAX_WINDOW_DAYS
    return max(MIN_WINDOW_DAYS, min(MAX_WINDOW_DAYS, int(PAGE_FILL * days / found + 1e-9)))


def catch_up_days(length, found, days, exhausted):
    """Most days one window of a phrase may cover when the phrase is behind: about CATCH_UP_VIDEOS videos at its last rate."""
    if not exhausted or days <= 0:
        return length + 1
    if found == 0:
        return MAX_CATCH_UP_DAYS
    return min(MAX_CATCH_UP_DAYS, max(length + 1, int(CATCH_UP_VIDEOS * days / found + 1e-9)))


def cursor_after(visit):
    """{"cursor", "length", "wide", "cap"}: where a phrase goes on, given its last visit {from, to, found, exhausted, probe, cut}.
    length: whole days to wait for the next window; cap: the most days that window may cover (more, when the phrase is behind).
    - A probe that was a sample (not read to the end, or cut): the phrase starts again from the probe's start, one day at a time.
    - A visit that an error cut: the same stretch again.
    - A window of several days that was not read to the end: again from its start, but one day.
    wide: a complete window reached WIDE_FOUND videos per day, or an incomplete short window is sampled; probes are not wide."""
    days = (visit["to"] - visit["from"]).total_seconds() / 86400
    if visit["probe"] and (visit["cut"] or not visit["exhausted"]):
        return {"cursor": visit["from"], "length": MIN_WINDOW_DAYS, "wide": False, "cap": MIN_WINDOW_DAYS}
    if visit["cut"]:
        return {"cursor": visit["from"], "length": max(MIN_WINDOW_DAYS, math.ceil(days - 1e-9)),
                "wide": False, "cap": days if days > 0 else MIN_WINDOW_DAYS}
    if not visit["exhausted"] and not visit["probe"] and days > SPLIT_DAYS:
        return {"cursor": visit["from"], "length": MIN_WINDOW_DAYS, "wide": False, "cap": MIN_WINDOW_DAYS}
    length = next_window(visit["found"], days, visit["exhausted"])
    wide = not visit["probe"] and days > 0 and (
        (not visit["exhausted"] and days <= SPLIT_DAYS) or visit["found"] >= WIDE_FOUND * days)
    return {"cursor": visit["to"], "length": length, "cap": catch_up_days(length, visit["found"], days, visit["exhausted"]),
            "wide": wide}


def pages_wanted(days, probe, wide):
    """Pages a window may take to be read to the end."""
    if probe:
        return PROBE_PAGES
    if days > SPLIT_DAYS:
        return MAX_SEARCH_PAGES
    return 1 if wide else 2


def plan_visits(keywords, memory, weights, now, rng=random):
    """[(keyword, from, to, probe)], the phrase that has waited longest (times its weight) first.
    memory[k] = {"cursor": datetime, "length": days, "wide": bool, "cap": days} of a phrase with a past visit."""
    end = now - timedelta(hours=INDEX_LAG_HOURS)
    plan = []
    for keyword in dict.fromkeys(keywords):                        # a phrase written twice is searched once
        seen = memory.get(keyword)
        if seen is None:
            plan.append((NEW_PRIORITY, keyword, end - timedelta(days=FIRST_WINDOW_DAYS), end, True))
            continue
        waited = (end - seen["cursor"]).total_seconds() / 86400
        cursor = max(seen["cursor"], end - timedelta(days=MAX_LAG_DAYS))            # older than this is let go
        if seen["wide"]:
            cursor = max(cursor, end - timedelta(days=SPLIT_DAYS))                  # a sampled phrase: only its newest day is worth a page
        gap = (end - cursor).total_seconds() / 86400
        if gap < seen["length"] - DUE_SLACK_HOURS / 24 - 1e-9:
            continue                                                # not due yet
        stop = min(end, cursor + timedelta(days=seen["cap"]))
        plan.append((waited * weights.get(keyword, 1.0), keyword, cursor, stop, False))
    rng.shuffle(plan)                                              # equal ranks in random order: the sort is stable
    plan.sort(key=lambda item: item[0], reverse=True)
    return [(k, a, b, probe) for _, k, a, b, probe in plan]



def age_bucket(age):
    return sum(age >= edge for edge in AGE_EDGES)

def norms(rows):
    """{age class: (cap, mean)} from rows (age, views): cap = VIEW_CAP x the median views of the class; mean = the mean
    of the views cut at the cap. A class with fewer than MIN_REF videos has none."""
    by_bucket = defaultdict(list)
    for age, views in rows:
        by_bucket[age_bucket(age)].append(views)
    out = {}
    for bucket, views in by_bucket.items():
        if len(views) >= MIN_REF and (median := statistics.median(views)) > 0:
            cap = VIEW_CAP * median
            out[bucket] = (cap, sum(min(v, cap) for v in views) / len(views))
    return out

def ratio(age, views, table):
    """The video's views over the normal views of videos of its age (1.0 = normal); None when its age class has no norm."""
    entry = table.get(age_bucket(age))
    return None if entry is None else min(views, entry[0]) / entry[1]

def phrase_rate(t, typical):
    """Videos a day of a phrase, for key_score. From its windows read to the end, pulled to the typical rate as if it
    had K_DAYS more days of it; with no such window: the typical rate, or the biggest rate a window showed if that is more."""
    if t["ex_days"]:
        return (t["ex_found"] + K_DAYS * typical) / (t["ex_days"] + K_DAYS)
    return max(typical, t["best"])

def key_score(t, typical):
    """1.00 is a typical phrase. t: the running totals of the phrase (see phrase_rows)."""
    if t["ratio_n"] < MIN_SCORED or not typical:
        return 1.0
    views = (t["ratio_sum"] + K_VIEWS) / (t["ratio_n"] + K_VIEWS)
    score = views * math.sqrt(typical / max(phrase_rate(t, typical), typical / 4))
    return min(SCORE_MAX, max(1 / SCORE_MAX, score))

def weight_of(score):
    """How much key_score moves a phrase in the queue: from half to double."""
    return min(WEIGHT_MAX, max(WEIGHT_MIN, math.sqrt(score)))

def chance(n, k, p):
    """How often n videos, each an anomaly channel's with probability p, would hold k or more anomaly channels: P(X >= k), X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    return min(1.0, max(0.0, sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))))

def arch_base(anomalies, videos):
    """The usual anomaly channels a video: the figures of the last 30 days, with ARCH_PRIOR_VIDEOS videos at ARCH_PRIOR_RATE added."""
    return max(ARCH_BASE_MIN, (anomalies + ARCH_PRIOR_RATE * ARCH_PRIOR_VIDEOS) / (videos + ARCH_PRIOR_VIDEOS))

def is_archanomaly(core, days, anomalies, fresh, base):
    """(flag, chance). core: videos of the result set (None when it is not known to be complete); anomalies: anomaly channels among
    them; fresh: of those, channels no earlier run had stored. Small, a new anomaly in it, and more anomalies than luck explains."""
    if core is None or days <= 0 or core > SMALL_VIDEOS or core / days > SMALL_PER_DAY:
        return False, 1.0
    luck = chance(core, anomalies, base)
    return fresh >= 1 and luck <= ARCH_CHANCE, luck

def growth(history, to):
    """Videos a day in the last 14 days over the 14 before, for the windows of a known size that ended by `to`
    (history: [(window_to, core, days)] of the phrase, probe left out); "" when a period has under 10 days or the two
    have under 30 videos."""
    recent = [(n, d) for t, n, d in history if to - timedelta(days=14) < t <= to]
    before = [(n, d) for t, n, d in history if to - timedelta(days=28) < t <= to - timedelta(days=14)]
    d1, d2 = sum(d for _, d in before), sum(d for _, d in recent)
    n1, n2 = sum(n for n, _ in before), sum(n for n, _ in recent)
    if d1 < 10 or d2 < 10 or n1 + n2 < 30:
        return ""
    return 99.0 if n1 == 0 else round(min(99.0, (n2 / d2) / (n1 / d1)), 1)

FUNNEL_COLUMNS = ("run_at", "keyword", "found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified", "channels", "anomalies",
                  "cut", "searches", "window_from", "window_to", "probe", "exhausted", "let_go", "on_topic",
                  "views_n", "views_sum", "ratio_n", "ratio_sum", "new_anomalies", "crawl_anomalies",
                  "core", "core_anomalies", "core_fresh", "arch", "arch_luck", "head_found", "head_new", "deep_new")

STOP_WORDS = {"and", "the", "you", "your", "for", "with", "playlist", "music", "song", "songs", "mix"}   # a video need not hold these

TAIL_N, TAIL_HITS = 20, 1      # a visit's relevant results have run out when at most 1 of its last 20 holds the phrase's words

def phrase_words(keyword):
    """The words a video about the phrase should hold: letters and digits, 3 or more of them, not in STOP_WORDS."""
    words = re.findall(r"[^\W_]+", keyword.casefold())
    return [w for w in words if len(w) > 2 and w not in STOP_WORDS]

def holds_words(text, words):
    """True when the text has every one of the words (as parts of words: "guitar" is in "guitars")."""
    return all(w in text for w in words)

def topic_end(hits):
    """hits: for the results of one visit, in the order Google gave them, True where the video holds the phrase's words.
    When Google did not say the result set ended, this estimates it: the number of such videos if the relevant ones seem to
    have run out (at least 2 x TAIL_N results, at least one hit, at most TAIL_HITS hits among the last TAIL_N); else None."""
    if len(hits) < 2 * TAIL_N or not any(hits) or sum(hits[-TAIL_N:]) > TAIL_HITS:
        return None
    return sum(hits)

def funnel_rows(now, found_by, windows, stage, videos, big_ids, anomaly_ids, known, stopped, let_go, tables, prior):
    """(rows, views, flagged) for the INSERTs. rows: one tuple per phrase (the FUNNEL_COLUMNS), views: (run_at, video_id, age, views,
    full) tuples, flagged: {phrase: chance} of the archanomalies. `videos`: classify_videos' dicts after the black-list and TA
    passes ("bucket", "channel_id", "published_at", "views", "text"); `tables`: {1: the norms of videos read in windows that
    ended, 0: of sampled ones}; `prior`: (anomaly channels, videos) of the visits of the last 30 days in earlier runs.
    stage["head"][phrase]: how many of its videos the first page gave (the rest came from later pages)."""
    run_at = now.isoformat(timespec="seconds")
    facts, finders = {}, {}
    for keyword, ids in found_by.items():
        got = [videos.get(i, {"bucket": "live_or_bad"}) for i in ids]
        channels = {v["channel_id"] for v in got if v["bucket"] == "qualified"} & big_ids
        taken_back = bool(channels & stopped)                         # the channel check stopped before one of its channels
        ended = keyword in stage["exhausted"]
        words = phrase_words(keyword)
        hits = [bool(words) and "text" in v and holds_words(v["text"], words) for v in got]  # in the order Google gave them
        topic_size = topic_end(hits) if all("text" in v for v in got) else None
        core = None if taken_back or keyword in stage["cut"] else (len(got) if ended else topic_size)
        inside = {v["channel_id"] for v, h in zip(got, hits) if v["bucket"] == "qualified" and (ended or h)} & big_ids
        head = stage["head"].get(keyword, len(got))
        new = lambda part: {v["channel_id"] for v in part if v["bucket"] == "qualified"} & big_ids & (anomaly_ids - set(known))
        facts[keyword] = {"got": got, "channels": channels, "taken_back": taken_back, "hits": hits, "core": core,
                          "inside": inside & anomaly_ids if core is not None else set(),
                          "head": head, "head_new": new(got[:head]), "deep_new": new(got[head:]) - new(got[:head])}
        for channel in channels & (anomaly_ids - set(known)):
            finders.setdefault(channel, []).append(keyword)           # a new anomaly: every phrase that led to it
    credit = Counter()
    for channel, keywords in finders.items():
        for keyword in keywords:
            credit[keyword] += 1 / len(keywords)                      # shared equally: the order of the plan gives no one more
    base = arch_base(prior[0] + sum(len(f["inside"]) for f in facts.values()),
                       prior[1] + sum(f["core"] or 0 for f in facts.values()))
    rows, views, flagged = [], {}, {}
    for keyword, ids in found_by.items():
        f = facts[keyword]
        got, channels, taken_back, core = f["got"], f["channels"], f["taken_back"], f["core"]
        buckets = [v["bucket"] for v in got]
        start, stop, probe = windows[keyword]
        if taken_back and probe:
            continue                                                  # a probe that is not done leaves no row: it is made again
        if taken_back:
            stop = start                                              # the window is not done: it is searched again
        full = int(keyword in stage["exhausted"])
        days = (stop - start).total_seconds() / 86400
        fresh = len(f["inside"] - set(known))
        arch, luck = is_archanomaly(core, days, len(f["inside"]), fresh, base)
        if arch:
            flagged[keyword] = luck
        figures = [0, 0, 0, 0.0]                                      # videos with views, their views, videos with a norm, their ratios
        for v in got:
            if v["bucket"] != "qualified" or v.get("views") is None or taken_back:
                continue
            figures[0] += 1
            figures[1] += v["views"]
            if v.get("published_at") is None:
                continue
            age = max(0.0, (now - v["published_at"]).total_seconds() / 86400)
            if (r := ratio(age, v["views"], tables[full])) is not None:
                figures[2] += 1
                figures[3] += r
        rows.append((run_at, keyword, len(ids), buckets.count("blacklisted"), buckets.count("ta"), buckets.count("live_or_bad"),
                     buckets.count("too_short"), buckets.count("qualified"), len(channels), len(channels & anomaly_ids),
                     int(keyword in stage["cut"]), stage["pages"][keyword], start.isoformat(timespec="seconds"),
                     stop.isoformat(timespec="seconds"), int(probe), int(full and not taken_back),
                     let_go.get(keyword, 0.0), sum(f["hits"]), *figures,
                     round(credit[keyword], 4), 0.0, core, len(f["inside"]) if core is not None else None,
                     fresh if core is not None else None, int(arch), round(luck, 4) if arch else None,
                     *((f["head"], len(f["head_new"]), len(f["deep_new"])) if not taken_back else (None, None, None))))
        if not taken_back:
            for i, v in zip(ids, got):
                if v["bucket"] == "qualified" and v.get("views") is not None and v.get("published_at") is not None:
                    old = views.get(i)
                    views[i] = (run_at, i, max(0.0, (now - v["published_at"]).total_seconds() / 86400), v["views"],
                                max(full, old[4] if old else 0))
    return rows, list(views.values()), flagged



def fresh_totals():
    return {"run_at": "", "searches": 0, "found": 0, "views_n": 0, "views_sum": 0, "ratio_n": 0, "ratio_sum": 0.0,
            "ex_found": 0, "ex_days": 0.0, "best": 0.0, "new": 0.0}

def phrase_rows(con, until=None):
    """(rows, last). rows: one dict per visit of the funnel (rows of before this version have no window and are left out),
    oldest first, each with "days" and "t", the running totals of its phrase up to and including the visit.
    last: {keyword: totals after its last visit}. `until`: only visits at or before this run_at.
    A visit whose result set is known to be complete (row["core"] is not None) feeds ex_found / ex_days, the phrase's rate."""
    # ponytail: full scan of funnel per call, ~18k rows/year; add a run_at index or a cache when a run takes >2 s here
    con.row_factory = sqlite3.Row
    sql = "SELECT * FROM funnel WHERE window_from IS NOT NULL AND window_to IS NOT NULL" + ("" if until is None else " AND run_at <= ?")
    total, rows = defaultdict(fresh_totals), []
    for r in con.execute(sql + " ORDER BY run_at, keyword", () if until is None else (until,)):
        row = dict(r)
        row["searches"] = row["searches"] or 0
        row["days"] = (datetime.fromisoformat(row["window_to"]) - datetime.fromisoformat(row["window_from"])).total_seconds() / 86400
        t = total[row["keyword"]]
        t["run_at"] = row["run_at"]
        t["searches"] += row["searches"]
        t["found"] += row["found"]
        t["new"] += (row["new_anomalies"] or 0) + (row["crawl_anomalies"] or 0)  # as Итоги count the finds
        for key in ("views_n", "views_sum", "ratio_n", "ratio_sum"):
            t[key] += row[key] or 0
        if row["days"] > 0:
            t["best"] = max(t["best"], row["found"] / row["days"])
            if row["core"] is not None:
                t["ex_found"] += row["core"]
                t["ex_days"] += row["days"]
        row["t"] = dict(t)
        rows.append(row)
    return rows, dict(total)

def typical_rate(last):
    """The typical videos a day: the median over the phrases visited in the last ACTIVE_DAYS days that have a window with a known size."""
    if not last:
        return 0.0
    newest = max(t["run_at"] for t in last.values())
    since = (datetime.fromisoformat(newest) - timedelta(days=ACTIVE_DAYS)).isoformat(timespec="seconds")
    rates = [t["ex_found"] / t["ex_days"] for t in last.values() if t["run_at"] >= since and t["ex_days"]]
    return statistics.median(rates) if rates else 0.0

def visit_of(r):
    """The last visit of a phrase, as cursor_after takes it, from a row of phrase_rows."""
    return {"from": datetime.fromisoformat(r["window_from"]), "to": datetime.fromisoformat(r["window_to"]), "found": r["found"],
            "exhausted": bool(r["exhausted"]), "probe": bool(r["probe"]), "cut": bool(r["cut"])}

def search_memory(con):
    """(memory, weights) for the planner: where each phrase goes on, and how key_score moves it in the queue."""
    rows, last = phrase_rows(con)
    typical = typical_rate(last)
    newest = {}
    for row in rows:
        newest[row["keyword"]] = row
    memory = {k: cursor_after(visit_of(r)) for k, r in newest.items()}
    return memory, {k: weight_of(key_score(t, typical)) for k, t in last.items()}

def yield_cells(t, base):
    """Three of the last four cells of «Фразы», from the running totals `t` of a phrase (see phrase_rows): new anomalies
    (search and crawl, as Итоги count them) per 100 searches and per 1000 videos read, and "Урожай ×": the phrase's yield
    per search with YIELD_PRIOR_SEARCHES pseudo-searches at `base` added, over `base`, the new anomalies per search of the
    whole list (1.0 = an average phrase; empty while the list has found nothing)."""
    seen = t["searches"] + YIELD_PRIOR_SEARCHES
    return [round(100 * t["new"] / t["searches"], 1) if t["searches"] else None,
            round(1000 * t["new"] / t["found"], 1) if t["found"] else None,
            round((t["new"] + YIELD_PRIOR_SEARCHES * base) / seen / base, 2) if base and seen else None]

def phrase_sheet_of(con):
    """The tab «Фразы» as write_xlsx and push_sheets take a sheet: (name, widths, [head, *rows]). The block of the newest run
    lists every phrase visited in the last ACTIVE_DAYS days: the ones not searched in that run with "Поисков в запуске" 0."""
    rows, last = phrase_rows(con)
    typical = typical_rate(last)
    base = sum(t["new"] for t in last.values()) / max(1, sum(t["searches"] for t in last.values()))  # new anomalies per search, all phrases
    history, cells, last_to = defaultdict(list), {}, {}
    for row in rows:
        t, to = row["t"], datetime.fromisoformat(row["window_to"])
        if row["core"] is not None and not row["probe"] and row["days"] > 0:
            history[row["keyword"]].append((to, row["core"], row["days"]))
        last_to[row["keyword"]] = to
        score = key_score(t, typical)
        arch = bool(row["arch"])
        end = "да" if row["exhausted"] else ("по теме" if row["core"] is not None else "нет")
        luck = row["arch_luck"] if arch and row["arch_luck"] is not None else 1.0       # chance by luck, 1.0 when no flag
        cells[(row["run_at"], row["keyword"])] = {"arch": arch, "luck": luck, "score": score, "left": [
            t["searches"], t["found"], t["views_n"], round(t["views_sum"] / t["views_n"]) if t["views_n"] else None,
            round(t["ratio_sum"] / t["ratio_n"], 2) if t["ratio_n"] else None, round(score, 2)], "right": [
            row["searches"], label(row["window_from"]), label(row["window_to"]), end,
            round(row["core"] / row["days"], 1) if row["core"] is not None and row["days"] > 0 else None,
            round(row["new_anomalies"] or 0, 2), round(row["crawl_anomalies"] or 0, 2),
            "да (случайно в %.0f%%)" % (100 * luck) if arch else "",
            growth(history[row["keyword"]], to), *yield_cells(t, base),
            round(100 * row["channels"] / row["qualified"], 1) if row["qualified"] else None]}  # the channels of the visit
    con.row_factory = sqlite3.Row
    newest = (con.execute("SELECT MAX(run_at) FROM funnel").fetchone() or [None])[0]
    phrase_dates = {k: (first, latest) for k, first, latest in con.execute(
        "SELECT keyword, MIN(run_at), MAX(run_at) FROM funnel GROUP BY keyword")}
    added = {k: label(first)[:10] for k, (first, _) in phrase_dates.items()}
    out = []
    if newest:
        for r in con.execute("SELECT * FROM funnel ORDER BY run_at DESC, keyword"):
            c = cells.get((r["run_at"], r["keyword"]))
            out.append((r["run_at"], bool(c and c["arch"]), c["score"] if c else 0.0, r["keyword"], c["luck"] if c else 1.0,
                        [label(r["run_at"]), r["keyword"], added[r["keyword"]], *(c["left"] if c else [None] * 6), r["found"], r["blacklisted"],
                         r["ta"], r["live_or_bad"], r["too_short"], r["qualified"], r["channels"], r["anomalies"],
                         "да" if r["cut"] else "", *(c["right"] if c else [None] * 13)]))
        visited = {x[3] for x in out if x[0] == newest}
        active_since = (datetime.fromisoformat(newest) - timedelta(days=ACTIVE_DAYS)).isoformat(timespec="seconds")
        for keyword, (_, latest) in phrase_dates.items():
            if keyword not in visited and latest >= active_since:
                t = last.get(keyword, fresh_totals())
                score = key_score(t, typical)
                out.append((newest, False, score, keyword, 1.0,
                            [label(newest), keyword, added.get(keyword), t["searches"], t["found"], t["views_n"],
                             round(t["views_sum"] / t["views_n"]) if t["views_n"] else None,
                             round(t["ratio_sum"] / t["ratio_n"], 2) if t["ratio_n"] else None, round(score, 2),
                             *[None] * 9, 0, None, None, "", None, None, None, "",
                             growth(history[keyword], last_to.get(keyword, datetime.fromisoformat(latest))),
                             *yield_cells(t, base), None]))
    out.sort(key=lambda x: x[3])                                       # phrase, then the keys below (each sort is stable)
    out.sort(key=lambda x: -x[2])                                      # key_score, the big first
    out.sort(key=lambda x: x[4])                                       # the least likely by luck first (1.0 for the rest)
    out.sort(key=lambda x: not x[1])                                   # archanomalies first
    out.sort(key=lambda x: x[0], reverse=True)                         # newest run first
    return ("Фразы", PHRASE_WIDTHS, [PHRASE_HEAD, *(x[5] for x in out)])

def scorecard(con):
    """Lines for finder.log after every run: what the owner reads after a week and after a month."""
    rows, last = phrase_rows(con)
    if not rows:
        return []
    now = datetime.fromisoformat(rows[-1]["run_at"])
    age = lambda r: (now - datetime.fromisoformat(r["run_at"])).total_seconds() / 86400
    finds = lambda part: sum((r["new_anomalies"] or 0) + (r["crawl_anomalies"] or 0) for r in part)
    per100 = lambda part: 100 * finds(part) / max(1, sum(r["searches"] for r in part))      # per 100 searches
    per1000 = lambda part: 1000 * finds(part) / max(1, sum(r["found"] for r in part))        # per 1000 videos read
    regular = [r for r in rows if not r["probe"]]                      # the probe is a one-off stock of 30 days
    week, before = [r for r in regular if age(r) < 7], [r for r in regular if 7 <= age(r) < 14]
    lines = ["Итоги 1. Новых аномалий (поиск и обход, без проб): последние 7 суток %.0f, на 100 поисков %.1f (поисков %d); "
             "7 суток до них %.0f, на 100 поисков %.1f (поисков %d)" % (
                 finds(week), per100(week), sum(r["searches"] for r in week),
                 finds(before), per100(before), sum(r["searches"] for r in before))]
    rate = lambda r: last[r["keyword"]]["ex_found"] / last[r["keyword"]]["ex_days"] if last[r["keyword"]]["ex_days"] else None
    month = [r for r in regular if age(r) < 28]
    narrow = [r for r in month if rate(r) is not None and rate(r) <= NARROW_PER_DAY]
    wide = [r for r in month if r not in narrow]
    lines.append("Итоги 2. За 28 суток, узкие фразы (до %d видео в сутки) против остальных: новых аномалий на 1000 прочитанных видео "
                 "%.1f против %.1f; на 100 поисков %.1f против %.1f; находок всего %.0f против %.0f" % (
                     NARROW_PER_DAY, per1000(narrow), per1000(wide), per100(narrow), per100(wide), finds(narrow), finds(wide)))
    recent = [r for r in rows if age(r) < 7]
    by_topic = [r for r in recent if r["core"] is not None and not r["exhausted"]]
    newest_row = {}
    for r in rows:
        newest_row[r["keyword"]] = r
    end_now = now - timedelta(hours=INDEX_LAG_HOURS)
    behind = []                                                         # phrases more than a day overdue (a sampled one is never behind)
    for k, r in newest_row.items():
        m = cursor_after(visit_of(r))
        late = (end_now - m["cursor"]).total_seconds() / 86400 - m["length"]
        if age(r) < ACTIVE_DAYS and not m["wide"] and late > 1.0:
            behind.append((late, k))
    behind.sort()
    lines.append("Итоги 3. Окна за 7 суток (%d): кончились по словам Google %d; по теме, оценка %d; выборка (окно в сутки не дочитано) %d; "
                 "недочитано и взято заново %d; пропущено суток (пауза дольше %d суток) %.1f; отстают больше чем на сутки: %d фраз%s" % (
                     len(recent), sum(1 for r in recent if r["exhausted"]), len(by_topic),
                     sum(1 for r in recent if r["core"] is None and not r["probe"] and 0 < r["days"] <= SPLIT_DAYS),
                     sum(1 for r in recent if not r["exhausted"] and not r["probe"] and r["days"] > SPLIT_DAYS and r["core"] is None),
                     MAX_LAG_DAYS, sum(r["let_go"] or 0 for r in recent), len(behind),
                     "; больше всех %s, на %.0f" % (behind[-1][1], behind[-1][0]) if behind else ""))
    small = [r for r in rows if age(r) < 28 and r["core"] is not None and r["days"] > 0 and r["core"] <= SMALL_VIDEOS
             and r["core"] / r["days"] <= SMALL_PER_DAY]
    flags = sum(1 for r in small if r["arch"])
    lines.append("Итоги 4. Малых выдач за 28 суток %d, из них со свежей аномалией %d, архианомалий %d (%.0f%% малых)" % (
        len(small), sum(1 for r in small if (r["core_fresh"] or 0) >= 1), flags, 100 * flags / max(1, len(small))))
    latest = [r for r in rows if r["run_at"] == rows[-1]["run_at"] and r["found"] and r["on_topic"] is not None]
    share = [r["on_topic"] / r["found"] for r in latest if r["on_topic"] is not None]
    if share:
        low = sorted(latest, key=lambda r: r["on_topic"] / r["found"])[:3]
        lines.append("Итоги 5. В этом запуске все слова фразы есть у %.0f%% найденных видео; меньше всего у: %s" % (
            100 * sum(r["on_topic"] for r in latest) / sum(r["found"] for r in latest),
            ", ".join("%s (%.0f%%)" % (r["keyword"], 100 * r["on_topic"] / r["found"]) for r in low)))
    cut_run = (now - timedelta(days=14)).isoformat(timespec="seconds")
    _, old_last = phrase_rows(con, until=cut_run)
    old_typical = typical_rate(old_last)
    scores = sorted(((key_score(t, old_typical), k) for k, t in old_last.items()), reverse=True)
    third = len(scores) // 3
    if third >= 3:
        top, bottom = {k for _, k in scores[:third]}, {k for _, k in scores[-third:]}
        after = [r for r in regular if r["run_at"] > cut_run]
        a, b = [r for r in after if r["keyword"] in top], [r for r in after if r["keyword"] in bottom]
        lines.append("Итоги 6. key_score на %s: за следующие 14 суток верхняя треть фраз (%d) дала %.1f, нижняя (%d) %.1f новых аномалий "
                     "на 1000 прочитанных видео; находок в обеих третях %.0f (меньше 30 - вывода нет)" % (
                         cut_run[:10], third, per1000(a), third, per1000(b), finds(a) + finds(b)))
    grown, crawl = channel_lines(con, now)
    if grown:
        lines.append("Итоги 7. Каналы-находки, впервые увиденные 14-28 суток назад: %d; у %d подписчиков стало больше на 30%% и более; "
                     "без «*» при первой встрече %d" % grown)
    if crawl:
        lines.append("Итоги 8. Каналы-находки за 28 суток, впервые увиденные: поиском %d, обходом %d (доля обхода %.0f%%)" % crawl)
    deep = [r for r in rows if age(r) < 28 and not r["exhausted"] and not r["cut"] and r["searches"] >= 2 and r["head_found"] is not None]
    if deep:
        head, tail = sum(r["head_found"] for r in deep), sum(r["found"] - r["head_found"] for r in deep)
        head_new, tail_new = sum(r["head_new"] or 0 for r in deep), sum(r["deep_new"] or 0 for r in deep)
        lines.append("Итоги 9. Выдачи, не прочитанные до конца, за 28 суток (%d окон): первая страница: видео %d, новых аномалий %d (%.1f на 1000); "
                     "вторая и дальше: видео %d, новых аномалий %d (%.1f на 1000)" % (
                         len(deep), head, head_new, 1000 * head_new / max(1, head), tail, tail_new, 1000 * tail_new / max(1, tail)))
    spent = defaultdict(lambda: [0, 0.0])                              # per phrase of the last ACTIVE_DAYS days: searches, new anomalies
    for r in rows:
        if age(r) < ACTIVE_DAYS:
            spent[r["keyword"]][0] += r["searches"]
            spent[r["keyword"]][1] += (r["new_anomalies"] or 0) + (r["crawl_anomalies"] or 0)
    dead = sorted(((n, k) for k, (n, found) in spent.items() if DEAD_SEARCHES and n >= DEAD_SEARCHES and not found), reverse=True)
    if dead:
        lines.append("Итоги 10. Фразы, на которые за %d суток ушло %d поисков и больше без единой новой аномалии: %s; на них %d поисков из %d "
                     "(убирать ли их из списка, решаете вы)" % (
                         ACTIVE_DAYS, DEAD_SEARCHES, ", ".join("%s (%d)" % (k, n) for n, k in dead[:5]),
                         sum(n for n, _ in dead), sum(n for n, _ in spent.values())))
    reach = reach_counts(con, now)
    if reach:
        lines.append("Итоги 11. Каналы-находки, впервые увиденные 14-28 суток назад, по охвату топ-видео при первой встрече: "
                     "от %g просмотров на подписчика %d, у %d подписчиков стало больше на 30%% и более; меньше %d, у %d "
                     "(пока в группе меньше 30 каналов, вывода нет)" % (REACH_NORM, *reach))
    return lines

def reach_counts(con, now):
    """(channels with a reach of REACH_NORM or more, how many of them grew, the other channels, how many of them grew), or
    None: the channels first seen 14 to 28 days ago and seen again, split by the views of the top video per subscriber
    at the first sight, "grew" meaning 30 % more subscribers in the newest snapshot (as Итоги 7 count it). It tests
    whether the column «Охват», and so Heat, picks the channels that really go on growing."""
    first = {}
    for run_at, channel_id, subs, views in con.execute(
            "SELECT run_at, channel_id, subs, top_views FROM snapshots ORDER BY run_at"):
        if channel_id in first:
            first[channel_id][3:] = [run_at, subs]
        else:
            first[channel_id] = [run_at, subs, views / subs if views is not None and subs else None, run_at, subs]
    day = lambda n: (now - timedelta(days=n)).isoformat(timespec="seconds")
    mine = [v for v in first.values() if day(28) <= v[0] <= day(14) and v[3] > v[0] and v[2] is not None]
    hot = [v for v in mine if v[2] >= REACH_NORM]
    rest = [v for v in mine if v[2] < REACH_NORM]
    grown = lambda part: sum(1 for v in part if v[4] >= 1.3 * v[1])
    return (len(hot), grown(hot), len(rest), grown(rest)) if mine else None

def channel_lines(con, now):
    """(grown, crawl) for Итоги 7 and 8, each None when there is nothing to say.
    grown: (channels first seen 14 to 28 days ago and seen again, how many have 30 % more subscribers in their newest snapshot,
    how many had no «*» in the first: subscribers not above the top video's views). crawl: (found by search, found by the walk,
    the walk's share in %) among the channels first seen in the last 28 days."""
    first = {}
    for run_at, channel_id, subs, top_views, source in con.execute(
            "SELECT run_at, channel_id, subs, top_views, source FROM snapshots ORDER BY run_at"):
        if channel_id in first:
            first[channel_id][3:5] = [run_at, subs]
        else:
            first[channel_id] = [run_at, subs, top_views is None or top_views >= subs, run_at, subs, source or FROM_SEARCH]
    day = lambda n: (now - timedelta(days=n)).isoformat(timespec="seconds")
    mine = [v for v in first.values() if day(28) <= v[0] <= day(14) and v[3] > v[0]]
    grown = (len(mine), sum(1 for v in mine if v[4] >= 1.3 * v[1]), sum(1 for v in mine if v[2])) if mine else None
    recent = [v for v in first.values() if v[0] >= day(28)]
    walked = sum(1 for v in recent if v[5] != FROM_SEARCH)
    crawl = (len(recent) - walked, walked, 100 * walked / len(recent)) if recent else None
    return grown, crawl


def _clean_tag(value: str) -> str:
    value = " ".join(value.split()).casefold()
    while value and (value[0].isspace() or unicodedata.category(value[0]).startswith("P")):
        value = value[1:]
    while value and (value[-1].isspace() or unicodedata.category(value[-1]).startswith("P")):
        value = value[:-1]
    return " ".join(value.split())


# ponytail: tags only; add title n-grams when too few videos carry tags
def candidate_terms(video: dict) -> set[str]:
    """Return usable normalized tags from one video."""
    channel_title = _clean_tag(video.get("channel_title") or "")
    terms = set()
    for raw in video.get("tags") or []:
        if not isinstance(raw, str):
            continue
        term = _clean_tag(raw)
        words = term.split()
        if (not 3 <= len(term) <= 40 or not 1 <= len(words) <= 4
                or set(words) <= _STOP_WORDS or term.isdigit() or term == channel_title):
            continue
        terms.add(term)
    return terms


def suggest_rows(videos: dict, anomaly_ids: set, run_at: str) -> list[tuple]:
    """Return one hit row per qualified channel and anomaly-seeded term."""
    by_channel = {}
    seeded = set()
    for video in videos.values():
        if video.get("bucket") != "qualified":
            continue
        channel_id = video["channel_id"]
        terms = candidate_terms(video)
        by_channel.setdefault(channel_id, set()).update(terms)
        if channel_id in anomaly_ids:
            seeded.update(terms)

    rows = [(run_at, term, channel_id, int(channel_id in anomaly_ids))
            for channel_id, terms in by_channel.items()
            for term in terms & seeded]
    return sorted(rows, key=lambda row: (row[1], row[2]))


def suggest_terms(con, now, phrases: list[str], blocked) -> list[dict]:
    """The terms of the recent run window that at least SUGGEST_MIN_CHANNELS anomaly channels carry and that are neither
    a part of a phrase nor blocked, with their counts and "Чаще обычного ×", in no order."""
    start = stamp(now - timedelta(days=SUGGEST_DAYS))
    end = stamp(now)
    squash = (lambda text: re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())) if SUGGEST_SQUASH \
        else str.casefold  # the tag "outlawcountry" is the phrase "outlaw country"
    phrase_keys = [squash(phrase) for phrase in phrases]
    rows = con.execute(
        "SELECT term, COUNT(DISTINCT CASE WHEN anomaly = 1 THEN channel_id END), "
        "COUNT(DISTINCT channel_id) FROM suggest_hits WHERE run_at >= ? AND run_at <= ? GROUP BY term",
        (start, end),
    )
    seeded, everyone = con.execute(
        "SELECT COUNT(DISTINCT CASE WHEN anomaly = 1 THEN channel_id END), COUNT(DISTINCT channel_id) "
        "FROM suggest_hits WHERE run_at >= ? AND run_at <= ?", (start, end)).fetchone()
    usual = max(seeded, 1) / max(everyone, 1)  # the anomaly share of all the channels that share a tag with an anomaly
    out = []
    for term, anomaly_channels, channels in rows:
        term = term.casefold()
        if any(squash(term) in key for key in phrase_keys) or blocked(term):
            continue
        if anomaly_channels < SUGGEST_MIN_CHANNELS:
            continue
        lift = (anomaly_channels + SUGGEST_PRIOR * usual) / (channels + SUGGEST_PRIOR) / usual
        out.append({"term": term, "added": "", "anomaly_channels": anomaly_channels, "channels": channels,
                    "share": anomaly_channels / channels, "lift": lift, "example_url": ""})
    return out


def suggestions(con, now, phrases: list[str], blocked, auto=()) -> list[dict]:
    """Summarize terms by distinct channels in the recent run window. The terms in `auto` (added to the search list by
    the finder itself) are kept beyond SUGGEST_TOP."""
    start = stamp(now - timedelta(days=SUGGEST_DAYS))
    keep_start = stamp(now - timedelta(days=SUGGEST_KEEP_DAYS))
    end = stamp(now)
    out = suggest_terms(con, now, phrases, blocked)
    order = ((lambda row: (-row["lift"], -row["anomaly_channels"], row["term"])) if SUGGEST_BY_LIFT
             else (lambda row: (-row["anomaly_channels"], -row["share"], row["term"])))
    out = [row for n, row in enumerate(sorted(out, key=order)) if n < SUGGEST_TOP or row["term"] in auto]
    for row in out:
        first_run = con.execute(
            "SELECT MIN(run_at) FROM suggest_hits WHERE term = ? AND run_at >= ? AND run_at <= ?",
            (row["term"], keep_start, end),
        ).fetchone()[0]
        row["added"] = label(first_run)[:10] if first_run else ""
        snapshot = con.execute(
            "SELECT url FROM snapshots WHERE run_at <= ? AND channel_id IN ("
            "SELECT channel_id FROM suggest_hits WHERE term = ? AND anomaly = 1 AND run_at >= ? AND run_at <= ?) "
            "ORDER BY run_at DESC, channel_id LIMIT 1",
            (end, row["term"], start, end),
        ).fetchone()
        row["example_url"] = snapshot[0] if snapshot else ""
    return out


def suggest_sheet_of(con, now, phrases, blocked) -> tuple:
    """Build the suggestions tab rows and display widths. A term the finder added to the search list itself stays on the
    tab, with the day it was added in "В поиске с"."""
    auto = {term: label(at)[:10] for term, at in con.execute("SELECT term, added_at FROM auto_keys")}
    rows = [[row["term"], row["added"], row["anomaly_channels"], row["channels"], f"{row['share']:.0%}",
             row["example_url"], round(row["lift"], 1), auto.get(row["term"], "")]
            for row in suggestions(con, now, [p for p in phrases if p.casefold() not in auto], blocked, auto)]
    return "Подсказки", SUGGEST_WIDTHS, [SUGGEST_HEAD, *rows]


def spaced(text: str) -> str:
    """A phrase as " word word " in one spelling (case, Unicode form, punctuation and ё/е do not matter): `spaced(a) in
    spaced(b)` tests for a whole-word part."""
    return " %s " % " ".join(re.findall(r"\w+", tag_key(unicodedata.normalize("NFKC", text))))


def pick_auto_keys(con, now, phrases: list[str], blocked) -> list[dict]:
    """The suggestions that become search phrases (see the AUTO_KEYS_* constants), the hottest first: not blocked, not part
    of the list (a term holding a phrase as whole words counts as the phrase), no glued hashtag, and no term whose anomaly
    channels are mostly those of an auto key (a tag-stuffing channel network wears dozens of tags)."""
    start, end = stamp(now - timedelta(days=SUGGEST_DAYS)), stamp(now)
    have = [spaced(p) for p in phrases] + [spaced(t) for (t,) in con.execute("SELECT term FROM auto_keys")]
    room = AUTO_KEYS_MAX - sum(1 for (t,) in con.execute("SELECT term FROM auto_keys") if not blocked(t))  # a key the owner black-listed frees its place
    taken = {c for (c,) in con.execute(
        "SELECT DISTINCT channel_id FROM suggest_hits WHERE anomaly = 1 AND run_at >= ? AND run_at <= ? "
        "AND term IN (SELECT term FROM auto_keys)", (start, end))}  # the channels of the auto keys of earlier runs
    picked = []
    for row in sorted(suggest_terms(con, now, phrases, blocked),
                      key=lambda r: (-r["lift"], -r["anomaly_channels"], r["term"])):
        term = row["term"]
        if len(picked) >= min(AUTO_KEYS_PER_RUN, room):
            break
        if (row["anomaly_channels"] < AUTO_KEYS_MIN_CHANNELS or row["lift"] < AUTO_KEYS_MIN_LIFT
                or (" " not in term and len(term) > AUTO_KEYS_GLUED) or any(key in spaced(term) for key in have)):
            continue
        channels = {c for (c,) in con.execute(
            "SELECT DISTINCT channel_id FROM suggest_hits WHERE term = ? AND anomaly = 1 AND run_at >= ? AND run_at <= ?",
            (term, start, end))}
        views = [v for c in channels for (v,) in con.execute(
            "SELECT top_views FROM snapshots WHERE channel_id = ? AND top_views IS NOT NULL ORDER BY run_at DESC LIMIT 1", (c,))]
        if not views or statistics.median(views) < AUTO_KEYS_MIN_VIEWS or len(channels & taken) >= AUTO_KEYS_OVERLAP * len(channels):
            continue
        taken |= channels
        picked.append({**row, "median_views": int(statistics.median(views))})
    return picked


def add_auto_keys(con, now, phrases: list[str], blocked) -> list[dict]:
    """Store what pick_auto_keys picks (they are searched from the next run on) and log the run's line about it."""
    picked = pick_auto_keys(con, now, phrases, blocked)
    with con:
        con.executemany("INSERT OR IGNORE INTO auto_keys (term, added_at, anomaly_channels, lift, median_views) VALUES (?, ?, ?, ?, ?)",
                        [(r["term"], stamp(now), r["anomaly_channels"], r["lift"], r["median_views"]) for r in picked])
    log.info("Авто-ключи: добавлено %d%s; всего %d (убрать лишний: чёрный список ключей на вкладке «%s»)", len(picked),
             ": " + ", ".join("%s (%d кан., ×%.1f)" % (r["term"], r["anomaly_channels"], r["lift"]) for r in picked) if picked else "",
             con.execute("SELECT COUNT(*) FROM auto_keys").fetchone()[0], LISTS_TAB)
    return picked


def auto_keys_of(folder: Path, keywords: list[str]) -> list[str]:
    """The search phrases the finder added by itself (table auto_keys), oldest first, except those the list has already."""
    if not (folder / "finder.db").exists():
        return []
    have = {spaced(k) for k in keywords}
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        return [t for (t,) in con.execute("SELECT term FROM auto_keys ORDER BY added_at, term") if spaced(t) not in have]


def log_scorecard() -> None:
    """Log the scorecard; a reporting failure is a warning and never fails the run."""
    if not (BASE / "finder.db").exists():
        return
    try:
        with closing(sqlite3.connect(BASE / "finder.db")) as con:
            prepare(con)
            for line in scorecard(con):
                log.info(line)
    except Exception as err:
        log.warning("Итоги не посчитаны: %s", err)


def parse_ta(lines: list[str]) -> dict:
    """The black list of TA from the rule lines behind its tags (tags_ta.txt): country codes, language codes and whole-word terms."""
    codes = {"страна": set(), "язык": set()}
    terms = []
    for line in lines:
        kind, colon, value = line.partition(":")
        kind, value = kind.strip().casefold(), value.strip().casefold()
        if colon and kind in codes:
            if value:  # an empty code must never match everything
                codes[kind].add(value)
        elif re.search(r"\w", line):  # a term of only "-" or "|" would match half of all titles
            terms.append(line.strip())  # any other line, a colon in it or not, is a term
    words = re.compile("(?<!\\w)(?:%s)(?!\\w)" % "|".join(map(re.escape, terms)), re.IGNORECASE) if terms else None
    return {"countries": codes["страна"], "languages": codes["язык"], "words": words}


NO_TA = parse_ta([])


def ta_hit(ta: dict, text: str, langs=()) -> bool:
    """True when the black list names a language tag (or its region), a script or a word of the text."""
    for tag in langs:
        if tag:
            language, *regions = str(tag).casefold().split("-")
            if language in ta["languages"] or not ta["countries"].isdisjoint(regions):
                return True
    return (any(rx.search(text) for code, rx in SCRIPTS.items() if code in ta["countries"])
            or (ta["words"] is not None and ta["words"].search(text) is not None))


def white_rank(white: list, text: str, langs=(), country: str | None = None) -> int:
    """Where the text belongs on the white list `white`, a list of (title, parsed rules) with the most important tag
    first: the index of the first tag that the text or a language tag hits (as ta_hit does) or that lists the profile
    country (unlike the black list, the country in a channel's profile counts here); len(white) when no tag does."""
    country = country.casefold() if isinstance(country, str) else ""
    for index, (_, rules) in enumerate(white):
        if ta_hit(rules, text, langs) or (country and country in rules["countries"]):
            return index
    return len(white)


def white_title(white: list, rank: int) -> str | None:
    """The title of the white-list tag at this rank, None for the rank past the list: no tag."""
    return white[rank][0] if rank < len(white) else None


def classify_videos(video_ids: list[str], blacklist: list[str], ta: dict | None = None) -> dict[str, dict]:
    """Every video that parsed, by id, with its bucket: blacklisted, ta, live_or_bad, too_short or qualified."""
    terms = [term.casefold() for term in blacklist]
    ta = NO_TA if ta is None else ta
    found, skipped = {}, []
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,snippet,statistics", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            vid = "?"
            try:  # real items sometimes lack fields (a duration, say): such an item is skipped and logged below
                vid = str(v["id"])
                snippet = v["snippet"]
                channel_id, title = snippet["channelId"], snippet["title"]
                channel_title = snippet.get("channelTitle", "")
                text = (title + " " + channel_title).casefold()
                tags = list(map(str, snippet.get("tags") or []))
                full_text = " ".join([title, channel_title, str(snippet.get("description") or ""), *tags]).casefold()
                try:
                    views = int(v["statistics"]["viewCount"])
                except BAD_ITEM:
                    views = None  # the count is hidden
                duration = 0  # only read for items that are neither blacklisted, ta nor live
                if any(term in text for term in terms):
                    bucket = "blacklisted"
                elif ta_hit(ta, " ".join([title, channel_title, *map(str, snippet.get("tags") or [])]),
                            [snippet.get("defaultLanguage"), snippet.get("defaultAudioLanguage")]):
                    bucket = "ta"
                elif snippet.get("liveBroadcastContent", "none") != "none":
                    bucket = "live_or_bad"
                else:
                    duration = parse_duration(v["contentDetails"]["duration"])
                    bucket = "qualified" if duration >= MIN_DURATION else "too_short"
                found[vid] = {"channel_id": channel_id, "title": title, "duration": duration, "bucket": bucket,
                              "published_at": utc(snippet.get("publishedAt")), "views": views, "text": full_text,
                              "tags": tags, "channel_title": channel_title}
            except BAD_ITEM:
                skipped.append(vid)
    if skipped:
        log.info("Пропущено видео без нужных полей: %d, первые 10: %s", len(skipped), ",".join(skipped[:10]))
    return found


def big_channels(channel_ids: list[str], ta: dict | None = None, white: list = ()) -> tuple[list[dict], set[str]]:
    """The channels that can be anomalies, and the ids of those the black list of TA flagged, whatever their size.

    Each candidate also has "white", its rank on the white list (len(white) = none), and "music", False only when
    YouTube lists topics for the channel and none of them is music.
    """
    ta = NO_TA if ta is None else ta
    big, flagged, skipped = [], set(), []
    for i in range(0, len(channel_ids), 50):
        response = api("channels", part="snippet,statistics,contentDetails,topicDetails",
                       id=",".join(channel_ids[i:i + 50]))
        for ch in response.get("items", []):
            cid = "?"
            try:  # a channel with missing or invalid fields is skipped and logged below
                cid = str(ch["id"])
                snippet = ch["snippet"]
                if ta_hit(ta, snippet["title"], [snippet.get("defaultLanguage")]):
                    flagged.add(cid)
                    continue
                stats = ch["statistics"]
                subs = int(stats.get("subscriberCount", 0))  # absent when the count is hidden
                video_count = int(stats.get("videoCount", 0))
                created = datetime.fromisoformat(snippet["publishedAt"])  # the channel's creation
                if not stats.get("hiddenSubscriberCount", False) and subs >= MIN_SUBS:
                    custom = snippet.get("customUrl", "")
                    path = custom if isinstance(custom, str) and custom.startswith("@") else "channel/" + cid
                    topics = (ch.get("topicDetails") or {}).get("topicCategories")
                    about = snippet["title"] + " " + str(snippet.get("description") or "")
                    big.append({"channel_id": cid, "title": snippet["title"], "subs": subs,
                                "video_count": video_count, "created": created, "views": count(stats.get("viewCount")),
                                "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                                "url": "https://www.youtube.com/" + path,
                                "white": white_rank(white, about, [snippet.get("defaultLanguage")],
                                                    snippet.get("country")),
                                "music": not topics or any("music" in str(t).casefold() for t in topics)})
            except BAD_ITEM:
                skipped.append(cid)
    if skipped:
        log.info("Пропущено каналов без нужных полей: %d, первые 10: %s", len(skipped), ",".join(skipped[:10]))
    return big, flagged


def long_uploads(uploads_id: str, cutoff: datetime | None = None) -> list[tuple[str, str | None]] | None:
    """The channel's long videos, newest first, as (video id, the date it was published or None): what YouTube's
    "Videos" tab shows, so Shorts and live streams are never in it. They are read from the channel's long-form
    playlist, "UULF" + the rest of the id of its uploads playlist ("UU...").

    None when the channel does not fit: that playlist is not found (a 404: no long videos) or is empty, its
    `totalResults` (when a whole number) or the items read reach MAX_VIDEOS, or, only with a `cutoff`, a video was
    published on or before it. The reading then stops right there, so one call rejects most old channels (an old channel
    must have shown its first video after the cutoff). A malformed item is skipped; one without a usable date is kept
    with None and never rejects.
    """
    # ponytail: the UULF playlist is undocumented; if YouTube drops it every channel reads as having no long videos
    # (log_spend() shouts when none is read and many are missing)
    params = {"part": "contentDetails", "playlistId": "UULF" + uploads_id[2:], "maxResults": 50}
    found: list[tuple[str, str | None]] = []
    for _ in range(MAX_VIDEOS // 50 + 2):  # a page without items but with a token cannot loop
        try:
            response = api("playlistItems", **params)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                LONG_PLAYLISTS["missing"] += 1
                return None
            raise
        if "pageToken" not in params:
            LONG_PLAYLISTS["read"] += 1  # a playlist is counted once, not once per page
        try:
            total = response["pageInfo"]["totalResults"]
        except BAD_ITEM:
            total = None
        if isinstance(total, int) and total >= MAX_VIDEOS:
            return None
        for item in response.get("items", []):
            try:
                details = item["contentDetails"]
                video_id = details["videoId"]
                published = details.get("videoPublishedAt")
            except BAD_ITEM:
                continue  # a malformed item is skipped, never fatal
            if not (isinstance(video_id, str) and video_id):
                continue  # no video id: not a video
            when = utc(published)
            if cutoff is not None and when is not None and when <= cutoff:
                return None  # the channel's first video is not recent: no need to read on
            found.append((video_id, published if when else None))
        if len(found) >= MAX_VIDEOS:
            return None
        if not response.get("nextPageToken"):
            return found or None
        params["pageToken"] = response["nextPageToken"]
    return None  # the page cap hit with pages left: far too many videos


def top_video(video_ids: list[str], ta: dict | None = None, white: list = ()) -> dict:
    """What the uploads say about their channel. {"ta": True} when any of them, whatever its length, hits the black
    list of TA: the channel is then out. Otherwise a dict with "white", the best rank on the white list over all the
    uploads (title and tags, whatever their length or category), and, when there is one, the most viewed upload of
    20 minutes or longer in the music category (the first wins a tie) as "title", "views" and "published_at", as of
    now, and the "median" views of all such uploads."""
    ta = NO_TA if ta is None else ta
    best, rank, views_all = {}, len(white), []
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,statistics,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            try:
                duration = parse_duration(v["contentDetails"]["duration"])
                views = int(v["statistics"]["viewCount"])
                snippet = v["snippet"]
                title, published_at = snippet["title"], snippet["publishedAt"]
                langs = [snippet.get("defaultLanguage"), snippet.get("defaultAudioLanguage")]
                text = " ".join([title, *map(str, snippet.get("tags") or [])])
                if ta_hit(ta, text, langs):
                    return {"ta": True}
                rank = min(rank, white_rank(white, text, langs))
            except BAD_ITEM:
                continue  # a malformed item is skipped, never fatal
            if duration >= MIN_DURATION and snippet.get("categoryId") == MUSIC_CATEGORY:
                views_all.append(views)
                if not best or views > best["views"]:
                    best = {"title": title, "views": views, "published_at": published_at,
                            "likes": count(v["statistics"].get("likeCount"))}
    return {**best, **({"median": statistics.median_low(views_all)} if views_all else {}), "white": rank}


def check_channel(ch: dict, cutoff: datetime, ta: dict | None, white: list) -> dict | None:
    """The one check of a candidate (a big_channels dict), shared by the search stage and the crawl. A young channel
    (created after `cutoff`) has all its long videos read; an old one only while its first long video is under
    MAX_AGE_DAYS old (see long_uploads). None when it does not fit: no long videos, MAX_VIDEOS or more of them, or an
    old channel whose first video is too old or undated. {"ta": True} when any long upload hits the black list of TA.
    Otherwise {"videos": how many long videos it has, "oldest": the date of the first of them as a stamp (None if none
    is dated), "top": top_video's answer, "white": the better white rank of the channel and its long uploads}.

    Network errors propagate: each caller has its own policy for them.
    """
    young = ch["created"] > cutoff
    uploads = long_uploads(ch["uploads"], None if young else cutoff)
    if not uploads:
        return None
    dates = [when for _, published in uploads if (when := utc(published))]
    if not (young or dates):
        return None  # an old channel's first video cannot be shown to be recent
    # ponytail: only long videos are read, so a Short never reaches the black list of TA or the white rank
    top = top_video([video_id for video_id, _ in uploads], ta, white)
    if top.get("ta"):
        return {"ta": True}
    return {"videos": len(uploads), "oldest": stamp(min(dates).astimezone(timezone.utc)) if dates else None,
            "top": top, "white": min(ch["white"], top["white"])}


def featured_channels(channel_id: str) -> list[str]:
    """The ids of the channels this channel features in its channel sections, in order, each once, never itself; an
    empty list when the channel is not found (404) or features nobody. One unit, and none of the search quota."""
    try:
        response = api("channelSections", part="contentDetails", channelId=channel_id)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return []
        raise
    ids: dict[str, None] = {}  # an ordered set
    for item in response.get("items", []):
        try:  # a section of playlists has no "channels"
            ids.update((str(cid), None) for cid in item["contentDetails"].get("channels") or [] if cid)
        except BAD_ITEM:
            continue  # a malformed item is skipped, never fatal
    ids.pop(channel_id, None)
    return list(ids)


PLAYLIST_CAP = 6  # playlists of one channel the walk reads, of the up to 50 it has (the first ones the API lists); 0 = all


def playlist_channels(channel_id: str) -> list[str]:
    """The ids of the channels whose videos this channel keeps in its own playlists, in order, each once, never itself:
    a mix of other people's songs leads to channels the featured links never name. One unit for the list of playlists
    and one per playlist read, none of the search quota: at most PLAYLIST_CAP playlists are read. A playlist that is gone
    or private (404, 403) is skipped."""
    # ponytail: the first PLAYLIST_CAP playlists in the API's order and the first 50 videos of each; raise the cap if
    # new channels hide deeper
    try:
        response = api("playlists", part="id", channelId=channel_id, maxResults=50)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return []
        raise
    ids: dict[str, None] = {}  # an ordered set
    for playlist in response.get("items", [])[:PLAYLIST_CAP or None]:
        try:
            items = api("playlistItems", part="snippet", playlistId=playlist["id"], maxResults=50).get("items", [])
        except urllib.error.HTTPError as err:
            if err.code in (403, 404) and not is_refusal(err):
                continue
            raise
        except BAD_ITEM:
            continue
        for item in items:
            try:
                owner = item["snippet"].get("videoOwnerChannelId")  # absent for a deleted or private video
            except BAD_ITEM:
                continue
            if owner:
                ids[str(owner)] = None
    ids.pop(channel_id, None)
    return list(ids)


def resolve_channels(entries) -> set[str]:
    """The ids of the channels on the black list of channels, from its raw entries (see channel_key; an entry that is
    none of its forms is skipped, load_lists has already named it). An id is taken as it is; each handle is looked up
    once, with channels.list (one unit). A handle that no channel has is a warning, and so is a network error (the
    entry is then skipped for this run; a refusal is already loud from api()). No entries, no call."""
    # ponytail: every handle is looked up on every run (1 unit and one PAUSE each); keep the ids in the lists cache if
    # the list ever grows to hundreds
    ids: set[str] = set()
    handles: dict[str, None] = {}  # an ordered set: each handle once
    for entry in entries:
        key = channel_key(entry)
        if key is not None and key.startswith("@"):
            handles[key] = None
        elif key is not None:
            ids.add(key)
    for handle in handles:
        try:
            items = api("channels", part="id", forHandle=handle).get("items") or []
        except NETWORK_ERRORS as err:
            log.warning("Канал из чёрного списка каналов не проверен: %s (%s); в этом запуске он не исключён",
                        handle, error_reason(err))
            continue
        try:
            ids.add(str(items[0]["id"]))
        except (IndexError, *BAD_ITEM):
            log.warning("Канал из чёрного списка каналов не найден: %s", handle)
    return ids


CRAWL_HEAT = True  # open the channels near an anomaly first, after the white rank; False = the plain order


def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist: list[str], ta: dict, white: list,
          cutoff: datetime, run_at: str, credit: Counter | None = None, folder: Path | None = None) -> int:
    """Walk outward from the found channels through the channels they feature, and save the new anomalies it meets:
    channels that pass check_channel (young, or old with a first long video under 90 days ago) and have a 20+ minute
    music upload, which the search phrases never turned up. Returns how many it saved.

    `seeds` are (channel id, url, white rank, young, roots) of the channels the search stage ended with; `roots` are
    the phrases whose videos led to the channel. `seen` holds every channel id already looked at and grows with every id
    the walk meets, so nothing is checked twice. The queue serves
    the white list first (the best rank), then the channels near an anomaly (heat 0: a channel that was ever an anomaly;
    1: one an anomaly links to; 2: the rest), then young channels before old, then the shallow before the deep. A channel
    that passes channels.list is walked on from while CRAWL_DEPTH has steps left and YouTube does not rule out music for
    it; young or old, since an old channel may feature young ones, and an old channel that fails its check (it has no
    anomaly in it) is walked on from all the same. A hit of the black list of TA, a black-listed title of its top video,
    and a young channel without long videos stop both saving and walking. The row of every anomaly is committed at once,
    so whatever stops the walk, even a killed process, keeps what it found.

    Each queued channel is kept in the table `crawled` with the time its featured links and its playlists were last
    read. A channel is opened only when one of them is due (never read, or read REVISIT_DAYS days ago): its links when
    they are due, and its playlists (playlist_channels) when they are due and the links gave no channel not met before.
    Unread links go first. The channels of the table that are due join the seeds, so a channel the walk left
    unreached is walked by the next run, and a channel of the table is never checked again as a new one.

    The walk goes on until the day's units are gone: it has no limit of units, and none of time (CRAWL_MINUTES) or of
    channels without a find (CRAWL_DRY) while those two are 0. It stops when the queue is empty, when the day's units
    are gone (units_gone(): the normal end, said once in the last log line), on another refusal (a 429: api() has
    already made it loud), after CRAWL_ERRORS_IN_A_ROW other errors in a row, or on the owner's command: Ctrl-C, or
    the file STOP_FILE in `folder` (looked for before each channel, deleted when honoured). Whatever ends it, the rows
    found are committed already and the run goes on to save the workbook and the Sheet; the channel in hand stays due
    for the next run. One such error, a 403
    on a suspended channel, a private playlist, a 500 or a timeout, only costs the channel it hit: opening a channel
    (its sections and its kids' channels.list) and checking a kid (long uploads and top video) are separate steps, and
    a failed one is skipped and counted (a young kid is then dropped, an old one still walked on from). Any step that
    works breaks the streak.
    """
    # ponytail: only channels that pass big_channels (1000+ subscribers, visible count) are walked on from; the crawl
    # has no row in the funnel of "Фразы"
    terms = [term.casefold() for term in blacklist]
    # T0-FIX: an older anomaly can be found through a new seed; it is rechecked but is not a new crawl discovery.
    previously_stored = {cid for (cid,) in con.execute("SELECT DISTINCT channel_id FROM snapshots")}
    hot = set(previously_stored)  # the anomalies so far, this run's included: the channels near them are the likeliest finds
    read = {cid: (links, lists) for cid, links, lists in con.execute(
        "SELECT channel_id, links_at, playlists_at FROM crawled")}
    since = datetime.fromisoformat(run_at) - timedelta(days=REVISIT_DAYS)
    due = lambda at: at is None or datetime.fromisoformat(at) < since
    seen.update(read)  # a channel met on an earlier run is walked from the table, never checked again as new
    queue: list[tuple] = []
    counter = itertools.count()  # ties go to the earlier one, and the ids are never compared

    def push(channel_id, url, rank, young, depth, roots, parent=None):
        """Queue a channel whose links or playlists are due: the unread links first, then the playlists. It goes to the
        table at once, so a channel the budget leaves unreached waits there for the next run."""
        links, lists = read.get(channel_id, (None, None))
        if due(links) or due(lists):
            heat = 2 if not CRAWL_HEAT else 0 if channel_id in hot else 1 if parent in hot else 2
            heapq.heappush(queue, (not due(links), rank, heat, not young, depth, next(counter), channel_id, url, roots))
            with con:
                con.execute("INSERT OR IGNORE INTO crawled (channel_id, url, rank, young, parent) VALUES (?, ?, ?, ?, ?)",
                            (channel_id, url, rank, int(young), parent))

    for channel_id, url, rank, young, roots in seeds:
        push(channel_id, url, rank, young, 0, roots)
    seeded = {seed[0] for seed in seeds}
    for channel_id, url, rank, young, parent in con.execute(
            "SELECT channel_id, url, rank, young, parent FROM crawled").fetchall():
        if channel_id not in seeded:
            push(channel_id, url, rank, bool(young), 0, (), parent)
    opened = saved = skipped = streak = lists_read = 0
    opened_by, checked_by, found_by = Counter(), Counter(), Counter()  # by heat: channels opened, their kids checked, anomalies saved
    why = "в очереди ничего не осталось"

    def skip(err: Exception) -> None:
        """Count a failed step and go on; raise the error again when it is a refusal or the last one allowed."""
        nonlocal skipped, streak
        if is_refusal(err):
            raise err
        skipped += 1
        streak += 1
        if streak >= CRAWL_ERRORS_IN_A_ROW:
            raise err

    global IN_CRAWL
    started, saved_then, opened_then = time.monotonic(), 0, 0
    stop_file = folder / STOP_FILE if folder else None
    log.info("Остановить обход: Ctrl-C или пустой файл %s в папке программы. Сам он кончается, когда кончаются "
             "единицы за сутки", STOP_FILE)
    IN_CRAWL = True
    try:
        while queue:
            if saved != saved_then:
                saved_then, opened_then = saved, opened  # a new anomaly: the dry count starts again
            if CRAWL_MINUTES and time.monotonic() - started >= 60 * CRAWL_MINUTES:
                why = "вышло время: %d мин" % CRAWL_MINUTES
                break
            if CRAWL_DRY and opened - opened_then >= CRAWL_DRY:
                why = "каналов подряд без аномалий: %d" % CRAWL_DRY
                break
            if stop_file and stop_file.exists():  # the owner's command: honoured once, so it does not stop the next run too
                why = "команда владельца: файл %s" % STOP_FILE
                try:
                    stop_file.unlink(missing_ok=True)
                except OSError:  # Windows: a held file; left, it would stop every later crawl at once
                    log.warning("Удалите файл %s сами: иначе он остановит и следующий обход", stop_file)
                break
            _, _, heat, _, depth, _, channel_id, url, roots = heapq.heappop(queue)
            links, lists = read.get(channel_id, (None, None))
            try:
                kids = []
                if due(links):
                    kids = [kid for kid in featured_channels(channel_id) if kid not in seen]
                    links = run_at
                if not kids and due(lists):  # no new featured links: the channels behind its playlists
                    kids = [kid for kid in playlist_channels(channel_id) if kid not in seen]
                    lists = run_at
                    lists_read += 1
                seen.update(kids)  # also when the next call fails: a kid of a skipped node is not asked about again
                found = big_channels(kids, ta, white)[0]
            except NETWORK_ERRORS as err:
                skip(err)
                continue
            opened += 1
            opened_by[heat] += 1
            checked_by[heat] += len(found)
            streak = 0
            for ch in found:
                if any(term in ch["title"].casefold() for term in terms):
                    continue  # neither saved nor walked on from
                young = ch["created"] > cutoff
                rank = ch["white"]
                try:
                    result = check_channel(ch, cutoff, ta, white)
                except NETWORK_ERRORS as err:
                    skip(err)  # a young channel is neither saved nor walked on from, an old one is walked on anyway
                    if young:
                        continue
                    result = None
                else:
                    streak = 0
                if result is None:
                    if young:
                        continue  # no long videos: neither saved nor walked on from
                else:
                    top = result.get("top", {})
                    if result.get("ta") or any(term in top.get("title", "").casefold() for term in terms):
                        continue
                    rank = result["white"]
                    if "views" in top:  # a 20+ minute music upload: an anomaly
                        with con:
                            added = con.execute(
                                "INSERT OR IGNORE INTO snapshots (run_at, channel_id, url, subs, first_video_at,"
                                " top_views, top_title, top_published_at, source, white, videos, oldest_at, median_views,"
                                " channel_views, top_likes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (run_at, ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                 top["title"], top["published_at"], url, white_title(white, rank), result["videos"],
                                 result["oldest"], top.get("median"), ch.get("views"), top.get("likes"))).rowcount
                        saved += added
                        found_by[heat] += added
                        hot.add(ch["channel_id"])
                        if added and credit is not None and ch["channel_id"] not in previously_stored:
                            for keyword in roots:
                                credit[keyword] += 1 / len(roots)
                if depth + 1 < CRAWL_DEPTH and ch["music"]:
                    push(ch["channel_id"], ch["url"], rank, young, depth + 1, roots, channel_id)
            with con:  # only now: a refusal in the middle of the kids leaves the channel due, so the next run asks again
                con.execute("UPDATE crawled SET links_at = ?, playlists_at = ? WHERE channel_id = ?",
                            (links, lists, channel_id))
            read[channel_id] = (links, lists)
            if opened % 50 == 0:
                log.info("Обход: открыто каналов %d, в очереди %d, аномалий %d, потрачено единиц %d",
                         opened, len(queue), saved, sum(CALLS.values()) - CALLS["search"])
    except NETWORK_ERRORS as err:  # only what skip() let through: a refusal (api() made it loud) or the last allowed
        if units_gone(err):  # the walk's normal end: nothing was shouted, this line is all
            why = "единицы за сутки кончились (%s)" % error_reason(err)
        elif is_refusal(err):
            why = error_reason(err)
        else:
            why = "%d ошибок подряд (%s)" % (streak, error_reason(err))
    except KeyboardInterrupt:  # the owner's command: the rows are committed as they come, the channel in hand stays due
        why = "команда владельца: Ctrl-C"
    finally:
        IN_CRAWL = False
    log.info("Обход закончен: открыто каналов %d, аномалий %d, пропущено из-за ошибок %d, остановка: %s",
             opened, saved, skipped, why)
    log.info("Плейлисты прочитаны у каналов: %d; ждут следующего запуска каналов: %d", lists_read, len(queue))
    log.info("Очередь обхода по близости к аномалиям (сами, их ссылки, прочие): открыто %s, проверено каналов %s, находок %s",
             *("/".join(str(counts[h]) for h in range(3)) for counts in (opened_by, checked_by, found_by)))
    return saved


HEAT_HEAD = ["Heat", "Разгон", "Охват", "Просмотры за сутки", "Стабильность"]
HEAT_WIDTHS = [8, 9, 9, 12, 12]
ANOMALY_HEAD = ["Score", "*", *HEAT_HEAD, "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео",
                "Просмотры топ-видео", "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через",
                "Дата добавления", "Найден фразами", "Score по просмотрам", "Лайков на 1000 просмотров"]
ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50, 14, 14]


def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
    """The five cells HEAT_HEAD names, for the snapshot `s` (its "subs", "age", "top_views", "top_published_at" and
    "median_views").
    `trail`: the channel's snapshots as (time, subs, top views, date of the top video), oldest first; the baseline is
    the oldest of them that is HEAT_MIN_HOURS to HEAT_DAYS days old at `run_time`. Score is never touched.
    Разгон: subscribers gained a day since the baseline over the lifetime pace (subs / age), smoothed with
    HEAT_PRIOR_DAYS days at that pace; 1.0 = as fast as always. Охват: views of the top video per subscriber.
    Просмотры за сутки: views a day the top video gained since the baseline (empty when another video is on top now).
    Стабильность: the median views of the channel's long music uploads over the top video's: near 1 every upload pulls,
    near 0 one hit carries the channel (empty in rows of before median_views).
    Heat: Охват / REACH_NORM times Разгон, each kept between 1/HEAT_CAP and HEAT_CAP; an unknown Разгон counts as 1.0."""
    i = bisect_left(trail, (run_time - timedelta(days=HEAT_DAYS),))  # the oldest snapshot that is at most HEAT_DAYS old
    base = trail[i] if i < len(trail) and run_time - trail[i][0] >= timedelta(hours=HEAT_MIN_HOURS) else None
    views, subs = s["top_views"], s["subs"]
    reach = views / subs if views is not None and subs else None
    momentum = pace = None
    if base:
        days = (run_time - base[0]).total_seconds() / 86400
        lifetime = subs / s["age"]
        momentum = (max(0, subs - base[1]) + lifetime * HEAT_PRIOR_DAYS) / (lifetime * (days + HEAT_PRIOR_DAYS))
        if views is not None and base[2] is not None and base[3] == s["top_published_at"]:
            pace = max(0, views - base[2]) / days
    band = lambda x: min(HEAT_CAP, max(1 / HEAT_CAP, x))
    heat = None if reach is None else band(reach / REACH_NORM) * band(1.0 if momentum is None else momentum)
    median = s.get("median_views")
    stable = median / views if views and median is not None else None
    return [None if x is None else float("%.3g" % x) for x in (heat, momentum, reach, pace, stable)]  # 3 digits, like the API's subscribers


def anomaly_row(s: dict) -> list:
    """A sheet row. The "*" after the score: more subscribers than the top video has views (none known: no star)."""
    star = "*" if s["top_views"] is not None and s["top_views"] < s["subs"] else ""
    return [round(s["score"], 1), star, *s["heat"], s["url"], s["subs"], s["age"], s["videos"], s["top_views"],
            s["top_title"], s["top_published_at"] and s["top_published_at"][:10], s["white"], s["source"] or FROM_SEARCH,
            s["added"], s["phrases"], *s["reach"]]


def finds_of(con: sqlite3.Connection) -> dict[str, list]:
    """{channel id: [(run_at, phrase, flagged, videos a day)]}, oldest first: the phrases whose results held the channel
    when it was an anomaly, with the visit's videos a day (None unless the size of its result set is known) and whether it
    flagged an archanomaly. A channel that only the crawl found, or one stored before the table `finds`, has none."""
    found = defaultdict(list)
    for cid, run_at, keyword, core, arch, start, stop in con.execute(
            "SELECT f.channel_id, f.run_at, f.keyword, u.core, u.arch, u.window_from, u.window_to FROM finds f "
            "LEFT JOIN funnel u ON u.run_at = f.run_at AND u.keyword = f.keyword ORDER BY f.run_at"):
        days = (datetime.fromisoformat(stop) - datetime.fromisoformat(start)).total_seconds() / 86400 if start and stop else 0
        found[cid].append((run_at, keyword, bool(arch), core / days if core is not None and days > 0 else None))
    return found


def finds_cell(found: list, until: str) -> str:
    """The cell "Найден фразами" of a run sheet (run_at = `until`): up to FINDS_SHOWN phrases of the visits up to that
    run, the flagged archanomalies first, then the fewest videos a day; a later visit of a phrase replaces an earlier one,
    so an old sheet does not change when a later run finds the channel again."""
    latest = {keyword: (flagged, rate) for run_at, keyword, flagged, rate in found if run_at <= until}

    def text(keyword, flagged, rate):
        notes = ([] if rate is None else ["%g видео в сутки" % float("%.2g" % rate)]) + (["архианомалия"] if flagged else [])
        return "%s (%s)" % (keyword, ", ".join(notes)) if notes else keyword

    order = sorted(latest.items(), key=lambda kv: (not kv[1][0], kv[1][1] is None, kv[1][1] or 0, kv[0]))
    return ", ".join(text(keyword, *seen) for keyword, seen in order[:FINDS_SHOWN])


def write_table(folder: Path, push: bool = False, white_order=(), *, now: datetime | None = None,
                phrases=(), blocked=None) -> bool:
    """Rebuild the workbook from the database, and with `push` mirror it to the Google Sheet; False when Excel has the
    workbook open (the data is safe, the next run retries).

    The workbook is "Фразы", the four ANOMALY_TABS (each shows the newest run's channels that fit its rule), then one
    sheet per run, newest first, with all that run's rows and, in the column "Вкладки", the numbers of the tabs each row
    fits (none for a row of before v4). A sheet lists the channels of the white list first, in the order of
    `white_order` (the tag titles, the most important first; a channel whose tag is not there, or that has none, comes
    after them all), then by score. The age is the tab's: an old channel's counts from its first long video.
    """
    now = now or datetime.now().astimezone()
    if blocked is None:
        blocked = lambda term: False
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        con.row_factory = sqlite3.Row
        prepare(con)
        priority = {title: index for index, title in enumerate(white_order)}
        phrase_sheet = phrase_sheet_of(con)
        suggestion_sheet = suggest_sheet_of(con, now, phrases, blocked)
        added = {cid: label(first)[:10] for cid, first in con.execute(
            "SELECT channel_id, MIN(run_at) FROM snapshots GROUP BY channel_id")}
        traced = finds_of(con)
        trail = defaultdict(list)  # every channel's snapshots of all runs, oldest first: the trend behind Heat
        for run_at, cid, subs, views, published in con.execute(
                "SELECT run_at, channel_id, subs, top_views, top_published_at FROM snapshots ORDER BY run_at"):
            trail[cid].append((datetime.fromisoformat(run_at), subs, views, published))
        tabs, runs = [], []
        names = set()
        for (run_at,) in con.execute("SELECT run_at FROM runs ORDER BY run_at DESC").fetchall():
            name = label(run_at)
            if name in names:
                continue  # two runs in one minute: the newer one has the sheet
            if len(names) == MAX_RUN_SHEETS:
                break
            names.add(name)
            run_time = datetime.fromisoformat(run_at)
            snapshots = [dict(r) for r in con.execute("SELECT * FROM snapshots WHERE run_at = ?", (run_at,))]
            for s in snapshots:
                s["added"] = added[s["channel_id"]]
                created = datetime.fromisoformat(s["first_video_at"])
                since = (s["oldest_at"] if is_old(created, run_time) else None) or s["first_video_at"]
                s["age"] = age_days(datetime.fromisoformat(since), run_time)
                s["score"] = score(s["subs"], s["age"], s["videos"])
                s["tabs"] = tabs_of(created, s["videos"], run_time)
                s["heat"] = heat_cells(s, run_time, trail[s["channel_id"]])
                s["phrases"] = finds_cell(traced.get(s["channel_id"], []), run_at)
                s["reach"] = [None if s["channel_views"] is None else round(score(s["channel_views"], s["age"], s["videos"]), 1),
                              round(1000 * s["top_likes"] / s["top_views"], 1) if s["top_likes"] is not None and s["top_views"] else None]
            snapshots.sort(key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))
            if not runs:  # the newest run: its four tabs
                tabs = [(tab_name, ANOMALY_WIDTHS,
                         [ANOMALY_HEAD, *(anomaly_row(s) for s in snapshots if n in s["tabs"])])
                        for n, (_, tab_name, _, _) in enumerate(ANOMALY_TABS)]
            runs.append((name, [*ANOMALY_WIDTHS, 10],
                         [[*ANOMALY_HEAD, "Вкладки"],
                          *([*anomaly_row(s), ", ".join(str(n + 1) for n in s["tabs"])] for s in snapshots)]))
    sheets = [phrase_sheet, suggestion_sheet, *tabs, *runs]
    saved = True
    try:
        write_xlsx(folder / TABLE, sheets, 2 if names else 0)
    except PermissionError:
        log.warning("Закройте %s в Excel: таблица открыта и не обновилась; "
                    "данные сохранены, следующий запуск её перепишет", TABLE)
        saved = False
    if push:
        push_sheets(sheets)  # the open workbook does not matter to it
    return saved


def tab_counts(con: sqlite3.Connection, run_at: str) -> list[int]:
    """How many snapshots of the run each of the ANOMALY_TABS holds."""
    run_time = datetime.fromisoformat(run_at)
    counts = [0] * len(ANOMALY_TABS)
    rows = con.execute("SELECT first_video_at, videos FROM snapshots WHERE run_at = ?", (run_at,))
    for first_video_at, videos in rows:
        for n in tabs_of(datetime.fromisoformat(first_video_at), videos, run_time):
            counts[n] += 1
    return counts


# the channels an earlier run stored that are checked again: young ones, and old ones whose first long video is recent
RECHECK = "first_video_at > :cutoff OR oldest_at > :cutoff"


def known_channel_stored(folder: Path, cutoff: datetime) -> bool:
    """True when the database already holds a snapshot of a channel to check again (see RECHECK)."""
    if not (folder / "finder.db").exists():
        return False
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        row = con.execute("SELECT 1 FROM snapshots WHERE %s LIMIT 1" % RECHECK, {"cutoff": stamp(cutoff)}).fetchone()
        return row is not None


def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime, ta: dict | None = None,
        white: list = (), banned: list[str] = ()) -> dict:
    """Search due phrase windows, recheck stored candidates, then crawl their featured channels."""
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    white_order = [title for title, _ in white]
    terms = [term.casefold() for term in blacklist]
    ta = NO_TA if ta is None else ta
    words = ta["words"]
    def suggestion_blocked(term):
        term = term.casefold()
        return any(word in term for word in terms) or (words is not None and words.search(term) is not None)

    searched = [k for k in keywords if not any(term in k.casefold() for term in terms)
                and not (words is not None and words.search(k))]
    skipped_keywords = len(keywords) - len(searched)
    empty = {"keywords": 0, "skipped_keywords": skipped_keywords, "videos": 0, "qualified": 0, "channels": 0,
             "anomalies": 0, "new": 0, "crawled": 0, "quota_hit": False, "stale": False, "table": False,
             "recent": False, "idle": False, "tabs": [0] * len(ANOMALY_TABS), "banned": 0}
    if not searched:
        log.error("Исправьте keywords.txt, blacklist.txt или tags_ta.txt: все фразы (%d) попали в чёрные списки",
                  skipped_keywords)
        return empty

    memory, weights, last, before = {}, {}, None, 0
    resumed = load_search(folder, searched)  # the pages of a run that died after its searches
    if (folder / "finder.db").exists():
        with closing(sqlite3.connect(folder / "finder.db")) as con:
            prepare(con)
            memory, weights = search_memory(con)
            last = con.execute("SELECT max(run_at) FROM runs WHERE complete = 1").fetchone()[0]
            before = searches_today(con, now)
            newest = con.execute("SELECT max(run_at) FROM runs").fetchone()[0] or ""
            saved = [k for k, v in resumed.items() if v["at"] and v["at"] <= newest]  # a saved run has them in the table already
            if saved:
                log.info("Файл %s остался от сохранённого запуска: его страницы не беру (фраз %d)", PENDING_FILE, len(saved))
                resumed = {k: v for k, v in resumed.items() if k not in saved}
            auto = {term for (term,) in con.execute("SELECT term FROM auto_keys")}
        new_phrase = any(keyword not in memory and keyword not in auto for keyword in searched)  # an auto key waits for the next full run
        if last and not new_phrase and now - datetime.fromisoformat(last) < timedelta(hours=RUN_EVERY_HOURS):
            log.info("Ничего делать не нужно: полный поиск уже был %.1f ч назад, "
                     "следующий не раньше чем через %d ч после него",
                     (now - datetime.fromisoformat(last)).total_seconds() / 3600, RUN_EVERY_HOURS)
            return {**empty, "recent": True, "table": write_table(folder, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked)}

    plan = [visit for visit in plan_visits(searched, memory, weights, now) if visit[0] not in resumed]
    idle = not plan and not resumed
    found_by: dict[str, dict[str, None]] = {}
    video_ids: dict[str, None] = {}
    windows, let_go = {}, {}
    stage = {"pages": Counter(), "head": {}, "exhausted": set(), "cut": set(), "at": {}}  # "at": when its first page was bought
    complete, quota_hit, stale = True, False, False
    search_error, failed_index = None, 0
    search_requests = 0
    tokens = {}
    later = {}  # phrase -> (its index in the plan, the pages it may take in all)
    order = [keyword for keyword, _, _, _ in plan]
    for keyword, v in resumed.items():  # paid for by a run that died: used as if read now
        windows[keyword] = (v["from"], v["to"], v["probe"])
        old = memory.get(keyword)
        if old and not old["wide"]:
            let_go[keyword] = max(0.0, (v["from"] - old["cursor"]).total_seconds() / 86400)
        stage["pages"][keyword], stage["head"][keyword] = v["pages"], v["head"]
        if v["ended"]:
            stage["exhausted"].add(keyword)
        if v["cut"]:
            stage["cut"].add(keyword)
        found_by[keyword] = dict.fromkeys(v["ids"])
        video_ids.update(found_by[keyword])
        stage["at"][keyword] = v["at"]
        search_requests += v["pages"] if same_quota_day(v["at"], now) else 0  # pages of an earlier quota day cost today nothing
    if resumed:
        log.warning("Ничего делать не нужно: прошлый запуск не успел сохранить поиск, беру его страницы "
                    "(фраз %d, видео %d, поисков %d) и не ищу их заново", len(resumed), len(video_ids),
                    sum(v["pages"] for v in resumed.values()))

    def read_page(keyword, index):
        nonlocal search_error, failed_index, complete, quota_hit, search_requests
        found_by.setdefault(keyword, {})  # T0-FIX: retain a successful empty visit before a later request hits quota.
        try:
            ids, token, _ = search_page(keyword, windows[keyword][0].astimezone(timezone.utc).strftime(API_TIME),
                                        windows[keyword][1].astimezone(timezone.utc).strftime(API_TIME),
                                        tokens.get(keyword))
        except NETWORK_ERRORS as err:
            complete = False
            search_error, failed_index = err, index
            quota_hit = is_refusal(err)
            if stage["pages"][keyword] == 0:
                found_by.pop(keyword, None)
            else:
                stage["cut"].add(keyword)
            return False
        search_requests += 1  # only a whole answer spent a search: a refused call did not
        stage["pages"][keyword] += 1
        stage["at"].setdefault(keyword, stamp(now))
        tokens[keyword] = token
        if stage["pages"][keyword] == 1:
            stage["head"][keyword] = len(ids)
        for video_id in ids:
            found_by[keyword][video_id] = None
            video_ids[video_id] = None
        return True

    for index, (keyword, start, stop, probe) in enumerate(plan, 1):
        windows[keyword] = (start, stop, probe)
        stage["pages"][keyword] = 0
        old = memory.get(keyword)
        if old and not old["wide"]:
            let_go[keyword] = max(0.0, (start - old["cursor"]).total_seconds() / 86400)
        days = (stop - start).total_seconds() / 86400
        page_limit = pages_wanted(days, probe, bool(old and old["wide"]))
        later[keyword] = (index, page_limit)
        while stage["pages"][keyword] < min(page_limit, FIRST_PASS_PAGES):
            if search_requests >= SEARCH_BUDGET:
                break
            if not read_page(keyword, index):
                break
            if not tokens[keyword]:
                stage["exhausted"].add(keyword)
                break
        keep_search(folder, found_by, windows, stage)
        if search_error:
            break

    if not search_error:  # the next pages, from what the first pass left, in the order of the queue
        for keyword, (index, page_limit) in later.items():
            while tokens.get(keyword) and stage["pages"][keyword] < page_limit and search_requests < SEARCH_BUDGET:
                if not read_page(keyword, index):
                    break
                if not tokens[keyword]:
                    stage["exhausted"].add(keyword)
            keep_search(folder, found_by, windows, stage)
            if search_error:
                break

    if not search_error:
        deep = [keyword for keyword, _, _, _ in plan if memory.get(keyword, {}).get("wide")]
        random.shuffle(deep)
        extra = 0
        for keyword in deep:
            index = order.index(keyword) + 1
            while (tokens.get(keyword) and stage["pages"][keyword] < DEEP_PAGES and extra < DEEP_MAX
                   and before + search_requests < min(DEEP_UNTIL, SEARCH_BUDGET)):
                if not read_page(keyword, index):
                    break
                extra += 1
                if not tokens[keyword]:
                    stage["exhausted"].add(keyword)
            keep_search(folder, found_by, windows, stage)
            if search_error:
                break

    if search_error and not found_by:
        reason = error_reason(search_error)
        if not quota_hit:
            raise search_error
        if not (CRAWL_DEPTH > 0 and known_channel_stored(folder, cutoff)):
            log.info("Ничего делать не нужно: квота поиска на сегодня уже израсходована (%s), новых данных нет", reason)
            return {**empty, "quota_hit": True, "stale": hours_since_ok(folder, now) > STALE_HOURS,
                    "table": write_table(folder, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked) if (folder / "finder.db").exists() else False}
        log.warning("Поиск ничего не дал: квота поиска израсходована (%s); "
                    "проверяю известные каналы и обхожу рекомендованные", reason)
        stale = hours_since_ok(folder, now) > STALE_HOURS
    elif search_error:
        reason = error_reason(search_error)
        log.warning("Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), "
                    "продолжаю с найденным: видео %d", failed_index, len(order), reason, len(video_ids))

    asked = sum(1 / memory[k]["length"] for k in searched if k in memory)
    log.info("Поиск: к поиску фраз %d из %d (ещё не искали %d), потрачено поисков %d из %d, прочитано фраз %d, видео %d%s",
             len(order), len(searched), sum(probe for _, _, _, probe in plan), search_requests, SEARCH_BUDGET,
             len(found_by), len(video_ids),
             "; известные фразы просят не меньше %.0f поисков в сутки" % asked if asked else "")
    if PACIFIC_QUOTA_DAY:
        reset = quota_day_start(quota_day_start(now) + timedelta(hours=30))
        log.info("Квота поиска, сутки по Тихому океану: до этого запуска потрачено %d, в этом %d, остаток по журналу %d из %d; "
                 "сброс в %s по часам этого ПК, через %.1f ч", before, search_requests,
                 max(0, SEARCH_BUDGET - before - search_requests), SEARCH_BUDGET, reset.astimezone().strftime("%H:%M"),
                 (reset - now).total_seconds() / 3600)

    banned_ids = resolve_channels(banned)
    videos = classify_videos(list(video_ids), blacklist, ta)
    for v in videos.values():
        if v["channel_id"] in banned_ids:
            v["bucket"] = "blacklisted"
    qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
    found_channels = list(dict.fromkeys(v["channel_id"] for v in qualified.values()))
    ta_seen = {v["channel_id"] for v in videos.values() if v["bucket"] == "ta"}

    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        # T0-FIX: freshness means never snapshotted; RECHECK separately selects channels still eligible for a revisit.
        prior_ids = {cid for (cid,) in con.execute("SELECT DISTINCT channel_id FROM snapshots")}
        known = {cid: source or FROM_SEARCH for cid, source in con.execute(
            "SELECT channel_id, source FROM snapshots WHERE %s ORDER BY run_at" % RECHECK,
            {"cutoff": stamp(cutoff)})}
        log.info("Известных каналов на перепроверку: %d, это около %d единиц", len(known), 3 * len(known))
        big, ta_channels = big_channels([cid for cid in dict.fromkeys([*found_channels, *known])
                                         if cid not in ta_seen and cid not in banned_ids], ta, white)
        ta_channels |= ta_seen
        snapshots, stopped = [], set()
        ranks = {}
        failed_in_a_row = 0
        for index, ch in enumerate(big, 1):
            try:
                result = check_channel(ch, cutoff, ta, white)
            except NETWORK_ERRORS as err:
                complete = False
                failed_in_a_row += 1
                if is_refusal(err) or failed_in_a_row >= CRAWL_ERRORS_IN_A_ROW:  # a refusal, or the API is down: stop
                    log.warning("Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), "
                                "проверенные сохранены", index, len(big), error_reason(err))
                    stopped.update(c["channel_id"] for c in big[index - 1:])
                    break
                # one bad answer (a 500, a timeout, a 403 on a suspended channel) costs the windows of this channel's
                # phrases only, not the searches of the whole day
                log.warning("Канал не проверен: %s (%s); окна его фраз прочитаю заново, иду дальше",
                            ch["url"], error_reason(err))
                stopped.add(ch["channel_id"])
                continue
            failed_in_a_row = 0
            if result is None:
                continue
            cid = ch["channel_id"]
            if result.get("ta"):
                ta_channels.add(cid)
                continue
            top = result["top"]
            ranks[cid] = result["white"]
            if "views" in top and not any(term in top["title"].casefold() for term in terms):
                source = FROM_SEARCH if cid in found_channels else known.get(cid, FROM_SEARCH)
                snapshots.append((stamp(now), cid, ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                  top["title"], top["published_at"], source, white_title(white, result["white"]),
                                  result["videos"], result["oldest"], top.get("median"), ch.get("views"), top.get("likes")))

        for v in qualified.values():
            if v["channel_id"] in ta_channels:
                v["bucket"] = "ta"
        qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
        big_ids = {c["channel_id"] for c in big} - ta_channels
        anomaly_ids = {s[1] for s in snapshots}

        roots = defaultdict(dict)
        for keyword, ids in found_by.items():
            for video_id in ids:
                v = videos.get(video_id)
                if v and v["bucket"] == "qualified":
                    roots[v["channel_id"]][keyword] = None

        prior = con.execute("SELECT COALESCE(SUM(core_anomalies), 0), COALESCE(SUM(core), 0) FROM funnel "
                            "WHERE core IS NOT NULL AND run_at >= ?",
                            (stamp(now - timedelta(days=ACTIVE_DAYS)),)).fetchone()
        prior = tuple(prior)
        since = stamp(now - timedelta(days=ACTIVE_DAYS))
        old_views = {full: [(age, views) for age, views in con.execute(
            "SELECT age, views FROM video_views WHERE full = ? AND run_at >= ?", (full, since))] for full in (0, 1)}
        full_ids = {video_id for keyword in stage["exhausted"] for video_id in found_by[keyword]}
        current_views = {0: [], 1: []}
        for video_id, v in videos.items():
            if v["bucket"] == "qualified" and v.get("views") is not None and v.get("published_at") is not None:
                age = max(0.0, (now - v["published_at"]).total_seconds() / 86400)
                current_views[int(video_id in full_ids)].append((age, v["views"]))
        tables = {full: norms(old_views[full] + current_views[full]) for full in (0, 1)}
        funnel, view_rows, flagged = funnel_rows(now, found_by, windows, stage, videos, big_ids, anomaly_ids,
                                                  prior_ids, stopped, let_go, tables, prior)
        suggest_hits = suggest_rows(videos, anomaly_ids, stamp(now))
        finds = [(stamp(now), cid, keyword) for cid in anomaly_ids for keyword in roots.get(cid, ())]

        with con:
            con.execute("INSERT INTO runs (run_at, complete) VALUES (?, ?)", (stamp(now), int(complete)))
            con.executemany("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
                            " top_published_at, source, white, videos, oldest_at, median_views, channel_views, top_likes)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
            con.executemany("INSERT INTO funnel (" + ", ".join(FUNNEL_COLUMNS) + ") VALUES (" +
                            ", ".join("?" for _ in FUNNEL_COLUMNS) + ")", funnel)
            con.executemany("INSERT OR REPLACE INTO video_views (run_at, video_id, age, views, full) VALUES (?, ?, ?, ?, ?)",
                            view_rows)
            con.executemany("INSERT INTO suggest_hits (run_at, term, channel_id, anomaly) VALUES (?, ?, ?, ?)",
                            suggest_hits)
            con.executemany("INSERT INTO finds (run_at, channel_id, keyword) VALUES (?, ?, ?)", finds)
            con.execute("DELETE FROM suggest_hits WHERE run_at < ?",
                        (stamp(now - timedelta(days=SUGGEST_KEEP_DAYS)),))
        if PENDING_FILE:
            try:
                (folder / PENDING_FILE).unlink(missing_ok=True)  # saved: nothing left to resume
            except OSError:  # Windows: a held file must not kill a saved run; the next run sees the run in the table and skips the file
                pass

        tagged = sum(bool(candidate_terms(v)) for v in qualified.values())
        tag_share = tagged / len(qualified) if qualified else 0.0
        top_suggestions = suggestions(con, now, keywords, suggestion_blocked)[:5]
        suggestion_text = ", ".join("%s (%d/%d, %.0f%%)" % (row["term"], row["anomaly_channels"],
                                                                          row["channels"], 100 * row["share"])
                                  for row in top_suggestions) or "нет"
        log.info("Подсказки: %s; видео с пригодными тегами: %d/%d (%.0f%%)", suggestion_text, tagged,
                 len(qualified), 100 * tag_share)
        if AUTO_KEYS:
            add_auto_keys(con, now, keywords, suggestion_blocked)
        log.info("Архианомалии этого запуска (малая выдача и в ней свежая аномалия): %s",
                 ", ".join("%s (случайно в %.0f%%)" % (k, 100 * p) for k, p in flagged.items()) or "нет")
        if video_ids or not quota_hit:
            (folder / "last_ok.txt").write_text(stamp(now), encoding="utf-8")
        crawled, crawl_credit = 0, Counter()
        seeds = [(ch["channel_id"], ch["url"], ranks.get(ch["channel_id"], ch["white"]), ch["created"] > cutoff,
                  tuple(roots.get(ch["channel_id"], ())))
                 for ch in big if ch["channel_id"] not in ta_channels]
        if CRAWL_DEPTH > 0 and seeds:
            write_table(folder, push=True, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked)
            seen = {v["channel_id"] for v in videos.values()} | set(known) | ta_channels | banned_ids
            crawled = crawl(con, seeds, seen, blacklist, ta, white, cutoff, stamp(now), crawl_credit, folder)
            if crawl_credit:
                with con:
                    con.executemany("UPDATE funnel SET crawl_anomalies = ? WHERE run_at = ? AND keyword = ?",
                                    [(round(crawl_credit[k], 4), stamp(now), k) for k in crawl_credit])
        tabs = tab_counts(con, stamp(now))

    return {"keywords": len(found_by), "skipped_keywords": skipped_keywords, "videos": len(video_ids),
            "qualified": len(qualified), "channels": len(big_ids), "anomalies": len(snapshots),
            "new": sum(s[1] not in prior_ids for s in snapshots), "crawled": crawled, "quota_hit": quota_hit,
            "stale": stale, "table": write_table(folder, push=True, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked), "recent": False,
            "idle": idle, "tabs": tabs, "banned": len(banned_ids)}

def log_spend() -> None:
    log.info("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
             "остальных запросов %d (лимит 10000 единиц в сутки)", CALLS["search"],
             sum(CALLS.values()) - CALLS["search"])
    if RETRIED:  # a flaky network is worth knowing about
        log.info("Повторов запроса после сбоя: %d (%s)", sum(RETRIED.values()),
                 ", ".join("%s %d" % item for item in sorted(RETRIED.items())))
    if LONG_PLAYLISTS:
        log.info("Плейлисты длинных видео (UULF): прочитано %d, не найдено %d",
                 LONG_PLAYLISTS["read"], LONG_PLAYLISTS["missing"])
    if not LONG_PLAYLISTS["read"] and LONG_PLAYLISTS["missing"] >= 5:  # YouTube may have dropped these playlists
        log.error("YouTube, похоже, убрал плейлисты длинных видео (UULF): не прочитан ни один, не найдено %d. "
                  "Все каналы теперь выглядят как «без длинных видео»: проверьте long_uploads() в finder.py",
                  LONG_PLAYLISTS["missing"])
    if REFUSALS:  # said once when it happened; said again here, where the owner reads last
        log.error("Были отказы API за этот запуск (%d): %s", len(REFUSALS), "; ".join(REFUSALS))


def main() -> None:
    global API_KEY, SHEETS_URL, SHEETS_TOKEN
    signal.signal(signal.SIGINT, signal.default_int_handler)  # started in the background (nohup ... &) it ignores Ctrl-C and kill -INT
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(BASE / "finder.log", encoding="utf-8"), logging.StreamHandler()])
    try:
        for line in read_lines(BASE / ".env"):
            name, _, value = line.partition("=")
            value = value.strip(" '\"")
            if name.strip() == "YT_API_KEY":
                API_KEY = value
            elif name.strip() == "SHEETS_WEBHOOK_URL":
                SHEETS_URL = value
            elif name.strip() == "SHEETS_WEBHOOK_TOKEN":
                SHEETS_TOKEN = value
        if not API_KEY:
            log.error("Впишите ключ в %s строкой YT_API_KEY=...: ключа нет", BASE / ".env")
            sys.exit(1)
        lists = load_lists(BASE)
        keywords = lists["keywords"]
        if not keywords:
            log.error("Впишите фразы в %s, по одной в строке: файл пуст", BASE / "keywords.txt")
            sys.exit(1)
        keywords = keywords + auto_keys_of(BASE, keywords)  # the owner's black list still applies: run() drops what it matches
        blacklist = lists["blacklist"]
        ta = parse_ta(lists["ta"])
        white = [(title, parse_ta(rules)) for title, rules in lists["white"]]
        stats = run(keywords, blacklist, BASE, datetime.now(timezone.utc), ta, white=white, banned=lists["channels"])
        if stats["keywords"] > 0 or stats["crawled"] > 0:  # a run that only crawled has a summary too
            log.info("%s: аномалий %d (новых %d), обход добавил %d; каналов %d, видео %d, подошло %d, фраз %d%s; "
                     "на вкладках 1/2/3/4: %s",
                     "Откройте " + TABLE if stats["table"] else "Закройте " + TABLE + " в Excel", stats["anomalies"],
                     stats["new"], stats["crawled"], stats["channels"], stats["videos"], stats["qualified"],
                     stats["keywords"],
                     ", каналов из чёрного списка %d" % stats["banned"] if stats["banned"] else "",  # only if any
                     "/".join(map(str, stats["tabs"])))
        log_scorecard()
        log_spend()  # after the summary: the owner reads the last lines, and the refusals are repeated here
        if stats["keywords"] == 0 and not stats["quota_hit"] and not stats["recent"] and not stats["idle"]:
            sys.exit(1)  # every phrase is blacklisted (run() logged it); a spent quota or a recent run is no failure
        if stats["stale"]:
            log.error("Проверьте интернет, ключ API и finder.log: "
                      "успешного запуска не было больше %d часов", STALE_HOURS)
            sys.exit(1)
    except Exception as err:
        log_spend()  # a run that failed has spent quota too
        # the traceback only shows "HTTP Error 403: Forbidden"; error_reason() has the API's reason
        log.exception("Посмотрите причину ниже: запуск не удался (%s)", error_reason(err))
        sys.exit(1)


if __name__ == "__main__":
    main()
