"""Which stocks active managers kept buying: daily / weekly / since-start net buys per stock.

For every ETF, consecutive holdings files (snapshots in docs/data/qty) are compared with
flows.net_buys; the result is booked on the newer file's date. File date D is the portfolio
that applies on trading day D, i.e. it reflects trades made up to the previous trading day.
"""
import collections

from . import flows

WEEK = 5  # trading days


def compute(etfs, start_label, info, price_fn):
    """etfs: kept ETFs (ticker, name, aum, source). info: market.universe().

    Returns (stocks, sectors, calendar, raw) where raw = (daily, per_etf, info) for backtest.
    """
    daily = collections.defaultdict(lambda: collections.defaultdict(float))       # key -> label -> net
    per_etf = collections.defaultdict(lambda: collections.defaultdict(dict))      # key -> ticker -> label -> net
    first_last = collections.defaultdict(dict)  # key -> ticker -> (first q, last q, last w, first label, last label)
    calendar = set()
    for e in etfs:
        store = flows.load(e["ticker"])
        labels = sorted(k for k in store if k >= start_label)
        if len(labels) < 2:
            continue
        calendar.update(labels[1:])
        trunc = e.get("source") in flows.TRUNCATED_SOURCES
        for a, b in zip(labels, labels[1:]):
            for k, (net, _) in flows.net_buys(store[b], store[a], e["aum"], trunc).items():
                daily[k][b] += net
                per_etf[k][e["ticker"]][b] = net
        first, last = store[labels[0]], store[labels[-1]]
        for k in set(first) | set(last):
            q0, w0 = first.get(k, [0.0, 0.0])
            q1, w1 = last.get(k, [0.0, 0.0])
            first_last[k][e["ticker"]] = (q0, q1, w0, w1)
    cal = sorted(calendar)
    if not cal:
        return [], [], [], None
    windows = {"1d": set(cal[-1:]), "1w": set(cal[-WEEK:]), "1m": set(cal)}
    names = {e["ticker"]: e["name"] for e in etfs}

    stocks = []
    for k, series in daily.items():
        code = k[3:]
        meta = info.get(code) or {}
        mcap = meta.get("mcap")
        row = {"key": k, "code": code, "name": meta.get("name") or code, "sector": meta.get("sector") or "기타",
               "mcap": mcap, "net": {}, "pct": {}, "buyers": {}, "sellers": {}}
        for w, labs in windows.items():
            net = sum(v for lab, v in series.items() if lab in labs)
            by_etf = {t: sum(v for lab, v in d.items() if lab in labs) for t, d in per_etf[k].items()}
            row["net"][w] = round(net, 2)
            row["pct"][w] = round(net / mcap * 100, 4) if mcap else None
            row["buyers"][w] = sum(1 for v in by_etf.values() if v > 0.01)
            row["sellers"][w] = sum(1 for v in by_etf.values() if v < -0.01)
        row["days_bought"] = sum(1 for lab in cal if series.get(lab, 0) > 0.01)
        row["days_sold"] = sum(1 for lab in cal if series.get(lab, 0) < -0.01)
        row["series"] = [[lab, round(series.get(lab, 0.0), 2)] for lab in cal]
        det = []
        for t, d in per_etf[k].items():
            q0, q1, w0, w1 = first_last[k].get(t, (0, 0, 0, 0))
            det.append({"ticker": t, "name": names.get(t, t),
                        "net_1w": round(sum(v for lab, v in d.items() if lab in windows["1w"]), 2),
                        "net_1m": round(sum(d.values()), 2),
                        "w0": round(w0, 2), "w1": round(w1, 2),
                        "q_chg": round((q1 / q0 - 1) * 100, 1) if q0 else None})
        row["etfs"] = sorted(det, key=lambda x: -x["net_1m"])
        stocks.append(row)

    # price change over the same period for stocks managers actually moved
    start_day = cal[0]
    movers = [s for s in stocks if abs(s["net"]["1m"]) >= 1]
    for s in movers:
        try:
            px = price_fn(s["code"])
        except Exception:
            px = []
        base = [v for d, v in px if d < start_day]
        if base and px:
            s["ret_1m"] = round((px[-1][1] / base[-1] - 1) * 100, 1)
            wk = [v for d, v in px if d < cal[-WEEK]] if len(cal) >= WEEK else []
            s["ret_1w"] = round((px[-1][1] / wk[-1] - 1) * 100, 1) if wk else None

    sec = collections.defaultdict(lambda: {"net": collections.Counter(), "mcap": 0.0, "stocks": 0,
                                           "bought": collections.Counter(), "ret_w": 0.0, "ret_cap": 0.0})
    for s in stocks:
        g = sec[s["sector"]]
        g["stocks"] += 1
        g["mcap"] += s["mcap"] or 0
        for w in windows:
            g["net"][w] += s["net"][w]
            if s["net"][w] > 0.01:
                g["bought"][w] += 1
        if s.get("ret_1m") is not None and s["mcap"]:
            g["ret_w"] += s["ret_1m"] * s["mcap"]
            g["ret_cap"] += s["mcap"]
    sectors = [{"sector": name, "stocks": g["stocks"],
                "net": {w: round(g["net"][w], 1) for w in windows},
                "bought": {w: g["bought"][w] for w in windows},
                "ret_1m": round(g["ret_w"] / g["ret_cap"], 1) if g["ret_cap"] else None}
               for name, g in sec.items()]
    sectors.sort(key=lambda x: -x["net"]["1w"])
    return stocks, sectors, cal, (daily, per_etf, info)
