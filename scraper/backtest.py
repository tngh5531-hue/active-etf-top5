"""Did the stocks managers were buying keep going up afterwards?

For every past file date D in the tracked month, take the stocks with the largest manager
net buying relative to market cap (bought by at least MIN_BUYERS ETFs) and measure their
price change from the close of D to the close 1 and 5 trading days later. File date D is
public by D's close at the latest, so buying at D's close is a conservative entry.
Benchmarks: KODEX 200 (KOSPI200) and KODEX 코스닥150 over the same days.

Two signals:  "1w" = net buying over the 5 files up to D;  "1d" = net buying in file D.
"""
import collections

TOP = 5
MIN_BUYERS = 2
HORIZONS = (1, 5)
BENCH = {"코스피200": "069500", "코스닥150": "229200"}


def run(cal, raw, closes_fn):
    if not raw or len(cal) < 2:
        return {"signals": [], "summary": {}}
    daily, per_etf, info = raw
    px_cache = {}

    def px(code):
        if code not in px_cache:
            try:
                px_cache[code] = dict(closes_fn(code, 90))
            except Exception:
                px_cache[code] = {}
        return px_cache[code]

    def fwd(code, day, h):
        p = px(code)
        days = sorted(p)
        if day not in p:
            prior = [d for d in days if d <= day]
            if not prior:
                return None
            day = prior[-1]
        i = days.index(day)
        if i + h >= len(days):
            return None
        return round((p[days[i + h]] / p[day] - 1) * 100, 2)

    signals = []
    for kind, width in (("1w", 5), ("1d", 1)):
        for i in range(width - 1, len(cal)):
            labs = set(cal[i - width + 1:i + 1])
            cands = []
            for k, series in daily.items():
                net = sum(v for lab, v in series.items() if lab in labs)
                if net <= 0.01:
                    continue
                buyers = sum(1 for d in per_etf[k].values()
                             if sum(v for lab, v in d.items() if lab in labs) > 0.01)
                meta = info.get(k[3:]) or {}
                if buyers < MIN_BUYERS or not meta.get("mcap"):
                    continue
                cands.append((net / meta["mcap"] * 100, k, net, buyers, meta))
            cands.sort(reverse=True)
            day = cal[i]
            picks = []
            for pct, k, net, buyers, meta in cands[:TOP]:
                picks.append({"code": k[3:], "name": meta.get("name"), "sector": meta.get("sector"),
                              "net": round(net, 1), "pct": round(pct, 3), "buyers": buyers,
                              "ret": {str(h): fwd(k[3:], day, h) for h in HORIZONS}})
            bench = {b: {str(h): fwd(c, day, h) for h in HORIZONS} for b, c in BENCH.items()}
            signals.append({"kind": kind, "date": day, "picks": picks, "bench": bench})

    summary = {}
    for kind in ("1w", "1d"):
        s = {}
        for h in map(str, HORIZONS):
            rows = [(sig, p) for sig in signals if sig["kind"] == kind for p in sig["picks"]
                    if p["ret"][h] is not None]
            if not rows:
                continue
            avg = sum(p["ret"][h] for _, p in rows) / len(rows)
            b200 = [sig["bench"]["코스피200"][h] for sig, _ in rows if sig["bench"]["코스피200"][h] is not None]
            bkq = [sig["bench"]["코스닥150"][h] for sig, _ in rows if sig["bench"]["코스닥150"][h] is not None]
            win = sum(1 for sig, p in rows if sig["bench"]["코스피200"][h] is not None
                      and p["ret"][h] > sig["bench"]["코스피200"][h])
            up = sum(1 for _, p in rows if p["ret"][h] > 0)
            dates = sorted({sig["date"] for sig, _ in rows})
            s[h] = {"n_picks": len(rows), "n_dates": len(dates), "from": dates[0], "to": dates[-1],
                    "avg": round(avg, 2),
                    "bench_kospi200": round(sum(b200) / len(b200), 2) if b200 else None,
                    "bench_kosdaq150": round(sum(bkq) / len(bkq), 2) if bkq else None,
                    "beat_kospi200_pct": round(win / len(rows) * 100) if rows else None,
                    "up_pct": round(up / len(rows) * 100)}
        summary[kind] = s
    signals.sort(key=lambda x: (x["date"], x["kind"]), reverse=True)
    return {"signals": signals, "summary": summary, "top": TOP, "min_buyers": MIN_BUYERS}
