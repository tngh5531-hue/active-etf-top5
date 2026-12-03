#!/bin/zsh
# Every 5 min (launchd com.activeetf.requests): the site's "update now" button opens a GitHub
# issue titled "update" on this repo. If the repo owner opened one, run the update and close it.
# Issues from anyone else are ignored (the repo is public).
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
OWNER=tngh5531-hue
nums=$(gh issue list --state open --author "$OWNER" --search "update in:title" --json number --jq '.[].number' 2>/dev/null)
[ -n "$nums" ] || exit 0
echo "--- $(date '+%Y-%m-%d %H:%M') update requested: $nums"
for n in ${(f)nums}; do gh issue comment "$n" --body "업데이트를 시작했습니다 ($(date '+%H:%M')). 2~3분 뒤 사이트를 새로고침하세요." >/dev/null; done
zsh scripts/run_update.sh button
zsh scripts/run_supply.sh button
result=$(tail -4 logs/update.log | grep -E "pushed|no change|failed" | tail -1)
for n in ${(f)nums}; do
  gh issue close "$n" --comment "완료 ($(date '+%H:%M')): ${result:-done}" >/dev/null
done
