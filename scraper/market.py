"""Sector (Naver industry), market cap and price history for Korean stocks."""
import json
import os
import re

from .net import fetch, fetch_json, now_kst

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache", "market.json")
MOBILE = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"}


def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except ValueError:
        return None


def universe():
    """{code: {"name", "sector", "sector_no", "mcap" (억원)}} for every listed stock, cached per day."""
    today = now_kst().strftime("%Y%m%d")
    try:
        with open(CACHE, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("date") == today and c.get("stocks"):
            return c["stocks"]
    except (OSError, ValueError):
        pass
    out = {}
    groups = fetch_json("https://m.stock.naver.com/api/stocks/industry?page=1&pageSize=100",
                        headers=MOBILE, gap=0.3).get("groups") or []
    for g in groups:
        page = 1
        while True:
            d = fetch_json("https://m.stock.naver.com/api/stocks/industry/%s?page=%d&pageSize=100"
                           % (g["no"], page), headers=MOBILE, gap=0.3)
            rows = d.get("stocks") or []
            for x in rows:
                out[x["itemCode"]] = {"name": x["stockName"], "sector": g["name"], "sector_no": g["no"],
                                      "mcap": _num(x.get("marketValue"))}
            if len(rows) < 100 or page * 100 >= (d.get("totalCount") or 0):
                break
            page += 1
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump({"date": today, "stocks": out}, f, ensure_ascii=False)
    return out


def closes(code, count=60):
    """[(YYYYMMDD, close)] daily, oldest first."""
    txt = fetch("https://fchart.stock.naver.com/sise.nhn?symbol=%s&timeframe=day&count=%d&requestType=0"
                % (code, count), encoding="euc-kr", gap=0.15)
    out = []
    for m in re.finditer(r'data="(\d{8})\|[^|]*\|[^|]*\|[^|]*\|([^|]*)\|', txt):
        v = _num(m.group(2))
        if v:
            out.append((m.group(1), v))
    return out
