"""Foreign investors' daily net buying: spot (KOSPI/KOSDAQ), KOSPI200 futures, stock futures,
KOSPI200 call/put options. Written to docs/data/supply.json; the page cumulates from any start date.

Spot and KOSPI closes: Daum finance (no login). Futures/options: KRX 정보데이터시스템 with the
user's account (Keychain). Each run re-reads the last weeks so same-day preliminary numbers are
replaced by the final ones.

    python3 -m scraper.supply            # update (re-read last 20 days)
    python3 -m scraper.supply 20260102   # rebuild from that date
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta

from . import krx
from .net import now_kst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "data", "supply.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
START = "20260102"

# KRX product code, call/put, unit (AMT = 거래대금, stored in 억원; matches the usual 외국인 선물 누적 charts)
DERIV = {
    "fut_index": ("KR___FUK2I", "ALL", "AMT"),   # 코스피200 선물
    "fut_stock": ("KR___FUEQU", "ALL", "AMT"),   # 주식 선물
    "call": ("KR___OPK2I", "C", "AMT"),          # 코스피200 옵션 CALL
    "put": ("KR___OPK2I", "P", "AMT"),           # 코스피200 옵션 PUT
    "wk_call": ("KR___OPWKI", "C", "AMT"),       # 코스피200 위클리옵션(목요일 만기) CALL
    "wk_put": ("KR___OPWKI", "P", "AMT"),        # 코스피200 위클리옵션(목요일 만기) PUT
}


def _num(s):
    return float(str(s).replace(",", "") or 0)


def daum(market, since):
    """{YYYYMMDD: (close, foreign net 억원)} back to `since`."""
    out = {}
    page = 1
    while True:
        req = urllib.request.Request(
            "https://finance.daum.net/api/market_index/days?page=%d&perPage=100&market=%s&pagination=true"
            % (page, market),
            headers={"User-Agent": UA, "Referer": "https://finance.daum.net/domestic/investors"})
        d = json.load(urllib.request.urlopen(req, timeout=30))
        rows = d.get("data") or []
        for x in rows:
            day = x["date"][:10].replace("-", "")
            if day >= since:
                out[day] = (x["tradePrice"], round(x["foreignStraightPurchasePrice"] / 1e8, 1))
        if not rows or rows[-1]["date"][:10].replace("-", "") < since or page >= d.get("totalPages", 1):
            return out
        page += 1


def krx_series(s, code, opt, unit, since, until):
    """{YYYYMMDD: foreign net} (계약, or 억원 for AMT), fetched in 3-month chunks."""
    out = {}
    a = datetime.strptime(since, "%Y%m%d")
    end = datetime.strptime(until, "%Y%m%d")
    while a <= end:
        b = min(a + timedelta(days=60), end)
        for attempt in range(3):
            try:
                rows = s.data("dbms/MDC/STAT/standard/MDCSTAT13102", inqTpCd="2", prtType=unit, prtCheck="SUN",
                              isuCd=code, prodId=code, isuOpt=opt, aggBasTpCd="", strtDd=a.strftime("%Y%m%d"),
                              endDd=b.strftime("%Y%m%d"), share="1", money="1").get("output") or []
                break
            except OSError:  # KRX is sometimes slow: wait and retry
                if attempt == 2:
                    raise
                time.sleep(10)
        for x in rows:
            v = _num(x["A12"])
            out[x["TRD_DD"].replace("/", "")] = round(v / 1e8, 2) if unit == "AMT" else int(v)
        a = b + timedelta(days=1)
    return out


def main(rebuild_from=None):
    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    today = now_kst().strftime("%Y%m%d")
    since = rebuild_from or (START if not data else (now_kst() - timedelta(days=20)).strftime("%Y%m%d"))
    if rebuild_from:
        data = {}
    series = data.setdefault("series", {})

    kospi, kosdaq = daum("KOSPI", since), daum("KOSDAQ", since)
    for key, src, idx in (("kospi", kospi, 0), ("spot_kospi", kospi, 1), ("spot_kosdaq", kosdaq, 1)):
        series.setdefault(key, {}).update({d: v[idx] for d, v in src.items()})

    s = krx.Session()
    for key, (code, opt, unit) in DERIV.items():
        # a series added later has no history yet: read it from the start once
        series.setdefault(key, {}).update(krx_series(s, code, opt, unit, since if series.get(key) else START, today))

    for key in series:
        series[key] = dict(sorted((d, v) for d, v in series[key].items() if d >= START))
    data["updated"] = now_kst().strftime("%Y-%m-%d %H:%M")
    data["last_day"] = max(series["fut_index"]) if series.get("fut_index") else None
    data["units"] = {"kospi": "pt", "spot_kospi": "억원", "spot_kosdaq": "억원", "fut_index": "억원",
                     "fut_stock": "억원", "call": "억원", "put": "억원",
                     "wk_call": "억원", "wk_put": "억원"}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("supply: %s days, last %s" % (len(series.get("kospi", {})), data["last_day"]), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
