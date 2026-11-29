#!/bin/zsh
# Hourly (launchd com.activeetf.recheck): if some ETFs are on the Naver fallback because
# their manager site refused us (e.g. KODEX rate-limit), retry once the site answers again.
# Does nothing while every manager site is being read directly.
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
failed=$(/usr/bin/python3 -c '
import json
d = json.load(open("docs/data/latest.json"))
print(sum(1 for e in d["etfs"] if e.get("source") == "Naver" and "수집 실패" in (e.get("note") or "")))')
[ "$failed" -gt 0 ] || exit 0
code=$(curl -s -o /dev/null -w "%{http_code}" -A "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/124 Safari/537.36" \
  -e "https://www.samsungfund.com/etf/product/list.do" "https://www.samsungfund.com/api/v1/kodex/dateTime.do")
echo "--- $(date '+%Y-%m-%d %H:%M') recheck: $failed ETFs on fallback, KODEX site $code"
[ "$code" = "200" ] && zsh scripts/run_update.sh recheck
