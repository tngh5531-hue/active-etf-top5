#!/bin/zsh
# Every 5 min (launchd com.activeetf.requests): the site's update buttons open a GitHub issue on
# this repo. Title "update" = ETF data (ETF page), "update-supply" = foreign flows (수급 page).
# Only issues opened by the repo owner count (the repo is public).
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
OWNER=tngh5531-hue
rows=$(gh issue list --state open --author "$OWNER" --search "update in:title" --json number,title \
       --jq '.[] | "\(.number) \(.title)"' 2>/dev/null)
[ -n "$rows" ] || exit 0
etf=(); sup=()
for r in ${(f)rows}; do
  n=${r%% *}; t=${r#* }
  case "$t" in
    update-supply) sup+=$n ;;
    update) etf+=$n ;;
  esac
done
run() {  # $1 = script, $2.. = issue numbers
  local script=$1; shift
  [ $# -gt 0 ] || return
  echo "--- $(date '+%Y-%m-%d %H:%M') $script requested: $*"
  for n in "$@"; do gh issue comment "$n" --body "업데이트를 시작했습니다 ($(date '+%H:%M')). 1~3분 뒤 사이트를 새로고침하세요." >/dev/null; done
  zsh scripts/$script button
  local result=$(tail -4 logs/update.log | grep -E "pushed|no change|failed" | tail -1)
  for n in "$@"; do gh issue close "$n" --comment "완료 ($(date '+%H:%M')): ${result:-done}" >/dev/null; done
}
run run_update.sh $etf
run run_supply.sh $sup
