"""Collect top-5 holdings of every Korean-listed active equity ETF and rank overlaps.

Usage: python3 build.py            # writes docs/data/latest.json (+ history)
       python3 build.py --limit 10 # quick test on 10 ETFs
"""
import argparse
import collections
import json
import os
import re
import sys
import traceback

from scraper import sources, flows, leaders, market, backtest
import backfill
from scraper.net import fetch, fetch_json, now_kst
from scraper.normalize import Normalizer, is_stock, name_key, ISIN, KR_ISIN

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(ROOT, "docs", "data")
TOP_N = 5

# Naver ETF tab codes: 3 = 국내 파생(레버리지/인버스), 4 = 해외 주식, 5 = 원자재, 6 = 채권
EXCLUDE_TABS = {3, 4, 5, 6}
# Overseas-equity and covered-call ETFs are out of scope (domestic stocks only).
EXCLUDE_FOREIGN = re.compile(
    r"(커버드콜|미국|글로벌|해외|차이나|중국|홍콩|일본|인도|베트남|대만|아시아|유럽|신흥국|선진국|"
    r"나스닥|S&P|다우|월간목표헤지|버퍼|테슬라|팔란티어|샤오미|엔비디아|애플|exChina|합성)", re.I)
# Broad market-index based active ETFs (KODEX 200액티브, TIME 코스피액티브, ...): not stock picks.
EXCLUDE_INDEX = re.compile(r"\s(코스피200|코스피|KOSPI|200|코스닥150|KRX300|토탈월드스탁)\s?액티브$", re.I)
MIN_KR_SHARE = 0.5
# Index-hugging filter: overlap (sum of min weights) with the KOSPI200 portfolio.
# An ETF whose overlap is at or above this % mostly mirrors the large-cap index and is excluded.
# (KOSDAQ150 overlap is computed for reference only: KOSDAQ active ETFs stay in by request.)
MAX_INDEX_OVERLAP = 40.0
FLOW_DAYS = 31  # manager buying is tracked over the last month (calendar days)
MIN_TOP5_FOR_MCAP = 2  # market-cap ranking only for stocks in the top 5 of at least this many ETFs
INDEX_REFS = {"코스피200": "102110", "코스닥150": "232080"}  # TIGER 200 / TIGER 코스닥150 holdings  # drop ETFs whose stock holdings are mostly non-Korean
EXCLUDE_NAME = re.compile(
    r"(채권|국고|국채|회사채|금융채|통안|전단채|크레딧|하이일드|금리|머니마켓|MMF|CD|KOFR|SOFR|"
    r"은행채|여전채|만기|\d{2}-\d{2}|단기|레버리지|인버스|2X|3X|자산배분|멀티에셋|TDF|TRF|TIF|채혼|금액티브|은액티브|국제금|금현물|원유)")


def active_etf_list():
    txt = fetch("https://finance.naver.com/api/sise/etfItemList.nhn?etfType=0", encoding="euc-kr")
    items = json.loads(txt)["result"]["etfItemList"]
    out = []
    for x in items:
        nm = x["itemname"]
        if "액티브" not in nm or x.get("etfTabCode") in EXCLUDE_TABS or EXCLUDE_NAME.search(nm) \
                or EXCLUDE_FOREIGN.search(nm) or EXCLUDE_INDEX.search(nm):
            continue
        out.append({"ticker": x["itemcode"], "name": nm, "brand": nm.split()[0],
                    "aum": x.get("marketSum") or 0})  # 억원
    out.sort(key=lambda e: -e["aum"])
    return out


def collect(etf):
    src = sources.source_for(etf["name"])
    err = None
    if src is not None:
        try:
            r = src.get(etf["ticker"])
            if r["holdings"]:
                r["source"] = type(src).__name__
                return r
            err = "운용사 파일 비어있음"
        except Exception as e:
            err = str(e)[:160]
    try:
        r = sources.NAVER.get(etf["ticker"])
        r["source"] = "Naver"
        r["note"] = ("운용사 수집 실패: " + err) if err else "운용사 직접 수집 미지원"
        return r
    except Exception as e:
        return {"source": None, "file_date": None, "holdings": [], "note": "수집 실패: %s / %s" % (err, e)}


_mcap_cache = {}


def market_cap(code):
    """Market cap in 억원 from Naver ('882조 7,921억' -> 8827921)."""
    if code in _mcap_cache:
        return _mcap_cache[code]
    val = None
    try:
        d = fetch_json("https://m.stock.naver.com/api/stock/%s/integration" % code,
                       headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"}, gap=0.3)
        for x in d.get("totalInfos") or []:
            if x.get("code") == "marketValue":
                txt = x["value"].replace(",", "")
                jo = re.search(r"(\d+)조", txt)
                eok = re.search(r"(\d+)억", txt)
                val = (int(jo.group(1)) * 10000 if jo else 0) + (int(eok.group(1)) if eok else 0) or None
    except Exception as ex:
        print("market cap failed", code, ex, file=sys.stderr)
    _mcap_cache[code] = val
    return val


def benchmark(ticker):
    try:
        d = sources.NAVER_JSON(ticker)
        return d.get("etfBaseIndex")
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--from-cache", action="store_true", help="reuse .cache/raw.json (no scraping)")
    args = ap.parse_args()
    cache_path = os.path.join(ROOT, ".cache", "raw.json")

    if args.from_cache:
        with open(cache_path, encoding="utf-8") as f:
            etfs, refs = json.load(f)
    else:
        etfs = active_etf_list()
        if args.limit:
            etfs = etfs[:args.limit]
        print("active equity ETFs:", len(etfs), file=sys.stderr)
        for i, e in enumerate(etfs, 1):
            r = collect(e)
            e.update(source=r.get("source"), file_date=r.get("file_date"), note=r.get("note"))
            e["_all"] = r["holdings"]
            e["bench"] = benchmark(e["ticker"])
            print("[%d/%d] %s %s %s %s n=%d" % (i, len(etfs), e["ticker"], e["name"], e["source"],
                                                e["file_date"], len(r["holdings"])), file=sys.stderr)
        refs = {}
        for nm, tk in INDEX_REFS.items():
            try:
                refs[nm] = sources.Tiger().get(tk)["holdings"]
            except Exception as ex:
                print("index ref failed", nm, ex, file=sys.stderr)
        if not refs.get("코스피200"):
            # Without the KOSPI200 portfolio the index-hugging filter cannot run:
            # publish nothing rather than an unfiltered ranking.
            sys.exit("ABORT: KOSPI200 reference holdings unavailable; keeping previous data")
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump([etfs, refs], f, ensure_ascii=False)

    # ---- identifier normalisation
    norm = Normalizer()
    isins = [h["id"].upper() for e in etfs for h in e["_all"][:15]
             if h.get("id") and ISIN.match(h["id"].upper()) and not KR_ISIN.match(h["id"].upper())]
    try:
        norm.resolve_isins(isins)
        norm.save()
    except Exception:
        traceback.print_exc()

    alias = {}  # name-key -> ticker-key, learned from rows that carry both
    for e in etfs:
        for h in e["_all"]:
            h["key"] = norm.key(h)
            if not h["key"].startswith("N:"):
                alias.setdefault(name_key(h["name"]), h["key"])
    display = collections.defaultdict(collections.Counter)
    for e in etfs:
        for h in e["_all"]:
            if h["key"].startswith("N:") and h["key"] in alias:
                h["key"] = alias[h["key"]]
            display[h["key"]][h["name"]] += 1

    def disp(k):
        names = display[k]
        kr = [n for n in names if re.search(r"[가-힣]", n)]
        if kr:
            return max(kr, key=lambda n: names[n])
        mixed = [n for n in names if re.search(r"[a-z]", n)]  # "Microsoft Corp" over "MICROSOFT"
        pool = mixed or list(names)
        return max(pool, key=lambda n: names[n])

    # ---- top-5 stocks per ETF
    kept = []
    for e in etfs:
        stocks = [h for h in e["_all"] if is_stock(h)]
        tot = sum(h["w"] for h in stocks)
        kr = sum(h["w"] for h in stocks if h["key"].startswith("KR:"))
        if tot and kr / tot < MIN_KR_SHARE:
            print("drop (mostly foreign):", e["name"], file=sys.stderr)
            continue
        kept.append(e)
    etfs[:] = kept

    # ---- index-hugging filter
    ref_w = {}
    for nm, rows in refs.items():
        w = collections.defaultdict(float)
        for h in rows:
            if is_stock(h):
                w[norm.key(h)] += h["w"]
        ref_w[nm] = w
    excluded = []
    kept = []
    for e in etfs:
        stocks = [h for h in e["_all"] if is_stock(h) and h["key"].startswith("KR:")]
        tot = sum(h["w"] for h in stocks)
        full = e["source"] != "Naver"  # Naver gives only the top 10: no rescaling, overlap is a lower bound
        scale = (100.0 / tot) if (full and tot) else 1.0
        ew = collections.defaultdict(float)
        for h in stocks:
            ew[h["key"]] += h["w"] * scale
        e["overlap"] = {nm: round(sum(min(v, w.get(k, 0.0)) for k, v in ew.items()), 1)
                        for nm, w in ref_w.items()}
        if e["overlap"].get("코스피200", 0) >= MAX_INDEX_OVERLAP:
            excluded.append(e)
        else:
            kept.append(e)
    etfs[:] = kept
    print("index-hugging excluded:", len(excluded), file=sys.stderr)
    for e in etfs:
        top = []
        seen = set()
        for h in e["_all"]:
            if not is_stock(h) or h["key"] in seen or not h["key"].startswith("KR:"):
                continue
            seen.add(h["key"])
            top.append({"key": h["key"], "name": disp(h["key"]), "raw": h["name"], "w": round(h["w"], 2)})
            if len(top) == TOP_N:
                break
        e["top"] = top
        if not top and e["_all"] and not e.get("note"):
            e["note"] = "주식 없음 (ETF·파생 위주)"
    # ---- share-count snapshots for buy/sell tracking (one per ETF per file date)
    today_label = now_kst().strftime("%Y%m%d")
    for e in etfs:
        snap = flows.snapshot(e["_all"], lambda h: h["key"], is_stock)
        if snap:
            store = flows.load(e["ticker"])
            store[e["file_date"] or today_label] = snap
            flows.save(e["ticker"], store)

    # ---- estimated money each ETF has in each stock (AUM x weight), from all known holdings
    held = collections.defaultdict(dict)  # key -> {ticker: (name, amount 억원, weight)}
    for e in etfs:
        for h in e["_all"]:
            if is_stock(h) and h["key"].startswith("KR:"):
                name, amt, w = held[h["key"]].get(e["ticker"], (e["name"], 0.0, 0.0))
                held[h["key"]][e["ticker"]] = (name, amt + e["aum"] * h["w"] / 100.0, w + h["w"])
    for e in etfs + excluded:
        e.pop("_all", None)

    # ---- overlap ranking: count of ETFs with the stock in their top 5, tie-break by summed weight
    agg = {}
    for e in etfs:
        for rank, h in enumerate(e["top"], 1):
            a = agg.setdefault(h["key"], {"key": h["key"], "name": h["name"], "count": 0, "wsum": 0.0, "etfs": []})
            a["count"] += 1
            a["wsum"] += h["w"]
            a["etfs"].append({"ticker": e["ticker"], "name": e["name"], "w": h["w"], "rank": rank})
    ranking = sorted(agg.values(), key=lambda a: (-a["count"], -a["wsum"]))
    for a in ranking:
        a["wsum"] = round(a["wsum"], 2)
        a["wavg"] = round(a["wsum"] / a["count"], 2)
        a["etfs"].sort(key=lambda x: -x["w"])

    # ---- market-cap relative: estimated active-ETF money in the stock / its market cap
    for a in ranking:
        h = held.get(a["key"], {})
        a["amount"] = round(sum(v[1] for v in h.values()), 1)        # 억원
        a["holders"] = len(h)
        a["mcap"] = market_cap(a["key"][3:])                        # 억원
        a["own_pct"] = round(a["amount"] / a["mcap"] * 100, 3) if a["mcap"] else None
        a["top_holders"] = sorted(({"name": v[0], "amount": round(v[1], 1), "w": round(v[2], 2)}
                                   for v in h.values()), key=lambda x: -x["amount"])[:8]
    ranking_mcap = sorted((a for a in ranking if a["count"] >= MIN_TOP5_FOR_MCAP and a["own_pct"] is not None),
                          key=lambda a: -a["own_pct"])

    dates = collections.Counter(e["file_date"] for e in etfs if e["file_date"])
    newest = max(dates) if dates else None
    latest_path = os.path.join(OUT_DIR, "latest.json")

    # ---- comparison with the most recent earlier file date
    prev = None
    hist_dir = os.path.join(OUT_DIR, "history")
    if os.path.isdir(hist_dir) and newest:
        older = sorted(f for f in os.listdir(hist_dir) if f.endswith(".json") and f[:8] < newest)
        if older:
            with open(os.path.join(hist_dir, older[-1]), encoding="utf-8") as f:
                prev = json.load(f)
    prev_count = {a["key"]: a["count"] for a in (prev or {}).get("ranking", [])}
    for a in ranking:
        a["prev"] = prev_count.get(a["key"], 0) if prev else None
    out = {
        "generated_at": now_kst().strftime("%Y-%m-%d %H:%M KST"),
        "newest_file_date": newest,
        "prev_file_date": (prev or {}).get("newest_file_date"),
        "etf_count": len(etfs),
        "covered": sum(1 for e in etfs if e["top"]),
        "date_counts": dict(dates),
        "max_index_overlap": MAX_INDEX_OVERLAP,
        "ranking": ranking,
        "ranking_mcap": [a["key"] for a in ranking_mcap],
        "min_top5_for_mcap": MIN_TOP5_FOR_MCAP,
        "etfs": etfs,
        "excluded": sorted(({"ticker": e["ticker"], "name": e["name"], "bench": e.get("bench"),
                             "overlap": e["overlap"], "source": e["source"]} for e in excluded),
                           key=lambda x: -x["overlap"].get("코스피200", 0)),
    }
    if args.limit:
        print(json.dumps(ranking[:5], ensure_ascii=False, indent=1))
        return

    # ---- manager buying over the last month (daily / weekly), by stock and sector
    start = (now_kst().date() - __import__("datetime").timedelta(days=FLOW_DAYS)).strftime("%Y%m%d")
    try:
        backfill.fill(etfs, start, norm)  # fills only missing days (e.g. a site was blocking earlier)
    except Exception:
        traceback.print_exc()
    info = market.universe()
    stocks, sectors, cal, raw = leaders.compute(etfs, start, info, market.closes)
    try:
        bt = backtest.run(cal, raw, market.closes)
        bt["generated_at"] = out["generated_at"]
        with open(os.path.join(OUT_DIR, "backtest.json"), "w", encoding="utf-8") as f:
            json.dump(bt, f, ensure_ascii=False, separators=(",", ":"))
    except Exception:
        traceback.print_exc()
    stocks = [x for x in stocks if max(abs(v) for v in x["net"].values()) >= 0.1]
    stocks.sort(key=lambda x: -(x["pct"]["1w"] or 0))
    with open(os.path.join(OUT_DIR, "flows.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_at": out["generated_at"], "start": cal[0] if cal else None,
                   "calendar": cal, "stocks": stocks, "sectors": sectors,
                   "etf_files": {e["ticker"]: sorted(k for k in flows.load(e["ticker"]) if k >= start)[-1:]
                                 for e in etfs}},
                  f, ensure_ascii=False, separators=(",", ":"))
    print("flows: %d stocks, %d sectors, %d days" % (len(stocks), len(sectors), len(cal)), file=sys.stderr)
    os.makedirs(os.path.join(OUT_DIR, "history"), exist_ok=True)
    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    if newest:
        with open(os.path.join(OUT_DIR, "history", newest + ".json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote", latest_path, "newest file date", newest, file=sys.stderr)


if __name__ == "__main__":
    main()
