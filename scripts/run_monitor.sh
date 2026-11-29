#!/bin/zsh
# Publish-time measurement, Mon 11/30 15:30 ~ Wed 12/02 09:00 only (launchd com.activeetf.monitor,
# every 15 min). Records when each manager posts a new holdings file; no site rebuild here.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
now=$(date +%Y%m%d%H%M)
[ "$now" -ge 202611301530 ] && [ "$now" -lt 202612020900 ] || exit 0
hm=$(date +%H%M)
if ! { [ "$hm" -ge 1530 ] || [ "$hm" -lt 0900 -a "$hm" -ge 0600 ]; }; then exit 0; fi
echo "--- $(date '+%Y-%m-%d %H:%M') monitor"
git pull -q --rebase
/usr/bin/python3 monitor.py
git add docs/data/publish_log.csv docs/data/publish_state.json
if ! git diff --cached --quiet; then
  git commit -q -m "publish-log: $(date '+%Y-%m-%d %H:%M') KST (Mac)" && git push -q || echo "push failed"
fi
