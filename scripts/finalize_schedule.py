"""Turn the Mon-Tue publish-time log into one evening and one morning update time.

Runs once on Wed 12/02 09:05 (launchd com.activeetf.finalize). It
  1. reads docs/data/publish_log.csv (only real publish events: rows with a previous date),
  2. evening time = latest evening (15:30-24:00) observation + 15 min, rounded up to 5 min,
     morning time = latest morning (06:00-09:00) observation + 15 min, likewise
     (08:40 if nobody publishes in the morning),
  3. writes docs/data/schedule.json (shown at the top of the site),
  4. points the launchd update job at those two times and stops the measurement jobs.
"""
import csv
import json
import os
import plistlib
import subprocess
import sys
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "docs", "data", "publish_log.csv")
OUT = os.path.join(ROOT, "docs", "data", "schedule.json")
LA = os.path.expanduser("~/Library/LaunchAgents")
BRANDS = ["KODEX", "TIGER", "KoAct", "RISE", "ACE", "SOL", "TIME"]


def round_up(t, minutes=5):
    t = t + timedelta(minutes=15)
    extra = (-t.minute) % minutes
    return (t + timedelta(minutes=extra)).replace(second=0)


def main(dry=False):
    rows = []
    if os.path.exists(LOG):  # no log (Mac was off all week): keep the default times
        with open(LOG) as f:
            rows = [r for r in csv.DictReader(f) if r["previous"].strip()]
    evening, morning = {}, {}
    for r in rows:
        t = datetime.strptime(r["observed_kst"], "%Y-%m-%d %H:%M")
        hm = t.hour * 100 + t.minute
        bucket = evening if hm >= 1530 else morning if hm >= 600 else None  # "morning" = next day until the close
        if bucket is None:
            continue
        # time of day only; keep the latest across days
        tod = t.replace(year=2000, month=1, day=1)
        bucket[r["brand"]] = max(bucket.get(r["brand"], tod), tod)

    ev = round_up(max(evening.values())).strftime("%H:%M") if evening else "19:30"
    if ev > "23:55":
        ev = "23:55"
    mo = round_up(max(morning.values())).strftime("%H:%M") if morning else "08:40"
    if mo > "15:00":
        mo = "15:00"
    unseen = [b for b in BRANDS if b not in evening and b not in morning]
    all_ready = mo if morning else ev
    sched = {
        "status": "fixed",
        "decided_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "evening": ev,
        "morning": mo,
        "evening_brands": sorted(evening, key=BRANDS.index),
        "morning_brands": sorted(morning, key=BRANDS.index),
        "evening_seen": {b: t.strftime("%H:%M") for b, t in evening.items()},
        "morning_seen": {b: t.strftime("%H:%M") for b, t in morning.items()},
        "unseen": unseen,
        "all_ready": all_ready,
        "all_ready_when": "morning" if morning else "evening",
    }
    print(json.dumps(sched, ensure_ascii=False, indent=1))
    if dry:
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sched, f, ensure_ascii=False, indent=1)

    # point the update job at the two fixed times (weekdays)
    p = os.path.join(LA, "com.activeetf.update.plist")
    d = plistlib.load(open(p, "rb"))
    times = [(int(ev[:2]), int(ev[3:])), (int(mo[:2]), int(mo[3:]))]
    d["StartCalendarInterval"] = [{"Weekday": w, "Hour": h, "Minute": m} for w in range(1, 6) for h, m in times]
    plistlib.dump(d, open(p, "wb"))
    uid = str(os.getuid())
    subprocess.call(["launchctl", "bootout", "gui/%s/com.activeetf.update" % uid])
    subprocess.call(["launchctl", "bootstrap", "gui/" + uid, p])
    # measurement is over
    for job in ("monitor",):  # the finalize job removes itself in finalize.sh, after pushing
        subprocess.call(["launchctl", "bootout", "gui/%s/com.activeetf.%s" % (uid, job)])
        try:
            os.remove(os.path.join(LA, "com.activeetf.%s.plist" % job))
        except OSError:
            pass


if __name__ == "__main__":
    main(dry="--dry-run" in sys.argv)
