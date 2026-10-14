#!/bin/sh
# Installs the Numbers mirror for the current user: copies the script to Application Support (a launchd job cannot
# read ~/Desktop without a privacy grant), writes the plist with the real home path and (re)loads the job.
# Safe to run again: it replaces the copy and reloads the job.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
LABEL=com.niche-finder.numbers-mirror
APP="$HOME/Library/Application Support/niche-numbers"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

mkdir -p "$APP" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cp "$HERE/numbers_mirror.py" "$APP/numbers_mirror.py"
sed "s|__HOME__|$HOME|g" "$HERE/$LABEL.plist" > "$PLIST"
plutil -lint "$PLIST"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true  # not loaded yet is fine
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Готово: $LABEL работает, первый цикл уже идёт. Лог: ~/Library/Logs/niche-numbers.log"
