"""Daily YouTube anomaly finder: music channels that already post videos of 20 minutes or longer, young ones (created
under 90 days ago) and old ones whose first long video is under 90 days old, ranked by subscribers per day per root of
their long videos, in four tabs by age and by how many long videos they have, and all of them in a fifth, «Все каналы».

- Inputs: the API key in `.env` next to this script (or in the folder named by the environment variable FINDER_HOME,
  the data folder: `.env`, `finder.db`, the lists, the logs; `sheet_columns.json` stays next to the script), as a line
  `YT_API_KEY=...`; search phrases in `keywords.txt`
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
  "VPH" (the last column) is the top video's views per hour since it came out, as of its snapshot's run (owner,
  2026-10-16): top views / hours from its date to the run, at least 1 hour; no date, no VPH.
- Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
  old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
  Each tab holds every channel's latest snapshot of all runs that fits it, as it was last seen (a channel that the newest
  run did not check stays), minus the channels of the black list of channels. A channel is old when it was created 90 or
  more days before the run of its snapshot. "Все каналы" holds EVERY channel ever found in its latest snapshot (same
  columns, same order), minus the black list of channels, whatever its age or its number of long videos: a channel of 400
  videos, or a row of before v4, fits none of the four tabs and is only there. The four tabs are the part of it that
  their rules take. The owner's rules (left_out) take four kinds of channel off all five, never off the run sheets:
  one with more Shorts than long videos (SHORTS_PER_VIDEO; the "Shorts" tab, one unit per saved channel, and
  fill_shorts reads it once for the rows of before), one with the "*" (more subscribers than top-video views; old
  channels only from 2026-10-16, any age since 2026-10-26), one with fewer total views than BOT_VIEWS_PER_SUB (10) per
  subscriber (2026-10-26: bought subscribers, whatever the videos), and one that a bot rule caught (2026-10-23, the next
  paragraph). The "*" and the views rule act on every stored row at read time, so no re-check is needed for them.
- Bots (owner, 2026-10-23; they replace the rule of 50 views per subscriber): four rules look for bought numbers, all
  from calls the run makes anyway. bot_reason reads the long videos a check lists, with their likes: H2 "купленные лайки"
  (likes over BOT_LIKES of the views on a video a few days old, or on several, or twice the views), H3 "купленные
  просмотры" (most of the views sit on big old videos that hardly any viewer liked) and, for a channel from MIN_SUBS
  subscribers, H1 "мёртвые подписчики" (the usual video gets under BOT_DEAD_SUBS of the subscribers). The reason is kept
  in the snapshot (`snapshots.bot`; for a small channel in `small.bot`): "" means judged clean, NULL never judged. The rows of
  before that day are judged once by fill_bots, after fill_shorts (the channel's long videos, 2 calls per 50 of them; one
  it cannot judge gets the old rule's verdict); until then the old rule of 50 total views per subscriber (owner,
  2026-10-20) stands in for a NULL (left_out). bot_batch reads a channel's measures: H4, a batch of subscribers
  (BOT_BATCH_SUBS per 100 new views, at least 50, a small channel 30) between two measures 48 or more hours apart. A channel
  caught by any of them is off every tab while the snapshot that caught it is within BOT_DAYS (60) days of the channel's
  own newest snapshot: one that no run checks again stays off (bot_ids: the same set for the tabs, the run's counts and the
  sync's status). H5, a views counter that falls while no video is gone, is only logged: a Sheet column for it is not
  approved.
- Стали ботами (owner, 2026-10-26): a channel that was clean at one measure and is caught at a later one is kept in the
  tab «Стали ботами» (BOTS_TAB, after «Справка»), built by bots_sheet from the history in `snapshots` and `small` (no table
  of its own): every measure is judged by bot_rule (its own bot rule, BOT_VIEWS_PER_SUB, the "*", bot_batch), and the tab
  holds the link, the day of the last clean measure, the day of the first catch after it, the rule, and the subscribers
  then and now. It keeps a channel that turns clean again, and a measure with unknown channel views counts as neither. The
  sync checks it by its row count, never by its links.
- До монеты (owner, 2026-10-22): a channel under MIN_SUBS (1000) subscribers, with the count visible, young by the same
  90-day rule, that one of our phrases found (a qualified video of 20+ minutes in the result; the crawl adds none) is
  kept in its own tables (`small`, `small_videos`, `small_finds`, `small_out`), never in `snapshots`: a snapshot makes
  an anomaly of it everywhere (funnel, re-check, crawl, «Все каналы», the sync's lost-history guard). Every run measures
  it again with the channels.list call it makes anyway (no search quota) until it is put out (an old first long video,
  no long videos, 270 or more, TA, a black-listed top title) or passes MIN_SUBS, when it goes the way of the anomalies
  (and, if no snapshot comes of it, leaves the list as "больше 1000"). An old channel (90 days or more) that no run has
  read stays on the list for SMALL_UNREAD_DAYS (7) days only. A run also reads the long videos of up to SMALL_DEEP_MAX
  (500) of them, about 3 units each: those that rise first, then the old ones never read; never a channel read less than
  20 hours ago. Each video's views are kept (`small_videos`) for later analysis. A failure in this part is logged and
  never stops the run. A channel rises when, over its last 1 to 7 days (the oldest measure that is 20 hours to 7 days
  old), it gains subscribers at 2 times its own pace (subscribers / age) and at least 5 a day, or its total views at
  2 times their own pace and at least 250 a day (small_rising). The tab «До монеты» (SMALL_TAB, the first of the Sheet)
  lists those whose videos a run has read (that read is the check of TA, titles and a first video), best Score first;
  the owner's rules (left_out) apply to it; it is built from the tables by build_sheets, so the sync rebuilds it at any
  time, and it is still pushed with its header only while none rises. The sync checks it by its row count, never by
  its links.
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
  normal end, one INFO line, no ERROR); when the quota day changes while it walks (PACIFIC_QUOTA_DAY: the units of the
  new day are left to the next run; the same normal end); after CRAWL_ERRORS_IN_A_ROW (5) errors in a row (the API or
  the net is down); after a 429 (loud, as before); or on the owner's command: Ctrl-C, or a file named `stop` (STOP_FILE) in the program
  folder, looked for before each channel and deleted when honoured. However it ends, what it found is saved and the run
  finishes as usual (workbook, Sheet); what it left in the queue waits in `crawled` for the next run.
- Loud refusals: a 429 or a quota error from the API is logged as an ERROR at once, naming the limit that refused
  (per minute: raise PAUSE; per day: the day's quota is spent), and repeated at the very end of the run; the crawl's
  403 quotaExceeded is its normal end and is not one of them. A run that the day's units cut outside the crawl (the
  cloud watchdog may start one after the crawl spent them) ends with one WARNING line, no traceback. When none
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
  (see `sheets_webhook.gs`) every run mirrors its workbook there ("До монеты" = the small channels that start growing
  sharply, the first tab; "Все каналы" = every channel's latest snapshot, the full table, the second tab; the four tabs
  "Аномалии 1" to "Аномалии 4" = the part of it that fits their rules; then
  "Списки", "Фразы", "Подсказки", "Справка" and "Стали ботами"; the per-run sheets stay in the workbook only; the table is pushed once after the
  search and again after the crawl, each tab in a call of its own (the Apps Script kills a run at 6 minutes, and a push
  of all tabs in one call can leave a tab empty); each push first reads the channel tabs back and is held back, with an
  error line and the file `SYNC_ALARM`, when the Sheet cannot be read or holds a channel the database does not know: a fresh or wrong
  database must not wipe it) and reads the phrases, their black list, the tags of the black and the white
  list of TA and the black list of channels from the tab "Списки" (the files are then only the fallback). The script
  finds each tab by a permanent key sent with it, so the tabs may be renamed. Every column has a number format, bound
  to its header text, and a note with its help (COLUMN_HELP); "Справка" lists them all. Only the columns that the owner
  approved in `sheet_columns.json` go to the Google Sheet: a new column waits there ("pending") until he says yes, and
  stays in the workbook meanwhile. A tag such as "Индия" is a human word;
  what it stands for (countries, languages, words; format in the file) is in `tags_ta.txt` and `tags_white.txt` and is
  unrolled behind the scenes into rules. The order of the white column is the priority.
- Outputs: `аномалии.xlsx` (31-column sheet "Фразы" with each phrase's first-seen date, cumulative searches and
  videos, average and normalized views, key_score, its window and per-run search/new-anomaly/crawl figures, growth,
  and its yield: new anomalies per 100 searches and per 1000 videos, "Урожай ×" (that per search over the whole
  list's, smoothed with 5 pseudo-searches; 1.0 = an average phrase) and the channels per 100 videos of the visit;
  "Все каналы" and the four tabs of every channel's latest snapshot, "До монеты", then one sheet per run, newest first, with every channel's subscribers, age, long
  videos, score, most viewed 20+ minute music video as of that run, white-list tag, source, first-added date, and
  tabs; "Стали ботами" before "Справка"), `finder.db` (snapshots, phrase visits, view metrics, and 30 days of suggestion hits), `finder.log` (with the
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
  letters ("rebelsoul"; a genre of AUTO_KEYS_GENRES, "bluegrass", is let through), and half its anomaly channels are not
  those of an auto key; at most 3 a run and 30 in all (a key the owner black-lists does not count; AUTO_KEYS_*;
  AUTO_KEYS = False adds no more). The key is searched from the next full run as any new phrase (a probe of 30 days,
  up to 2 pages) but does not lift the 20-hour pause. "Подсказки" keeps it, with its date in "В поиске с"; each run logs
  one "Авто-ключи" line, with every auto key now in the search and the new ones. To drop a key, put it in the black list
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
- Search top-up: Google often refuses the day's searches before the 100th (87-92 of them). Hours later it may serve more, so a run
  that was refused tries what is left of the budget once more before the crawl; those pages wait in the same file for the next run.
- Quota ledger: every whole API answer is counted in `quota_ledger.json` (LEDGER_FILE) by bucket, searches and units, for the
  Pacific quota day, over every run and restart; a bucket Google refuses is marked. cloud/quota_line.py turns it into the line
  of what is left that the cloud's watchdog adds to its reply. It is only the project's own count: other users of the key are not in it.
- A complete run (no search or channel-check error) is done at most once per 20 hours unless a phrase is new (not an auto key); an
  incomplete one does not count, so the next run carries on. The crawl comes after the run is saved and does not change that.
- The last lines of a run are its summary (with the channels per tab), the API calls it spent and the long-video
  playlists it read, and, if there were any, the refusals again. The limit of the day's searches is no refusal: it is the usual
  end of the search, and the very last line says so as a note.
- Merge: `python3 finder.py --merge-db PATH` adds what another finder database holds to `finder.db` (insert only: a
  row the target already has is never changed, a row is never deleted; only the columns both tables have are copied).
  It refuses the target itself and a missing file. Never merge `analysis_inputs/finder_union-*.db`: its 2026-10-10
  rows are synthetic, rebuilt from the old Sheet.
- Sync: `python3 finder.py --sync` (forever) and `--sync-once` (one cycle; exit 0 = OK, 2 = alarm) mirror the database
  to the Google Sheet and check it, as a sidecar of the run: it never calls the YouTube API (no quota), never writes
  the workbook nor changes a row of `finder.db` (at its start it only merges `history/*.db`, see HISTORY_DIR), and needs only SHEETS_WEBHOOK_URL and SHEETS_WEBHOOK_TOKEN in `.env` (and, for
  the spare read of the Sheet when the script does not answer, SHEETS_ID=; see local_settings). Every SYNC_EVERY (120) seconds it copies the database (read only), builds the
  tabs from the copy, reads the Sheet back (one xlsx export; a tab by its name, else by its place, so a renamed tab is
  still read) and writes the tabs that changed since their last write, each in a call of its own (the others ride along
  as "keep"; SHEETS_TIMEOUT = 400 s covers the 6 minutes the script may run); then it checks that every channel of the
  payload is in the Sheet (above all in «Все каналы», which holds every channel found). Only the script's "ok" counts as a write: a call that got no answer or an error page is no
  alarm by itself, but the tab is written again next cycle and its second failure in a row is an alarm. A tab short of
  channels («Все каналы», an anomaly tab) or of rows («До монеты», «Фразы», «Подсказки», «Справка», «Стали ботами», counted in the same export) is written again
  by the next cycles (SYNC_REWRITES). The record of the tabs written (state.json) belongs to one Sheet and script: with
  another SHEETS_ID or SHEETS_WEBHOOK_URL every tab is written again. Every SYNC_HEARTBEAT (30 minutes) it writes
  its status tab alone, no data. It does not push
  when the Sheet cannot be read, nor when the Sheet holds a channel that the database does not know (a fresh or wrong
  database must not wipe it). Any fault is an alarm: the file `SYNC_ALARM` in the data folder (with the message) exists
  exactly while it lasts, `sync.log` gets an ERROR every cycle, and the last tab of the Sheet, «Синхронизация», tells the
  state, the times, how many channels the base holds, the table shows, the four tabs show and the black list hides, how
  many small channels «До монеты» watches and how many of them are new, and whether a run is on. One instance per data folder (`sync.lock`); SIGTERM ends it cleanly. Every SYNC_UPDATE_EVERY (30
  minutes) it moves its own detached checkout to a newer origin/v2-table and restarts on it (code_update). Every run starts it
  beside itself (start_sync), so a machine that runs finder needs no other step for the Sheet to follow live.
- It calls no LLM, only the YouTube Data API.
"""
import argparse
import hashlib
import heapq
import http.client
import io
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
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

BASE = Path(os.environ.get("FINDER_HOME") or Path(__file__).resolve().parent)  # the data folder: .env, finder.db, the lists cache; FINDER_HOME lets another checkout of the code work on the run folder's data
MIN_SUBS = 1000
SMALL_TAB = ("small", "До монеты")  # (key, name) of the Sheet's first tab: channels under MIN_SUBS that start growing sharply (owner, 2026-10-22)
BOTS_TAB = ("bots", "Стали ботами")  # (key, name) of the tab after «Справка»: channels that were clean at one measure and caught by a bot rule at a later one (owner, 2026-10-26)
SMALL_RISE = 2.0              # «резкий рост»: subscribers (or the channel's views) gained a day at least this many times its own pace (subs / age) ...
SMALL_MIN_SUBS_A_DAY = 5      # ... and at least this many subscribers a day ...
SMALL_MIN_VIEWS_A_DAY = 250   # ... or, for the views, at least this many a day (250 = 5 subs x 50 views)
SMALL_DEEP_MAX = 500          # small channels whose long videos (and their views) a run reads: about 3 units each, taken from what the crawl would spend
SMALL_UNREAD_DAYS = 7         # an old channel (created MAX_AGE_DAYS or more ago) must show a recent first long video to stay on the watch list; one read puts it out or keeps it, so a channel nobody read is dropped after this many days
MAX_VIDEOS = 270  # long videos (those of the "Videos" tab): a channel with this many or more does not fit
FEW_VIDEOS = 30  # the tabs 1 and 3 hold the channels with at most this many
SHORTS_PER_VIDEO = 1  # a channel with more Shorts than this many per long video is on no channel tab: «много шортсов и мало видео» (owner, 2026-10-16)
MIN_VIEWS_PER_SUB = 50   # only for a snapshot no bot rule has judged yet (bot NULL, rows of before 2026-10-23): the old rule (owner, 2026-10-20) until fill_bots reads the channel
BOT_VIEWS_PER_SUB = 10   # fewer total channel views than this many per subscriber: bought subscribers, whatever the videos (owner, 2026-10-26)
BOT_DAYS = 60            # a channel caught by a bot rule stays off the tabs until its own newest snapshot is this many days past the one that caught it (owner, 2026-10-23); one no run checks again stays off
BOT_DEAD_SUBS = 0.2      # H1: the median 20+ min video (7+ days old) gets under this share of the subscribers ...
BOT_DEAD_BEST = 10       # ... and even the best one under this many times the subscribers
BOT_LIKES = 0.15         # H2: more likes than this share of the views
BOT_COLD_LIKES = 0.001   # H3: big videos with fewer likes than this share of their views ...
BOT_COLD_SHARE = 0.5     # ... hold at least this share of the channel's 20+ min views
BOT_BATCH_SUBS = 5       # H4: at least this many new subscribers per 100 new channel views, between two snapshots 48+ hours apart
MAX_AGE_DAYS = 90
MIN_DURATION = 1200  # 20 minutes; there is no upper limit
MUSIC_CATEGORY = "10"
SEARCH_BUDGET = 100        # search.list calls per run: the project's daily limit
UNIT_BUDGET = 10000        # the other bucket of the quota day: units of every call that is no search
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
AUTO_KEYS_GLUED = 8        # a term of one word longer than this is a hashtag glued from words ("rebelsoul"), not a phrase people type ...
AUTO_KEYS_GENRES = frozenset({"bluegrass", "rockabilly", "americana", "vaporwave", "psychedelic", "instrumental", "synthwave"})  # ... except a genre that is spelled as one word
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
EXTRA_FILE = "extra_channels.txt"  # channels the owner hands over (see read_extra); a saved run renames it to *.done
EXTRA_SOURCE = "список"  # the source of a listed channel whose line names none
MAX_RUN_SHEETS = 90
FINDS_SHOWN = 3  # phrases named in the column "Найден фразами" of a channel; 0 leaves the cell empty
STALE_HOURS = 30  # no successful run for longer than this is an error
RUN_EVERY_HOURS = 20  # at most one complete run per this many hours: the daily scheduler retries must not all search
TABLE = "аномалии.xlsx"
MERGE_TABLES = ("runs", "snapshots", "funnel", "video_views", "finds", "suggest_hits", "crawled", "auto_keys",
                "small", "small_videos", "small_finds", "small_out")  # what --merge-db copies
MERGE_BUSY_SECONDS = 120  # --merge-db waits this long for the lock of a live finder that is writing
HISTORY_DIR = Path(__file__).resolve().with_name("history")  # finder databases of machines that are gone; every sync start merges them (merge_history)
# The four settings of one machine come from .env (local_settings), never from the code: SHEETS_ID, TZ, SYNC_NEXT_RUN_UTC, and the script's address with its token
SHEET_ID = ""  # set from SHEETS_ID=: the Sheet, shared "anyone with the link: viewer"; only for the spare read (export_tabs) when the script does not answer
SYNC_EVERY = 120  # seconds between two cycles of --sync
SYNC_HEARTBEAT = 30 * 60  # seconds: --sync writes its status tab (and no data) once the last status is this old: it proves the sync is alive
SYNC_REWRITES = 2  # a tab that is not whole in the Sheet after its write is written again at most this many cycles in a row (the script has a daily quota of run time)
SYNC_NEXT_RUN_UTC = "08:01"  # (.env: SYNC_NEXT_RUN_UTC=) when the cloud's daily run starts (after midnight Pacific in winter time too): the sync promises a sign of life 3 hours after it
SYNC_TZ = "Asia/Ho_Chi_Minh"  # (.env: TZ=) the clock of the dates and times the sync writes; a TZ already set wins (cloud/ensure_sync.sh sets the same)
SYNC_RUNNING_MINUTES = 45  # while a run is on, the sync promises its next sign of life within this
SYNC_READ_TIMEOUT = 60  # seconds for one read of the Sheet (a full read through the script takes 5-10 s; on 2026-10-16 one answer hung for good)
SYNC_READ_TRIES = 3  # reads of the Sheet through the script per check, SYNC_READ_PAUSE seconds apart: one lost answer is no fault
SYNC_READ_PAUSE = 10
SYNC_UPDATE_EVERY = 30 * 60  # seconds between two looks of --sync at origin/SYNC_BRANCH: a fix pushed during the day reaches a running sync within this
SYNC_BRANCH = "v2-table"  # the branch the cloud runs (its daily routine checks out the newest one descending from it)
SYNC_CODE = ""  # the commit a --sync that follows SYNC_BRANCH runs (sync_main sets it); its state names it as "code"
SYNC_STOP_WAIT = 60  # seconds a run waits for an old sync it stopped (stop_old_sync) to let go of its lock, before it kills it
SYNC_READ_STRIKES = 2  # cycles in a row the Sheet cannot be read before that is an alarm: one bad minute of the network is not
SYNC_VERIFY_TRIES = 3  # reads of the Sheet after a push, until every pushed channel is there ...
SYNC_VERIFY_PAUSE = 15  # ... this many seconds apart
SYNC_DIR = "sync"  # in the data folder: the sync's copy of the database (finder.db) and its state (state.json)
SYNC_LOG = "sync.log"  # the sync's own log (never finder.log)
SYNC_LOCK = "sync.lock"  # one sync instance per data folder
SYNC_ALARM = "SYNC_ALARM"  # a file in the data folder, with the message, exactly while the sync is in alarm
LINK_HEADER = "Ссылка на канал"  # the column of a channel tab («Все каналы», an anomaly tab) that holds the channel's link
API_KEY: str | None = None  # set by main()
SHEETS_URL: str | None = None  # the shared Google Sheet's Apps Script web app and its token: both optional, set by main()
SHEETS_TOKEN: str | None = None
SHEETS_TIMEOUT = 400  # seconds: longer than the 6 minutes after which Apps Script kills a run, so its answer, or its error page, always comes back
SHEET_ARG_SEP = ";"  # the Google Sheet's locale is ru_RU: its formulas split arguments with ";" ("," as in the workbook gives #ERROR!)
ANOMALY_TABS = (  # (key, name, most long videos, old): the Sheet finds a tab by its key, so people may rename it
    ("anomalies_1", "Аномалии 1", FEW_VIDEOS, False), ("anomalies_2", "Аномалии 2", MAX_VIDEOS - 1, False),
    ("anomalies_3", "Аномалии 3", FEW_VIDEOS, True), ("anomalies_4", "Аномалии 4", MAX_VIDEOS - 1, True))
ALL_TAB = ("all", "Все каналы")  # (key, name) of the tab of EVERY channel ever found, whatever its age or video count: the second tab of the Sheet, after «До монеты»
CHANNEL_TABS = (ALL_TAB, *((key, name) for key, name, *_ in ANOMALY_TABS))  # the tabs with a column of channel links, in the Sheet's order
LISTS_TAB = "Списки"  # the tab people edit: columns A, C, E, G, I (a date column after each), the phrases, their black list, both lists of TA, channels
LIST_KEYS = ("keywords", "blacklist", "ta", "white", "channels")  # in the column order; "ta" and "white" hold tag names
CHANNELS_FILE = "blacklist_channels.txt"  # the black list of channels (urls, @handles or ids), the fallback of column E
TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: its countries, languages and words
WHITE_TAGS_FILE = "tags_white.txt"  # the same for the white list of TA, whose tags are in priority order
LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
PENDING_FILE = "pending_search.json"  # the search pages of a run that has not saved them yet, for the next run to use; "" turns it off
LEDGER_FILE = "quota_ledger.json"  # the quota day's whole answers by bucket, over every run and restart: what the cloud's report says is left; "" turns it off
CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
RETRIED = Counter()  # calls made again after a failure that may pass, by endpoint; said at the end of the run
LONG_PLAYLISTS = Counter()  # long-video playlists of this process: "read" (they exist) and "missing" (a 404)
SHORTS_PLAYLISTS = Counter()  # the same for the Shorts playlists of shorts_count
SHORTS_MISSING_ALARM = 50  # none read and this many missing: YouTube may have dropped them (most channels have no Shorts: 87 % of 273 on 2026-10-15)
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
  shorts INTEGER,  -- its Shorts (the "Shorts" tab, see shorts_count); NULL until read: rows of before 2026-10-16 until fill_shorts
  bot TEXT,  -- the bot rule that caught it (bot_reason); '' = judged clean; NULL = never judged (rows of before 2026-10-23, until fill_bots)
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
-- the channels under MIN_SUBS are kept apart from snapshots: a snapshots row counts as an anomaly everywhere
CREATE TABLE IF NOT EXISTS small (
  run_at TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT,
  subs INTEGER NOT NULL,
  channel_views INTEGER,  -- the channel's total views (Shorts included); NULL when YouTube gave none
  created TEXT NOT NULL,
  videos INTEGER,  -- from here: NULL unless this run read the channel's long videos
  oldest_at TEXT,
  shorts INTEGER,
  top_views INTEGER,
  top_published_at TEXT,
  bot TEXT,  -- the bot rule that caught it when this run read its long videos (bot_reason), '' = clean; NULL: this run did not read them
  PRIMARY KEY (run_at, channel_id)
);
CREATE TABLE IF NOT EXISTS small_videos (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, video_id TEXT NOT NULL, title TEXT,
  published_at TEXT, views INTEGER NOT NULL, likes INTEGER, duration INTEGER,
  PRIMARY KEY (run_at, video_id));  -- the views, likes (NULL: hidden) and seconds of each upload when a run read the channel
CREATE TABLE IF NOT EXISTS small_finds (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, keyword TEXT NOT NULL,
  PRIMARY KEY (run_at, channel_id, keyword));  -- the phrases whose results held a small channel, per run
CREATE INDEX IF NOT EXISTS small_videos_channel ON small_videos (channel_id, run_at);  -- small_sheet looks them up per channel; both tables grow every run
CREATE INDEX IF NOT EXISTS small_finds_channel ON small_finds (channel_id, run_at);
CREATE TABLE IF NOT EXISTS small_out (channel_id TEXT PRIMARY KEY, run_at TEXT NOT NULL, why TEXT NOT NULL);  -- no longer watched
"""


def prepare(con: sqlite3.Connection) -> None:
    """Create the tables, and give the tables of an older layout (snapshots, funnel, crawled, small) the columns they lack,
    keeping their rows."""
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
    for column, kind in (("source", "TEXT"), ("white", "TEXT"), ("videos", "INTEGER"), ("oldest_at", "TEXT"),
                         ("median_views", "INTEGER"), ("channel_views", "INTEGER"), ("top_likes", "INTEGER"),
                         ("shorts", "INTEGER"), ("bot", "TEXT")):
        if column not in have:
            con.execute("ALTER TABLE snapshots ADD COLUMN %s %s" % (column, kind))
    for table, column, kind in (("small", "bot", "TEXT"), ("small_videos", "likes", "INTEGER"), ("small_videos", "duration", "INTEGER")):
        if column not in {r[1] for r in con.execute("PRAGMA table_info(%s)" % table)}:
            con.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, kind))  # a database of before the bot rules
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


class Link(NamedTuple):
    """A cell that shows `text` and opens `url`: a HYPERLINK formula, in the workbook and in the Google Sheet."""
    url: str
    text: str

    def formula(self, sep: str = ",") -> str:
        """The formula text; the workbook's grammar is English (","), the Google Sheet's is its locale's (SHEET_ARG_SEP)."""
        return 'HYPERLINK("%s"%s"%s")' % (self.url.replace('"', '""'), sep, self.text.replace('"', '""'))


def xlsx_cell(ref: str, value) -> str:
    """One cell: a number, a clickable https link, a Link, or text (inline, so it is never run as a formula)."""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        return '<c r="%s"><v>%s</v></c>' % (ref, value)
    if isinstance(value, Link):
        return '<c r="%s" t="str"><f>%s</f><v>%s</v></c>' % (ref, xml_text(value.formula()), xml_text(value.text))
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


def sheets_cell(value, pattern="General"):
    """A cell for Google Sheets, which reads text like a typed entry: a link becomes a formula, text that would run
    as a formula (a video title like "=1+1") gets a leading apostrophe and stays text. A "@" column is plain text: Sheets
    keeps every value there as it is, so nothing is changed (the apostrophe would show, a link would stay a long text)."""
    if value is None:
        return ""
    if isinstance(value, Link):
        return value.text if pattern == "@" else "=" + value.formula(SHEET_ARG_SEP)
    if isinstance(value, str) and pattern != "@":
        if value.startswith("https://"):
            return '=HYPERLINK("%s")' % value.replace('"', '""')
        if value[:1] in ("=", "+", "-", "@"):
            return "'" + value
    return value


def script_post(body: dict, timeout: float = SHEETS_TIMEOUT) -> str:
    """POST to the Apps Script web app and return its answer; a network error raises. `timeout` is per socket operation:
    the script runs before it answers, so it covers the script's run time too."""
    body = {"token": SHEETS_TOKEN, **body}
    request = urllib.request.Request(SHEETS_URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    # the 302 after the POST is followed as a GET: the script has already run, the answer is only fetched
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace").strip()


def sheets_call(body: dict, failed: str, timeout: float = SHEETS_TIMEOUT) -> str | None:
    """script_post; on a network error None and the warning `failed`."""
    try:
        return script_post(body, timeout)
    except NETWORK_ERRORS as err:
        log.warning(failed, net_reason(err))
        return None


def net_reason(err: Exception) -> str:
    """error_reason, and for a network error without an HTTP answer the words it came with (a timeout, a proxy that refused
    the tunnel, a name not found): "URLError" alone does not tell which, and the cloud and the Mac fail differently."""
    reason = error_reason(err)
    if isinstance(err, urllib.error.URLError) and not isinstance(err, urllib.error.HTTPError):
        reason += ": %s" % str(err.reason)[:100]
    return reason


def page_text(answer: str) -> str:
    """The words of an answer that is not what was asked for (the error page of a script that died), without the HTML,
    its styles and scripts, and without any address (a proxy's page may show the script's, which is half a key): the
    text goes to the status tab, which anyone with the link sees."""
    text = re.sub(r"(?is)<(style|script)\b.*?</\1\s*>|<[^>]+>", " ", answer)
    return " ".join(re.sub(r"https?://\S+", "[адрес]", text).split())[:120] or "пусто"


SHEET_COLUMNS = Path(__file__).resolve().parent / "sheet_columns.json"  # the columns the owner approved for the Google Sheet (not BASE: it is the data folder)
HELP_TAB = "Справка"
HELP_HEAD = ["Вкладка", "Колонка", "Что это", "Как считается", "Когда пусто"]
HELP_WIDTHS = [18, 26, 60, 90, 50]
SYNC_TAB = "Синхронизация"  # the status tab, the last of the Sheet; written by --sync only, never in the workbook
SYNC_HEAD = ["Что", "Значение"]
SYNC_WIDTHS = [40, 90]
HELP_TITLES = {"anomalies": "Все каналы, Аномалии 1–4", "small": SMALL_TAB[1], "runs": "Листы запусков (только в файле)", "lists": LISTS_TAB,
               "phrases": "Фразы", "suggest": "Подсказки", "help": HELP_TAB, "bots": BOTS_TAB[1], "sync": SYNC_TAB}  # the column «Вкладка» of «Справка»
TAB_GROUPS = {**{key: "anomalies" for key, _ in CHANNEL_TABS}, SMALL_TAB[0]: "small", "lists": "lists", "phrases": "phrases",
              "suggest": "suggest", "help": "help", BOTS_TAB[0]: "bots", "sync": "sync"}  # the key of a pushed tab -> its group in COLUMN_HELP and COLUMN_FORMATS
SHEET_TABS = (SMALL_TAB, *CHANNEL_TABS, ("lists", LISTS_TAB), ("phrases", "Фразы"),
              ("suggest", "Подсказки"), ("help", HELP_TAB), BOTS_TAB)  # the tabs of a data push, in the Sheet's order (the status tab comes after them)
WARNED_COLUMNS: set = set()  # (tab name, header, ...) already said in this process: a column that waits for the owner is said once

# Every column of every tab, by group: (what it is, how it is counted, when it is empty), in plain Russian. The keys are the
# headers, letter for letter, in the order of the columns; a test fails when a header has no entry or an entry no header.
# The text feeds the note on the header cell and the tab «Справка» of the Google Sheet, and «Справка» of the workbook.
COLUMN_HELP = {
    "anomalies": {
        "Score": (
            "Как быстро канал набирает подписчиков. Чем число больше, тем лучше канал. По нему стоят строки.",
            "Подписчики ÷ возраст в днях ÷ корень из числа видео. Возраст: у молодого канала (создан меньше 90 дней назад) "
            "это дни с создания, у старого это дни с его первого видео на вкладке «Видео»; не меньше 1 дня. "
            "Пример: 1990 ÷ 49 дней ÷ √5 видео = 18,2. Округлено до 0,1. Порядок строк: сначала каналы из белого списка ЦА "
            "(по порядку тегов), внутри этого по Score сверху вниз.",
            "Всегда заполнено.",
        ),
        "*": (
            "Предупреждение: подписчиков больше, чем просмотров у лучшего видео. Подписчики, скорее всего, старые, "
            "а не от новых видео.",
            "Звезда стоит, если просмотры топ-видео меньше числа подписчиков (то же самое, что Охват меньше 1). "
            "Канала со «*» нет на вкладках, в любом возрасте (решение владельца 26.10.2026; до этого только старые): "
            "звезда видна только на листах запусков в файле.",
            "Пусто, если у топ-видео просмотров не меньше, чем подписчиков. Так у всех строк на вкладках.",
        ),
        "Heat": (
            "Жар канала: одно число, которое говорит, насколько сильно канал несёт прямо сейчас. 1,0 это обычный канал. "
            "Ниже 1: слабые просмотры на подписчика или медленный рост сейчас. Выше 1: наоборот. Какая из двух причин, "
            "видно в колонках «Охват» и «Разгон». Score и порядок строк Heat не меняет.",
            "Heat = Охват ÷ 25 × Разгон. Оба множителя зажаты между ¼ и 4: что ниже ¼, считается как ¼, что выше 4, "
            "считается как 4 (HEAT_CAP=4). 25 это обычный Охват (REACH_NORM=25; у первых 91 аномалий середина была 28). "
            "Нет Разгона: он считается за 1,0. Значит Heat бывает от 0,06 до 16. Охват 100 и выше уже упёрся в потолок 4. "
            "Пример: Охват 101, Разгон 2,71 → 4 × 2,71 = 10,8. Heat 4 при пустом Разгоне это только Охват у потолка. "
            "Округлено до 3 значащих цифр.",
            "Почти всегда заполнено. Пусто только если нет просмотров топ-видео (строки очень старых запусков).",
        ),
        "Разгон": (
            "Как быстро канал набирает подписчиков сейчас, по сравнению с его обычной скоростью. "
            "1,0 значит как всегда. Больше 1 быстрее обычного, меньше 1 медленнее.",
            "Скрипт берёт прошлый замер этого канала: самый старый из тех, что старше 20 часов и не старше 7 дней "
            "(HEAT_MIN_HOURS=20, HEAT_DAYS=7). Формула: (прирост подписчиков + обычная скорость × 1) ÷ "
            "(обычная скорость × (дни с того замера + 1)). Обычная скорость = подписчики ÷ возраст в днях. "
            "Один «условный» день (HEAT_PRIOR_DAYS=1) добавлен потому, что YouTube округляет подписчиков до 3 цифр. "
            "Прирост не меньше 0. Пример: было 1210, стало 1410 за 1,355 дня; обычная скорость 1410 ÷ 38 = 37,1 в день; "
            "(200 + 37,1) ÷ (37,1 × 2,355) = 2,71.",
            "Пусто, пока у канала нет прошлого замера возрастом от 20 часов до 7 дней: канал увидели впервые, или его "
            "прошлый замер был меньше 20 часов назад, или больше 7 дней назад. Заполнится в первом запуске, который идёт "
            "через 20 часов или позже после первого замера канала (и не позже чем через 7 дней). Запуски, что идут подряд "
            "в пределах 20 часов, не помогают. В Heat пустой Разгон считается за 1,0.",
        ),
        "Охват": (
            "Сколько просмотров у лучшего видео на одного подписчика. Показывает, смотрят ли видео сильнее, "
            "чем подписчиков у канала.",
            "Просмотры топ-видео ÷ подписчики. Обычное значение 25 (REACH_NORM). Меньше 1: подписчиков больше, "
            "чем просмотров (рядом будет «*», а такого канала на вкладках нет). 100 и больше: Heat уже на потолке. "
            "Пример: 142995 ÷ 1410 = 101. Округлено до 3 значащих цифр.",
            "Всегда заполнено.",
        ),
        "Просмотры за сутки": (
            "Сколько просмотров в день набрало лучшее видео канала с прошлого замера.",
            "(просмотры сейчас − просмотры в прошлом замере) ÷ дни между замерами. Замер: самый старый из тех, что "
            "старше 20 часов, не старше 7 дней и у которых топ-видео то же самое (та же дата выхода). Минус считается за 0. "
            "Пример: (142995 − 109648) ÷ 1,355 дня = 24 600. Округлено до 3 значащих цифр.",
            "Пусто, если нет прошлого замера возрастом от 20 часов до 7 дней (как у Разгона), или во всех таких замерах "
            "лучшее видео было другое (дата выхода не та же), или просмотров там не было. Заполнится в первом запуске, "
            "где такой замер появился.",
        ),
        "Стабильность": (
            "Тянет ли канал каждое видео или один хит. Около 1: каждое видео набирает примерно столько же, сколько лучшее. "
            "Около 0: один хит держит весь канал.",
            "Средние просмотры (медиана) всех длинных музыкальных видео канала (20+ минут, категория «Музыка») ÷ "
            "просмотры лучшего видео. Медиана это видео, что стоит посередине, если выстроить все по просмотрам "
            "(если середин две, берётся нижняя). Данные приходят вместе с топ-видео, лишних запросов нет. "
            "Пример: 0,0171 значит, что типичное видео канала набрало 1,7% от лучшего. Округлено до 3 значащих цифр.",
            "Пусто в строках запусков, сделанных до того, как скрипт стал хранить медиану (в базе поле median_views пустое). "
            "В новых строках заполнено.",
        ),
        "Ссылка на канал": (
            "Ссылка на канал на YouTube.",
            "Адрес вида https://www.youtube.com/@имя. Если у канала нет @имени, то https://www.youtube.com/channel/UC… (по ID). "
            "В Google-таблице это ссылка, которую можно нажать.",
            "Всегда заполнено.",
        ),
        "Подписчики": (
            "Сколько у канала подписчиков.",
            "Число от YouTube на момент последней проверки канала (его последней строки в базе). "
            "YouTube округляет его до 3 цифр (например 1410, а не 1412). "
            "Каналы меньше чем с 1000 подписчиков и каналы со скрытым числом в таблицу не берутся (MIN_SUBS=1000). "
            "Каналы меньше чем с 1000 подписчиков, которые резко растут, на вкладке «До монеты».",
            "Всегда заполнено.",
        ),
        "Возраст (дни)": (
            "Сколько дней каналу. Идёт в Score.",
            "Целые дни до дня последней проверки канала, не меньше 1. Молодой канал (создан меньше 90 дней назад, MAX_AGE_DAYS=90): "
            "дни с создания канала. Старый (90 и больше дней): дни с его первого видео на вкладке «Видео»; "
            "если даты нет, то с создания.",
            "Всегда заполнено.",
        ),
        "Всего видео": (
            "Сколько видео на вкладке «Видео» канала.",
            "Число видео из списка «Видео» на YouTube: без Shorts и без трансляций, любой длины. Канала, где Shorts больше, "
            "чем этих видео, в таблице нет (SHORTS_PER_VIDEO=1, решение владельца 16.10.2026). Канал, где их 270 и больше, "
            "как аномалия не подходит (MAX_VIDEOS=270). Корень из этого числа стоит в Score. Вкладки «Аномалии» 1 и 3: "
            "не больше 30 видео, вкладки 2 и 4: до 269; «Все каналы» берёт любой записанный в базе канал, с любым числом видео.",
            "Пусто только в строках запусков до версии v4 (число тогда не хранили): такая строка не стоит ни на одной "
            "из вкладок «Аномалии» 1–4, она только на вкладке «Все каналы», а в Score считается как 1 видео.",
        ),
        "Просмотры топ-видео": (
            "Сколько просмотров у самого просматриваемого видео канала (топ-видео).",
            "Из длинных видео канала берутся только музыкальные (категория «Музыка») длиной 20 минут и больше "
            "(MIN_DURATION=1200 секунд). Из них выбирается то, где просмотров больше всего (при равенстве первое). "
            "Число читается заново в каждом запуске.",
            "Всегда заполнено (канал без такого видео в таблицу не попадает).",
        ),
        "Название топ-видео": (
            "Название топ-видео.",
            "Как на YouTube. Канал, у которого в названии топ-видео есть слово из чёрного списка ключей, "
            "аномалией не становится.",
            "Всегда заполнено.",
        ),
        "Дата топ-видео": (
            "Когда вышло топ-видео.",
            "Дата выхода по UTC, ГГГГ-ММ-ДД. По ней скрипт понимает, что топ-видео то же самое (для «Просмотры за сутки»).",
            "Всегда заполнено.",
        ),
        "Белый список ЦА": (
            "Название тега белого списка ЦА, к которому подошёл канал (например США). Это приоритет: такие каналы стоят выше.",
            "Теги берутся из колонки «Белый список ЦА» на вкладке «Списки» по порядку. Что скрыто за тегом "
            "(страны, языки, слова), записано в файле tags_white.txt. Канал подходит, если тег совпал с названием или "
            "описанием канала, его языком или страной в профиле, либо с названием, тегами или языком любого его "
            "длинного видео. Подошло несколько тегов: берётся самый верхний. Ничего не убирает.",
            "Пусто, если ни один тег не подошёл или белый список пуст.",
        ),
        "Найден через": (
            "Как скрипт нашёл канал.",
            "«поиск»: канал нашла одна из фраз при последней проверке. Иначе это ссылка на другой канал, который показывает "
            "этот канал у себя (избранные каналы или плейлисты): так его нашёл обход. Если канал нашёл обход, "
            "ссылка остаётся, пока поиск его не найдёт снова. Другой текст (например «курс: …»): канал дал владелец "
            "списком в файле extra_channels.txt.",
            "Всегда заполнено (пустое считается как «поиск»).",
        ),
        "Дата добавления": (
            "День, когда канал впервые попал в таблицу.",
            "Дата самого раннего замера этого канала в базе (по часам компьютера), ГГГГ-ММ-ДД. "
            "В следующих запусках не меняется.",
            "Всегда заполнено.",
        ),
        "Найден фразами": (
            "Какие фразы поиска привели к каналу.",
            "До 3 фраз (FINDS_SHOWN=3), в выдаче которых было видео этого канала, когда он стал аномалией. "
            "В скобках: сколько видео в сутки в той выдаче (если размер выдачи известен) и слово «архианомалия», "
            "если фраза так помечена. Порядок: сначала архианомалии, потом самая малая выдача в сутки, потом по алфавиту. "
            "Пример: clawhammer banjo (1.2 видео в сутки, архианомалия).",
            "Пусто, если канал нашёл только обход, или его записали до таблицы finds.",
        ),
        "Score по просмотрам": (
            "Тот же Score, но вместо подписчиков стоят все просмотры канала.",
            "Все просмотры канала ÷ возраст в днях ÷ корень из числа видео. Возраст и число видео те же, что в Score. "
            "Округлено до 0,1. Пример: Score 47 и Score по просмотрам 1046,6: просмотров примерно в 22 раза больше, "
            "чем подписчиков.",
            "Пусто, если просмотры канала скрыты, или строка записана до того, как скрипт стал их хранить.",
        ),
        "Лайков на 1000 просмотров": (
            "Сколько лайков на каждую 1000 просмотров у топ-видео.",
            "1000 × лайки топ-видео ÷ просмотры топ-видео. Округлено до 0,1. Пример: 20,4 значит 20 лайков на 1000 просмотров.",
            "Пусто, если лайки скрыты, или строка записана до того, как скрипт стал их хранить.",
        ),
        "VPH": (
            "Просмотры в час у топ-видео (views per hour) в среднем с его выхода. Как VPH у vidIQ, только не за последние "
            "часы, а за всю жизнь видео.",
            "Просмотры топ-видео ÷ часы от его выхода до проверки канала (не меньше 1 часа). Округлено до 0,1. "
            "Пример: 900 просмотров за 171 час = 5,3. Те же данные, что в «Просмотры топ-видео» и «Дата топ-видео», "
            "лишних запросов нет. Скорость прямо сейчас видна в «Просмотры за сутки» (÷ 24 = просмотры в час).",
            "Пусто, если нет просмотров или даты выхода топ-видео (строки очень старых запусков).",
        ),
    },
    "small": {
        "Score": (
            "Как быстро канал набирает подписчиков, как на остальных вкладках. По нему стоят строки, лучшие сверху.",
            "Подписчики ÷ возраст в днях ÷ корень из числа видео на вкладке «Видео». Возраст: дни с создания канала "
            "(у канала старше 90 дней: с первого видео на вкладке «Видео»), не меньше 1. Округлено до 0,1.",
            "Всегда заполнено.",
        ),
        "Ссылка на канал": (
            "Ссылка на канал на YouTube.",
            "Адрес вида https://www.youtube.com/@имя, без @имени: https://www.youtube.com/channel/UC….",
            "Всегда заполнено.",
        ),
        "Подписчики": (
            "Сколько у канала подписчиков. На этой вкладке только каналы меньше чем с 1000 подписчиков: монетизации у них ещё нет.",
            "Число от YouTube в последнем прогоне. До 1000 YouTube его не округляет, оно точное. "
            "Каналы со скрытым числом сюда не попадают.",
            "Всегда заполнено.",
        ),
        "Подписчиков за сутки": (
            "Сколько подписчиков канал набирает в сутки сейчас.",
            "Прибавка подписчиков с прошлого замера ÷ дни между замерами. Прошлый замер: самый старый из тех, что старше "
            "20 часов и не старше 7 дней. Меньше 0 не бывает. Канал стоит на вкладке, если тут не меньше 5 и "
            "Разгон подписчиков не меньше 2 (или так же растут просмотры).",
            "Всегда заполнено: без прошлого замера канала на вкладке нет.",
        ),
        "Разгон подписчиков": (
            "Во сколько раз быстрее обычного канал набирает подписчиков сейчас. 1 = как всегда, 2 = вдвое быстрее.",
            "Подписчиков за сутки ÷ (подписчики ÷ возраст в днях). Округлено до 3 цифр.",
            "Пусто, если подписчиков 0.",
        ),
        "Просмотров канала за сутки": (
            "Сколько просмотров в сутки набирает весь канал, все его видео вместе.",
            "Прибавка общего числа просмотров канала (от YouTube, все видео, Shorts тоже) с того же прошлого замера ÷ дни. "
            "Меньше 0 не бывает (YouTube иногда снимает накрученные просмотры). Канал стоит на вкладке, если тут не меньше 250 "
            "и Разгон просмотров не меньше 2 (или так же растут подписчики).",
            "Пусто, если YouTube не дал число просмотров канала.",
        ),
        "Разгон просмотров": (
            "Во сколько раз быстрее обычного канал набирает просмотры сейчас.",
            "Просмотров канала за сутки ÷ (все просмотры канала ÷ возраст в днях). Округлено до 3 цифр.",
            "Пусто, если просмотров нет или их число неизвестно.",
        ),
        "Возраст (дни)": (
            "Сколько дней каналу. Идёт в Score и в обычную скорость.",
            "Целые дни до последнего прогона, не меньше 1: с создания канала; у канала старше 90 дней с его первого видео "
            "на вкладке «Видео».",
            "Всегда заполнено.",
        ),
        "Всего видео": (
            "Сколько видео на вкладке «Видео» канала (без Shorts и трансляций).",
            "Читается вместе с просмотрами каждого видео (до 500 каналов за прогон, SMALL_DEEP_MAX, растущие первыми). "
            "Канал, чьи видео ещё ни разу не читались, на вкладку не попадает.",
            "Всегда заполнено.",
        ),
        "Видео-лидер прироста": (
            "Видео, которое набрало больше всех просмотров в сутки с прошлого чтения видео канала: скорее всего, "
            "от него канал и растёт. Нажмите, чтобы открыть.",
            "Для каждого видео: прибавка его просмотров с прошлого чтения (20 часов – 7 дней назад) ÷ дни. Видео без "
            "прошлого чтения: все его просмотры ÷ дни с выхода. Берётся видео с самым большим числом.",
            "Пусто, если ни одно длинное видео канала не набрало просмотров с прошлого чтения.",
        ),
        "Дата видео-лидера": (
            "Когда вышло видео-лидер.",
            "Дата публикации на YouTube, ГГГГ-ММ-ДД.",
            "Пусто, если видео-лидера нет.",
        ),
        "Его просмотров за сутки": (
            "Сколько просмотров в сутки набирает видео-лидер.",
            "То самое число, по которому выбран видео-лидер (см. его колонку). Округлено до целого.",
            "Пусто, если видео-лидера нет.",
        ),
        "Просмотров на подписчика": (
            "Все просмотры канала на одного подписчика. Просто число для глаза: каналы с накруткой отсюда уже убраны.",
            "Все просмотры канала ÷ подписчики, округлено до целого. Накрутку ловят 4 правила (решение владельца "
            "23.10.2026), канал с любым из них не показывается, пока у него нет чистого замера через 60 дней после пойманного (канал, который прогоны больше не проверяют, скрыт насовсем): купленные лайки (у видео лайков больше 15 % от "
            "просмотров при 1000+ просмотрах, или так у двух видео со 100+ просмотрами, у малых каналов у трёх, или "
            "лайков вдвое больше просмотров); купленные просмотры (больше половины просмотров дают видео с 5000+ "
            "просмотров почти без лайков, меньше 1 на 1000); мёртвые подписчики (у канала с 1000+ подписчиков обычное "
            "видео набирает меньше 20 % от числа подписчиков, а лучшее меньше 10×); подписчики пачкой (между замерами "
            "через 48+ часов пришло 50+ подписчиков, у малых 30+, и на каждые 100 новых просмотров 5+ новых подписчиков). "
            "Каналов, где Shorts больше, чем видео, тоже нет. Меньше 10 просмотров канала на подписчика — канал не "
            "показывается (BOT_VIEWS_PER_SUB=10, решение владельца 26.10.2026). Канала со «*» нет на вкладках, в любом "
            "возрасте (решение владельца 26.10.2026; до этого только старые): у него подписчиков больше, чем просмотров у "
            "лучшего видео.",
            "Пусто, если YouTube не дал число просмотров канала.",
        ),
        "Найден фразами": (
            "Какие фразы поиска нашли этот канал.",
            "До 3 фраз, в выдаче которых было его длинное видео (20 минут и больше).",
            "Пусто, если ни одна фраза его ещё не находила (канал только перемеряется).",
        ),
        "Дата добавления": (
            "Когда канал впервые попал в наблюдение.",
            "Дата первого прогона, где канал записан с подписчиками меньше 1000, ГГГГ-ММ-ДД. Канал попадает на вкладку не раньше "
            "своего второго замера: рост меряется между замерами (прошлый замер старше %d часов). Поэтому дата здесь всегда хотя бы "
            "на день раньше последнего прогона; каналы, найденные в последнем прогоне, считает строка «До монеты: новых в "
            "последнем прогоне» на вкладке «Синхронизация»." % HEAT_MIN_HOURS,
            "Всегда заполнено.",
        ),
    },
    "runs": {
        "Вкладки": (
            "Номера вкладок «Аномалии 1–4», правилам которых подходит эта строка. Колонка есть только на листах запусков в файле "
            "аномалии.xlsx (в Google-таблицу листы запусков не уходят). Канала, которого нет в таблице по решению владельца "
            "(Shorts больше, чем видео, «*», меньше 10 просмотров канала на подписчика или накрутка: купленные лайки, купленные "
            "просмотры, мёртвые подписчики или подписчики пачкой, см. «Просмотров на подписчика» на вкладке «До монеты»), нет и на "
            "этих вкладках, хотя номера здесь стоят.",
            "1: молодой канал, до 30 видео. 2: молодой, до 269 видео. 3: старый канал с первым длинным видео моложе 90 дней, "
            "до 30 видео. 4: старый, до 269 видео. Канал с 30 видео и меньше стоит на двух вкладках, например «1, 2».",
            "Пусто у строк до версии v4 (нет числа видео): они не стоят ни на одной из вкладок «Аномалии 1–4», только на «Все каналы».",
        ),
    },
    "lists": {
        "Ключи": (
            "Фразы для поиска на YouTube. Одна фраза в одной ячейке.",
            "Скрипт читает колонку при каждом запуске. Фраза ищет видео от 20 минут в категории «Музыка» (регион США) "
            "страницами по 50 видео; на весь проект 100 поисков в сутки. Фраза, где есть слово из чёрного списка ключей "
            "или из чёрного списка ЦА, не ищется. Строка с # в начале это комментарий.",
            "Если колонка пустая, остаются прежние фразы (последнее чтение, потом файл keywords.txt).",
        ),
        "Чёрный список ключей": (
            "Слова и куски слов, которых вы не хотите.",
            "Ищется внутри любого текста, регистр не важен («дожд» поймает «дождь»). Фраза поиска с таким куском не ищется. "
            "Видео с ним в названии или в имени канала выбрасывается (число в «Чёрный список ключевиков» на вкладке «Фразы»). "
            "Канал, у которого такое слово в названии топ-видео, не становится аномалией; обход пропускает канал "
            "с таким словом в имени. Подсказки с таким куском не показываются.",
            "Может быть пустой: тогда ничего не отсеивается.",
        ),
        "Чёрный список ЦА": (
            "Теги стран, языков и слов, чьи каналы и видео вам не нужны (Индия, Пакистан...).",
            "В ячейке только название тега, его можно выбрать из списка. Что скрыто за тегом (коды стран, языки, слова), "
            "записано в файле tags_ta.txt на компьютере. Тег, которого нет в файле, не действует и попадает в finder.log. "
            "Совпадение убирает видео, а канал убирается, если под тег попало его название или язык, либо любое его длинное "
            "видео (название, теги, язык). Фраза поиска с запрещённым словом не ищется. Страна в профиле канала здесь не считается. "
            "Число убранных видео стоит в «Чёрный список ЦА» на вкладке «Фразы».",
            "Может быть пустой: тогда ЦА не отсеивается.",
        ),
        "Белый список ЦА": (
            "Теги тех, кто нужен больше всего (США, Германия, Франция). Ничего не убирает, только ставит выше.",
            "Порядок тегов сверху вниз и есть приоритет: верхний самый главный. Что скрыто за тегом, записано в tags_white.txt. "
            "Обход открывает сначала каналы с верхним тегом; в вкладках «Аномалии» они стоят выше, а название тега "
            "пишется в колонке «Белый список ЦА». Страна в профиле канала здесь считается.",
            "Может быть пустой: тогда приоритета нет.",
        ),
        "Чёрный список каналов": (
            "Каналы, которые брать нельзя.",
            "Ссылка на канал (https://www.youtube.com/@имя или …/channel/UC…), @имя или ID канала. Такой канал никогда не "
            "станет аномалией и обход не идёт через него. Каждое @имя скрипт один раз за запуск превращает в ID "
            "(1 единица квоты, не поиск). Видео такого канала считаются в «Чёрный список ключевиков».",
            "Может быть пустой: тогда никто не исключён.",
        ),
        "Дата добавления": (
            "Колонка справа от каждого из пяти списков. Скрипт ставит её сам, править не нужно.",
            "При каждом чтении вкладки скрипт ставит сегодняшнюю дату (ГГГГ-ММ-ДД, по часовому поясу таблицы) рядом с "
            "записью, у которой даты ещё нет. Если запись стёрли, дата стирается тоже. Строки с # даты не получают.",
            "Пусто у пустой строки, у комментария # и у записи, которую скрипт ещё не видел (до первого запуска после ввода).",
        ),
        "Как пользоваться": (
            "Справка для людей: правила вкладки «Списки» по строке на правило. Скрипт эту колонку не читает.",
            "Колонка K: заголовок и 10 строк текста (одна запись в ячейке, комментарии #, даты, что такое каждый список, "
            "что значит «*»). Текст берётся из LISTS_HINT в sheets_webhook.gs и пишется только когда вкладка создаётся "
            "или переносится на новый вид.",
            "Пусто ниже 11-й строки.",
        ),
    },
    "phrases": {
        "Дата поиска": (
            "Когда была эта проверка фразы. Одна строка это один визит фразы в один запуск.",
            "Начало запуска по часам компьютера, ГГГГ-ММ-ДД чч.мм. Новые строки сверху. В блок последнего запуска "
            "добавлены и фразы, которых в нём не искали, но искали за последние 30 дней (ACTIVE_DAYS=30): "
            "у них «Поисков в запуске» 0.",
            "Всегда заполнено.",
        ),
        "Фраза": (
            "Фраза поиска из колонки «Ключи» на вкладке «Списки».",
            "Как записана. Порядок строк в запуске: сначала архианомалии (у кого шанс «случайно» меньше, тот выше), потом по key_score "
            "от большего к меньшему, потом по алфавиту.",
            "Всегда заполнено.",
        ),
        "Дата добавления": (
            "День, когда фразу впервые искали.",
            "Дата самого раннего визита этой фразы в базе. Это не день, когда фразу вписали в «Списки»: тот день "
            "стоит на самой вкладке «Списки».",
            "Всегда заполнено.",
        ),
        "Поисков всего": (
            "Сколько поисков фраза потратила за всё время.",
            "Сумма «Поисков в запуске» по всем визитам фразы до этой строки включительно. Один поиск это одна страница "
            "выдачи (до 50 видео). На весь проект 100 поисков в сутки.",
            "Пусто в строках старых запусков, где у фразы не записано окно дат.",
        ),
        "Видео всего": (
            "Сколько видео нашёл поиск по фразе за всё время.",
            "Сумма «Найдено видео» по всем визитам до этой строки. Одно видео, найденное в двух визитах, считается дважды.",
            "Пусто в строках старых запусков без окна дат.",
        ),
        "Видео с просмотрами": (
            "Сколько подошедших видео (20+ минут) с видимыми просмотрами нашла фраза за всё время.",
            "Сумма по визитам: видео из «Подошло», у которых просмотры не скрыты (визит, прерванный из-за канала, "
            "в счёт не идёт). Из этих видео считаются «Просмотров в среднем» и «Просмотры к норме».",
            "Пусто в строках старых запусков без окна дат.",
        ),
        "Просмотров в среднем": (
            "Средние просмотры подошедших видео этой фразы.",
            "Сумма просмотров ÷ «Видео с просмотрами» по всем визитам. Округлено до целых.",
            "Пусто, если нет ни одного видео с просмотрами.",
        ),
        "Просмотры к норме": (
            "Во сколько раз просмотры видео фразы больше обычного для видео такого же возраста. 1,0 значит как обычно.",
            "Для каждого видео: его просмотры (не больше 10 медиан своего возраста, VIEW_CAP=10) ÷ средние (тоже обрезанные) просмотры "
            "видео того же возраста. Возраст делится на классы: до 3, 3–5, 5–9, 9–16, от 16 дней (AGE_EDGES); "
            "норма есть у класса, где не меньше 30 видео (MIN_REF=30), данные за 30 дней. "
            "В колонке среднее этих чисел по всем видео фразы за всё время. Округлено до 0,01.",
            "Пусто, если ни у одного видео фразы нет нормы (мало видео в классе).",
        ),
        "key_score": (
            "Оценка фразы: 1,00 это обычная фраза. Больше 1 фраза лучше обычной, меньше 1 хуже.",
            "(сумма «Просмотры к норме» всех видео + 10) ÷ (число таких видео + 10), то есть средние просмотры к норме, "
            "подтянутые к 1,0 десятью условными видео (K_VIEWS=10); умножить на корень из "
            "(обычное число видео в сутки ÷ видео в сутки у фразы). «Обычное» это середина по всем фразам за 30 дней. "
            "Видео в сутки у фразы берётся из окон, прочитанных до конца, и подтянуто к обычному тремя условными днями "
            "(K_DAYS=3); ниже четверти обычного не считается. Итог зажат между 0,1 и 10. "
            "Меньше 3 видео с нормой, или обычное число видео в сутки неизвестно: всегда 1,00 (MIN_SCORED=3). "
            "Читать так: хорошие просмотры и узкая выдача (мало видео в сутки, меньше соперников) дают больше 1. "
            "key_score двигает фразу в очереди поиска: вес = корень из key_score, от 0,5 до 2. "
            "Пример: (182,9 + 10) ÷ (148 + 10) = 1,22; 1,22 × √(2,48 ÷ 2,25) = 1,28.",
            "Пусто в строках старых запусков без окна дат.",
        ),
        "Найдено видео": (
            "Сколько видео вернул поиск в этом визите.",
            "Все видео со всех прочитанных страниц выдачи. Поиск просит видео от 20 минут, категория «Музыка», регион США, "
            "по важности, в окне дат «Окно с» – «Окно по». Дальше число делится без остатка: Найдено видео = "
            "Чёрный список ключевиков + Чёрный список ЦА + Стрим или без данных + Короче 20 минут + Подошло.",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Чёрный список ключевиков": (
            "Сколько видео выбросил чёрный список ключей (и чёрный список каналов).",
            "Видео, у которого в названии или в имени канала есть слово из чёрного списка ключей (ищется внутри слова, "
            "регистр не важен), или чей канал стоит в чёрном списке каналов. Они только считаются.",
            "Пусто у фраз, которых в этом запуске не искали. 0 значит, что ничего не выброшено.",
        ),
        "Чёрный список ЦА": (
            "Сколько видео выбросил чёрный список ЦА.",
            "Видео, у которого в названии, имени канала или тегах слово из чёрного списка ЦА, либо язык или письменность "
            "страны из тега; а также подошедшие видео каналов, которых проверка ЦА выбросила целиком "
            "(любое длинное видео канала попало под тег).",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Стрим или без данных": (
            "Сколько видео оказались трансляциями или без данных.",
            "Прямые эфиры, ожидаемые эфиры, а также видео, о которых YouTube ничего не вернул (удалено, закрыто, нет нужных полей).",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Короче 20 минут": (
            "Сколько видео короче 20 минут.",
            "Видео короче 1200 секунд (MIN_DURATION). Поиск просит длинные видео, но пара коротких попадается.",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Подошло": (
            "Сколько видео подошли: 20 минут и дольше, не из чёрных списков, не трансляция.",
            "Только эти видео идут дальше: по ним берутся каналы.",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Каналов": (
            "Сколько разных каналов у подошедших видео.",
            "Считаются только каналы с 1000 и более подписчиков (MIN_SUBS), которых не выбросила проверка ЦА.",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Аномалий": (
            "Сколько из этих каналов оказались аномалиями в этом запуске.",
            "Аномалия: канал молодой, или старый с первым длинным видео моложе 90 дней; на вкладке «Видео» меньше 270 видео; "
            "есть топ-видео 20+ минут из музыки; в названии топ-видео нет слова из чёрного списка. "
            "Считаются и каналы, что уже были в таблице раньше.",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Прервано": (
            "Отметка «да»: чтение выдачи оборвалось на ошибке.",
            "«да», если после первой страницы поиск упал (например кончилась квота или пропала сеть). "
            "Прочитанное сохранено, но это окно дат при следующем запуске читается заново с начала.",
            "Пусто, если визит дошёл до конца.",
        ),
        "Поисков в запуске": (
            "Сколько поисков фраза потратила в этом визите.",
            "Одна страница выдачи (до 50 видео) это один поиск из 100 в сутки (SEARCH_BUDGET=100 на запуск). "
            "Первая страница есть у каждой фразы из очереди, вторая и дальше берут остаток запаса. "
            "0 значит, что фразу в этом запуске не искали: строка добавлена для обзора.",
            "Пусто в строках старых запусков без окна дат.",
        ),
        "Окно с": (
            "С какого времени искали видео (по дате выхода видео).",
            "Начало окна дат в часах компьютера. Новая фраза: окно 30 дней, которое кончается за 48 часов до запуска "
            "(INDEX_LAG_HOURS=48: YouTube индексирует с опозданием); до 2 страниц (PROBE_PAGES=2). Дальше окна по 1–7 дней "
            "на примерно 30 видео (PAGE_FILL=30); отставшая фраза берёт окно до 8 дней; старше 30 дней пропускается.",
            "Пусто у фраз, которых в этом запуске не искали, и в строках старых запусков.",
        ),
        "Окно по": (
            "До какого времени искали видео (по дате выхода видео).",
            "Конец окна дат; следующий визит фразы начнётся отсюда, если окно прочитано до конца. Если визит прервала ошибка, "
            "или окно на несколько дней не прочитано до конца, следующий запуск начнёт заново с «Окно с». "
            "Если оборвалась проверка каналов, «Окно по» равно «Окно с» (окно не сделано).",
            "Пусто у фраз, которых в этом запуске не искали, и в строках старых запусков.",
        ),
        "Выдача целиком": (
            "Знаем ли мы, сколько всего видео в выдаче окна: «да», «по теме» или «нет».",
            "«да»: Google отдал все страницы окна до конца, мы прочитали всё. "
            "«по теме»: до конца не дошли, но видно, что нужные видео кончились: в последних 20 найденных не больше 1 "
            "со словами фразы (нужно не меньше 40 видео); размер выдачи тогда равен числу видео со словами фразы. "
            "«нет»: размер выдачи неизвестен. «Видео в сутки» считается только при «да» и «по теме».",
            "Пусто у фраз, которых в этом запуске не искали.",
        ),
        "Видео в сутки": (
            "Сколько видео в сутки дают слова фразы в окне. Показывает, насколько тема тесная.",
            "Размер выдачи ÷ дни окна. Размер: «Найдено видео» при «да», число видео со словами фразы при «по теме». "
            "Округлено до 0,1. Пример: 35 ÷ 30 дней = 1,2.",
            "Пусто при «нет» и когда визит прерван.",
        ),
        "Новых аномалий": (
            "Сколько новых аномальных каналов дала фраза в этом запуске (поиском).",
            "Новый канал это тот, которого раньше не было в таблице ни в одном запуске. Если канал вывели несколько фраз, "
            "он делится между ними поровну (1 канал на 2 фразы: по 0,5). Округлено до 0,01.",
            "Пусто у фраз без визита. 0 значит, что нового нет.",
        ),
        "Через обход": (
            "Сколько новых аномалий нашёл обход, начав с каналов, что вывела эта фраза.",
            "Обход идёт по избранным каналам и плейлистам от найденных каналов и не тратит поиски. Новый канал, который "
            "он нашёл, делится поровну между фразами, чьи каналы были началом пути. Заполняется в конце запуска, поэтому "
            "в первой отправке в таблицу (до обхода) всегда 0.",
            "Пусто у фраз без визита. 0 значит, что обход ничего нового не нашёл.",
        ),
        "Архианомалия": (
            "Отметка: в маленькой выдаче по фразе нашёлся новый аномальный канал. Это «живая ниша».",
            "Ставится, если вместе выполнено: размер выдачи известен («да» или «по теме»); в выдаче не больше 50 видео "
            "(SMALL_VIDEOS=50) и не больше 5 в сутки (SMALL_PER_DAY=5); среди её аномальных каналов есть хотя бы один, "
            "которого раньше не было в таблице. В скобках «случайно в N%»: с каким шансом при обычной доле аномалий "
            "(за 30 дней, не меньше 0,01) в выдаче такого размера случайно нашлось бы столько же аномальных каналов "
            "или больше. Проверка на случайность сейчас выключена (ARCH_CHANCE=1,0), поэтому процент только для справки. "
            "Пример: да (случайно в 14%).",
            "Пусто, если условия не выполнены (почти всегда).",
        ),
        "Рост числа новых видео": (
            "Растёт ли тема: сколько видео в сутки сейчас против прошлого.",
            "Видео в сутки за последние 14 дней ÷ видео в сутки за 14 дней до них (по окнам с известным размером выдачи, "
            "пробу в 30 дней не считаем). 1: без перемен, больше 1: растёт, меньше 1: падает. "
            "Если раньше было 0 видео, то 99. Не больше 99. Округлено до 0,1.",
            "Пусто, пока мало данных: нужно не меньше 10 дней окон с известным размером выдачи в каждом из двух периодов "
            "по 14 дней и вместе не меньше 30 видео. То есть нужна история примерно в 4 недели с первого обычного окна "
            "фразы (проба в 30 дней не считается).",
        ),
        "Новых на 100 поисков": (
            "Сколько новых аномалий фраза даёт на 100 потраченных поисков (за всё время).",
            "100 × (все новые аномалии фразы за всё время, то есть «Новых аномалий» и «Через обход») ÷ «Поисков всего». "
            "Пример: 2 ÷ 1 × 100 = 200.",
            "Пусто, если у фразы 0 поисков.",
        ),
        "Новых на 1000 видео": (
            "Сколько новых аномалий фраза даёт на 1000 найденных видео (за всё время).",
            "1000 × (все новые аномалии фразы) ÷ «Видео всего». Пример: 2 ÷ 35 × 1000 = 57,1.",
            "Пусто, если видео ещё не было.",
        ),
        "Урожай ×": (
            "Во сколько раз фраза урожайнее среднего по всему списку. 1,0 значит средняя фраза, 2,0 в два раза лучше.",
            "(новые аномалии фразы + 5 × средний урожай) ÷ (поиски фразы + 5) ÷ средний урожай. "
            "Средний урожай = новые аномалии всех фраз ÷ поиски всех фраз за всё время. "
            "5 условных поисков (YIELD_PRIOR_SEARCHES=5) нужны, чтобы фраза с одним поиском не прыгала. "
            "Пример: (5,5 + 5 × 0,729) ÷ (2 + 5) ÷ 0,729 = 1,79.",
            "Пусто, пока по всему списку не найдено ни одной новой аномалии (средний урожай 0).",
        ),
        "Каналов на 100 видео": (
            "Сколько каналов даёт 100 подошедших видео в этом визите. Мало значит, что одни и те же каналы выкладывают много.",
            "100 × «Каналов» ÷ «Подошло» этого визита. Заголовок говорит «видео», но делится именно на «Подошло» "
            "(видео от 20 минут), а не на «Найдено видео». Пример: 100 × 11 ÷ 34 = 32,4.",
            "Пусто, если «Подошло» 0 или у фразы в этом запуске не было визита.",
        ),
    },
    "suggest": {
        "Подсказка": (
            "Тег с видео, по которому можно завести новую фразу поиска. Скрипт сам фразу не добавляет.",
            "Берутся теги видео (20+ минут), найденных поиском в запуске, но только те, что есть хотя бы у одного "
            "видео канала-аномалии. Тег подходит, если в нём 3–40 знаков и 1–4 слова, он не из одних служебных слов "
            "(music, mix, playlist...), не число и не имя самого канала. Не показывается тег, который уже внутри вашей "
            "фразы (пробелы не важны: outlawcountry = outlaw country) или под чёрным списком ключей или ЦА. "
            "Считаются последние 14 дней (SUGGEST_DAYS=14), нужно не меньше 2 аномальных каналов (SUGGEST_MIN_CHANNELS=2), "
            "в таблице до 20 строк (SUGGEST_TOP=20), самые сильные сверху (по «Чаще обычного ×»).",
            "Всегда заполнено.",
        ),
        "Дата добавления": (
            "День, когда тег впервые увидели.",
            "Первый запуск за последние 30 дней (SUGGEST_KEEP_DAYS=30), где тег был у видео аномального канала. "
            "Старше 30 дней скрипт не помнит, поэтому раньше не покажет.",
            "Всегда заполнено.",
        ),
        "Аномальных каналов": (
            "Сколько разных каналов-аномалий за 14 дней имели видео с этим тегом.",
            "Число разных каналов, которые в каком-то запуске за 14 дней были аномалиями и у которых видео несло этот тег.",
            "Всегда заполнено (не меньше 2).",
        ),
        "Всех каналов": (
            "Сколько всего разных каналов за 14 дней имели видео с этим тегом.",
            "Все каналы с видео от 20 минут, найденными поиском, у которых есть этот тег: аномальные и нет. Считается "
            "только в запусках, где этот тег был и у видео какого-то канала-аномалии.",
            "Всегда заполнено.",
        ),
        "Доля аномальных": (
            "Какая часть каналов с этим тегом оказалась аномалиями.",
            "«Аномальных каналов» ÷ «Всех каналов», в процентах без дробей. Пример: 4 ÷ 7 = 57%.",
            "Всегда заполнено.",
        ),
        "Пример канала": (
            "Один канал-аномалия с этим тегом, чтобы посмотреть глазами.",
            "Канал с самым новым замером среди аномалий, у которых видео с этим тегом за 14 дней.",
            "Всегда заполнено.",
        ),
        "Чаще обычного ×": (
            "Во сколько раз аномалий среди каналов с этим тегом больше обычного. 1,0 значит как обычно.",
            "(аномальные + 10 × обычная доля) ÷ (все + 10) ÷ обычная доля. Обычная доля = аномальные каналы ÷ все каналы, "
            "у которых есть хотя бы один тег, общий с аномалией (за 14 дней). 10 условных каналов (SUGGEST_PRIOR=10) нужны, "
            "чтобы 2 из 2 не обгоняло 4 из 7. По этому числу строки стоят от большего к меньшему. "
            "Округлено до 0,1. Пример: 4,7 значит, что аномалий в 4,7 раза больше обычного.",
            "Всегда заполнено.",
        ),
        "В поиске с": (
            "Дата, с которой программа сама добавила эту подсказку в список фраз для поиска.",
            "День запуска, в котором подсказка прошла все пороги: её теги стоят у 3 и больше аномальных каналов за 14 дней, "
            "встречаются у них в 3 и больше раз чаще обычного, а типичное топ-видео этих каналов (медиана) набрало от "
            "10 000 просмотров. За запуск добавляется не больше 3 фраз, всего не больше 30. Искать начинают со следующего "
            "полного запуска.",
            "Подсказку не добавляли в поиск. Убрать добавленную: впишите её в «Чёрный список ключей» на вкладке «Списки» "
            "— это же уберёт из результатов каналы с этим словом.",
        ),
    },
    "help": {
        "Вкладка": (
            "Название вкладки, у которой есть колонка из этой строки.",
            "Берётся из списка вкладок скрипта. «Все каналы» и четыре вкладки «Аномалии» устроены одинаково и описаны одной "
            "строкой на колонку. «Все каналы» это каждый найденный канал, какого бы он ни был возраста и сколько бы ни было "
            "у него видео; вкладки «Аномалии» это те из них, что подошли их правилам. На всех пяти нет каналов из чёрного "
            "списка каналов и четырёх видов каналов по решению владельца (16.10.2026, 23.10.2026 и 26.10.2026): у кого Shorts больше, "
            "чем видео на вкладке «Видео» (SHORTS_PER_VIDEO=1); со «*» (подписчиков больше, чем просмотров у лучшего видео), в любом "
            "возрасте; у кого меньше 10 просмотров канала на подписчика (BOT_VIEWS_PER_SUB=10); и каналов "
            "с накруткой: купленные лайки, купленные просмотры, мёртвые подписчики или подписчики пачкой (см. «Просмотров на "
            "подписчика» на вкладке «До монеты»), такой канал не показывается, пока у него нет чистого замера через 60 дней после пойманного (BOT_DAYS=60; канал, который прогоны больше не проверяют, скрыт насовсем). Листы запусков в файле хранят всех.",
            "Всегда заполнено.",
        ),
        "Колонка": (
            "Заголовок колонки так, как он написан в таблице.",
            "Буква в букву, как в первой строке вкладки. Под каждым таким заголовком в таблице стоит та же справка в виде примечания.",
            "Всегда заполнено.",
        ),
        "Что это": (
            "Коротко: что показывает колонка.",
            "Пишется вручную в скрипте и проверяется тестом: у каждой колонки каждой вкладки есть своя запись.",
            "Всегда заполнено.",
        ),
        "Как считается": (
            "Откуда берётся число и по какой формуле, с примером и с названиями настроек.",
            "Пишется вручную в скрипте, рядом с кодом, который считает колонку.",
            "Всегда заполнено.",
        ),
        "Когда пусто": (
            "Почему клетка бывает пустой и когда она заполнится.",
            "Пишется вручную в скрипте. «Всегда заполнено» значит, что пустой клетки в этой колонке быть не должно.",
            "Всегда заполнено.",
        ),
    },
    "bots": {
        "Ссылка на канал": (
            "Канал, который сначала был нормальным, а потом его поймало правило против ботов и накрутки. Такой канал скрыт со всех "
            "остальных вкладок, а здесь остаётся навсегда.",
            "Ссылка на канал на YouTube.",
            "Всегда заполнено.",
        ),
        "Когда был нормальным": (
            "Дата последнего замера, где ни одно правило против ботов канал не ловило.",
            "ГГГГ-ММ-ДД.",
            "Всегда заполнено.",
        ),
        "Когда стал ботом": (
            "Дата первого замера после этого, где правило канал поймало.",
            "ГГГГ-ММ-ДД.",
            "Всегда заполнено.",
        ),
        "Какое правило поймало": (
            "Почему канал считается ботом.",
            "Одно из: купленные лайки, купленные просмотры, мёртвые подписчики, подписчики пачкой, мало просмотров на подписчика "
            "(меньше 10), подписчиков больше, чем просмотров у лучшего видео («*»).",
            "Всегда заполнено.",
        ),
        "Подписчики тогда": (
            "Подписчики на дату «Когда был нормальным».",
            "Число от YouTube.",
            "Всегда заполнено.",
        ),
        "Подписчики сейчас": (
            "Подписчики в последнем замере канала.",
            "Число от YouTube.",
            "Всегда заполнено.",
        ),
    },
    "sync": {
        "Что": (
            "Название строки: что именно сообщает синхронизация.",
            "Двенадцать строк по порядку: Состояние, Проверено, Последняя удачная выгрузка, Каналов в базе, Каналов в таблице, "
            "Из них на вкладках «Аномалии 1–4», В чёрном списке каналов (не показаны), Отсеяны правилами: шортсы, «*», "
            "накрутка (не показаны), До монеты: каналов под наблюдением, До монеты: новых в последнем прогоне (на вкладке не "
            "раньше следующего), Прогон, Следующая отметка не позже.",
            "Всегда заполнено.",
        ),
        "Значение": (
            "Ответ на вопрос из первой колонки. Вкладку пишет только программа синхронизации (finder.py --sync).",
            "Состояние: OK, если каждый найденный канал стоит в таблице, иначе «ТРЕВОГА: причина». "
            "Каналов в базе: все каналы, у которых есть замер. Каналов в таблице: сколько строк на вкладке «Все каналы» "
            "(все каналы из базы, кроме чёрного списка и отсеянных правилами). Из них на вкладках «Аномалии 1–4»: сколько каналов "
            "подошло правилам хотя бы одной из четырёх вкладок. В чёрном списке каналов (не показаны): каналы из базы, которых в "
            "таблице нет по решению владельца. Отсеяны правилами: каналы из базы, у которых Shorts больше, чем видео, или со «*», "
            "или меньше 10 просмотров канала на подписчика, или с накруткой: купленные лайки, купленные просмотры, мёртвые подписчики или подписчики пачкой (см. "
            "«Просмотров на подписчика» на вкладке «До монеты»); канал из чёрного списка считается только там. "
            "До монеты: каналов под наблюдением: сколько каналов меньше чем с 1000 подписчиков замерено в последнем прогоне "
            "(их перемеряют каждый прогон; на вкладку «До монеты» из них попадают те, что резко растут). "
            "До монеты: новых в последнем прогоне (на вкладке не раньше следующего): сколько из них записано в последнем прогоне впервые; "
            "рост меряется между замерами, поэтому на вкладке такой канал появится не раньше следующего прогона. "
            "Прогон: идёт ли сейчас поиск (finder.py или run_all.py). Следующая отметка не позже: к этому времени "
            "синхронизация должна обновить вкладку снова; если время прошло, она остановилась. Времена: ГГГГ-ММ-ДД чч:мм и сдвиг от "
            "UTC (+0700) по часам компьютера, где она работает.",
            "Пусто у «Последней удачной выгрузки», пока не было ни одной.",
        ),
    },
}

# The number format of every column, by group and header text, never by position: a column that is added, removed or
# moved cannot change the format of another one. The patterns are Google Sheets' own. "@" is text, and so is every date
# (an ISO date as in the workbook), which is never read as a number; "General" leaves the cell as it comes, for the links
# (a "@" cell would turn =HYPERLINK into text) and for "поиск". The Apps Script sets the pattern on the whole column of
# the tab, below the data too, before the values go in, so no format of an earlier layout survives.
COLUMN_FORMATS = {
    "anomalies": {
        "Score": "0.0", "*": "@", "Heat": "0.0###", "Разгон": "0.0##", "Охват": "0.0####", "Просмотры за сутки": "#,##0",
        "Стабильность": "0.0####", "Ссылка на канал": "General", "Подписчики": "#,##0", "Возраст (дни)": "0",
        "Всего видео": "0", "Просмотры топ-видео": "#,##0", "Название топ-видео": "@", "Дата топ-видео": "@",
        "Белый список ЦА": "@", "Найден через": "General", "Дата добавления": "@", "Найден фразами": "@",
        "Score по просмотрам": "#,##0.0", "Лайков на 1000 просмотров": "0.0", "VPH": "#,##0.0"},
    "small": {
        "Score": "0.0", "Ссылка на канал": "General", "Подписчики": "#,##0", "Подписчиков за сутки": "0.0",
        "Разгон подписчиков": "0.0#", "Просмотров канала за сутки": "#,##0", "Разгон просмотров": "0.0#",
        "Возраст (дни)": "0", "Всего видео": "0", "Видео-лидер прироста": "General", "Дата видео-лидера": "@",
        "Его просмотров за сутки": "#,##0", "Просмотров на подписчика": "#,##0", "Найден фразами": "@", "Дата добавления": "@"},
    "bots": {
        "Ссылка на канал": "General", "Когда был нормальным": "@", "Когда стал ботом": "@", "Какое правило поймало": "@",
        "Подписчики тогда": "#,##0", "Подписчики сейчас": "#,##0"},
    "phrases": {
        "Дата поиска": "@", "Фраза": "@", "Дата добавления": "@", "Поисков всего": "0", "Видео всего": "#,##0",
        "Видео с просмотрами": "#,##0", "Просмотров в среднем": "#,##0", "Просмотры к норме": "0.00", "key_score": "0.00",
        "Найдено видео": "#,##0", "Чёрный список ключевиков": "#,##0", "Чёрный список ЦА": "#,##0",
        "Стрим или без данных": "#,##0", "Короче 20 минут": "#,##0", "Подошло": "#,##0", "Каналов": "#,##0",
        "Аномалий": "#,##0", "Прервано": "@", "Поисков в запуске": "0", "Окно с": "@", "Окно по": "@",
        "Выдача целиком": "@", "Видео в сутки": "0.0", "Новых аномалий": "0.0#", "Через обход": "0.0#",
        "Архианомалия": "@", "Рост числа новых видео": "0.0", "Новых на 100 поисков": "0.0", "Новых на 1000 видео": "0.0",
        "Урожай ×": "0.00", "Каналов на 100 видео": "0.0"},
    "suggest": {
        "Подсказка": "@", "Дата добавления": "@", "Аномальных каналов": "0", "Всех каналов": "0",
        "Доля аномальных": "0%", "Пример канала": "General", "Чаще обычного ×": "0.0",
        "В поиске с": "@"},  # the share goes out as "57%", which Sheets reads as 0.57
    "help": {header: "@" for header in HELP_HEAD},
    "sync": {header: "@" for header in SYNC_HEAD},
}


def column_formats(group: str, head: list) -> list:
    """The Sheets format of each column of `head`, found by its header text; a header with no format (a test forbids it) is "General"."""
    return [COLUMN_FORMATS[group].get(header, "General") for header in head]


def column_note(group: str, header: str) -> str:
    """The note on the header cell: the three texts of COLUMN_HELP; empty for a header it does not know."""
    if header not in COLUMN_HELP[group]:
        return ""
    what, how, empty = COLUMN_HELP[group][header]
    return "%s\n\nКак считается: %s\n\nКогда пусто: %s" % (what, how, empty)


def help_sheet(shown: dict | None = None) -> tuple:
    """The tab «Справка» as write_xlsx and push_sheets take a sheet: one row per column of every group of COLUMN_HELP.
    `shown`: {group: headers}, only these columns (the Google Sheet lists the columns it has); None: all of them."""
    rows = [HELP_HEAD]
    for group, columns in COLUMN_HELP.items():
        rows += [[HELP_TITLES[group], header, *texts] for header, texts in columns.items()
                 if shown is None or header in shown.get(group, ())]
    return HELP_TAB, HELP_WIDTHS, rows


def approved_tabs() -> dict | None:
    """{tab key: {"approved": [headers], "pending": [headers]}} from sheet_columns.json; None (and a warning) when the
    file cannot be read: with no list of approved columns nothing goes to the Google Sheet."""
    try:
        tabs = json.loads(SHEET_COLUMNS.read_text(encoding="utf-8"))["tabs"]
        if not all(isinstance(tab["approved"], list) for tab in tabs.values()):
            raise TypeError(tabs)
        return tabs
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        log.warning("Нет списка одобренных колонок %s (%s): в Google-таблицу ничего не уходит", SHEET_COLUMNS.name,
                    type(err).__name__)
        return None


def say_once(*what) -> bool:
    """True the first time in this process for `what`."""
    if what in WARNED_COLUMNS:
        return False
    WARNED_COLUMNS.add(what)
    return True


def approved_rows(name: str, rows: list, approved: list) -> list:
    """`rows` of the tab `name` with exactly the columns of `approved`, in that order, found by the header text. A column
    the code makes that is not approved is left out (the workbook keeps it); an approved one the code no longer makes is
    empty, so no other column shifts. Each case is said once."""
    where = {header: n for n, header in enumerate(rows[0])}
    for header in rows[0]:
        if header not in approved and say_once(name, header):
            log.warning("Новая колонка «%s» (вкладка «%s») ждёт одобрения владельца: в Google-таблицу не попадает",
                        header, name)
    for header in approved:
        if header not in where and say_once(name, header, "gone"):
            log.warning("Колонка «%s» (вкладка «%s») одобрена, но скрипт её больше не делает: в Google-таблице она пустая",
                        header, name)
    return [[row[where[header]] if header in where and where[header] < len(row) else (header if n == 0 else "")
             for header in approved] for n, row in enumerate(rows)]  # the title stays on the empty column


def tab_body(approved: dict, key: str, sheet: tuple, mode: str = "replace") -> dict | None:
    """One tab of the Google Sheet as the Apps Script takes it, from `sheet` = (name, widths, rows), with only the columns
    that `approved` (sheet_columns.json) lists for `key`; None (and a warning, once) when it lists none."""
    name, widths, rows = sheet
    columns = approved.get(key, {}).get("approved", [])
    if not columns:
        if say_once(name, "no columns"):
            log.warning("Для вкладки «%s» нет одобренных колонок: в Google-таблицу она не попадает", name)
        return None
    width = dict(zip(rows[0], widths))
    formats = column_formats(TAB_GROUPS[key], columns)
    body = {"key": key, "name": name, "mode": mode, "widths": [width.get(header, 12) for header in columns],
            "rows": [[sheets_cell(v, pattern) for v, pattern in zip(row, formats)] for row in approved_rows(name, rows, columns)],
            "formats": formats,
            "notes": [column_note(TAB_GROUPS[key], header) for header in columns]}
    return {**body, "wrap": True} if key == "help" else body


def status_body(state: dict) -> dict | None:
    """The status tab «Синхронизация» as the Apps Script takes it, from a state record of the sync (see sync_cycle); None
    when sheet_columns.json cannot be read or lists no columns for it."""
    approved = approved_tabs()
    return None if approved is None else tab_body(approved, "sync", sync_status_sheet(state))


def sheet_bodies(sheets: list[tuple[str, list[float], list[list]]]) -> list[dict]:
    """The tabs of the Google Sheet as the Apps Script takes them, in their final order, built without any network.

    `sheets` is the workbook's (see push_sheets): «До монеты» comes first, then the channel tabs, each found in it by its
    name, not by its place (the run sheets come after them), and «Стали ботами» is last (after «Справка»). Each tab carries only the columns that sheet_columns.json approves for
    its key, in the approved order, with `formats` (one Sheets pattern per column) and `notes` (the help of the header
    cell), both found by the header text. «Списки» only gets its notes: its content is the people's.
    """
    approved = approved_tabs()
    if approved is None:
        return []
    shown: dict = {}
    for key, tab in approved.items():
        shown.setdefault(TAB_GROUPS.get(key), set()).update(tab["approved"])
    tab = lambda key, sheet: tab_body(approved, key, sheet)
    phrases, suggestion, *rest = sheets
    named = {sheet[0]: sheet for sheet in rest}
    lists = {"key": "lists", "name": LISTS_TAB, "mode": "keep",
             "notes": [column_note("lists", header) for header in approved.get("lists", {}).get("approved", [])]}
    bodies = [*(tab(key, named[name]) for key, name in (SMALL_TAB, *CHANNEL_TABS) if name in named), lists, tab("phrases", phrases),
              tab("suggest", suggestion), tab("help", help_sheet(shown)),
              tab(BOTS_TAB[0], named[BOTS_TAB[1]]) if BOTS_TAB[1] in named else None]
    return [body for body in bodies if body]


def keep_of(tab: dict) -> dict:
    """A tab of a body as the Apps Script keeps it: its content untouched, only its place ("Списки" keeps its own body,
    which has the notes of its header)."""
    return tab if tab["mode"] == "keep" else {"key": tab["key"], "name": tab["name"], "mode": "keep"}


def lone_call(tabs: list[dict], tab: dict) -> dict:
    """The body that writes `tab` and nothing else: every other tab of `tabs` rides along as "keep", so the order of the
    Sheet stays. The Apps Script kills a run at 6 minutes, in the middle of a tab (a tab is cleared before it is written):
    one tab a call keeps a call short, and a call that dies has damaged one tab, not the whole Sheet."""
    return {"sheets": [tab if t is tab else keep_of(t) for t in tabs]}


def push_sheets(sheets: list[tuple[str, list[float], list[list]]]) -> None:
    """Mirror the workbook into the shared Google Sheet through its Apps Script web app; never fatal.

    `sheets` is the workbook's: "Фразы", "Подсказки", then «Все каналы» (every channel's latest snapshot) and the four anomaly
    tabs (the part of it that fits their rules), then «До монеты», then the runs, which stay in the workbook only (and «Стали
    ботами» and «Справка» at the end). The tabs go: «До монеты» (the channels under 1000 subscribers that start growing: the first thing a visitor
    opens), «Все каналы», the four anomaly tabs, "Списки" (people edit it, so the script only sets its place), "Фразы",
    "Подсказки", "Справка", «Стали ботами» (the channels that were clean and got caught by a bot rule). Every tab carries a stable key besides its name, and the script finds a tab by it, so people may rename a
    tab. Each tab but "Списки" is written in a call of its own (lone_call), all of them, every time, so a push that failed,
    or that ran twice, is repaired by the next one. The first call that does not get "ok" ends the push: a dead network
    would otherwise cost one SHEETS_TIMEOUT per tab at the end of the run. What each tab holds is sheet_bodies': only the
    columns the owner approved.
    """
    if not (SHEETS_URL and SHEETS_TOKEN):
        return
    tabs = sheet_bodies(sheets)
    for tab in tabs:
        if tab["mode"] == "keep":
            continue
        answer = sheets_call(lone_call(tabs, tab),
                             "Google-таблица не обновилась (%s): данные сохранены, следующий запуск её допишет")
        if answer is not None and answer.startswith("ok"):
            continue
        if answer is not None and answer.startswith("columns"):  # the script refuses a tab whose formats or notes do not match its columns
            log.warning("Google-таблица: у вкладок %s не совпали списки колонок, в таблицу ничего не записано",
                        answer[len("columns"):].strip().replace(",", ", ") or "?")
        elif answer is not None:
            log.warning("Google-таблица не обновилась (ответ: %s): проверьте токен и адрес в .env", answer[:40] or "пусто")
        return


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
    answer = sheets_call(body, "Списки из Google-таблицы не прочитаны (%s): беру прежние", SYNC_READ_TIMEOUT)  # a read: a hung answer must not hold the cycle 400 s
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


def wall_now() -> datetime:
    """The clock, aware, UTC: what the crawl asks for the quota day (a run's `now` is the moment it started)."""
    return datetime.now(timezone.utc)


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


def pacific_day(now: datetime) -> str:
    """The date in Pacific time: the name of the quota day `now` falls in."""
    now = now.astimezone(timezone.utc)
    return (now - timedelta(hours=pacific_offset(now))).strftime("%Y-%m-%d")


def count_quota(endpoint: str = "", over: str = "") -> None:
    """Add one whole answer to LEDGER_FILE, the count of the quota day over every run and restart (CALLS is per process);
    over="search" or "units" marks that bucket as refused by Google, with the count it ended on. The count starts again at
    midnight Pacific time. Only a report for cloud/quota_line.py: it never raises."""
    if not LEDGER_FILE:
        return
    path, day = BASE / LEDGER_FILE, pacific_day(wall_now())
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ledger = None
    if not isinstance(ledger, dict) or ledger.get("day") != day:
        ledger = {"day": day, "search": 0, "units": 0}
    ledger.update(search_limit=SEARCH_BUDGET, unit_limit=UNIT_BUDGET)
    if endpoint:
        bucket = "search" if endpoint == "search" else "units"
        ledger[bucket] = (ledger[bucket] if isinstance(ledger.get(bucket), int) else 0) + 1
        ledger.pop(bucket + "_over", None)  # an answer after a refusal: Google gave more
    if over:
        ledger[over + "_over"] = ledger[over] if isinstance(ledger.get(over), int) else 0
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(ledger), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)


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
            count_quota(endpoint)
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
    is where the crawl ends, and crawl() says so. Not the limit of the day's searches either: that is the usual end of the
    search, so it is a note."""
    if not is_refusal(err):
        return
    reason = error_reason(err)  # remembered on the exception, so the callers can still ask
    day_over = endpoint == "search" and "searchlistperday" in reason.casefold()
    if day_over or units_gone(err):
        count_quota(over="search" if day_over else "units")
    if IN_CRAWL and units_gone(err):
        return
    if day_over:
        log.info("Заметка: поиски на сутки кончились после %d запросов (%s): это обычный конец поиска", CALLS["search"], reason)
        return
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


def top_up_search(folder: Path, visits: list[tuple], left: int) -> None:
    """Try again the `left` searches of the budget that Google refused: hours after a refusal it may serve more (2026-10-09:
    9 more, 3.8 hours after the refusal at 87), and a refused call costs nothing. `visits` are the phrases of the run's plan it
    did not read. The run has saved its searches, so the pages wait in PENDING_FILE for the next run. One page a phrase; the
    first failure ends the try."""
    at = stamp(wall_now())  # later than the run_at of this run: the next run must not take the pages for saved ones
    found_by, windows = {}, {}
    stage = {"pages": Counter(), "head": {}, "exhausted": set(), "cut": set(), "at": {}}
    for keyword, start, stop, probe in visits[:left]:
        try:
            ids, token, _ = search_page(keyword, start.astimezone(timezone.utc).strftime(API_TIME),
                                        stop.astimezone(timezone.utc).strftime(API_TIME))
        except NETWORK_ERRORS:
            break
        found_by[keyword], windows[keyword] = dict.fromkeys(ids), (start, stop, probe)
        stage["pages"][keyword], stage["head"][keyword], stage["at"][keyword] = 1, len(ids), at
        if not token:
            stage["exhausted"].add(keyword)
        keep_search(folder, found_by, windows, stage)
    log.info("Поиск перед обходом: добрано страниц %d из %d, их разберёт следующий запуск", len(found_by), left)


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
    walked = sum(1 for v in recent if v[5].startswith("https://"))  # the walk's source is a url; a listed channel's is its label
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
                or (" " not in term and len(term) > AUTO_KEYS_GLUED and term not in AUTO_KEYS_GENRES)
                or any(key in spaced(term) for key in have)):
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
    """Store what pick_auto_keys picks (they are searched from the next run on) and log the run's line: every auto key now
    in the search (the owner's black list not counted), and which of them are new."""
    picked = pick_auto_keys(con, now, phrases, blocked)
    with con:
        con.executemany("INSERT OR IGNORE INTO auto_keys (term, added_at, anomaly_channels, lift, median_views) VALUES (?, ?, ?, ?, ?)",
                        [(r["term"], stamp(now), r["anomaly_channels"], r["lift"], r["median_views"]) for r in picked])
    searched = [t for (t,) in con.execute("SELECT term FROM auto_keys ORDER BY added_at, term") if not blocked(t)]  # all of them, not the new ones only
    log.info("Авто-ключи в поиске (%d): %s; новые в этом запуске: %s (убрать: впишите в «Чёрный список ключей» — это же "
             "уберёт такие каналы из результатов)", len(searched), ", ".join(searched) or "нет",
             ", ".join(r["term"] for r in picked) or "нет")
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


def big_channels(channel_ids: list[str], ta: dict | None = None, white: list = (),
                 small: list | None = None) -> tuple[list[dict], set[str]]:
    """The channels that can be anomalies, and the ids of those the black list of TA flagged, whatever their size.

    Each candidate also has "white", its rank on the white list (len(white) = none), and "music", False only when
    YouTube lists topics for the channel and none of them is music. A `small` list takes, as the same dicts, the
    channels with a visible count under MIN_SUBS (the same call answers for them); a hidden count is in neither.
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
                if not stats.get("hiddenSubscriberCount", False) and (subs >= MIN_SUBS or small is not None):
                    custom = snippet.get("customUrl", "")
                    path = custom if isinstance(custom, str) and custom.startswith("@") else "channel/" + cid
                    topics = (ch.get("topicDetails") or {}).get("topicCategories")
                    about = snippet["title"] + " " + str(snippet.get("description") or "")
                    (big if subs >= MIN_SUBS else small).append({
                        "channel_id": cid, "title": snippet["title"], "subs": subs,
                        "video_count": video_count, "created": created, "views": count(stats.get("viewCount")),
                        "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                        "url": "https://www.youtube.com/" + path,
                        "white": white_rank(white, about, [snippet.get("defaultLanguage")], snippet.get("country")),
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


def shorts_count(uploads_id: str) -> int | None:
    """How many Shorts the channel has: the size of its "Shorts" tab, the playlist "UUSH" + the rest of the id of its
    uploads playlist ("UU..."), read in one call (one unit); 0 when it has none (a 404), None when the answer gives no
    total. Network errors propagate."""
    # ponytail: undocumented like UULF; should YouTube drop it, every channel reads as having no Shorts and the rule lets
    # all through (log_spend() shouts when none is read and SHORTS_MISSING_ALARM are missing)
    try:
        response = api("playlistItems", part="id", playlistId="UUSH" + uploads_id[2:], maxResults=1)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            SHORTS_PLAYLISTS["missing"] += 1
            return 0
        raise
    SHORTS_PLAYLISTS["read"] += 1
    total = (response.get("pageInfo") or {}).get("totalResults")
    return total if isinstance(total, int) else None


def top_video(video_ids: list[str], ta: dict | None = None, white: list = ()) -> dict:
    """What the uploads say about their channel. {"ta": True} when any of them, whatever its length, hits the black
    list of TA: the channel is then out. Otherwise a dict with "white", the best rank on the white list over all the
    uploads (title and tags, whatever their length or category), and, when there is one, the most viewed upload of
    20 minutes or longer in the music category (the first wins a tie) as "title", "views" and "published_at", as of
    now, and the "median" views of all such uploads. Also "seen", every upload with a view count (any length or
    category) as (video id, title, published_at, views, likes, seconds) in the API's order; the likes are None when hidden."""
    ta = NO_TA if ta is None else ta
    best, rank, views_all, seen = {}, len(white), [], []
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,statistics,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            try:
                duration = parse_duration(v["contentDetails"]["duration"])
                views = int(v["statistics"]["viewCount"])
                snippet = v["snippet"]
                title, published_at, video_id = snippet["title"], snippet["publishedAt"], str(v["id"])
                langs = [snippet.get("defaultLanguage"), snippet.get("defaultAudioLanguage")]
                text = " ".join([title, *map(str, snippet.get("tags") or [])])
                if ta_hit(ta, text, langs):
                    return {"ta": True}
                rank = min(rank, white_rank(white, text, langs))
            except BAD_ITEM:
                continue  # a malformed item is skipped, never fatal
            likes = count(v["statistics"].get("likeCount"))
            seen.append((video_id, title, published_at, views, likes, duration))
            if duration >= MIN_DURATION and snippet.get("categoryId") == MUSIC_CATEGORY:
                views_all.append(views)
                if not best or views > best["views"]:
                    best = {"title": title, "views": views, "published_at": published_at, "likes": likes}
    return {**best, **({"median": statistics.median_low(views_all)} if views_all else {}), "white": rank, "seen": seen}


def check_channel(ch: dict, cutoff: datetime, ta: dict | None, white: list) -> dict | None:
    """The one check of a candidate (a big_channels dict), shared by the search stage and the crawl. A young channel
    (created after `cutoff`) has all its long videos read; an old one only while its first long video is under
    MAX_AGE_DAYS old (see long_uploads). None when it does not fit: no long videos, MAX_VIDEOS or more of them, or an
    old channel whose first video is too old or undated. {"ta": True} when any long upload hits the black list of TA.
    Otherwise {"videos": how many long videos it has, "oldest": the date of the first of them as a stamp (None if none
    is dated), "top": top_video's answer, "white": the better white rank of the channel and its long uploads, "shorts":
    shorts_count's answer, read only when there is a top video (else the channel is not saved, and it stays None); a
    failure of that one call that is no refusal leaves it None too (fill_shorts reads it later), a refusal propagates,
    "bot": bot_reason's answer, the bot rule the uploads hit or "" (judged clean; NULL in the database means never judged)}.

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
    shorts = None
    if "views" in top:
        try:
            shorts = shorts_count(ch["uploads"])
        except NETWORK_ERRORS as err:
            if is_refusal(err):
                raise
    # every caller passes its cutoff = its now - MAX_AGE_DAYS, so the cutoff gives back the time of the check
    return {"videos": len(uploads), "oldest": stamp(min(dates).astimezone(timezone.utc)) if dates else None,
            "top": top, "white": min(ch["white"], top["white"]), "shorts": shorts,
            "bot": bot_reason(ch["subs"], ch.get("views"), top["seen"], cutoff + timedelta(days=MAX_AGE_DAYS)) or ""}


LATEST = ("SELECT s.* FROM snapshots s JOIN (SELECT channel_id, MAX(run_at) AS run_at FROM snapshots GROUP BY channel_id)"
          " USING (channel_id, run_at)")  # each channel's newest snapshot, whichever run it is from


def fill_shorts(con: sqlite3.Connection) -> int:
    """Read the Shorts count (shorts_count, one unit) of each channel whose latest snapshot has none: the rows of before
    2026-10-16, and those of the channels no run checks again, which would never get one. Each count goes into that
    snapshot at once, so it is read once. A refusal (the day's units gone) or CRAWL_ERRORS_IN_A_ROW failures in a row stop
    it; one failed channel is skipped. The rest wait for the next run. Returns how many it filled."""
    rows = con.execute("SELECT run_at, channel_id FROM (%s) WHERE shorts IS NULL" % LATEST).fetchall()
    filled = failed_in_a_row = 0
    for run_at, channel_id in rows:
        try:
            shorts = shorts_count("UU" + channel_id[2:])  # the uploads playlist of channel UC... is UU...
        except NETWORK_ERRORS as err:
            failed_in_a_row += 1
            if is_refusal(err) or failed_in_a_row >= CRAWL_ERRORS_IN_A_ROW:
                log.warning("Шортсы: чтение остановлено (%s), прочитано у %d каналов из %d, остальные в следующий раз",
                            error_reason(err), filled, len(rows))
                return filled
            continue
        failed_in_a_row = 0
        if shorts is not None:
            with con:
                con.execute("UPDATE snapshots SET shorts = ? WHERE run_at = ? AND channel_id = ?", (shorts, run_at, channel_id))
            filled += 1
    if rows:
        log.info("Шортсы: прочитано у %d каналов из %d, у которых их числа не было", filled, len(rows))
    return filled


def fill_bots(con: sqlite3.Connection, now: datetime) -> int:
    """Judge by the bot rules (bot_reason, at `now`) each channel whose latest snapshot has no verdict (bot NULL): the rows of
    before 2026-10-23, and those of the channels no run checks again, which would never get one and would come back on the tabs
    once the old rule of 50 views per subscriber is gone. It reads all the channel's long videos (long_uploads without a
    cutoff, then top_video): 2 calls per 50 long videos, once per channel. The verdict (a rule's name, or "" for clean) goes
    into that snapshot at once. A channel it cannot judge (no long videos read: none, or MAX_VIDEOS and more; or none of 20
    minutes) is not cleared by that: the old rule stands, "мало просмотров на подписчика" when its views are under
    MIN_VIEWS_PER_SUB per subscriber, else "". A refusal (the day's units gone) or CRAWL_ERRORS_IN_A_ROW failures in a row
    stop it; one failed channel is skipped. The rest wait for the next run. Returns how many it judged."""
    rows = con.execute("SELECT run_at, channel_id, subs, channel_views FROM (%s) WHERE bot IS NULL" % LATEST).fetchall()
    judged = caught = failed_in_a_row = 0
    for run_at, channel_id, subs, views in rows:
        try:
            uploads = long_uploads("UU" + channel_id[2:])  # the uploads playlist of channel UC... is UU...
            seen = top_video([video_id for video_id, _ in uploads])["seen"] if uploads else []
        except NETWORK_ERRORS as err:
            failed_in_a_row += 1
            if is_refusal(err) or failed_in_a_row >= CRAWL_ERRORS_IN_A_ROW:
                log.warning("Боты: чтение остановлено (%s), проверено каналов %d из %d, остальные в следующий раз",
                            error_reason(err), judged, len(rows))
                return judged
            continue
        failed_in_a_row = 0
        if any(item[5] >= MIN_DURATION for item in seen):
            bot = bot_reason(subs, views, seen, now) or ""
        else:  # nothing to judge: the old rule keeps a channel it hid off the tabs, as it is
            bot = "мало просмотров на подписчика" if views is not None and views < MIN_VIEWS_PER_SUB * subs else ""
        with con:
            con.execute("UPDATE snapshots SET bot = ? WHERE run_at = ? AND channel_id = ?", (bot, run_at, channel_id))
        judged += 1
        caught += bool(bot)
    if rows:
        log.info("Боты: проверено каналов %d из %d, пойманы %d", judged, len(rows), caught)
    return judged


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


def read_extra(folder: Path) -> dict[str, str]:
    """{channel id: source} of EXTRA_FILE in `folder`, empty without it. A line is a channel (as channel_key reads it)
    and, after a space, the source the Sheet shows for it (EXTRA_SOURCE when none); "#" lines and blanks are skipped.
    A handle is looked up with channels.list (one unit); one that no channel has, or a failed lookup, is a warning."""
    path = folder / EXTRA_FILE
    if not path.exists():
        return {}
    extra = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        entry, _, source = line.strip().partition(" ")
        key = None if entry.startswith("#") else channel_key(entry)
        if key is not None and key.startswith("@"):
            try:
                key = str((api("channels", part="id", forHandle=key).get("items") or [{}])[0]["id"])
            except (*NETWORK_ERRORS, *BAD_ITEM):
                log.warning("Канал из %s не найден: %s", EXTRA_FILE, entry)
                continue
        if key is not None:
            extra[key] = source.strip() or EXTRA_SOURCE
    return extra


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
    already made it loud), after CRAWL_ERRORS_IN_A_ROW other errors in a row, when the quota day changes while it walks
    (PACIFIC_QUOTA_DAY: the units of the new day are left to the next run; the same normal end), or on the owner's
    command: Ctrl-C, or the file STOP_FILE in `folder` (looked for before each channel, deleted when honoured). Whatever ends it, the rows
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
    quota_day = quota_day_start(wall_now()) if PACIFIC_QUOTA_DAY else None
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
            if quota_day and quota_day_start(wall_now()) != quota_day:  # new units are the next run's: they are not spent here
                why = "квотные сутки кончились, новые единицы оставлены следующему запуску"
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
                                " channel_views, top_likes, shorts, bot) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (run_at, ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                 top["title"], top["published_at"], url, white_title(white, rank), result["videos"],
                                 result["oldest"], top.get("median"), ch.get("views"), top.get("likes"),
                                 result["shorts"], result["bot"])).rowcount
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
                "Дата добавления", "Найден фразами", "Score по просмотрам", "Лайков на 1000 просмотров", "VPH"]
ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50, 14, 14, 8]
RUN_HEAD = [*ANOMALY_HEAD, "Вкладки"]  # a run's own sheet in the workbook: all its rows, and the tabs each fits (never in the Google Sheet)
SMALL_HEAD = ["Score", "Ссылка на канал", "Подписчики", "Подписчиков за сутки", "Разгон подписчиков", "Просмотров канала за сутки",
              "Разгон просмотров", "Возраст (дни)", "Всего видео", "Видео-лидер прироста", "Дата видео-лидера",
              "Его просмотров за сутки", "Просмотров на подписчика", "Найден фразами", "Дата добавления"]  # the tab «До монеты» (the owner approved them 2026-10-22)
SMALL_WIDTHS = [9, 45, 13, 12, 12, 14, 12, 14, 12, 50, 16, 14, 14, 50, 16]
BOTS_HEAD = ["Ссылка на канал", "Когда был нормальным", "Когда стал ботом", "Какое правило поймало", "Подписчики тогда",
             "Подписчики сейчас"]  # the tab «Стали ботами» (the owner approved them 2026-10-26)
BOTS_WIDTHS = [45, 16, 16, 40, 14, 14]


def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
    """The five cells HEAT_HEAD names, for the snapshot `s` (its "subs", "age", "top_views", "top_published_at" and
    "median_views").
    `trail`: the channel's snapshots as (time, subs, top views, date of the top video), oldest first; the baseline is
    the oldest of them that is HEAT_MIN_HOURS to HEAT_DAYS days old at `run_time`. Score is never touched.
    Разгон: subscribers gained a day since the baseline over the lifetime pace (subs / age), smoothed with
    HEAT_PRIOR_DAYS days at that pace; 1.0 = as fast as always. Охват: views of the top video per subscriber.
    Просмотры за сутки: views a day the top video gained since the oldest snapshot of that age that shows the same top
    video (empty when no such snapshot exists, e.g. when another video is on top now).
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
        # the pace is read against the oldest snapshot of that age that shows this same top video: the baseline itself may show another
        same = next((b for b in trail[i:] if run_time - b[0] >= timedelta(hours=HEAT_MIN_HOURS)
                     and b[2] is not None and b[3] == s["top_published_at"]), None)
        if views is not None and same:
            pace = max(0, views - same[2]) / ((run_time - same[0]).total_seconds() / 86400)
    band = lambda x: min(HEAT_CAP, max(1 / HEAT_CAP, x))
    heat = None if reach is None else band(reach / REACH_NORM) * band(1.0 if momentum is None else momentum)
    median = s.get("median_views")
    stable = median / views if views and median is not None else None
    return [None if x is None else float("%.3g" % x) for x in (heat, momentum, reach, pace, stable)]  # 3 digits, like the API's subscribers


def small_age(created: str, oldest_at: str | None, run_time: datetime) -> int:
    """The age in days of a small channel (the rule of `fill` in build_sheets): from its creation, an old channel from
    its first long video (`oldest_at`) when that is known."""
    since = (oldest_at if is_old(datetime.fromisoformat(created), run_time) else None) or created
    return age_days(datetime.fromisoformat(since), run_time)


def small_growth(trail: list, run_time: datetime, subs: int, views: int | None, age: int) -> tuple | None:
    """How fast a small channel grows now: (subscribers a day, its rise, channel views a day, its rise); None without a
    baseline. `trail`: the channel's measures as (time, subs, channel views), oldest first; the baseline is picked as
    in heat_cells. A rise is the gain a day over the channel's own pace (value / age), 3 digits, None when that pace is
    0; the gains never go below 0 (YouTube takes spam views away). Without views (now or then) both views cells are None."""
    i = bisect_left(trail, (run_time - timedelta(days=HEAT_DAYS),))
    if i == len(trail) or run_time - trail[i][0] < timedelta(hours=HEAT_MIN_HOURS):
        return None
    days = (run_time - trail[i][0]).total_seconds() / 86400

    def pace(now, then):
        a_day = max(0, now - then) / days
        return a_day, float("%.3g" % (a_day / (now / age))) if now else None

    subs_a_day, subs_rise = pace(subs, trail[i][1])
    views_a_day = views_rise = None
    if views is not None and trail[i][2] is not None:
        views_a_day, views_rise = pace(views, trail[i][2])
        views_a_day = round(views_a_day)
    return round(subs_a_day, 1), subs_rise, views_a_day, views_rise


def small_rising(growth: tuple | None) -> bool:
    """True when a small channel grows sharply: subscribers or channel views a day reach their floor and SMALL_RISE
    times the channel's own pace."""
    if growth is None:
        return False
    subs_a_day, subs_rise, views_a_day, views_rise = growth
    fast = lambda a_day, rise, floor: rise is not None and a_day >= floor and rise >= SMALL_RISE
    return fast(subs_a_day, subs_rise, SMALL_MIN_SUBS_A_DAY) or fast(views_a_day, views_rise, SMALL_MIN_VIEWS_A_DAY)


def small_leader(rows: list) -> tuple | None:
    """The video that explains a small channel's growth: (id, title, date, views a day) of the video of the newest read
    that gained the most. `rows`: the channel's small_videos as (read time, id, title, published_at, views), oldest first.
    A video gains (its views - those of its oldest read that is HEAT_MIN_HOURS to HEAT_DAYS days old, not below 0) over
    the days between; one without such a read has all its views over the days since it came out (at least an hour;
    an unreadable date skips it). The first of a tie wins; a best of 0 views a day is no leader (None)."""
    if not rows:
        return None
    last = max(r[0] for r in rows)
    base = {}  # the oldest read of each video that is old enough and not too old
    for at, video, _, _, views in rows:
        if last - timedelta(days=HEAT_DAYS) <= at <= last - timedelta(hours=HEAT_MIN_HOURS):
            base.setdefault(video, (at, views))
    best = None
    for at, video, title, published, views in rows:
        when = utc(published)
        if at != last or when is None:
            continue
        if video in base:
            rate = max(0, views - base[video][1]) / ((last - base[video][0]).total_seconds() / 86400)
        else:
            rate = views / max(1 / 24, (last - when).total_seconds() / 86400)
        if best is None or rate > best[0]:
            best = (rate, video, title, published[:10])
    return None if best is None or round(best[0]) == 0 else (best[1], best[2], best[3], round(best[0]))


def vph(views: int | None, published: str | None, run_time: datetime) -> float | None:
    """The top video's views per hour since it came out (`published`, ISO) until `run_time`, at least 1 hour; None
    without views or without a readable date (a row of an old layout)."""
    try:
        hours = (run_time - datetime.fromisoformat(published)).total_seconds() / 3600
    except (TypeError, ValueError):
        return None
    return None if views is None else round(views / max(1.0, hours), 1)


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


def suggestion_blocker(terms: list[str], words):
    """The test the suggestions get: True for a term that the black list of phrases (`terms`, casefolded) or the black
    list of TA (`words`, its compiled words or None) catches."""
    def blocked(term):
        term = term.casefold()
        return any(word in term for word in terms) or (words is not None and words.search(term) is not None)
    return blocked


def banned_test(entries):
    """A test (channel id, url) -> True for a channel of the black list of channels, worked out offline from its raw
    entries: an id compares with the id, an @handle (case aside) with the handle in the url; no API call."""
    keys = {key for key in map(channel_key, entries) if key}
    return lambda channel_id, link: channel_id in keys or channel_key(link) in keys


def bot_reason(subs: int, channel_views: int | None, seen: list, now: datetime) -> str | None:
    """The first bot rule (owner, 2026-10-23) that a channel's uploads hit, by its name, else None. `seen`: top_video's
    list, judged at `now`: only uploads of MIN_DURATION or longer with a readable date count, but the views of all the
    uploads listed (the shorter ones too) are what the channel's views and the share of the cold videos are held against.
    In this order:
    H2 "купленные лайки" (any size): a video 3 days old or more with 1000+ views and likes over BOT_LIKES of them, or two
    such videos with 100+ views (three for a channel under MIN_SUBS), or one with 10+ likes and twice as many likes as
    views; videos with hidden likes are skipped. H3 "купленные просмотры" (any size): the videos 7 days old or more with
    5000+ views and under BOT_COLD_LIKES of likes hold 20000+ views and BOT_COLD_SHARE of all the views listed.
    H1 "мёртвые подписчики" (from MIN_SUBS subscribers only): 5+ videos 7 days old or more, the channel's views at most
    twice the listed ones, the median old video under BOT_DEAD_SUBS of the subscribers and even the best of all under
    BOT_DEAD_BEST times them."""
    used = []  # (age in days, views, likes)
    for _, _, published, views, likes, duration in seen:
        when = utc(published)
        if duration >= MIN_DURATION and when is not None:
            used.append(((now - when).total_seconds() / 86400, views, likes))
    liked = [(views, likes) for age, views, likes in used if age >= 3 and likes is not None]
    if (any(views >= 1000 and likes / views > BOT_LIKES for views, likes in liked)
            or sum(views >= 100 and likes / views > BOT_LIKES for views, likes in liked) >= (3 if subs < MIN_SUBS else 2)
            or any(likes >= 10 and likes >= 2 * views for views, likes in liked)):
        return "купленные лайки"
    listed = sum(item[3] for item in seen)
    cold = sum(views for age, views, likes in used if age >= 7 and views >= 5000 and likes is not None and likes / views < BOT_COLD_LIKES)
    if cold >= 20000 and cold >= BOT_COLD_SHARE * listed:
        return "купленные просмотры"
    old = [views for age, views, _ in used if age >= 7]
    if (subs >= MIN_SUBS and len(old) >= 5 and channel_views is not None and channel_views <= 2 * listed
            and statistics.median(old) < BOT_DEAD_SUBS * subs and max(views for _, views, _ in used) < BOT_DEAD_BEST * subs):
        return "мёртвые подписчики"
    return None


def bot_rule(s: dict, batch: bool) -> str | None:
    """The verdict on ONE measure `s` (a snapshot or a `small` row: a dict with subs, channel_views, top_views and bot) by
    the rules the tabs apply (owner, 2026-10-26): the first that holds of the row's own bot rule (bot_reason's, when
    non-empty), "мало просмотров на подписчика" (under BOT_VIEWS_PER_SUB), the "*" (top views under the subscribers), and
    "подписчики пачкой" when `batch` (bot_batch says so for the trail up to this measure). None: clean, which only a
    measure that a rule judged can be (bot ""). "?": nothing caught it but the channel's views are unknown, or no rule has
    judged it (bot NULL: H1-H3 never ran on it), so it is not called clean either (tab «Стали ботами» takes only a clean
    measure as the last good one: a channel judged for the first time today was not "normal" on an old unjudged date)."""
    views = s["channel_views"]
    if s["bot"]:
        return s["bot"]
    floor = MIN_VIEWS_PER_SUB if s["bot"] is None else BOT_VIEWS_PER_SUB  # a row no rule has judged goes by the old rule, as in left_out
    if views is not None and views < floor * s["subs"]:
        return "мало просмотров на подписчика"
    if s["top_views"] is not None and s["top_views"] < s["subs"]:
        return "подписчиков больше, чем просмотров у лучшего видео («*»)"
    if batch:
        return "подписчики пачкой"
    return "?" if views is None or s["bot"] is None else None


def bot_batch(trail: list, min_subs: int) -> bool:
    """H4, a batch of subscribers: True when, at any measure of the last BOT_DAYS days before the channel's newest, the
    subscribers grew by a batch against the newest measure at least 48 hours older, with hardly any views behind them.
    `trail`: the channel's measures as (time, subscribers, channel views, long videos or None), oldest first. A batch: the
    views and the long videos did not go down (an unknown count rules nothing out, unknown views rule the test out), the
    gain is at least `min_subs` and 5 steps of YouTube's 3-digit rounding of the older count, and at least BOT_BATCH_SUBS
    subscribers came per 100 new views."""
    times = [at for at, *_ in trail]
    for at, subs, views, videos in trail:
        i = bisect_right(times, at - timedelta(hours=48)) - 1
        if i < 0 or at < times[-1] - timedelta(days=BOT_DAYS):
            continue
        _, old_subs, old_views, old_videos = trail[i]
        if views is None or old_views is None or views < old_views or (videos is not None and old_videos is not None and videos < old_videos):
            continue
        gain = subs - old_subs
        if gain >= max(min_subs, 5 * 10 ** max(0, len(str(old_subs)) - 3)) and 100 * gain >= BOT_BATCH_SUBS * (views - old_views):
            return True
    return False


def bot_ids(con: sqlite3.Connection) -> set[str]:
    """The channels the bot rules keep off the tabs: those with a snapshot that bot_reason flagged (`snapshots.bot` holds a
    rule's name; "" is clean, NULL never judged) within BOT_DAYS days before the channel's OWN newest snapshot, and those
    whose snapshots show a batch of subscribers (bot_batch, at least 50, anchored the same way). So a channel that no run
    checks any more keeps the verdict of its last data (fill_bots writes into old snapshots, which must not expire at
    once), and a re-checked one shows again once its newest snapshot is BOT_DAYS days past the flagged one. One set for the
    tabs, the run's counts and the sync's status, so that they agree."""
    trails, flagged = defaultdict(list), {}  # per channel: its snapshots, the time of its newest flagged one
    for cid, run_at, subs, views, videos, bot in con.execute(
            "SELECT channel_id, run_at, subs, channel_views, videos, bot FROM snapshots ORDER BY run_at"):
        trails[cid].append((datetime.fromisoformat(run_at), subs, views, videos))
        if bot:
            flagged[cid] = trails[cid][-1][0]
    return {cid for cid, trail in trails.items()
            if (cid in flagged and flagged[cid] >= trail[-1][0] - timedelta(days=BOT_DAYS)) or bot_batch(trail, 50)}


def judged_bot(s: dict, bots: set[str]) -> str | None:
    """What left_out is told about the latest snapshot `s` (a dict with `channel_id` and `bot`): a name when its channel is
    in `bots` (bot_ids), else None while no rule has judged the snapshot (the old rule stands in) and "" once one has. One
    answer for the tabs, the run's counts and the sync's status."""
    return "бот" if s["channel_id"] in bots else None if s["bot"] is None else ""


def left_out(s: dict) -> bool:
    """True for a channel whose latest snapshot `s` no channel tab shows: more Shorts than SHORTS_PER_VIDEO per long video
    (owner, 2026-10-16); more subscribers than its top video has views (the "*"), at any age: its subscribers came from
    before, not from these videos; fewer total views than BOT_VIEWS_PER_SUB per subscriber, whatever the videos (both
    owner, 2026-10-26; the star was for old channels only until then); or a channel that a bot rule caught (owner,
    2026-10-23): s["bot"] is judged_bot's answer (a name: out; "": judged clean; for a small channel a bool). While there
    is no verdict (None, or no key: a row of before 2026-10-23 until fill_bots reads the channel) the old rule stands in
    for the views: fewer than MIN_VIEWS_PER_SUB per subscriber (owner, 2026-10-20). An unknown count is no reason."""
    many_shorts = s["shorts"] is not None and s["videos"] is not None and s["shorts"] > SHORTS_PER_VIDEO * s["videos"]
    star = s["top_views"] is not None and s["top_views"] < s["subs"]
    bot, views = s.get("bot"), s.get("channel_views")
    few_views = views is not None and views < (MIN_VIEWS_PER_SUB if bot is None else BOT_VIEWS_PER_SUB) * s["subs"]
    return many_shorts or star or bool(bot) or few_views


def small_sheet(con: sqlite3.Connection, is_banned) -> tuple:
    """The tab «До монеты» as (name, widths, rows): the small channels measured in the newest run that grow sharply
    (small_rising, against their own earlier measures) and that no rule puts out: not in small_out or snapshots, not banned,
    not left_out, and with a read of their long videos behind them (the only check of TA in the uploads, of a black-listed top
    title, of 270+ videos and of an old first video). Subscribers and channel views are the newest row's; the videos, the age
    and the leader video come from the newest row that read the channel's long videos. A channel that a bot rule caught is
    not on it: a row with a `bot` within BOT_DAYS days before its newest row, or a batch of subscribers (bot_batch, 30) in its measures.
    Best Score first, then most subscribers. No such channel: the header only."""
    newest = con.execute("SELECT MAX(run_at) FROM small").fetchone()[0]
    rows = []
    if newest:
        run_time = datetime.fromisoformat(newest)
        gone = {cid for (cid,) in con.execute("SELECT channel_id FROM small_out UNION SELECT channel_id FROM snapshots")}
        since = stamp(run_time - timedelta(days=BOT_DAYS))  # a channel shown has a row in the newest run, so this is the window before its own newest row
        trail, first, latest, deep, flagged = defaultdict(list), {}, {}, {}, set()  # per channel: its measures, first run, newest row, newest row that read the videos, bot rule seen lately
        for r in con.execute("SELECT * FROM small ORDER BY run_at"):
            cid = r["channel_id"]
            trail[cid].append((datetime.fromisoformat(r["run_at"]), r["subs"], r["channel_views"], r["videos"]))
            first.setdefault(cid, r["run_at"])
            latest[cid] = r
            if r["videos"] is not None:
                deep[cid] = r
            if r["bot"] and r["run_at"] >= since:
                flagged.add(cid)
        for cid, r in latest.items():
            if r["run_at"] != newest or cid in gone or cid not in deep or is_banned(cid, r["url"]):
                continue
            d = deep[cid]
            subs, views, videos = r["subs"], r["channel_views"], d["videos"]
            age = small_age(r["created"], d["oldest_at"], run_time)
            growth = small_growth(trail[cid], run_time, subs, views, age)
            top = d["top_views"] if d["top_views"] is not None and d["top_views"] < d["subs"] else None  # the "*" is judged at the deep read: later subscribers do not make it
            seen = {"run_at": newest, "first_video_at": r["created"], "shorts": d["shorts"], "videos": videos,
                    "top_views": top, "subs": subs, "channel_views": views,
                    "bot": cid in flagged or bot_batch(trail[cid], 30)}
            if not small_rising(growth) or left_out(seen):
                continue
            leader = small_leader([(datetime.fromisoformat(at), *rest) for at, *rest in con.execute(
                "SELECT run_at, video_id, title, published_at, views FROM small_videos WHERE channel_id = ? ORDER BY run_at", (cid,))])
            found = [(at, keyword, False, None) for at, keyword in con.execute(
                "SELECT run_at, keyword FROM small_finds WHERE channel_id = ? ORDER BY run_at", (cid,))]
            link = leader and Link("https://www.youtube.com/watch?v=" + leader[0], leader[1] or leader[0])
            value = score(subs, age, videos)
            rows.append((value, subs, [round(value, 1), r["url"], subs, *growth, age, videos, link,
                                       leader and leader[2], leader and leader[3], round(views / subs) if views is not None and subs else None,
                                       finds_cell(found, newest), label(first[cid])[:10]]))
    return SMALL_TAB[1], SMALL_WIDTHS, [SMALL_HEAD, *(row for _, _, row in sorted(rows, key=lambda x: (-x[0], -x[1])))]


def bots_sheet(con: sqlite3.Connection, is_banned) -> tuple:
    """The tab «Стали ботами» as (name, widths, rows), worked out from the history in `snapshots` and `small` (no table of
    its own): every channel's measures, oldest first, each judged by bot_rule (H4 by bot_batch over the trail of its own
    table up to it, as the tabs hide: the snapshots' points with 50 subscribers, the small rows' points with 30). A channel
    is listed when some measure was clean and a LATER one is caught: "Когда был нормальным" is the last clean measure before
    the first catch that follows a clean one, "Когда стал ботом" that catch; it stays listed when it turns clean again
    (the history does not change). A measure judged "?" is neither clean nor caught. Subscribers then are those of the clean measure, now those of the channel's newest measure.
    Banned channels are left out. Newest "Когда стал ботом" first, then by link. No such channel: the header only."""
    measures = defaultdict(list)  # per channel: its snapshots and small rows, as dicts
    for table in ("snapshots", "small"):
        for r in con.execute("SELECT run_at, channel_id, url, subs, channel_views, videos, top_views, bot FROM " + table):
            measures[r["channel_id"]].append({**r, "small": table == "small"})
    rows = []
    for cid, trail in measures.items():
        trail.sort(key=lambda m: m["run_at"])
        if is_banned(cid, trail[-1]["url"]):
            continue
        points = {False: [], True: []}  # the points of the snapshots and of the small rows apart: each tab judges the batch on its own trail
        clean = None
        # ponytail: bot_batch over each prefix of the trail is O(n²) a channel (1400 channels of 60 measures: about 3 s a
        # build); let bot_batch hand out its hits once if the sync ever feels it
        for m in trail:
            points[m["small"]].append((datetime.fromisoformat(m["run_at"]), m["subs"], m["channel_views"], m["videos"]))
            # a small row whose videos were not read has no top views and no verdict: it is unknown, as small_sheet never shows it
            rule = "?" if m["small"] and m["videos"] is None else bot_rule(m, bot_batch(points[m["small"]], 30 if m["small"] else 50))
            if rule is None:
                clean = m
            elif rule != "?" and clean:
                rows.append([trail[-1]["url"], label(clean["run_at"])[:10], label(m["run_at"])[:10], rule, clean["subs"], trail[-1]["subs"]])
                break
    rows.sort(key=lambda row: row[0])
    rows.sort(key=lambda row: row[2], reverse=True)  # a stable sort: the same day stays in the order of the links
    return BOTS_TAB[1], BOTS_WIDTHS, [BOTS_HEAD, *rows]


def build_sheets(db: Path, white_order=(), *, now: datetime | None = None, phrases=(), blocked=None, banned=()) -> list:
    """The workbook as a list of sheets (the form write_xlsx and push_sheets take), read from the database `db`; it
    writes no file, so the sync can build from a copy of the database.

    The sheets are "Фразы", "Подсказки", «Все каналы», the four ANOMALY_TABS, «До монеты» (small_sheet: the small channels
    that grow sharply, from their own tables; the header only while none does), then one sheet per run, newest first, with
    all that run's rows and, in the column "Вкладки", the numbers of the tabs each row fits (none for a row of before
    v4), then «Стали ботами» (bots_sheet: the channels that were clean at one measure and caught at a later one, from the history
    in `snapshots` and `small`; the header only while none was), and last "Справка", the help of every column. «Все каналы» holds EVERY channel's latest snapshot of all runs,
    whatever its age or video count, and each ANOMALY_TAB the part of them that fits its rules (a channel that the newest
    run did not check stays, as it was last seen; MAX_RUN_SHEETS does not limit them), each worked out against its own
    run's time, and all of them leave out the channels of the black list of channels (`banned`, its raw entries) and those
    that left_out takes out; the run sheets keep every row.
    A sheet lists the channels of the white list first, in the order of `white_order` (the tag titles, the most
    important first; a channel whose tag is not there, or that has none, comes after them all), then by score. The age
    is the tab's: an old channel's counts from its first long video. A database with no run and no snapshot has no tabs.
    """
    now = now or datetime.now(timezone.utc)  # UTC, as run() passes it: run_at is stored in UTC and the suggestions compare it as text
    if blocked is None:
        blocked = lambda term: False
    is_banned = banned_test(banned)
    with closing(sqlite3.connect(db)) as con:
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

        def fill(snapshots):
            """Add to each snapshot (a dict) the cells the rows need, as of the time of its own run; return them sorted."""
            for s in snapshots:
                run_time = datetime.fromisoformat(s["run_at"])
                s["added"] = added[s["channel_id"]]
                created = datetime.fromisoformat(s["first_video_at"])
                since = (s["oldest_at"] if is_old(created, run_time) else None) or s["first_video_at"]
                s["age"] = age_days(datetime.fromisoformat(since), run_time)
                s["score"] = score(s["subs"], s["age"], s["videos"])
                s["tabs"] = tabs_of(created, s["videos"], run_time)
                s["heat"] = heat_cells(s, run_time, trail[s["channel_id"]])
                s["phrases"] = finds_cell(traced.get(s["channel_id"], []), s["run_at"])
                s["reach"] = [None if s["channel_views"] is None else round(score(s["channel_views"], s["age"], s["videos"]), 1),
                              round(1000 * s["top_likes"] / s["top_views"], 1) if s["top_likes"] is not None and s["top_views"] else None,
                              vph(s["top_views"], s["top_published_at"], run_time)]
            return sorted(snapshots, key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))

        runs = []
        names = set()
        for (run_at,) in con.execute("SELECT run_at FROM runs ORDER BY run_at DESC").fetchall():
            name = label(run_at)
            if name in names:
                continue  # two runs in one minute: the newer one has the sheet
            if len(names) == MAX_RUN_SHEETS:
                break
            names.add(name)
            snapshots = fill([dict(r) for r in con.execute("SELECT * FROM snapshots WHERE run_at = ?", (run_at,))])
            runs.append((name, [*ANOMALY_WIDTHS, 10],
                         [RUN_HEAD,
                          *([*anomaly_row(s), ", ".join(str(n + 1) for n in s["tabs"])] for s in snapshots)]))
        latest = fill([dict(r) for r in con.execute(LATEST)])
        bots = bot_ids(con)
        for s in latest:
            s["bot"] = judged_bot(s, bots)  # the one set of the tabs, the run's counts and the sync's status
        kept = [s for s in latest if not is_banned(s["channel_id"], s["url"]) and not left_out(s)]  # fill() has sorted them
        tabs = [(ALL_TAB[1], ANOMALY_WIDTHS, [ANOMALY_HEAD, *map(anomaly_row, kept)]),
                *((tab_name, ANOMALY_WIDTHS, [ANOMALY_HEAD, *(anomaly_row(s) for s in kept if n in s["tabs"])])
                  for n, (_, tab_name, _, _) in enumerate(ANOMALY_TABS)),
                small_sheet(con, is_banned)] if names or latest else []
        bots = [bots_sheet(con, is_banned)] if tabs else []
    return [phrase_sheet, suggestion_sheet, *tabs, *runs, *bots, help_sheet()]  # «Справка» is last in the workbook


def write_table(folder: Path, push: bool = False, white_order=(), *, now: datetime | None = None,
                phrases=(), blocked=None, banned=()) -> bool:
    """Rebuild the workbook from the database (see build_sheets), and with `push` mirror it to the Google Sheet, unless
    push_allowed refuses; False when Excel has the workbook open (the data is safe, the next run retries)."""
    sheets = build_sheets(folder / "finder.db", white_order, now=now, phrases=phrases, blocked=blocked, banned=banned)
    saved = True
    try:
        write_xlsx(folder / TABLE, sheets, 2 if sheets[2][0] == ALL_TAB[1] else 0)  # it opens on «Все каналы», if there is one
    except PermissionError:
        log.warning("Закройте %s в Excel: таблица открыта и не обновилась; "
                    "данные сохранены, следующий запуск её перепишет", TABLE)
        saved = False
    if push and push_allowed(folder, banned):
        push_sheets(sheets)  # the open workbook does not matter to it
    return saved


def tab_counts(con: sqlite3.Connection, run_at: str) -> list[int]:
    """How many snapshots of the run each of the ANOMALY_TABS shows: left_out's channels are on none."""
    run_time = datetime.fromisoformat(run_at)
    counts = [0] * len(ANOMALY_TABS)
    columns = ("run_at", "first_video_at", "videos", "shorts", "top_views", "subs", "channel_id", "channel_views", "bot")
    bots = bot_ids(con)
    for row in con.execute("SELECT %s FROM snapshots WHERE run_at = ?" % ", ".join(columns), (run_at,)).fetchall():
        s = dict(zip(columns, row))
        s["bot"] = judged_bot(s, bots)
        if not left_out(s):
            for n in tabs_of(datetime.fromisoformat(s["first_video_at"]), s["videos"], run_time):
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


def small_watch(con: sqlite3.Connection, cutoff: datetime, now: datetime) -> list[str]:
    """The ids of the small channels a run measures again, in the order they were first seen: not put out (small_out),
    never snapshotted (a channel that passed MIN_SUBS goes the way of the anomalies), and still young: created after
    `cutoff`, or its first long video (the newest `oldest_at` known) is, or, while no run read its videos, it was first
    seen less than SMALL_UNREAD_DAYS before `now` (an old channel nobody read in that time is dropped)."""
    first, born, oldest = {}, {}, {}
    for cid, run_at, created, oldest_at in con.execute(
            "SELECT channel_id, run_at, created, oldest_at FROM small WHERE channel_id NOT IN (SELECT channel_id FROM small_out)"
            " AND channel_id NOT IN (SELECT channel_id FROM snapshots) ORDER BY run_at"):
        first.setdefault(cid, run_at)
        born[cid] = created
        if oldest_at:
            oldest[cid] = oldest_at
    since, unread = stamp(cutoff), stamp(now - timedelta(days=SMALL_UNREAD_DAYS))
    return [cid for cid, seen in first.items()
            if born[cid] > since or oldest.get(cid, "") > since or (cid not in oldest and seen > unread)]


def measure_small(con: sqlite3.Connection, small: list[dict], found: set[str], roots: dict, now: datetime,
                  cutoff: datetime, ta: dict | None, white: list, terms: list[str]) -> dict:
    """Store this run's measure of each small channel (`small`: big_channels' dicts of the ones to keep; `found`: those
    the search phrases found, with `roots` naming the phrases), then read the long videos (check_channel) of up to
    SMALL_DEEP_MAX of them: first the ones that rise now (the larger rise first), then those never read, the old ones
    (one playlist call usually puts them out) before the young ones, the newest found first, then the rest (the longest
    unread first). A channel read less than HEAT_MIN_HOURS ago is left alone: a run that the cloud restarts would pay
    about 3 units again for nothing. A channel that does not fit, hits the black list of TA or has a black-listed top
    title is put out (small_out) for good; the others get their video fields and the bot rule that hit them (a bot is
    kept, measured again and left off the tab, see small_sheet) and the views, likes and length of every upload
    (small_videos), one commit each. A refusal, or CRAWL_ERRORS_IN_A_ROW errors in a row, stop the reads (the rows
    stay); any other error skips the channel. Returns {"watched": measured, "rising": rising now, "deep": read}."""
    run_at = stamp(now)
    out = {cid for (cid,) in con.execute("SELECT channel_id FROM small_out")}
    small = [ch for ch in small if ch["channel_id"] not in out]
    with con:
        con.executemany("INSERT OR REPLACE INTO small (run_at, channel_id, url, title, subs, channel_views, created)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        [(run_at, ch["channel_id"], ch["url"], ch["title"], ch["subs"], ch["views"], stamp(ch["created"]))
                         for ch in small])
        con.executemany("INSERT OR IGNORE INTO small_finds (run_at, channel_id, keyword) VALUES (?, ?, ?)",
                        [(run_at, ch["channel_id"], keyword) for ch in small if ch["channel_id"] in found
                         for keyword in roots.get(ch["channel_id"], ())])
    trail, read, oldest = defaultdict(list), {}, {}  # the measures of each channel, when its videos were last read, its first video
    for cid, at, subs, views, oldest_at, videos in con.execute(
            "SELECT channel_id, run_at, subs, channel_views, oldest_at, videos FROM small WHERE channel_id IN"
            " (SELECT channel_id FROM small WHERE run_at = ?) ORDER BY run_at", (run_at,)):
        trail[cid].append((datetime.fromisoformat(at), subs, views))
        if videos is not None:
            read[cid] = trail[cid][-1][0]
        oldest[cid] = oldest_at or oldest.get(cid)
    rise = {}
    for ch in small:
        cid = ch["channel_id"]
        growth = small_growth(trail[cid], now, ch["subs"], ch["views"], small_age(stamp(ch["created"]), oldest[cid], now))
        if small_rising(growth):
            rise[cid] = max(r for r in (growth[1], growth[3]) if r is not None)
    def rank(ch):
        cid = ch["channel_id"]
        if cid in rise:
            return 0, -rise[cid]
        if cid not in read:  # never read: an old one first, one call usually sends it out; then the newest found
            return 1 + (ch["created"] > cutoff), -trail[cid][0][0].timestamp()
        return 3, read[cid].timestamp()
    due = [ch for ch in small if ch["channel_id"] not in read or now - read[ch["channel_id"]] >= timedelta(hours=HEAT_MIN_HOURS)]
    deep = failed = 0
    for ch in sorted(due, key=rank)[:SMALL_DEEP_MAX]:
        cid = ch["channel_id"]
        try:
            result = check_channel(ch, cutoff, ta, white)
            failed = 0
            top = (result or {}).get("top", {})
            why = ("не подходит" if result is None else "ЦА" if result.get("ta")
                   else "чёрный список" if "views" in top and any(term in top["title"].casefold() for term in terms) else None)
            with con:
                if why:
                    con.execute("INSERT OR REPLACE INTO small_out (channel_id, run_at, why) VALUES (?, ?, ?)", (cid, run_at, why))
                else:
                    con.execute("UPDATE small SET videos = ?, oldest_at = ?, shorts = ?, top_views = ?, top_published_at = ?, bot = ?"
                                " WHERE run_at = ? AND channel_id = ?",
                                (result["videos"], result["oldest"], result["shorts"], top.get("views"), top.get("published_at"),
                                 result["bot"], run_at, cid))
                    con.executemany("INSERT OR REPLACE INTO small_videos (run_at, channel_id, video_id, title, published_at, views,"
                                    " likes, duration) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                    [(run_at, cid, *video) for video in top["seen"]])
            deep += not why
        except NETWORK_ERRORS as err:
            failed += 1
            if is_refusal(err) or failed >= CRAWL_ERRORS_IN_A_ROW:
                log.warning("До монеты: чтение видео остановлено (%s), прочитано у %d каналов, остальные в следующий раз",
                            error_reason(err), deep)
                break
            log.warning("До монеты: видео канала не прочитаны: %s (%s); иду дальше", ch["url"], error_reason(err))
        except Exception:  # a bad answer or a value that cannot be stored costs this channel only
            log.exception("До монеты: сбой на канале %s, иду дальше", ch["url"])
    log.info("До монеты: под наблюдением %d, растут %d, видео прочитаны у %d", len(small), len(rise), deep)
    return {"watched": len(small), "rising": len(rise), "deep": deep}


def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime, ta: dict | None = None,
        white: list = (), banned: list[str] = ()) -> dict:
    """Search due phrase windows, recheck stored candidates, then crawl their featured channels."""
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    white_order = [title for title, _ in white]
    terms = [term.casefold() for term in blacklist]
    ta = NO_TA if ta is None else ta
    words = ta["words"]
    suggestion_blocked = suggestion_blocker(terms, words)
    searched = [k for k in keywords if not any(term in k.casefold() for term in terms)
                and not (words is not None and words.search(k))]
    skipped_keywords = len(keywords) - len(searched)
    empty = {"keywords": 0, "skipped_keywords": skipped_keywords, "videos": 0, "qualified": 0, "channels": 0,
             "anomalies": 0, "new": 0, "crawled": 0, "quota_hit": False, "stale": False, "table": False,
             "recent": False, "idle": False, "tabs": [0] * len(ANOMALY_TABS), "banned": 0, "small": {}}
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
            return {**empty, "recent": True, "table": write_table(folder, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked, banned=banned)}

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
                    "table": write_table(folder, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked, banned=banned) if (folder / "finder.db").exists() else False}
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
        watched = small_watch(con, cutoff, now)
        extra = read_extra(folder)
        log.info("Известных каналов на перепроверку: %d, это около %d единиц; малых каналов на перемер: %d; из %s: %d",
                 len(known), 3 * len(known), len(watched), EXTRA_FILE, len(extra))
        small_found = []
        big, ta_channels = big_channels([cid for cid in dict.fromkeys([*found_channels, *known, *watched, *extra])
                                         if cid not in ta_seen and cid not in banned_ids], ta, white, small_found)
        ta_channels |= ta_seen
        snapshots, stopped = [], set()
        ranks = {}
        failed_in_a_row = 0
        previous = {cid: (views, videos) for cid, views, videos in con.execute(
            "SELECT channel_id, channel_views, videos FROM (%s)" % LATEST)}  # what each channel's last snapshot says, for the log below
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
                source = FROM_SEARCH if cid in found_channels else known.get(cid) or extra.get(cid, FROM_SEARCH)
                snapshots.append((stamp(now), cid, ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                  top["title"], top["published_at"], source, white_title(white, result["white"]),
                                  result["videos"], result["oldest"], top.get("median"), ch.get("views"), top.get("likes"),
                                  result["shorts"], result["bot"]))
                was, was_videos = previous.get(cid, (None, None))
                views = ch.get("views")
                # H5 (owner, 2026-10-23): the counter fell by 1 % or 500 while no long video is gone; YouTube takes bought views
                # away. Only a log line: a place for it in the Sheet would be a new column, which the owner has not approved.
                if (was is not None and views is not None and was - views >= max(500, was / 100)
                        and not (was_videos is not None and result["videos"] < was_videos)):
                    log.warning("Счётчик просмотров упал: %s, было %d, стало %d (YouTube снимает накрутку?)", ch["url"], was, views)

        for v in qualified.values():
            if v["channel_id"] in ta_channels:
                v["bucket"] = "ta"
        qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
        big_ids = {c["channel_id"] for c in big} - ta_channels
        anomaly_ids = {s[1] for s in snapshots}
        # a watched channel that passed MIN_SUBS and is no anomaly (a black-listed title, 270 videos) would be asked about for ever
        passed = set(watched) & {c["channel_id"] for c in big} - anomaly_ids - stopped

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
                            " top_published_at, source, white, videos, oldest_at, median_views, channel_views, top_likes, shorts, bot)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
            con.executemany("INSERT INTO funnel (" + ", ".join(FUNNEL_COLUMNS) + ") VALUES (" +
                            ", ".join("?" for _ in FUNNEL_COLUMNS) + ")", funnel)
            con.executemany("INSERT OR REPLACE INTO video_views (run_at, video_id, age, views, full) VALUES (?, ?, ?, ?, ?)",
                            view_rows)
            con.executemany("INSERT INTO suggest_hits (run_at, term, channel_id, anomaly) VALUES (?, ?, ?, ?)",
                            suggest_hits)
            con.executemany("INSERT INTO finds (run_at, channel_id, keyword) VALUES (?, ?, ?)", finds)
            con.executemany("INSERT OR IGNORE INTO small_out (channel_id, run_at, why) VALUES (?, ?, 'больше 1000')",
                            [(cid, stamp(now)) for cid in passed])
            con.execute("DELETE FROM suggest_hits WHERE run_at < ?",
                        (stamp(now - timedelta(days=SUGGEST_KEEP_DAYS)),))
        if PENDING_FILE:
            try:
                (folder / PENDING_FILE).unlink(missing_ok=True)  # saved: nothing left to resume
            except OSError:  # Windows: a held file must not kill a saved run; the next run sees the run in the table and skips the file
                pass
        if extra:
            try:
                (folder / EXTRA_FILE).replace(folder / (EXTRA_FILE + ".done"))  # checked: the next runs recheck or watch them as any other
            except OSError:
                log.warning("Не удалось переименовать %s: следующий прогон проверит его каналы ещё раз", EXTRA_FILE)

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
        # a stored anomaly that fell under MIN_SUBS stays an anomaly; the other small channels are found now or watched
        try:
            small = measure_small(con, [c for c in small_found if c["channel_id"] not in prior_ids],
                                  set(found_channels), roots, now, cutoff, ta, white, terms)
        except Exception:  # the small channels are a side job: whatever breaks there, the anomalies and the push still happen
            log.exception("До монеты: сбой, прогон идёт дальше")
            small = {}
        fill_shorts(con)  # before the crawl, which spends whatever units are left
        fill_bots(con, now)  # the same: a stored channel no run checks again gets its bot verdict once
        if quota_hit and PENDING_FILE and before + search_requests < SEARCH_BUDGET:
            top_up_search(folder, [visit for visit in plan if visit[0] not in found_by], SEARCH_BUDGET - before - search_requests)
        crawled, crawl_credit = 0, Counter()
        seeds = [(ch["channel_id"], ch["url"], ranks.get(ch["channel_id"], ch["white"]), ch["created"] > cutoff,
                  tuple(roots.get(ch["channel_id"], ())))
                 for ch in big if ch["channel_id"] not in ta_channels]
        # the listed channels, small ones too, are walked before every other channel: rank -1 is above any white rank
        seeds = [(cid, url, -1 if cid in extra else rank, young, roots) for cid, url, rank, young, roots in seeds] + [
            (ch["channel_id"], ch["url"], -1, ch["created"] > cutoff, ()) for ch in small_found if ch["channel_id"] in extra]
        if CRAWL_DEPTH > 0 and seeds:
            write_table(folder, push=True, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked, banned=banned)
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
            "stale": stale, "table": write_table(folder, push=True, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked, banned=banned), "recent": False,
            "idle": idle, "tabs": tabs, "banned": len(banned_ids), "small": small}

def copy_db(source: Path, copy: Path) -> None:
    """Copy the database `source` to the new file `copy` with the sqlite3 backup API, from a read-only connection: a
    database that is being written is copied whole, and `source` is never changed."""
    with closing(sqlite3.connect("%s?mode=ro" % source.resolve().as_uri(), uri=True)) as reader, \
            closing(sqlite3.connect(copy)) as writer:
        reader.backup(writer)


def merge_db(other: Path) -> dict[str, int] | None:
    """Add the rows of the finder database `other` to BASE/finder.db and return the rows added per table; None (and an
    error line) when it refuses: `other` is the target itself, or is missing.

    Insert only: a copy of `other` is made and given the current layout (prepare), then ONE transaction on the target
    (it waits up to MERGE_BUSY_SECONDS: the live finder may be writing) runs INSERT OR IGNORE for each of MERGE_TABLES,
    with the columns both tables have, in the target's order. The target wins every key it already has; no row of it is
    ever updated or deleted. The tables of `other` that the target lacks are created empty by prepare.
    """
    target = BASE / "finder.db"
    if not other.is_file():
        log.error("Слияние: файла %s нет", other)
        return None
    if target.exists() and other.samefile(target):
        log.error("Слияние: %s это сама база %s, сливать её саму в себя нечего", other, target)
        return None
    channels = "SELECT COUNT(DISTINCT channel_id) FROM main.snapshots"
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "other.db"
        copy_db(other, copy)
        with closing(sqlite3.connect(copy)) as con, con:
            prepare(con)
        with closing(sqlite3.connect(target, timeout=MERGE_BUSY_SECONDS, isolation_level=None)) as con:
            prepare(con)
            con.execute("ATTACH DATABASE ? AS other", (str(copy),))
            before = con.execute(channels).fetchone()[0]
            added: dict[str, int] = {}
            con.execute("BEGIN IMMEDIATE")
            try:
                for table in MERGE_TABLES:
                    there = {row[1] for row in con.execute("PRAGMA other.table_info(%s)" % table)}
                    columns = ", ".join(row[1] for row in con.execute("PRAGMA main.table_info(%s)" % table) if row[1] in there)
                    added[table] = con.execute("INSERT OR IGNORE INTO main.%s (%s) SELECT %s FROM other.%s"
                                               % (table, columns, columns, table)).rowcount
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
            after = con.execute(channels).fetchone()[0]
    log.info("Слияние %s в %s, добавлено строк: %s", other, target, ", ".join("%s %d" % item for item in added.items()))
    log.info("Каналов с замерами в базе: было %d, стало %d", before, after)
    return added


def merge_history() -> None:
    """Merge every finder database in HISTORY_DIR into BASE/finder.db (merge_db: insert only, so the second time adds
    nothing). They hold the channels of machines that no longer run (the Mac, October 7 to 9); without them the run's
    database lacks channels the Sheet has, and the sync and the run's push refuse to write (lost_history). No
    finder.db, no merge: a fresh machine must still show that its state was lost. Never fatal: a bad file is an error line."""
    if not (BASE / "finder.db").exists():
        return
    for db in sorted(HISTORY_DIR.glob("*.db")):
        try:
            merge_db(db)
        except Exception as err:
            log.error("Слияние истории %s не удалось (%s): синхронизация идёт дальше без неё", db, error_reason(err))


CODE_DIR = Path(__file__).resolve().parent  # the checkout this code runs from


def git_in(here: Path, *args: str) -> subprocess.CompletedProcess:
    """git in the checkout `here`, never asking anything (no terminal prompt, no stdin), within 120 s."""
    return subprocess.run(["git", "-C", str(here), *args], capture_output=True, text=True, errors="replace", timeout=120,
                          stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def code_head(here: Path) -> str:
    """The commit the checkout `here` has checked out; "" when it is no checkout (or git fails). Never raises."""
    try:
        done = git_in(here, "rev-parse", "HEAD")
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def code_update(here: Path = CODE_DIR, to: str = "") -> bool:
    """Move the checkout `here` to the commit `to` (by default origin/SYNC_BRANCH, fetched first) when it is a DETACHED
    checkout (as the cloud's are) and strictly behind it; True when it moved. A branch checkout (a developer's), a HEAD
    that went its own way, a change of a tracked file that the new code would overwrite (git refuses, and says so in the
    log), a commit the clone lacks, no git or no network: False, nothing touched. Never raises."""
    try:
        if git_in(here, "symbolic-ref", "-q", "HEAD").returncode == 0 or (not to and git_in(here, "fetch", "-q", "origin", SYNC_BRANCH).returncode):
            return False
        head, ahead = code_head(here), git_in(here, "rev-parse", "-q", "--verify", (to or "origin/" + SYNC_BRANCH) + "^{commit}").stdout.strip()
        if not ahead or head == ahead or git_in(here, "merge-base", "--is-ancestor", "HEAD", ahead).returncode:
            return False
        git_in(here, "checkout", "-q", "--", WHITE_TAGS_FILE)  # cloud/run_all.py rewrites it at every start (again after a restart): its edit must not block a commit that changes the file
        done = git_in(here, "checkout", "-q", "--detach", ahead)
        if done.returncode:
            log.warning("Новый код в %s не взят: git отказал (%s)", here, " ".join(done.stderr.split())[:160])
            return False
    except (OSError, subprocess.SubprocessError):
        return False
    log.info("Новый код в %s: %s -> %s", here, head[:7], ahead[:7])
    return True


def code_ready(here: Path) -> bool:
    """True when the code in the checkout `here` starts: `python -c "import finder"` there succeeds within 60 s."""
    try:
        return subprocess.run([sys.executable, "-c", "import finder"], cwd=here, capture_output=True, timeout=60,
                              stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def new_code(here: Path, started: str) -> bool:
    """The look of a running sync every SYNC_UPDATE_EVERY: move its checkout when it is behind (code_update), then True
    when the checkout's commit differs from `started` (the one this process runs: the daily routine may have moved the
    checkout too) and that code starts (code_ready). Code that does not start is moved back when this look moved it (else
    the routine owns the checkout), and the sync goes on with what it runs. Never raises."""
    try:
        before = code_head(here)
        moved = code_update(here)
        now = code_head(here)
        if not started or not now or now == started:
            return False
        if code_ready(here):
            return True
        log.error("Новый код %s не запускается (import finder не прошёл): остаюсь на %s", now[:7], started[:7])
        if moved:
            git_in(here, "checkout", "-q", "--detach", before)
    except Exception as err:  # the look must never end the sync
        log.warning("Проверка нового кода не удалась (%s)", error_reason(err))
    return False


def run_on_new_code() -> None:
    """At the start of a run in its own checkout (BASE is the code's folder, as on the cloud): a detached checkout behind
    origin/SYNC_BRANCH moves to it and the process starts over on it with the very same command line (sys.orig_argv:
    ensure_finder.py knows the run by "python3 …/run_all.py", and a second run would start beside a renamed one), when
    that code starts (new_code; code that does not is moved back). So a fix reaches the cloud's next run with nobody's
    `git checkout`: the daily routine's own was refused to its agent 2026-10-17..19, the run stayed on e750173, which does
    not start the sync, and the Sheet got none of those days' channels. A test or a checkout on FINDER_HOME (BASE is
    elsewhere) and a branch checkout (a developer's) are never moved. A failed restart goes on with the old code."""
    if BASE != CODE_DIR or not new_code(CODE_DIR, code_head(CODE_DIR)):
        return
    log.info("Прогон перезапускается на новом коде")
    try:
        os.execv(sys.executable, sys.orig_argv)
    except OSError as err:
        log.error("Перезапуск на новом коде не удался (%s): прогон идёт на прежнем", err)


def start_sync() -> None:
    """Start the sync (finder.py --sync, see sync_main) beside this run, on its data folder, in a session of its own: it
    outlives the run and writes every channel the run finds to the Sheet within minutes, not only at the end of the run.
    A sync already running keeps going (the new one finds sync.lock taken and exits), unless stop_old_sync stops it first
    (one that does not follow SYNC_BRANCH). No Sheet in .env, no sync; a failed start is a warning, never the end of the run."""
    if not (SHEETS_URL and SHEETS_TOKEN):
        return
    stop_old_sync()
    try:
        env = {"TZ": SYNC_TZ, **os.environ, "FINDER_HOME": str(BASE), "FINDER_SYNC_UPDATE": "1"}  # UTC on a cloud machine: the Sheet's dates are Hanoi's; the sync follows SYNC_BRANCH
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--sync"], env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as err:
        log.warning("Синхронизация с таблицей не запустилась (%s): таблица получит данные только в конце прогона", err)


def stop_old_sync() -> None:
    """Stop a sync of this data folder that does not follow SYNC_BRANCH (its state names no "code": started without
    FINDER_SYNC_UPDATE, or before 2026-10-16), so that start_sync puts the current code in its place: an old sync pushes
    its own table over this code's (it does not hide what left_out hides) and alarms about the channels it then misses.
    SIGTERM ends it after its cycle; one that still holds the lock SYNC_STOP_WAIT seconds later is killed. A sync that
    follows the branch moves to new code itself and is left alone. Unix only (no fcntl: nothing to do); never raises."""
    try:
        lock = sync_lock(BASE)
    except (ImportError, OSError):
        return
    if lock is not None:  # no sync runs
        lock.close()
        return
    if read_sync_state(BASE).get("code"):
        return
    log.info("Синхронизация идёт на коде, который сам не обновляется: останавливаю её, запущу на новом")
    # ponytail: pkill -f takes every "finder.py --sync" of the machine, not only this folder's; one data folder per machine today
    for how, wait in (("-TERM", SYNC_STOP_WAIT), ("-KILL", 10)):
        try:
            subprocess.run(["pkill", how, "-f", "finder[.]py --sync"], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return
        for _ in range(wait):
            try:
                lock = sync_lock(BASE)
            except OSError:
                return
            if lock is not None:
                lock.close()
                return
            time.sleep(1)
    log.warning("Старая синхронизация не остановилась: новая не запустится, пока она держит замок %s", BASE / SYNC_LOCK)


class SyncSkip(Exception):
    """A Sheet that could not be read, fewer than SYNC_READ_STRIKES cycles in a row: the cycle ends without a verdict and
    the next one tries again. The text is the reason."""


class SyncAlarm(Exception):
    """A broken sync. The text is the alarm message, in plain Russian: it goes to the SYNC_ALARM file, to sync.log and to
    the status tab."""


def norm_link(cell) -> str:
    """A channel link as the sync compares it: stripped, case aside, without a trailing "/" and without the
    =HYPERLINK("...") a push writes around it (the Sheet's CSV may come back either way)."""
    text = str(cell).strip()
    wrapped = re.fullmatch(r'=HYPERLINK\("([^"]*)"\)', text)
    return (wrapped.group(1) if wrapped else text).strip().casefold().removesuffix("/")


def channel_links(entry: str) -> set[str]:
    """The links an entry of the black list of channels can stand for in the Sheet: itself, and the url of its id or @handle."""
    links = {norm_link(entry)}
    key = channel_key(entry)
    if key:
        links.add(norm_link("https://www.youtube.com/" + (key if key.startswith("@") else "channel/" + key)))
    return links


def xlsx_tabs(z: zipfile.ZipFile) -> list[tuple[str, str]]:
    """(name, path of its xml) of every tab of the workbook `z`, in tab order. Found through the workbook and its
    relationships, because the sheet files are not named after the tabs; Google writes absolute targets, write_xlsx
    relative ones."""
    targets = {rel.get("Id"): rel.get("Target") for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    tabs = []
    for tab in ET.fromstring(z.read("xl/workbook.xml")).iterfind("m:sheets/m:sheet", {"m": MAIN_NS}):
        target = targets[tab.get("{%s}id" % REL_NS)]
        tabs.append((tab.get("name"), target.lstrip("/") if target.startswith("/") else "xl/" + target))
    return tabs


def xlsx_rows(z: zipfile.ZipFile, path: str, strings: list[str]) -> list[dict[str, str]]:
    """The rows of the sheet xml `path` as {column letters: text} of their non-empty cells; a row with none is left out
    (Google pads every tab with empty styled cells). `strings` are the shared strings; an inline string (write_xlsx's)
    and the text of a formula cell (a =HYPERLINK's link, in <v>) are read too."""
    ns = {"m": MAIN_NS}
    rows = []
    for row in ET.fromstring(z.read(path)).iterfind("m:sheetData/m:row", ns):
        cells = {}
        for cell in row.iterfind("m:c", ns):
            kind, value = cell.get("t"), cell.findtext("m:v", "", ns)
            text = ("".join(t.text or "" for t in cell.iterfind("m:is//m:t", ns)) if kind == "inlineStr"
                    else strings[int(value)] if kind == "s" else value)
            if text.strip():
                cells[re.match("[A-Z]+", cell.get("r")).group()] = text
        if cells:
            rows.append(cells)
    return rows


def lost_history(sheet: dict[str, set[str]], stored: list, banned=()) -> str | None:
    """The alarm text when the Sheet (see read_sheet_links) holds channels that the database does not know, else None.
    `stored` are the (channel_id, url) pairs of the database's snapshots, `banned` the raw entries of the black list of
    channels: those may be missing from the database, they were taken out on purpose. A fresh or wrong database must
    never wipe the Sheet, as happened on 2026-10-10."""
    known = {norm_link(link) for _, link in stored}.union(*map(channel_links, banned))
    lost = set().union(*sheet.values()) - known
    return ("в базе нет %d каналов, которые уже есть в таблице (%s): база потеряла историю, нужна починка"
            % (len(lost), ", ".join(sorted(lost)[:5]))) if lost else None


def script_tabs() -> tuple[dict[str, list[dict[str, str]]] | None, str]:
    """(tabs, "") with the tabs of SHEET_TABS but «Списки» as the Apps Script reads them (its `read` action): {key: the
    rows with text, each {column letters: text}, as xlsx_rows gives them}; a tab the script did not find is left out.
    (None, why) when there is no script in .env, or it did not answer that in SYNC_READ_TRIES tries SYNC_READ_PAUSE seconds
    apart (a network error, an error page of a script that died, an older deployment): read_sheet reads the xlsx export
    then. A cloud machine may not reach docs.google.com (2026-10-15: «таблица не читается: URLError» every cycle), but it
    reaches the script it writes through; and one answer of it may hang (2026-10-16: 400 s, then the alarm), so a read
    waits SYNC_READ_TIMEOUT, not the SHEETS_TIMEOUT of a write, and is asked again."""
    if not (SHEETS_URL and SHEETS_TOKEN):
        return None, "в .env нет скрипта"
    why = ""
    for attempt in range(SYNC_READ_TRIES):
        if attempt:
            time.sleep(SYNC_READ_PAUSE)
        try:
            answer = script_post({"read": [{"key": key, "name": name} for key, name in SHEET_TABS if key != "lists"]},
                                 timeout=SYNC_READ_TIMEOUT)
        except NETWORK_ERRORS as err:
            why = net_reason(err)
            continue
        try:
            return {key: [cells for cells in ({xlsx_column(n): str(text) for n, text in enumerate(row, 1) if str(text).strip()}
                                              for row in rows) if cells]
                    for key, rows in json.loads(answer).items()}, ""
        except (TypeError, ValueError, AttributeError):
            why = "ответ не таблица: %s" % page_text(answer)
    log.warning("Google-таблица не прочитана через скрипт за %d попытки (%s): читаю выгрузку xlsx", SYNC_READ_TRIES, why)
    return None, why


def export_tabs(sheet_id: str) -> dict[str, list[dict[str, str]]]:
    """The tabs of SHEET_TABS but «Списки» from ONE download of the Sheet as xlsx, as script_tabs gives them. The Sheet is
    shared "anyone with the link: viewer", so no login is needed. (A gviz CSV a tab is lighter, but gviz answers the FIRST
    tab for a name it does not know, so a tab that people renamed, as the Apps Script allows, would be read as
    «Аномалии 1»: the check would be blind to its channels.) A tab is found by its name, else by its place among the tabs
    (the Apps Script keeps them in the order of SHEET_TABS, «До монеты» first); one that is not there is left out."""
    request = urllib.request.Request("https://docs.google.com/spreadsheets/d/%s/export?format=xlsx" % urllib.parse.quote(sheet_id),
                                     headers={"User-Agent": "niche-finder-sync/1"})
    with urllib.request.urlopen(request, timeout=SYNC_READ_TIMEOUT) as response:
        data = response.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        ns = {"m": MAIN_NS}
        tabs = xlsx_tabs(z)
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():  # phonetic hints (<rPh>) are left out
            strings = ["".join(t.text or "" for t in si.findall("m:t", ns) + si.findall("m:r/m:t", ns))
                       for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iterfind("m:si", ns)]
        by_name = dict(tabs)
        found = {}
        for place, (key, name) in enumerate(SHEET_TABS):
            path = by_name.get(name) or (tabs[place][1] if place < len(tabs) else None)
            if key != "lists" and path:
                found[key] = xlsx_rows(z, path, strings)
        return found


def read_sheet(sheet_id: str) -> tuple[dict[str, set[str]], dict[str, int]]:
    """(links, rows) of the Sheet: links = {tab name: the normalised links of its «Ссылка на канал» column} for «Все каналы»
    and each of the four anomaly tabs, rows = {tab name: how many of its rows hold some text} for each of the other tabs a
    data push writes («До монеты», whose channels have no snapshot to be compared with, «Фразы», «Подсказки», «Справка»,
    «Стали ботами», whose channels the tabs hide on purpose; «Списки» is the people's).

    Read through the Apps Script (script_tabs), else from the xlsx export (export_tabs). A tab that is not there holds
    nothing (no link, 0 rows), and so does one with no cell at all (the script clears a tab before it writes it, and may
    die in between: an empty tab has nothing a push could wipe, and the push is what repairs it). A network or HTTP error,
    a file that is not a workbook, or a channel tab with cells but no such column raises SyncAlarm («таблица не читается»).
    """
    found, filled = {}, {}
    tabs, why = script_tabs()
    if tabs is None and not sheet_id:
        raise SyncAlarm("таблица не читается: через скрипт: %s; для запасного чтения впишите SHEETS_ID=... в .env" % why)
    if tabs is None:
        try:
            tabs = export_tabs(sheet_id)
        except (*NETWORK_ERRORS, zipfile.BadZipFile, ET.ParseError, *BAD_ITEM, IndexError) as err:
            export = net_reason(err)
            raise SyncAlarm("таблица не читается: %s" % (
                "через скрипт: %s; выгрузка xlsx: %s" % (why, export) if SHEETS_URL and SHEETS_TOKEN else export)) from err
    try:
        for key, name in SHEET_TABS:
            if key == "lists":
                continue
            rows = tabs.get(key, [])
            if key not in dict(CHANNEL_TABS):  # «До монеты» and «Стали ботами» too: the first has no snapshot, the second hides its channels from every link tab, so a link check would call them lost
                filled[name] = len(rows)
                continue
            column = next((letter for letter, text in rows[0].items() if text.strip() == LINK_HEADER), None) if rows else None
            if rows and column is None:
                raise SyncAlarm("таблица не читается: на вкладке «%s» нет колонки «%s»" % (name, LINK_HEADER))
            found[name] = {norm_link(row[column]) for row in rows[1:] if column in row}
    except (*BAD_ITEM, IndexError) as err:
        raise SyncAlarm("таблица не читается: %s" % error_reason(err)) from err
    return found, filled


def read_sheet_links(sheet_id: str) -> dict[str, set[str]]:
    """The links of «Все каналы» and the four anomaly tabs of the Sheet (see read_sheet), which is all the run's own guard needs."""
    return read_sheet(sheet_id)[0]


def push_allowed(folder: Path, banned=()) -> bool:
    """The guard of the run's own push (write_table), the same check as step 5 of the sync for the other writer: True
    when the Sheet can be read and holds no channel that the database in `folder` does not know. Otherwise False, with an
    error line and the message in the file SYNC_ALARM: the table is not pushed. Without it a run on a fresh or wrong
    database (a new VM, a rescued copy that lacks channels) replaces the channel tabs with its own table, and the sync, which
    compares the Sheet with the same database, finds nothing wrong afterwards. Never fatal: the run goes on, its data
    stays in finder.db, and the sync (or the next run) pushes it once the database is whole. No Sheet address, no read."""
    if not (SHEETS_URL and SHEETS_TOKEN):
        return True  # push_sheets sends nothing
    try:
        with closing(sqlite3.connect(folder / "finder.db")) as con:
            stored = con.execute("SELECT DISTINCT channel_id, url FROM snapshots").fetchall()
        refusal = lost_history(read_sheet_links(SHEET_ID), stored, banned)
    except SyncAlarm as err:
        refusal = str(err)
    except Exception as err:  # a locked database, a corrupt download: whatever it is, the guard must not stop the run
        refusal = "сбой проверки таблицы: %s" % error_reason(err)
    try:
        if refusal is None:
            (folder / SYNC_ALARM).unlink(missing_ok=True)  # an earlier refusal is over; the sync writes its own again every cycle it is in alarm
        else:
            (folder / SYNC_ALARM).write_text(refusal + "\n", encoding="utf-8")
    except OSError:
        pass  # the file is a courtesy to whoever watches the folder; the log line below is the alarm
    if refusal is not None:
        log.error("Выгрузка в Google-таблицу отменена: %s", refusal)
    return refusal is None


def body_links(body: dict) -> set[str]:
    """The normalised channel links of a channel tab («Все каналы» or an anomaly tab) of a push."""
    head = body["rows"][0]
    if LINK_HEADER not in head:
        raise SyncAlarm("в выгрузке нет колонки «%s» (вкладка «%s»)" % (LINK_HEADER, body["name"]))
    column = head.index(LINK_HEADER)
    return {norm_link(row[column]) for row in body["rows"][1:] if row[column]}


def sync_status_sheet(state: dict) -> tuple:
    """The status tab as tab_body takes a sheet, from a state record of sync_cycle. Times are local with their offset,
    "YYYY-MM-DD HH:MM +0700", so that a reader (the Mac mirror) needs to know nothing of the zone the sync runs in."""
    def when(iso):
        moment = parse_moment(iso)
        return moment.astimezone().strftime("%Y-%m-%d %H:%M %z") if moment else ""

    def number(key):
        return "" if state.get(key) is None else str(state[key])

    rows = [SYNC_HEAD,
            ["Состояние", "OK" if state.get("state") == "OK" else "ТРЕВОГА: %s" % state.get("message", "")],
            ["Проверено", when(state.get("checked_at"))],
            ["Последняя удачная выгрузка", when(state.get("last_ok_push_at"))],
            ["Каналов в базе", number("channels_in_db")],
            ["Каналов в таблице", number("channels_in_sheet")],
            ["Из них на вкладках «Аномалии 1–4»", number("channels_in_tabs")],
            ["В чёрном списке каналов (не показаны)", number("banned")],
            ["Отсеяны правилами: шортсы, «*», накрутка (не показаны)", number("left_out")],
            ["До монеты: каналов под наблюдением", number("small_watched")],
            ["До монеты: новых в последнем прогоне (на вкладке не раньше следующего)", number("small_new")],
            ["Прогон", "идёт" if state.get("finder_running") else "не идёт"],
            ["Следующая отметка не позже", when(state.get("next_expected_by"))]]
    return SYNC_TAB, SYNC_WIDTHS, rows


def parse_moment(text) -> datetime | None:
    """A time of the state file, or None when it is missing or damaged (a damaged state is a fresh start)."""
    try:
        return datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def read_sync_state(folder: Path) -> dict:
    try:
        state = json.loads((folder / SYNC_DIR / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def write_sync_state(folder: Path, state: dict) -> None:
    path = folder / SYNC_DIR / "state.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def finder_running() -> bool:
    """True while a finder run is on this machine: a process with an argument whose file name is finder.py or run_all.py
    and none that holds --sync (`ps -eo args`; an editor with that file open counts, ensure_finder.py or test_finder.py
    do not). A machine without ps (or a ps that fails) says False."""
    try:
        listing = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return any(any(Path(word).name in ("finder.py", "run_all.py") for word in words) and not any("--sync" in word for word in words)
               for words in map(str.split, listing.splitlines()))


def next_expected(now: datetime, running: bool) -> datetime:
    """By when the sync promises its next sign of life: a run is on, so SYNC_RUNNING_MINUTES on; else 3 hours after the
    next daily start of the cloud's run (SYNC_NEXT_RUN_UTC). The Mac mirror alarms when this time has passed."""
    if running:
        return now + timedelta(minutes=SYNC_RUNNING_MINUTES)
    hour, minute = map(int, SYNC_NEXT_RUN_UTC.split(":"))
    start = now.astimezone(timezone.utc).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if start <= now:
        start += timedelta(days=1)
    return (start + timedelta(hours=3)).astimezone()


def sync_lock(folder: Path):
    """Take the lock of the one sync instance of this data folder: the open lock file (keep it open as long as the sync
    runs; the system frees the lock when the process ends), or None when another instance holds it."""
    import fcntl  # Unix only, imported here so that finder.py still starts where there is no fcntl
    handle = open(folder / SYNC_LOCK, "a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def tab_hash(body: dict) -> str:
    """What a tab of the Sheet holds, as a digest of its body: the same body, the same digest."""
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def sheet_target() -> str:
    """Which Sheet, through which script, the sync writes to: a short digest, so that the address of the script (half a
    key) is not kept in state.json. What the state records about the tabs holds for that target only."""
    return hashlib.sha256(("%s\n%s" % (SHEET_ID, SHEETS_URL)).encode("utf-8")).hexdigest()[:16]


def text_rows(body: dict) -> int:
    """How many rows of a tab's body hold some text: what the Sheet's export shows of them (a blank row is left out there)."""
    return sum(1 for row in body["rows"] if any(cell is not None and str(cell).strip() for cell in row))


def sync_check(folder: Path, now: datetime, old: dict, new: dict) -> None:
    """Steps 1 to 7 of a sync cycle; raises SyncAlarm(message) for any fault. `old` is the state record of the cycle
    before, `new` the record of this one: it gets what the cycle learns on the way, also when the cycle ends in an alarm.

    1 a copy of finder.db (read only, the backup API), prepared; 2 the lists; 3 the payload: the workbook's sheets
    built from the copy, as the Sheet's bodies; 4 the Sheet read; 5 the guard: no push when the Sheet cannot be read
    (fail closed) or holds a channel the database does not know (a fresh or wrong database must never wipe it; it takes
    the links of every tab it reads, «Все каналы» included); 6 the push: each tab whose body differs from the one last
    written (state tab_hashes) or that is marked dirty goes in a call of its own (lone_call), in tab order; 7 the check
    that every channel of the payload is in the Sheet, tab by tab, up to SYNC_VERIFY_TRIES reads SYNC_VERIFY_PAUSE seconds
    apart after a write to a channel tab. «Все каналы» is the main check: it holds every channel found, so one that no
    anomaly tab takes is checked there. Without a write the first read is the check.

    A tab counts as written when the script answered "ok", and only then its hash is stored. A call that got no answer, or
    an error page (the script died, a quota, a timeout), proves nothing, not even when the Sheet shows the tab's channels:
    the call may have died before it cleared the tab, so a banned channel or a changed cell would stay for good. Such a tab
    stays unwritten and is tried again next cycle; the second cycle in a row it fails is an alarm. A tab the check finds
    short of channels is marked dirty (state `dirty`: tab key -> cycles in a row it was not whole) and written again by the
    next cycles, at most SYNC_REWRITES times, whatever the hash; the alarm stays until the Sheet holds them. The other data
    tabs are checked by their row count in the Sheet's export (read anyway): one that is missing, emptied or cut is marked
    dirty and written again at once, with the same cap. "forbidden" and "columns ..." are refusals of the script: an alarm
    at once.
    """
    source, work = folder / "finder.db", folder / SYNC_DIR
    if not source.exists():
        raise SyncAlarm("нет базы %s" % source)
    copy = work / "finder.db"
    copy.unlink(missing_ok=True)
    copy_db(source, copy)
    with closing(sqlite3.connect(copy)) as con, con:
        prepare(con)  # on the copy only: the run's database is never written
        stored = con.execute("SELECT DISTINCT channel_id, url FROM snapshots").fetchall()
        con.row_factory = sqlite3.Row
        latest = [dict(r) for r in con.execute(LATEST)]
        bots = bot_ids(con)
        for s in latest:
            s["bot"] = judged_bot(s, bots)  # the set build_sheets uses, so that the status agrees with the tabs
        small_watched, small_new = con.execute(  # the channels of the newest run of `small`, and those it saw for the first time
            "SELECT COALESCE(SUM(seen_last = newest), 0), COALESCE(SUM(seen_first = newest), 0) FROM"
            " (SELECT MIN(run_at) AS seen_first, MAX(run_at) AS seen_last, (SELECT MAX(run_at) FROM small) AS newest"
            " FROM small GROUP BY channel_id)"
        ).fetchone()
    channels = {channel_id for channel_id, _ in stored}
    if not channels:  # nothing to show, and the build below needs the tabs: never push an empty table over the Sheet
        raise SyncAlarm("в базе нет ни одного канала: выгружать нечего (база пуста или потеряла историю)")
    # ponytail: the lists are read from the Sheet on every cycle, one Apps Script call each; cache them for a few cycles
    # if the script's daily run time ever runs short
    lists = load_lists(folder)
    keywords = lists["keywords"] + auto_keys_of(work, lists["keywords"])
    blocked = suggestion_blocker([term.casefold() for term in lists["blacklist"]], parse_ta(lists["ta"])["words"])
    sheets = build_sheets(copy, [title for title, _ in lists["white"]], now=now, phrases=keywords, blocked=blocked,
                          banned=lists["channels"])
    bodies = sheet_bodies(sheets)
    if not bodies:
        raise SyncAlarm("нечего выгружать: в %s нет одобренных колонок" % SHEET_COLUMNS.name)
    link_keys = {key for key, _ in CHANNEL_TABS}
    payload = {body["name"]: body_links(body) for body in bodies if body["key"] in link_keys}
    if ALL_TAB[1] not in payload:  # the main check must not go blind because the owner's file lists no columns for the tab
        raise SyncAlarm("в выгрузке нет вкладки «%s»: в %s для неё нет одобренных колонок" % (ALL_TAB[1], SHEET_COLUMNS.name))
    banned = banned_test(lists["channels"])
    banned_count = len({c for c, u in stored if banned(c, u)})
    new.update(channels_in_db=len(channels), channels_in_sheet=len(payload[ALL_TAB[1]]),
               channels_in_tabs=len(set().union(*(links for name, links in payload.items() if name != ALL_TAB[1]))),
               banned=banned_count,  # ponytail: over every url a channel ever had, while the tabs ban by the latest one
               small_watched=small_watched, small_new=small_new,
               left_out=sum(left_out(s) and not banned(s["channel_id"], s["url"]) for s in latest))  # a banned one counts there only
    def read():
        """read_sheet; an unreadable Sheet is a SyncSkip until SYNC_READ_STRIKES cycles in a row could not read it."""
        try:
            got = read_sheet(SHEET_ID)
        except SyncAlarm as err:
            new["read_failures"] = new.get("read_failures", 0) + 1  # new starts as old; a good read of this cycle set it to 0
            if str(err).startswith("таблица не читается") and new["read_failures"] < SYNC_READ_STRIKES:
                raise SyncSkip(str(err)) from err
            raise
        new["read_failures"] = 0
        return got

    sheet, rows = read()
    lost = lost_history(sheet, stored, lists["channels"])
    if lost:
        raise SyncAlarm(lost)
    hashes = {body["key"]: tab_hash(body) for body in bodies if body["mode"] != "keep"}  # "Списки" is kept, never written
    done, dirty = dict(old.get("tab_hashes") or {}), dict(old.get("dirty") or {})
    new.update(tab_hashes=done, dirty=dirty)  # filled in below: a fault further on must not lose what is already written
    new.pop("payload_hash", None)  # the one hash of the whole payload, from before one tab a call
    # ponytail: a row count tells a tab that is missing, emptied or cut, not a cell changed by hand in a tab of the same size:
    # that stays until the tab's body changes. A digest of the cells would see it, at the price of reading «Фразы» in full.
    short = {}  # key -> the alarm text: a tab written before whose rows are not all in the Sheet (not one written this cycle)
    for body in bodies:
        key = body["key"]
        if key in hashes and key not in link_keys and hashes[key] == done.get(key):
            have, want = rows.get(body["name"], 0), text_rows(body)
            if have == want:
                dirty.pop(key, None)
            else:
                short[key] = "вкладка «%s» в таблице неполная: строк %d из %d" % (body["name"], have, want)
                dirty[key] = dirty.get(key, 0) + 1
    todo = [body for body in bodies if body["key"] in hashes
            and (hashes[body["key"]] != done.get(body["key"]) or 0 < dirty.get(body["key"], 0) <= SYNC_REWRITES)]
    refusals, unanswered, sent = [], [], []  # sent: the tabs the script answered "ok" to
    for body in todo:
        answer = sheets_call(lone_call(bodies, body), "Google-таблица не обновилась (%s): данные сохранены, следующий цикл повторит")
        if answer is not None and answer.startswith("ok"):
            sent.append(body)
            done[body["key"]] = hashes[body["key"]]
        elif answer is not None and answer.startswith(("forbidden", "columns")):
            refusals.append((body, "выгрузка отклонена: %s" % answer[:80]))
        else:  # no answer, or the error page of a script that died: nothing is known of the tab, it is written again
            if answer is not None:  # sheets_call has told a lost network itself
                log.warning("Google-таблица не приняла вкладку «%s» (ответ: %s): данные сохранены, следующий цикл повторит",
                            body["name"], answer[:40] or "пусто")
            unanswered.append((body, "нет связи с Google-таблицей" if answer is None else "ответ: %s" % (answer[:80] or "пусто")))
    if sent:
        new["last_ok_push_at"] = now.isoformat(timespec="seconds")
    check = {body["name"] for body in [*sent, *(body for body, _ in unanswered)] if body["key"] in link_keys}  # what to wait for
    for attempt in range(SYNC_VERIFY_TRIES if check else 0):
        if attempt:
            time.sleep(SYNC_VERIFY_PAUSE)
        sheet, _ = read()
        if not any(payload[name] - sheet.get(name, set()) for name in check):
            break
    refused = {body["key"] for body, _ in refusals}
    gone = {body["key"]: payload[body["name"]] - sheet.get(body["name"], set()) for body in bodies
            if body["name"] in payload and body["key"] not in refused}  # the channels of a tab the Sheet lacks
    gone = {key: links for key, links in gone.items() if links}
    # a channel tab that holds a channel the payload has not (the push of a run on older code, a black-listed channel the
    # write did not clear) is written again, without an alarm: lost_history above has made sure the database knows it
    extra = {body["key"] for body in bodies if body["name"] in payload and body["key"] not in refused
             and sheet.get(body["name"], set()) - payload[body["name"]]}
    stuck = {body["key"] for body, _ in unanswered}
    for key in hashes:
        if key in refused or key in short:  # a short tab was counted above
            continue
        if key in gone or key in stuck or key in extra:
            dirty[key] = dirty.get(key, 0) + 1
        else:
            dirty.pop(key, None)
    problems = list(dict.fromkeys(why for _, why in refusals))
    if gone:
        missing = set().union(*gone.values())
        problems.append("найдено, но нет в таблице: %d каналов: %s" % (len(missing), ", ".join(sorted(missing)[:10])))
    problems += ["вкладка «%s» не записывается: %s" % (body["name"], why) for body, why in unanswered if dirty[body["key"]] >= 2]
    problems += [why for key, why in short.items() if dirty[key] >= 2]
    if problems:
        raise SyncAlarm("; ".join(problems))
    if sent:
        log.info("Синхронизация: в таблицу записано вкладок %d из %d, каналов %d (в базе %d), все на месте",
                 len(sent), len(hashes), new["channels_in_sheet"], len(channels))


def sync_cycle(folder: Path, now: datetime | None = None) -> bool:
    """One cycle of the sync (see sync_check); True when OK, False on an alarm. It never raises for a fault of the cycle:
    an exception becomes an alarm, with its traceback in sync.log.

    BASE/sync/state.json keeps the record: state (OK or ALARM), message, checked_at, last_ok_push_at (the last cycle that
    wrote a data tab), tab_hashes (the digest of each data tab last written, see sync_check), dirty, target (a digest of
    the Sheet id and the script address the record is about: another target drops tab_hashes and dirty, so every tab is
    written to the new Sheet), channels_in_db (channels with a snapshot), channels_in_sheet (rows of «Все каналы»),
    channels_in_tabs (of them, those on «Аномалии 1–4»), banned (channels of the base on the black list of channels, not
    shown), small_watched and small_new (the small channels measured in the newest run of `small`, and those of them seen
    there for the first time), finder_running, next_expected_by, and
    status_sent and status_at, the verdict and the time the Sheet's status tab last got. The file SYNC_ALARM (with the message) exists exactly while the state is ALARM;
    every cycle in alarm logs an ERROR. After the check the status tab is written alone ("keep" for every other tab:
    nothing else is rewritten, the order stays) when a data tab was written, the verdict (state, message, whether a run is
    on) differs from the one the Sheet has, or SYNC_HEARTBEAT passed since its last write: that call is the heartbeat, it
    proves the sync is alive and writes no data.
    """
    now = now or datetime.now(timezone.utc)  # UTC like run()'s: the data window is compared with run_at as text; local time is for people (the status tab)
    (folder / SYNC_DIR).mkdir(exist_ok=True)
    old = read_sync_state(folder)
    old.pop("hidden_by_rules", None)  # the field of before «Все каналы»: its meaning moved into channels_in_sheet, channels_in_tabs and banned
    target = sheet_target()
    if old.get("target") != target:  # the record is of another Sheet or script, or of before the target was kept: nothing it says of the tabs holds here
        old = {key: value for key, value in old.items() if key not in ("tab_hashes", "dirty")}
    running = finder_running()
    new = {**old, "target": target, "checked_at": now.isoformat(timespec="seconds"), "finder_running": running,
           "next_expected_by": next_expected(now, running).isoformat(timespec="seconds")}
    new.pop("code", None)  # a sync that does not follow the branch says so by naming none (see stop_old_sync)
    if SYNC_CODE:
        new["code"] = SYNC_CODE
    try:
        sync_check(folder, now, old, new)
        message = ""
    except SyncSkip as err:  # no verdict: the state, the alarm file and the status tab stay as the last verdict left them
        log.warning("Таблица не прочитана (%s): следующий цикл повторит; тревога, если не прочитается %d цикла подряд",
                    err, SYNC_READ_STRIKES)
        write_sync_state(folder, {**new, "state": old.get("state", "STARTING"), "message": old.get("message", "")})
        return False
    except SyncAlarm as err:
        message = str(err)
    except Exception as err:
        log.exception("Сбой цикла синхронизации (%s)", error_reason(err))
        message = "сбой синхронизации: %s, подробности в %s" % (error_reason(err), SYNC_LOG)
    new.update(state="ALARM" if message else "OK", message=message)
    alarm = folder / SYNC_ALARM
    if message:
        alarm.write_text(message + "\n", encoding="utf-8")
        log.error("СИНХРОНИЗАЦИЯ НАРУШЕНА: %s", message)
    else:
        alarm.unlink(missing_ok=True)
    verdict = [new["state"], new["message"], running]  # the run too: the promise (45 minutes, or tomorrow's) changes when it starts and ends
    beat = parse_moment(old.get("status_at"))
    if (new.get("last_ok_push_at") != old.get("last_ok_push_at") or verdict != old.get("status_sent")
            or beat is None or (now - beat).total_seconds() >= SYNC_HEARTBEAT):
        status = status_body(new)
        if status is not None:
            keep = [{"key": key, "name": name, "mode": "keep"} for key, name in SHEET_TABS]
            answer = sheets_call({"sheets": [*keep, status]}, "Состояние синхронизации не записано в таблицу (%s)")
            if answer is not None and answer.startswith("ok"):
                new.update(status_sent=verdict, status_at=now.isoformat(timespec="seconds"))
            elif answer is not None:
                log.warning("Состояние синхронизации не записано в таблицу (ответ: %s)", answer[:40] or "пусто")
    write_sync_state(folder, new)
    return not message


def sync_main(once: bool) -> None:
    """--sync-once (one cycle; exit 0 = OK, 2 = alarm) and --sync (a cycle every SYNC_EVERY seconds until SIGTERM).
    Needs SHEETS_WEBHOOK_URL and SHEETS_WEBHOOK_TOKEN in .env, not YT_API_KEY; logs to sync.log. One instance per data
    folder: a second one logs a line and exits 0."""
    global SHEETS_URL, SHEETS_TOKEN, SYNC_CODE
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(BASE / SYNC_LOG, encoding="utf-8"), logging.StreamHandler()])
    lock = sync_lock(BASE)
    if lock is None:
        log.info("Синхронизация уже запущена (замок %s занят): второй экземпляр не нужен", BASE / SYNC_LOCK)
        sys.exit(0)
    try:
        env = read_env(BASE)
        SHEETS_URL = env.get("SHEETS_WEBHOOK_URL", SHEETS_URL)
        SHEETS_TOKEN = env.get("SHEETS_WEBHOOK_TOKEN", SHEETS_TOKEN)
        local_settings(env)
        if not (SHEETS_URL and SHEETS_TOKEN):
            log.error("Впишите в %s строки SHEETS_WEBHOOK_URL=... и SHEETS_WEBHOOK_TOKEN=...: синхронизации нужна таблица",
                      BASE / ".env")
            sys.exit(1)
        merge_history()
        if once:
            sys.exit(0 if sync_cycle(BASE) else 2)
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda signum, frame: stop.set())
        updating = os.environ.get("FINDER_SYNC_UPDATE") == "1"  # set by start_sync and cloud/ensure_sync.sh: follow SYNC_BRANCH
        started = code_head(CODE_DIR) if updating else ""
        SYNC_CODE = started
        log.info("Синхронизация запущена: проверка раз в %d с, журнал %s%s", SYNC_EVERY, BASE / SYNC_LOG,
                 ", код %s" % started[:7] if started else "")
        looked = time.monotonic()
        while not stop.is_set():
            try:
                sync_cycle(BASE)
            except Exception as err:  # a fault outside the cycle's own guard (the state file, a full disk): the loop goes on
                log.exception("Сбой синхронизации вне цикла (%s)", error_reason(err))
            if started and not finder_running():
                # between runs the run's checkout gets this sync's code (its own, or a no-op): the next run then starts on
                # code that keeps itself new and starts the sync (main), even when the routine's agent may not run git
                code_update(BASE, started)
            # ponytail: a sync the run started runs from the run's own checkout, so the look below may move it under the
            # run; the run keeps its code in memory, only its end push reads the new sheet_columns.json (a new column
            # stays empty in the Sheet until the next run). A checkout of the sync's own, if that ever matters.
            if started and not stop.is_set() and time.monotonic() - looked >= SYNC_UPDATE_EVERY:
                looked = time.monotonic()
                # a fix pushed since the start: restart on it, so that nobody has to restart the cloud by hand
                if new_code(CODE_DIR, started) and not stop.is_set():
                    log.info("Синхронизация перезапускается на новом коде")
                    lock.close()  # the new process takes the lock again
                    try:
                        os.execv(sys.executable, [sys.executable, str(CODE_DIR / "finder.py"), "--sync"])
                    except OSError as err:
                        log.error("Перезапуск на новом коде не удался (%s): синхронизация идёт дальше на прежнем", err)
                        lock = sync_lock(BASE)
                        if lock is None:  # another instance took the lock meanwhile: it syncs, this one is not needed
                            log.info("Замок взял другой экземпляр синхронизации: этот выходит")
                            return
            stop.wait(SYNC_EVERY)
        log.info("Синхронизация остановлена")
    except Exception as err:
        log.exception("Посмотрите причину ниже: синхронизация не запустилась (%s)", error_reason(err))
        sys.exit(1)
    finally:
        if lock is not None:
            lock.close()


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
    if not SHORTS_PLAYLISTS["read"] and SHORTS_PLAYLISTS["missing"] >= SHORTS_MISSING_ALARM:  # the same for the Shorts tab
        log.error("YouTube, похоже, убрал плейлисты Shorts (UUSH): не прочитан ни один, не найдено %d. Все каналы теперь "
                  "выглядят как «без Shorts», и правило «много шортсов» никого не убирает: проверьте shorts_count() в finder.py",
                  SHORTS_PLAYLISTS["missing"])
    if REFUSALS:  # said once when it happened; said again here, where the owner reads last
        log.error("Были отказы API за этот запуск (%d): %s", len(REFUSALS), "; ".join(REFUSALS))


def read_env(folder: Path) -> dict[str, str]:
    """The `NAME=value` lines of `folder/.env` (quotes and spaces around the value dropped); a missing file raises."""
    env = {}
    for line in read_lines(folder / ".env"):
        name, _, value = line.partition("=")
        env[name.strip()] = value.strip(" '\"")
    return env


def local_settings(env: dict[str, str]) -> None:
    """The optional lines of .env that tie the program to one person's Sheet and clock: SHEETS_ID, SYNC_NEXT_RUN_UTC (HH:MM)
    and TZ (an IANA name; not on Windows, whose C library misreads such names). A line left out or empty changes nothing."""
    global SHEET_ID, SYNC_NEXT_RUN_UTC
    SHEET_ID = env.get("SHEETS_ID") or SHEET_ID
    start = env.get("SYNC_NEXT_RUN_UTC")
    if start and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", start):
        SYNC_NEXT_RUN_UTC = start
    elif start:
        log.warning("SYNC_NEXT_RUN_UTC=%s в .env не время вида 08:01: беру %s", start, SYNC_NEXT_RUN_UTC)
    if env.get("TZ") and hasattr(time, "tzset"):
        os.environ["TZ"] = env["TZ"]
        time.tzset()


def main(argv=()) -> None:
    global API_KEY, SHEETS_URL, SHEETS_TOKEN
    parser = argparse.ArgumentParser(description="Поиск молодых музыкальных каналов-аномалий на YouTube. Без аргументов: один запуск.")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--merge-db", metavar="PATH", help="добавить в finder.db строки другой базы finder (только вставка)")
    what.add_argument("--sync", action="store_true",
                      help="сторож: раз в %d с выгружать базу в Google-таблицу и проверять её; ничего не тратит у YouTube" % SYNC_EVERY)
    what.add_argument("--sync-once", action="store_true", help="один цикл сторожа; код выхода 0 = всё в порядке, 2 = тревога")
    args = parser.parse_args(argv)
    if args.sync or args.sync_once:
        sync_main(once=args.sync_once)
        return
    signal.signal(signal.SIGINT, signal.default_int_handler)  # started in the background (nohup ... &) it ignores Ctrl-C and kill -INT
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(BASE / "finder.log", encoding="utf-8"), logging.StreamHandler()])
    try:
        if args.merge_db:
            sys.exit(0 if merge_db(Path(args.merge_db)) is not None else 1)
        run_on_new_code()  # before the sync starts: it starts on the code the run runs
        env = read_env(BASE)
        API_KEY = env.get("YT_API_KEY", API_KEY)
        SHEETS_URL = env.get("SHEETS_WEBHOOK_URL", SHEETS_URL)
        SHEETS_TOKEN = env.get("SHEETS_WEBHOOK_TOKEN", SHEETS_TOKEN)
        local_settings(env)  # the run's push reads the Sheet first (push_allowed), as the sync does
        if not API_KEY:
            log.error("Впишите ключ в %s строкой YT_API_KEY=...: ключа нет", BASE / ".env")
            sys.exit(1)
        start_sync()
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
        if stats["quota_hit"] and not REFUSALS:  # the line the cloud's watchdog shows until the next run
            log.info("Заметка: поисков %d из %d; Google дальше отказал, это норма", CALLS["search"], SEARCH_BUDGET)
        if stats["keywords"] == 0 and not stats["quota_hit"] and not stats["recent"] and not stats["idle"]:
            sys.exit(1)  # every phrase is blacklisted (run() logged it); a spent quota or a recent run is no failure
        if stats["stale"]:
            log.error("Проверьте интернет, ключ API и finder.log: "
                      "успешного запуска не было больше %d часов", STALE_HOURS)
            sys.exit(1)
    except Exception as err:
        log_spend()  # a run that failed has spent quota too
        if units_gone(err):  # e.g. the cloud watchdog started a run after the crawl spent them: the refusal said it all
            log.warning("Единицы на сутки кончились (%s): запуск окончен, остальное сделает следующий", error_reason(err))
            sys.exit(1)
        # the traceback only shows "HTTP Error 403: Forbidden"; error_reason() has the API's reason
        log.exception("Посмотрите причину ниже: запуск не удался (%s)", error_reason(err))
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
