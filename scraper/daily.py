"""Data for the follow-the-managers page: net buying per stock, per ETF, per trading day,
plus daily closing prices, so the page can recompute any start date in the browser.

Two consecutive holdings files a -> b of an ETF (file date = the trading day the portfolio
applies to) differ by the trades made ON day a. So the net buy measured between them is
booked on trading day a.
"""
import collections

from . import flows

BENCH = {"코스닥150": "229200", "코스피200": "069500"}


def build(etfs, info, closes_fn, since_label, min_abs=0.1):
    net = collections.defaultdict(lambda: collections.defaultdict(float))                     # key -> day -> 억
    by_etf = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(float)))
    weights = collections.defaultdict(dict)  # key -> ticker -> latest weight
    days = set()
    per_day = collections.Counter()  # how many ETFs have a file pair for each trading day
    for e in etfs:
        labels = sorted(k for k in flows.load(e["ticker"]) if k >= since_label)
        per_day.update(labels[:-1])
    full = max(per_day.values()) if per_day else 0
    # a day only some managers have posted yet (e.g. TIGER posts early) would look complete: leave it out
    ready = {d for d, n in per_day.items() if n >= full * 0.5}
    for e in etfs:
        store = flows.load(e["ticker"])
        labels = sorted(k for k in store if k >= since_label)
        if not labels:
            continue
        for k, (q, w) in store[labels[-1]].items():
            weights[k][e["ticker"]] = round(w, 2)
        trunc = e.get("source") in flows.TRUNCATED_SOURCES
        for a, b in zip(labels, labels[1:]):
            if a not in ready:
                continue
            days.add(a)
            for k, (v, _) in flows.net_buys(store[b], store[a], e["aum"], trunc).items():
                net[k][a] += v
                by_etf[k][e["ticker"]][a] += v
    days = sorted(days)
    stocks = []
    for k, series in net.items():
        if max(abs(v) for v in series.values()) < min_abs:
            continue
        code = k[3:]
        meta = info.get(code) or {}
        try:
            px = closes_fn(code, 90)
        except Exception:
            px = []
        stocks.append({
            "code": code, "name": meta.get("name") or code, "sector": meta.get("sector") or "기타",
            "mcap": meta.get("mcap"),
            "net": {d: round(v, 2) for d, v in series.items() if abs(v) >= 0.005},
            "etf": {t: {d: round(v, 2) for d, v in s.items() if abs(v) >= 0.005} for t, s in by_etf[k].items()},
            "w": weights.get(k, {}),
            "px": {d: v for d, v in px if not days or d >= _minus(days[0], 10)},
        })
    bench = {}
    for name, code in BENCH.items():
        try:
            bench[name] = {d: v for d, v in closes_fn(code, 90) if not days or d >= _minus(days[0], 10)}
        except Exception:
            bench[name] = {}
    return {"days": days, "stocks": stocks, "bench": bench,
            "etfs": {e["ticker"]: {"name": e["name"], "aum": e["aum"], "source": e.get("source"),
                                   "files": len(flows.load(e["ticker"]))} for e in etfs}}


def _minus(label, n):
    from datetime import datetime, timedelta
    return (datetime.strptime(label, "%Y%m%d") - timedelta(days=n)).strftime("%Y%m%d")
