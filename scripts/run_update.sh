#!/bin/zsh
# Daily collection on this Mac (Korean IP: every manager site is reachable).
# Invoked by launchd (com.activeetf.update) on weekdays at 19:30; logs to logs/update.log
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') update start"
git pull -q --rebase || echo "git pull failed"
if /usr/bin/python3 build.py; then
  git add docs/data
  if ! git diff --cached --quiet; then
    git commit -q -m "data: $(date '+%Y-%m-%d %H:%M') KST (Mac)"
    git push -q && echo "pushed" || echo "git push failed"
  else
    echo "no change"
  fi
else
  echo "build failed; previous data kept"
fi
echo "=== $(date '+%Y-%m-%d %H:%M:%S') update end"
