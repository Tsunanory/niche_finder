"""Keep the finder run going until the quota day's 10,000 non-search units are spent.

`python3 ensure_finder.py` checks once; `--watch N` keeps checking every 20 s for N seconds (for the guardian agent).
Prints one status word per check: ALIVE (running), STARTED (was dead, restarted), DONE (a non-search per-day refusal
or the crawl's end on the day's units was logged this quota day: nothing left to spend), NOENV (.env missing),
CRASHLOOP (died again within 10 minutes of a restart: not restarted, look at run_all.out), PAUSED (file
cron_probe/PAUSED exists: never started).
"""
import datetime as dt
import fcntl
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]  # the folder that holds the checkouts (/home/user on the cloud)
RUN = ROOT / "niche_finder_run"
RUNNER = Path(__file__).resolve().with_name("run_all.py")
PROBE = ROOT / "cron_probe"
LOG = PROBE / "guardian.log"
# a per-day refusal outside the search, or the crawl's normal end on the day's units (finder.py logs no ERROR for it)
REFUSED = re.compile(r"Отказ API: (?!search:)\w+: HTTP \d+.*(Лимит в сутки|quota)|остановка: единицы за сутки кончились", re.I)


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def note(word: str) -> None:
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{now():%Y-%m-%dT%H:%M:%SZ} {word}\n")


def quota_day_start(at: dt.datetime) -> dt.datetime:
    """Google refills the quota at midnight Pacific time."""
    pacific = at.astimezone(ZoneInfo("America/Los_Angeles"))
    return pacific.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(dt.timezone.utc)


def running() -> bool:
    """The finder itself (python3 .../run_all.py), not a shell whose command line merely mentions it."""
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            argv = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if len(argv) > 1 and argv[0].endswith(b"python3") and argv[1].endswith(b"run_all.py"):
            return True
    return False


def depleted() -> bool:
    start = quota_day_start(now()).strftime("%Y-%m-%d %H:%M:%S")
    try:
        lines = (RUN / "finder.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    return any(line[:19] >= start and REFUSED.search(line) for line in lines)


def last_start() -> dt.datetime | None:
    try:
        starts = [l for l in LOG.read_text(encoding="utf-8").splitlines() if l.endswith(" STARTED")]
    except OSError:
        return None
    return dt.datetime.fromisoformat(starts[-1].split()[0].replace("Z", "+00:00")) if starts else None


def check() -> str:
    PROBE.mkdir(parents=True, exist_ok=True)
    with open(PROBE / "ensure.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # the guardian and the watchdog routines never start two runs
        if (PROBE / "PAUSED").exists():  # the user stopped the run: nothing is started until the file is deleted
            return "PAUSED"
        if running():
            return "ALIVE"
        if depleted():
            return "DONE"
        if not (RUN / ".env").exists():
            return "NOENV"
        started = last_start()
        if started and now() - started < dt.timedelta(minutes=10):
            return "CRASHLOOP"
        with open(RUN / "run_all.out", "ab") as out:
            subprocess.Popen(["python3", str(RUNNER)], cwd=RUN, stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT, start_new_session=True)
        note("STARTED")
        return "STARTED"


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--watch":
        until = time.monotonic() + int(sys.argv[2])
        while True:
            word = check()
            (PROBE / "guardian.hb").write_text(f"{now():%Y-%m-%dT%H:%M:%SZ} {word}\n")
            if word != "ALIVE" or time.monotonic() >= until:
                break
            time.sleep(20)
    else:
        word = check()
    if word != "ALIVE":
        note(word)
    print(word)
