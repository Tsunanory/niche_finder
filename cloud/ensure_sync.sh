#!/bin/sh
# Keeps the Sheet sync (finder.py --sync) alive on the cloud VM and prints its state in one line:
#   SYNC=OK ... (exit 0), SYNC=STARTING ... (exit 0, the first check has not finished), SYNC=ALARM ... (exit 2).
# It never touches the finder run: the sync reads a copy of the run's database and writes only the Google Sheet.
# The sync runs from its own checkout of origin/v2-table against the run's data folder (FINDER_HOME), so the
# run's code version does not matter. Called by the cloud routines (daily run and the two watchdogs).
REPO=/home/user/niche_finder
SYNC=/home/user/niche_finder_sync
RUN=/home/user/niche_finder_run
started=""

if [ ! -f "$SYNC/finder.py" ]; then  # a fresh VM: make the sync's checkout
  git -C "$REPO" fetch -q origin v2-table &&
    git -C "$REPO" worktree add -f --detach "$SYNC" origin/v2-table >/dev/null 2>&1 ||
    { echo "SYNC=ALARM нет кода синхронизации в $SYNC (git worktree не создан)"; exit 2; }
fi
[ -f "$RUN/.env" ] || { echo "SYNC=ALARM нет $RUN/.env: синхронизации нечем писать в таблицу"; exit 2; }

if ! pgrep -f "finder.py --sync" >/dev/null; then
  git -C "$SYNC" fetch -q origin v2-table 2>/dev/null && git -C "$SYNC" checkout -q --detach origin/v2-table 2>/dev/null
  (cd "$SYNC" && TZ=Asia/Ho_Chi_Minh FINDER_HOME="$RUN" nohup python3 finder.py --sync >/dev/null 2>&1 &)
  sleep 5
  pgrep -f "finder.py --sync" >/dev/null ||
    { echo "SYNC=ALARM синхронизация не запускается: последние строки $RUN/sync.log: $(tail -n 2 "$RUN/sync.log" 2>/dev/null | tr '\n' ' ' | cut -c1-200)"; exit 2; }
  started=" (перезапущена)"
fi

python3 - "$RUN/sync/state.json" "$started" <<'EOF'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as f:
        s = json.load(f)
except FileNotFoundError:
    print("SYNC=STARTING первая проверка ещё не прошла" + sys.argv[2])
    sys.exit(0)
print("SYNC=%s %s; каналов в базе %s, в таблице %s, на вкладках «Аномалии» %s%s" % (
    s.get("state"), s.get("message", ""), s.get("channels_in_db"), s.get("channels_in_sheet", "?"),
    s.get("channels_in_tabs"), sys.argv[2]))
sys.exit(0 if s.get("state") == "OK" else 2)
EOF
