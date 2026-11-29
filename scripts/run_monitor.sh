#!/bin/zsh
# Publish-time measurement: launchd calls this every 15 min; it only works on
# weekdays 15:30-24:00 and 06:00-09:00 KST. Logs to logs/monitor.log
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
dow=$(date +%u); hm=$(date +%H%M)
[ "$dow" -le 5 ] || exit 0
if ! { [ "$hm" -ge 1530 ] || [ "$hm" -lt 0900 -a "$hm" -ge 0600 ]; }; then exit 0; fi
echo "--- $(date '+%Y-%m-%d %H:%M') monitor"
git pull -q --rebase
/usr/bin/python3 monitor.py
git add docs/data/publish_log.csv docs/data/publish_state.json
if ! git diff --cached --quiet; then
  git commit -q -m "publish-log: $(date '+%Y-%m-%d %H:%M') KST (Mac)" && git push -q || echo "push failed"
fi
