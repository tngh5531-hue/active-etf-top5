"""Record when each manager publishes a new holdings file.

Checks one representative ETF per manager. Managers label files differently (some by the
next trading day, some by the trade date), so a publish is detected by the file CONTENT
changing (top holdings and weights), not by the label. Each change appends a row to
docs/data/publish_log.csv (observed time KST, brand, file label, previous label, kind).
Run every 15 minutes after the close and early morning (scripts/run_monitor.sh);
scripts/finalize_schedule.py turns the log into fixed daily update times.
`python3 monitor.py --report` summarises observed publish times per manager.
"""
import csv
import hashlib
import json
import os
import sys

from scraper import sources
from scraper.net import now_kst

ROOT = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(ROOT, "docs", "data", "publish_state.json")
LOG = os.path.join(ROOT, "docs", "data", "publish_log.csv")


def probes():
    kodex = sources.Kodex(); kodex.ids = {"445290": "2ETFH5"}
    koact = sources.KoAct(); koact.ids = {"0015B0": "2ETFQ1"}
    rise = sources.Rise(); rise.ids = {"0000Z0": "44I0"}
    sol = sources.Sol(); sol.ids = {"444200": "210940"}
    tm = sources.Time(); tm.ids = {"441800": 12}
    return [
        ("KODEX", lambda: kodex.get("445290")),
        ("KoAct", lambda: koact.get("0015B0")),
        ("TIGER", lambda: sources.Tiger().get("466950")),
        ("ACE", lambda: sources.Ace().get("457480")),
        ("RISE", lambda: rise.get("0000Z0")),
        ("SOL", lambda: sol.get("444200")),
        ("TIME", lambda: tm.get("441800")),
    ]


def signature(rows):
    top = [(r.get("id"), r.get("name"), r.get("w")) for r in rows[:15]]
    return hashlib.sha1(json.dumps(top, ensure_ascii=False).encode()).hexdigest()[:12]


def check():
    """Returns True when a manager posted a new file since the last check."""
    published = False
    state = {}
    if os.path.exists(STATE):
        with open(STATE) as f:
            state = json.load(f)
    new_log = not os.path.exists(LOG)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    ts = now_kst().strftime("%Y-%m-%d %H:%M")
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        if new_log:
            w.writerow(["observed_kst", "brand", "file_date", "previous", "kind"])
        for brand, fn in probes():
            try:
                r = fn()
            except Exception as e:
                print(brand, "error", e, file=sys.stderr)
                continue
            if not r["holdings"]:
                continue
            cur = {"date": r["file_date"] or "", "sig": signature(r["holdings"])}
            old = state.get(brand)
            if isinstance(old, str):  # old format: date only
                old = {"date": old, "sig": None}
            if old is None:
                w.writerow([ts, brand, cur["date"], "", "baseline"])
            elif cur["sig"] != old.get("sig") and old.get("sig"):
                kind = "new-label" if cur["date"] != old["date"] else "same-label"
                w.writerow([ts, brand, cur["date"], old["date"], kind])
                print(ts, brand, old["date"], "->", cur["date"], kind)
                published = True
            state[brand] = cur
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
    return published


def report():
    with open(LOG) as f:
        rows = list(csv.DictReader(f))
    by = {}
    for r in rows:
        if not r["previous"]:
            continue  # first observation is not a real publish event
        by.setdefault(r["brand"], []).append(r)
    for brand, rs in sorted(by.items()):
        times = [r["observed_kst"] for r in rs]
        print("%-6s %s" % (brand, ", ".join("%s(file %s)" % (t, r["file_date"]) for t, r in zip(times, rs))))


if __name__ == "__main__":
    if "--report" in sys.argv:
        report()
    else:
        check()
