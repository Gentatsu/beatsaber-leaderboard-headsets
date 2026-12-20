#!/usr/bin/env python3
"""Headset census from ScoreSaber score labels. `census.py DB OUT.csv`. Reads `meta` only, never `outcome`.

Per calendar month and headset: scores, and players whose most-used headset that month it was.
"""

import collections
import csv
import sqlite3
import sys
import time

if __name__ == "__main__":
    db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
    plays = collections.Counter()
    by = collections.defaultdict(collections.Counter)  # (pid, month) -> hmd counts
    q = "select pid, t, hmd from meta where hmd != ''"
    for pid, t, hmd in db.execute(q):
        m = time.strftime("%Y-%m", time.gmtime(t))
        plays[m, hmd] += 1
        by[pid, m][hmd] += 1
    main = collections.Counter((m, c.most_common(1)[0][0]) for (p, m), c in by.items())
    with open(sys.argv[2], "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["month", "headset", "scores", "players_main"])
        for m, h in sorted(set(plays) | set(main)):
            w.writerow([m, h, plays[m, h], main[m, h]])
    print("rows", len(plays), "player-months", len(by))
