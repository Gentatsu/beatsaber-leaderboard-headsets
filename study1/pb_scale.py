#!/usr/bin/env python3
"""PB-arm threshold scaling from counts only: PBs per attempt and per clear, for players in both databases."""

import gzip
import json
import sqlite3
import statistics
import sys

pb = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
sc = sqlite3.connect(f"file:{sys.argv[2]}?mode=ro", uri=True)
pbs = {}
for pid, t in pb.execute("select player_id, timeset from scores"):
    pbs.setdefault(pid, []).append(t)
both = [
    p for (p,) in sc.execute("select distinct player_id from attempts_raw") if p in pbs
]
ra, rc = [], []
for pid in both:
    ts, ends = [], []
    for (body,) in sc.execute(
        "select body from attempts_raw where player_id=?", (pid,)
    ):
        for a in json.loads(gzip.decompress(body)).get("data") or []:
            ts.append(a.get("timepost") or 0)
            ends.append(a.get("endType"))
    lo, hi = min(ts), max(ts)  # overlap window: the attempt log's span
    n_pb = sum(lo <= t <= hi for t in pbs[pid])
    ra.append(n_pb / len(ts))
    rc.append(n_pb / max(1, ends.count(1)))
print(f"players in both: {len(both)}")
print(
    f"PBs per attempt: median {statistics.median(ra):.3f} IQR {statistics.quantiles(ra, n=4)}"
)
print(
    f"PBs per clear:   median {statistics.median(rc):.3f} IQR {statistics.quantiles(rc, n=4)}"
)
