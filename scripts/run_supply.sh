#!/bin/zsh
# Foreign investors' spot/futures/options flows -> docs/data/supply.json, pushed to GitHub.
# launchd com.activeetf.supply: weekdays 16:00 (after the close) and 18:30
# (re-read so the day's final numbers replace preliminary ones). Shares the update lock.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
LOCK=.update.lock
for i in {1..40}; do mkdir "$LOCK" 2>/dev/null && break; sleep 15; done
[ -d "$LOCK" ] || exit 0
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
{
echo "=== $(date '+%Y-%m-%d %H:%M:%S') supply start ($1)"
git pull -q --rebase || echo "git pull failed"
if /usr/bin/python3 -m scraper.supply 2> logs/supply_last.log; then
  tail -1 logs/supply_last.log
  git add docs/data/supply.json
  if ! git diff --cached --quiet; then
    git commit -q -m "supply: $(date '+%Y-%m-%d %H:%M') KST (Mac)"
    git push -q && { echo "pushed"; date "+%Y-%m-%d %H:%M" > logs/last_ok_supply; } || echo "git push failed"
  else
    echo "no change"; date "+%Y-%m-%d %H:%M" > logs/last_ok_supply
  fi
else
  tail -3 logs/supply_last.log
  echo "supply failed; previous data kept"
fi
echo "=== $(date '+%Y-%m-%d %H:%M:%S') supply end"
} >> logs/update.log 2>&1
