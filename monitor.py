"""Record when each manager publishes a new holdings file.

Checks one representative ETF per manager; when its file date changes, appends a
row to docs/data/publish_log.csv (observed time KST, brand, new file date).
Run every 15 minutes after the close (scripts/run_monitor.sh); exit code 10 means a
manager posted a new file, and the caller then rebuilds the site.
`python3 monitor.py --report` summarises observed publish times per manager.
"""
import csv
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
        w = csv.writer(f)
        if new_log:
            w.writerow(["observed_kst", "brand", "file_date", "previous"])
        for brand, fn in probes():
            try:
                fdate = fn()["file_date"]
            except Exception as e:
                print(brand, "error", e, file=sys.stderr)
                continue
            if fdate and fdate != state.get(brand):
                w.writerow([ts, brand, fdate, state.get(brand, "")])
                print(ts, brand, state.get(brand), "->", fdate)
                if state.get(brand):
                    published = True
                state[brand] = fdate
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
        sys.exit(10 if check() else 0)  # 10 = new file published -> caller rebuilds
