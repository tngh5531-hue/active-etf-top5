#!/bin/zsh
# Every 4 hours (launchd com.activeetf.recheck). Retries sites that were blocking us:
#  - ETFs shown via the Naver fallback because their manager site refused us (KODEX), or
#  - ETFs whose month of share-count history is missing (KoAct backfill was blocked).
# When the site answers normally again, runs a full update (which fills only missing days).
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
cd "$(dirname "$0")/.." || exit 1
UA="Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/124 Safari/537.36"
need=$(/usr/bin/python3 -c '
import json, os
d = json.load(open("docs/data/latest.json"))
fallback = any(e.get("source") == "Naver" and "수집 실패" in (e.get("note") or "") for e in d["etfs"])
def files(t):
    try: return len(json.load(open("docs/data/qty/%s.json" % t)))
    except Exception: return 0
koact = any(files(e["ticker"]) < 5 for e in d["etfs"] if e["brand"] == "KoAct")
print(("kodex " if fallback else "") + ("koact" if koact else ""))')
[ -n "$need" ] || exit 0
ok=1
if [[ "$need" == *kodex* ]]; then
  c=$(curl -s -o /dev/null -w "%{http_code}" -A "$UA" "https://www.samsungfund.com/api/v1/kodex/dateTime.do"); [ "$c" = "200" ] || ok=0
fi
if [[ "$need" == *koact* ]]; then
  c=$(curl -s -o /dev/null -w "%{http_code}" -A "$UA" "https://www.samsungactive.co.kr/api/v1/product/etf-pdf/2ETFQ1.do?gijunYMD=$(date +%Y%m%d)"); [ "$c" = "200" ] || ok=0
fi
echo "--- $(date '+%Y-%m-%d %H:%M') recheck: needs [$need], sites ok=$ok"
[ "$ok" = "1" ] && zsh scripts/run_update.sh recheck
