"""Fetch each ETF's daily holdings files for a past period and store share-count snapshots.

Usage: python3 backfill.py 20261030          # from that date to today
Only ETFs read directly from a manager site (Naver has no history). Already stored dates
are skipped, so it can be re-run safely.
"""
import json
import os
import sys
from datetime import datetime, timedelta

from scraper import sources, flows
from scraper.net import now_kst
from scraper.normalize import Normalizer, is_stock

ROOT = os.path.dirname(os.path.abspath(__file__))


def main(start):
    with open(os.path.join(ROOT, "docs", "data", "latest.json"), encoding="utf-8") as f:
        etfs = json.load(f)["etfs"]
    fill(etfs, start)


def fill(etfs, start, norm=None):
    norm = norm or Normalizer()
    day0 = datetime.strptime(start, "%Y%m%d").date()
    today = now_kst().date()
    days = [day0 + timedelta(days=i) for i in range((today - day0).days + 1)]  # never future dates
    days = [d for d in days if d.weekday() < 5]
    for n, e in enumerate(etfs, 1):
        src = sources.source_for(e["name"])
        if src is None:
            continue
        store = flows.load(e["ticker"])
        got = 0
        for d in days:
            if d.strftime("%Y%m%d") in store:
                continue
            r = None
            try:
                r = src.get(e["ticker"], d)
            except Exception as ex:
                print("  ", e["ticker"], d, "error", str(ex)[:80], file=sys.stderr)
            if (not r or not r.get("holdings")) and src is not sources.FUNETF:
                try:  # manager site failed or blocked: the same KRX file from FunETF
                    r = sources.FUNETF.get(e["ticker"], d)
                except Exception as ex:
                    print("  ", e["ticker"], d, "funetf error", str(ex)[:80], file=sys.stderr)
                    continue
            label = r.get("file_date")
            if not label or not r["holdings"] or label in store:
                continue
            snap = flows.snapshot(r["holdings"], norm.key, is_stock)
            if snap:
                store[label] = snap
                got += 1
        flows.save(e["ticker"], store)
        print("[%d/%d] %s %s +%d files (now %d)" % (n, len(etfs), e["ticker"], e["name"], got, len(store)),
              file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "20261030")
