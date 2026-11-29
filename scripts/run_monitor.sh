#!/bin/zsh
# Every 15 min (launchd com.activeetf.monitor); active on weekdays 15:30-24:00 and 06:00-09:00.
# Records when each manager posts a new holdings file and, when one does, rebuilds the site.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
dow=$(date +%u); hm=$(date +%H%M)
[ "$dow" -le 5 ] || exit 0
if ! { [ "$hm" -ge 1530 ] || [ "$hm" -lt 0900 -a "$hm" -ge 0600 ]; }; then exit 0; fi
echo "--- $(date '+%Y-%m-%d %H:%M') monitor"
git pull -q --rebase
/usr/bin/python3 monitor.py; rc=$?
git add docs/data/publish_log.csv docs/data/publish_state.json
if ! git diff --cached --quiet; then
  git commit -q -m "publish-log: $(date '+%Y-%m-%d %H:%M') KST (Mac)" && git push -q || echo "push failed"
fi
if [ "$rc" = "10" ]; then
  echo "new file published -> rebuilding"
  zsh scripts/run_update.sh monitor
fi
