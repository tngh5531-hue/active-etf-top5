"""What active managers bought or sold: share-count changes between holdings files.

Weights move with prices, so buying is measured from the number of shares per creation
unit (CU). For one ETF and one stock:
    net buy (KRW) ~= current holding value x (1 - old shares / new shares)
where current holding value = ETF size (AUM) x weight. A new position counts as fully
bought; a position that disappeared counts as fully sold (only for sources that publish
the whole list). If nearly every holding's share count moved by the same ratio, the
manager changed the CU size: that ratio is divided out.

Snapshots (shares and weight per stock, per file date) are kept per ETF in
docs/data/qty/<ticker>.json. Missing past files are fetched once from the manager's site.
"""
import json
import os
import statistics
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QTY_DIR = os.path.join(ROOT, "docs", "data", "qty")
KEEP_DAYS = 70  # a bit over two months of daily files
TRUNCATED_SOURCES = {"Naver", "Rise"}  # publish only the top 10 / 30 holdings


def _d(label):
    return datetime.strptime(label, "%Y%m%d").date()


def _path(ticker):
    return os.path.join(QTY_DIR, "%s.json" % ticker)


def load(ticker):
    try:
        with open(_path(ticker), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(ticker, store):
    os.makedirs(QTY_DIR, exist_ok=True)
    if store:
        newest = _d(max(store))
        store = {k: v for k, v in store.items() if (newest - _d(k)).days <= KEEP_DAYS}
    with open(_path(ticker), "w", encoding="utf-8") as f:
        json.dump(store, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def snapshot(rows, keyfn, is_stock):
    """{key: [shares per CU, weight %]} for Korean stocks."""
    out = {}
    for h in rows:
        if h.get("q") is None or h.get("w") is None or not is_stock(h):
            continue
        k = keyfn(h)
        if not k.startswith("KR:"):
            continue
        q, w = out.get(k, [0.0, 0.0])
        out[k] = [q + h["q"], w + h["w"]]
    return out


def _weekdays_before(d, n):
    out = []
    while len(out) < n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            out.append(d)
    return out


def find_or_fetch(store, cur_label, kind, fetch):
    """Label of the comparison file ('1d' = previous file, '1w' = about a week earlier).

    Uses stored snapshots; when missing and fetch is given, fetches past files from the
    manager (fetch(day) -> (label, snapshot) or None) and stores them.
    """
    cur = _d(cur_label)
    if kind == "1d":
        older = [k for k in store if k < cur_label]
        best = max(older) if older else None
        if best and (cur - _d(best)).days <= 5:
            return best
        tries = _weekdays_before(cur, 5)
    else:
        target = cur - timedelta(days=7)
        older = [k for k in store if _d(k) <= target]
        best = max(older) if older else None
        if best and (target - _d(best)).days <= 4:
            return best
        tries = [target] + _weekdays_before(target, 4) if target.weekday() < 5 else _weekdays_before(target, 5)
    if fetch is None:
        return best
    for day in tries:
        got = fetch(day)
        if not got:
            continue
        label, snap = got
        if not label or not snap or label >= cur_label:
            continue
        store[label] = snap
        if kind == "1d" or _d(label) <= cur - timedelta(days=5):
            return label
    return best


def net_buys(new, old, aum, truncated):
    """{key: (net buy 억원, share change ratio or None)} between two snapshots of one ETF."""
    ratios = [new[k][0] / old[k][0] for k in new if k in old and old[k][0] > 0 and new[k][0] > 0]
    scale = 1.0
    if len(ratios) >= 5:
        m = statistics.median(ratios)
        near = sum(1 for r in ratios if abs(r / m - 1) < 0.01) / len(ratios)
        if abs(m - 1) > 0.02 and near > 0.6:
            scale = m  # CU size changed, not trades
    out = {}
    for k in set(new) | set(old):
        qn, wn = new.get(k, [0.0, 0.0])
        qo, wo = old.get(k, [0.0, 0.0])
        qo *= scale
        if qn > 0 and qo > 0:
            r = qn / qo - 1
            if abs(r) < 0.002:
                continue
            out[k] = (aum * wn / 100.0 * (1 - qo / qn), r)
        elif truncated:
            continue  # dropped out of / entered a top-N list: not necessarily a trade
        elif qn > 0:
            out[k] = (aum * wn / 100.0, None)          # new position
        elif qo > 0:
            out[k] = (-aum * wo / 100.0, -1.0)          # sold out
    return out
