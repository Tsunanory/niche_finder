#!/bin/sh
# Installs the Numbers mirror for the current user: copies the script to Application Support (a launchd job cannot
# read ~/Desktop without a privacy grant), writes the plist with the real home path and (re)loads the job.
# The Sheet is the one named by the line SHEETS_ID= in the .env of the project folder.
# Safe to run again: it replaces the copy and reloads the job.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
LABEL=com.niche-finder.numbers-mirror
APP="$HOME/Library/Application Support/niche-numbers"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

ID=$(sed -n 's/^ *SHEETS_ID *= *//p' "$HERE/../.env" 2>/dev/null | tail -n 1 | tr -d " \"'\r")
case "$ID" in
  "" | *[!A-Za-z0-9_-]*) echo "Впишите в .env проекта строку SHEETS_ID=...: часть адреса таблицы между /d/ и /edit" >&2; exit 1 ;;
esac

mkdir -p "$APP" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
sed "s|PASTE_THE_SPREADSHEET_ID|$ID|" "$HERE/numbers_mirror.py" > "$APP/numbers_mirror.py"
sed "s|__HOME__|$HOME|g" "$HERE/$LABEL.plist" > "$PLIST"
plutil -lint "$PLIST"

# The job may not write ~/Desktop (macOS privacy), so the Numbers file lives in $APP and the Desktop gets a link to it.
# A plain file there (an older install) is moved into $APP first, so the link points at something from the start.
NAME="Niche finder — аномалии.numbers"
if [ -e "$HOME/Desktop/$NAME" ] && [ ! -L "$HOME/Desktop/$NAME" ]; then
  rm -rf "$APP/$NAME"
  mv "$HOME/Desktop/$NAME" "$APP/$NAME"
fi
ln -sfn "$APP/$NAME" "$HOME/Desktop/$NAME"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true  # not loaded yet is fine
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Готово: $LABEL работает, первый цикл уже идёт. Лог: ~/Library/Logs/niche-numbers.log"
