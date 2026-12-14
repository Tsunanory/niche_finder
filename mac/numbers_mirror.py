"""Numbers mirror of the Google Sheet v2 for the owner's Mac, and a second pair of eyes on the sync alarm.

One cycle per start (launchd runs it every 10 minutes, see com.niche-finder.numbers-mirror.plist):
1. Download the whole Sheet as xlsx (it is shared "anyone with the link: viewer", so no login). Three failed downloads
   in a row raise a notification: a mirror that cannot see the Sheet must not look fine.
2. When what the Sheet holds differs from the last conversion, or the Numbers file is gone, Numbers opens the file and
   saves it as a Numbers document; that replaces `~/Desktop/Niche finder — аномалии.numbers`. "What the Sheet holds" is
   the text and formula of every cell of every tab but the status tab, not the bytes: Google writes another zip on every
   download (the shared strings and the styles come in another order) and the status tab changes with every heartbeat.
3. Read the tab «Синхронизация» (written by `finder.py --sync` in the cloud) and notify when it says ТРЕВОГА, when the
   cloud missed its «Следующая отметка не позже», or when the tab is not there at all. The tab is found by its name,
   and, renamed, as the last tab whose header row is «Что», «Значение».
4. Everything goes to ~/Library/Logs/niche-numbers.log. A cycle never raises: the next start tries again.

Stdlib only and python 3.9: it runs under /usr/bin/python3, and a launchd job cannot read ~/Desktop, so mac/install.sh
copies this file to ~/Library/Application Support/niche-numbers/ and the plist starts it from there.
Never touches the Google Sheet (read-only) and never calls the YouTube API.
"""
import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

SHEET_ID = "PASTE_THE_SPREADSHEET_ID"  # mac/install.sh puts SHEETS_ID of .env here, in the installed copy
EXPORT_URL = "https://docs.google.com/spreadsheets/d/%s/export?format=xlsx" % SHEET_ID
STATUS_TAB = "Синхронизация"
STATUS_HEAD = ["Что", "Значение"]
APP_DIR = Path.home() / "Library" / "Application Support" / "niche-numbers"
LOG_FILE = Path.home() / "Library" / "Logs" / "niche-numbers.log"
# A launchd job may not write ~/Desktop (macOS privacy, no prompt), so the file lives here and the Desktop holds a
# symbolic link to it, made once by mac/install.sh (DESKTOP_LINK).
TARGET = APP_DIR / "Niche finder — аномалии.numbers"
RETRY_PAUSE = 10  # seconds Numbers gets to start before the one retry of a conversion
DESKTOP_LINK = Path.home() / "Desktop" / "Niche finder — аномалии.numbers"
# The times of the status tab are plain text with their own offset ("2026-10-14 17:40 +0700"): the cloud's time zone is
# whatever its sync process runs in, so nothing here may assume one.
SHEET_TIME = "%Y-%m-%d %H:%M %z"
FETCH_TIMEOUT = 60
CONVERT_TIMEOUT = 300  # Numbers waiting on a dialog must not hold the job forever
FAIL_LIMIT = 3  # failed downloads in a row before the first notification
HOLD = 3600  # the same notification at most once an hour
MISSING_HOLD = 6 * 3600  # no status tab means the cloud is not connected yet: say so rarely

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"m": MAIN_NS}

# Numbers is asked, not driven: open the xlsx, save it as a Numbers document, close it unsaved, and quit Numbers only
# when this script started it (the owner may have other documents open). The two paths arrive as arguments. A plain
# `save doc in dst` writes the native format: with `as Numbers` the bare word is read as the plural of the class
# `number` inside the tell block and the save fails with "Can't get every number" (-2700) on every run.
CONVERT_SCRIPT = """on run argv
set src to POSIX file (item 1 of argv)
set dst to POSIX file (item 2 of argv)
set wasRunning to application "Numbers" is running
set doc to missing value
set problem to ""
tell application "Numbers"
try
set doc to open src
save doc in dst
on error msg
set problem to msg
end try
try
if doc is not missing value then close doc saving no
end try
if not wasRunning then quit saving no
end tell
if problem is not "" then error problem
end run"""
# The text arrives as an argument too, so a quote in a message can never break the script.
NOTIFY_SCRIPT = """on run argv
display notification (item 1 of argv) with title "Niche finder" sound name "Basso"
end run"""

log = logging.getLogger("numbers_mirror")


def osascript(script: str, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    argv = ["osascript"] + [part for line in script.splitlines() for part in ("-e", line)] + list(args)
    return subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)


def fetch(url: str) -> bytes:
    # ponytail: the timeout is per socket read, not for the whole download; fine for a few MB, add a deadline if not
    request = urllib.request.Request(url, headers={"User-Agent": "niche-numbers/1"})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as answer:
        return answer.read()


def download() -> Optional[bytes]:
    """The Sheet as xlsx bytes, or None. A login page comes back as 200 HTML when the sharing is switched off, so
    anything that is not a zip counts as a failed download."""
    try:
        data = fetch(EXPORT_URL)
    except (OSError, http.client.HTTPException) as error:
        log.warning("Таблица не скачалась: %s", error)
        return None
    if not data.startswith(b"PK"):
        log.warning("Таблица не скачалась: пришёл не xlsx (%d байт)", len(data))
        return None
    return data


def shared_strings(z: zipfile.ZipFile) -> list:
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    # text runs of a rich string are <r><t>; phonetic hints (<rPh>) are left out
    return ["".join(t.text or "" for t in si.findall("m:t", NS) + si.findall("m:r/m:t", NS))
            for si in root.iterfind("m:si", NS)]


def cell_text(cell, strings: list) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in cell.iterfind("m:is//m:t", NS))
    value = cell.findtext("m:v", "", NS)
    return strings[int(value)] if kind == "s" else value


def read_book(xlsx: Path) -> list:
    """Every tab of the workbook as (name, {cell ref: (text, formula)}) in tab order; the empty cells are left out.

    Workbook -> relationships -> sheet xml, because the sheet files are not named after the tabs. Google writes shared
    strings and absolute relationship targets, finder.write_xlsx inline strings and relative ones; both are read. A file
    that is not a workbook raises (BadZipFile, KeyError or ParseError).
    """
    tabs = []
    with zipfile.ZipFile(xlsx) as z:
        book = ET.fromstring(z.read("xl/workbook.xml"))
        targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        strings = shared_strings(z)
        for tab in book.iterfind("m:sheets/m:sheet", NS):
            target = targets[tab.get("{%s}id" % REL_NS)]
            sheet = ET.fromstring(z.read(target.lstrip("/") if target.startswith("/") else "xl/" + target))
            cells = {}
            for cell in sheet.iterfind("m:sheetData/m:row/m:c", NS):
                text, formula = cell_text(cell, strings), cell.findtext("m:f", "", NS)
                if text or formula:
                    cells[cell.get("r")] = (text, formula)
            tabs.append((tab.get("name"), cells))
    return tabs


def status_cells(book: list) -> Optional[dict]:
    """The cells of the status tab: the tab named STATUS_TAB, else (people may rename tabs) the last tab, when its header
    row is «Что», «Значение». None when the workbook has no such tab."""
    for name, cells in book:
        if name == STATUS_TAB:
            return cells
    if book and [book[-1][1].get(ref, ("", ""))[0] for ref in ("A1", "B1")] == STATUS_HEAD:
        return book[-1][1]
    return None


def status_of(book: list) -> Optional[dict]:
    """The rows of the status tab as {«Что»: «Значение»}, or None when the workbook has no such tab (see status_cells)."""
    cells = status_cells(book)
    if cells is None:
        return None
    rows = {}
    for ref, (text, _) in cells.items():
        column, number = re.match(r"([A-Z]+)(\d+)", ref).groups()
        rows.setdefault(int(number), {})[column] = text
    status = {}
    for number in sorted(rows):  # a later row of a label wins
        if rows[number].get("A"):
            status[rows[number]["A"]] = rows[number].get("B", "")
    status.pop(STATUS_HEAD[0], None)
    return status


def read_status(xlsx: Path) -> Optional[dict]:
    return status_of(read_book(xlsx))


def book_digest(book: list) -> str:
    """sha256 of what the Sheet holds: the name, text and formula of every cell of every tab but the status tab."""
    status = status_cells(book)
    held = [[name, sorted([ref, text, formula] for ref, (text, formula) in cells.items())]
            for name, cells in book if cells is not status]
    return hashlib.sha256(json.dumps(held, ensure_ascii=False).encode("utf-8")).hexdigest()


def sheet_time(text: str) -> Optional[datetime]:
    try:
        return datetime.strptime(text.strip(), SHEET_TIME)
    except ValueError:
        return None


def alarm_for(status: Optional[dict], now: datetime) -> Optional[tuple]:
    """(message, hold in seconds) when the owner should hear about the sync, else None. One alarm per cycle, the worst
    first: the cloud's own alarm, then a cloud that went quiet, then a Sheet that has no status tab yet."""
    if status is None:
        return "В таблице нет вкладки «%s»: облако ещё не подключено" % STATUS_TAB, MISSING_HOLD
    state = status.get("Состояние", "")
    if state.startswith("ТРЕВОГА"):
        return state, HOLD
    deadline = status.get("Следующая отметка не позже", "")
    due = sheet_time(deadline)
    if deadline and due is None:
        log.warning("Не понял время «Следующая отметка не позже»: %r", deadline)
    if due is not None and now > due:
        return "Облако не отметилось в таблице: ждали до %s" % deadline, HOLD
    return None


def notify(message: str) -> bool:
    try:
        done = osascript(NOTIFY_SCRIPT, message)
    except (OSError, subprocess.SubprocessError) as error:
        log.error("Уведомление не показано: %s", error)
        return False
    if done.returncode != 0:
        log.error("Уведомление не показано: %s", done.stderr.strip()[:200])
    return done.returncode == 0


def alert(state: dict, message: str, hold: int, now: datetime) -> None:
    """Notify, unless this same message was shown less than `hold` seconds ago. A notification that did not show is
    not remembered, so the next cycle tries again."""
    sent, stamp = state.setdefault("sent", {}), now.timestamp()
    for old in [m for m, t in sent.items() if stamp - t > MISSING_HOLD]:
        del sent[old]  # the longest hold has passed: the state file does not grow with every new message
    log.warning("Тревога: %s", message)
    if message in sent and stamp - sent[message] < hold:
        return
    if notify(message):
        sent[message] = stamp


def convert(xlsx: Path, out: Path) -> None:
    done = osascript(CONVERT_SCRIPT, str(xlsx), str(out), timeout=CONVERT_TIMEOUT)
    if done.returncode != 0 and "running" in done.stderr:  # «Application isn’t running» (-600, or -2700 re-raised)
        # "Application isn't running": Numbers was still quitting from an earlier cycle, or slow to start; seen live
        # 2026-10-14. Start it in the background, give it time, try once more.
        subprocess.run(["open", "-g", "-a", "Numbers"], capture_output=True, timeout=30)
        time.sleep(RETRY_PAUSE)
        done = osascript(CONVERT_SCRIPT, str(xlsx), str(out), timeout=CONVERT_TIMEOUT)
    if done.returncode != 0 or not out.exists():
        raise RuntimeError(done.stderr.strip()[:200] or "Numbers не сохранил файл (код %d)" % done.returncode)


def remove(path: Path) -> None:
    """A Numbers document is a file or, in older versions, a package directory."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def replace_target(new: Path, target: Path) -> None:
    """Put `new` in the place of `target`: the old one is moved aside first and comes back if the new one cannot be
    moved in, so a failed cycle never leaves the owner without a file."""
    old = target.with_name("." + target.name + ".old")
    remove(old)  # a leftover of a cycle that died between the two moves
    had_old = os.path.lexists(target)
    if had_old:
        os.rename(target, old)
    try:
        shutil.move(str(new), str(target))
    except Exception:
        if had_old:
            remove(target)  # whatever a half-done copy left
            os.rename(old, target)
        raise
    remove(old)


def load_state(path: Path) -> dict:
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def save_state(path: Path, state: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def mirror(digest: str, xlsx: Path, work: Path, target: Path, state: dict, now: datetime) -> None:
    """Step 2: convert and replace when the Sheet changed (`digest`, see book_digest) or the file is gone. A failure is
    told to the owner and retried next cycle (the hash is stored only after a good replace)."""
    try:
        if digest == state.get("hash") and os.path.lexists(target):
            return
        out = work / "mirror.numbers"
        convert(xlsx, out)
        replace_target(out, target)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        log.error("Не удалось обновить Numbers-файл: %s", error)
        alert(state, "Не удалось обновить файл Numbers: %s" % str(error)[:80], HOLD, now)
        return
    state["hash"] = digest
    log.info("Numbers-файл обновлён (таблица %d КБ)", xlsx.stat().st_size // 1024)


def run_cycle(app_dir: Path, target: Path, now: datetime) -> None:
    app_dir.mkdir(parents=True, exist_ok=True)
    state_file = app_dir / "state.json"
    state = load_state(state_file)
    work = app_dir / "work"
    shutil.rmtree(work, ignore_errors=True)  # a killed cycle leaves it behind
    try:
        data, book = download(), None
        work.mkdir()
        xlsx = work / "sheet.xlsx"
        if data is not None:
            xlsx.write_bytes(data)
            try:
                book = read_book(xlsx)
            except (zipfile.BadZipFile, KeyError, ET.ParseError) as error:  # a zip, but not a workbook
                log.warning("Таблица не скачалась: файл не читается как xlsx (%s)", error)
        if book is None:
            state["fails"] = state.get("fails", 0) + 1
            if state["fails"] >= FAIL_LIMIT:
                alert(state, "Google-таблица не скачивается", HOLD, now)
            return
        state["fails"] = 0
        mirror(book_digest(book), xlsx, work, target, state, now)
        status = status_of(book)
        found = alarm_for(status, now)
        if found:
            alert(state, found[0], found[1], now)
        log.info("Цикл: таблица %d КБ, состояние: %s", len(data) // 1024,
                 "нет вкладки" if status is None else status.get("Состояние", "?"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
        save_state(state_file, state)


def main() -> int:
    """Always 0: launchd restarts nothing on failure here, the next start is the retry, and the traceback is in the log."""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        # ponytail: no log rotation (about 15 KB a day); add a RotatingFileHandler if it ever matters
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                            filename=str(LOG_FILE), encoding="utf-8")
        run_cycle(APP_DIR, TARGET, datetime.now(timezone.utc))
    except Exception:
        log.exception("Цикл упал")
    return 0


if __name__ == "__main__":
    sys.exit(main())
