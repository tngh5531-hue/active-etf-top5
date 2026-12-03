#!/bin/zsh
# Collect holdings, rebuild the ranking and push to GitHub (Pages serves docs/).
# Called by launchd (com.activeetf.update: weekdays 19:30 and 08:40 as a safety net),
# by run_monitor.sh when a manager posts a new file, and by recheck.sh.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
LOCK=.update.lock
if ! mkdir "$LOCK" 2>/dev/null; then
  # stale lock (older than 30 min) from a crashed run is cleared
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +30)" ]; then rmdir "$LOCK"; mkdir "$LOCK"; else echo "update already running"; exit 0; fi
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
{
echo "=== $(date '+%Y-%m-%d %H:%M:%S') update start ($1)"
git pull -q --rebase || echo "git pull failed"
if /usr/bin/python3 build.py 2> logs/build_last.log; then
  tail -2 logs/build_last.log
  git add docs/data
  if ! git diff --cached --quiet; then
    git commit -q -m "data: $(date '+%Y-%m-%d %H:%M') KST (Mac)"
    git push -q && { echo "pushed"; date "+%Y-%m-%d %H:%M" > logs/last_ok_update; } || echo "git push failed"
  else
    echo "no change"; date "+%Y-%m-%d %H:%M" > logs/last_ok_update
  fi
else
  tail -3 logs/build_last.log
  echo "build failed; previous data kept"
fi
echo "=== $(date '+%Y-%m-%d %H:%M:%S') update end"
} >> logs/update.log 2>&1
