#!/bin/zsh
# Wed 12/02 09:05 (launchd com.activeetf.finalize): fix the two daily update times
# from the Mon-Tue measurement, publish them, then remove this one-off job.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
echo "=== $(date '+%Y-%m-%d %H:%M') finalize"
git pull -q --rebase
/usr/bin/python3 scripts/finalize_schedule.py || exit 1
git add docs/data/schedule.json
git commit -q -m "schedule: fixed daily update times from Mon-Tue measurement" && git push -q && echo pushed
rm -f ~/Library/LaunchAgents/com.activeetf.finalize.plist
launchctl bootout gui/$(id -u)/com.activeetf.finalize
