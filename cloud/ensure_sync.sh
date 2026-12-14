#!/bin/sh
# Keeps the Sheet sync (finder.py --sync) alive on the cloud VM and prints its state in one line:
#   SYNC=OK ... (exit 0), SYNC=STARTING ... (exit 0, the first check has not finished), SYNC=ALARM ... (exit 2).
# It never touches the finder run: the sync reads a copy of the run's database and writes only the Google Sheet.
# The sync runs from its own checkout of origin/v2-table against the run's data folder (FINDER_HOME), so the
# run's code version does not matter. Called by the cloud routines (daily run and the two watchdogs).
ROOT=$(cd "$(dirname "$0")/../.." && pwd)  # the folder that holds the checkouts (/home/user on the cloud)
REPO=$ROOT/niche_finder
SYNC=$ROOT/niche_finder_sync
RUN=$ROOT/niche_finder_run
started=""
since=""  # when this call started the sync: the line waits for a check after it, not the state of the stopped one

if [ ! -f "$SYNC/finder.py" ]; then  # a fresh VM: make the sync's checkout
  git -C "$REPO" fetch -q origin v2-table &&
    git -C "$REPO" worktree add -f --detach "$SYNC" origin/v2-table >/dev/null 2>&1 ||
    { echo "SYNC=ALARM нет кода синхронизации в $SYNC (git worktree не создан)"; exit 2; }
fi
[ -f "$RUN/.env" ] || { echo "SYNC=ALARM нет $RUN/.env: синхронизации нечем писать в таблицу"; exit 2; }

if ! pgrep -f "finder.py --sync" >/dev/null; then
  git -C "$SYNC" fetch -q origin v2-table 2>/dev/null && git -C "$SYNC" checkout -q --detach origin/v2-table 2>/dev/null
  since=$(date +%s)
  (cd "$SYNC" && TZ="${TZ:-Asia/Ho_Chi_Minh}" FINDER_HOME="$RUN" FINDER_SYNC_UPDATE=1 nohup python3 finder.py --sync >/dev/null 2>&1 &)
  sleep 5
  pgrep -f "finder.py --sync" >/dev/null ||
    { echo "SYNC=ALARM синхронизация не запускается: последние строки $RUN/sync.log: $(tail -n 2 "$RUN/sync.log" 2>/dev/null | tr '\n' ' ' | cut -c1-200)"; exit 2; }
  started=" (перезапущена)"
fi

python3 - "$RUN/sync/state.json" "$started" "$since" 120 <<'EOF'
import json, os, sys, time
path, since, wait = sys.argv[1], float(sys.argv[3] or 0), float(sys.argv[4])
fresh = lambda: os.path.exists(path) and os.path.getmtime(path) >= since
deadline = time.time() + (wait if since else 0)  # no restart: say at once what there is
while not fresh() and time.time() < deadline:  # a sync started just now: wait for its first check (a few seconds to minutes)
    time.sleep(3)
if not fresh():
    print("SYNC=STARTING первая проверка ещё не прошла" + sys.argv[2])
    sys.exit(0)
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        s = json.load(f)
except FileNotFoundError:
    print("SYNC=STARTING первая проверка ещё не прошла" + sys.argv[2])
    sys.exit(0)
print("SYNC=%s %s; каналов в базе %s, в таблице %s, на вкладках «Аномалии» %s%s" % (
    s.get("state"), s.get("message", ""), s.get("channels_in_db"), s.get("channels_in_sheet", "?"),
    s.get("channels_in_tabs"), sys.argv[2]))
sys.exit(0 if s.get("state") in ("OK", "STARTING") else 2)  # STARTING: a first cycle that could not read yet
EOF
