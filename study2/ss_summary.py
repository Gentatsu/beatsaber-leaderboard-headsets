#!/usr/bin/env python3
"""Summarise ss_counts.jsonl (timestamps and headsets only): when attempt logging starts, and Quest 2 -> 3 yield."""

import collections
import datetime as dt
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
Q2, Q3 = {"Quest 2", "legacy256"}, {"Quest 3", "legacy512"}
R = [json.loads(x) for x in open(f"{HERE}/ss_counts.jsonl")]


def day(s):
    return dt.datetime.fromisoformat(s).timestamp() / 86400


def switch(rows, blip, run_n, side, start=None):
    """Study 1 rules on (time, headset) rows: first Quest 2 -> Quest 3 event, or None. `start` = log start (day)."""
    r = sorted(
        (day(t), h) for t, h in rows if h not in ("legacy0", "legacyNone", "None")
    )
    if start:
        r = [x for x in r if x[0] >= start]
    runs = []
    for t, h in r:
        if runs and runs[-1][0] == h:
            runs[-1][1].append(t)
        else:
            runs.append([h, [t]])
    m = []
    for h, ts in runs:
        if len(ts) < blip:
            continue
        if m and m[-1][0] == h:
            m[-1][1] += ts
        else:
            m.append([h, list(ts)])
    ok = lambda x: len(x[1]) >= run_n and x[1][-1] - x[1][0] >= 28
    for a, b in zip(m, m[1:]):
        if a[0] in Q2 and b[0] in Q3 and ok(a) and ok(b):
            s = b[1][0]
            pre = sum(s - 196 <= t < s for t in a[1])
            post = sum(s <= t < s + 196 for t in b[1])
            if pre >= side and post >= side and r[0][0] <= s - 84:
                return s, pre, post
    return None


if __name__ == "__main__":
    print("players", len(R), "errors", sum(any(r["err"]) for r in R))
    M = collections.defaultdict(lambda: [0, 0, 0, 0])
    for r in R:
        b = collections.Counter(m[:7] for m, _ in r["best"])
        a = collections.Counter(m[:7] for m, _ in r["all"])
        for k in set(a) | set(b):
            M[k][0] += b[k]
            M[k][1] += a[k]
            M[k][2] += a[k] > b[k]
            M[k][3] += 1
    print("month best all players_with_extra players ratio")
    for k in sorted(M):
        b, a, x, n = M[k]
        print(k, b, a, x, n, round(a / max(1, b), 2))
    tot = [len(r["all"]) for r in R]
    print(
        "rows per player: mean",
        np.mean(tot),
        "median",
        np.median(tot),
        "p90",
        np.quantile(tot, 0.9),
        "mean pages",
        np.mean([x // 100 + 1 for x in tot]),
    )
    for name, key, args in (
        ("best-only, PB-scaled thresholds", "best", (2, 23, 54)),
        ("best-only, >= 20 a side", "best", (2, 20, 20)),
        (
            "attempt rows since 2025-06, Study 1 thresholds",
            "all",
            (20, 200, 100, day("2025-06-01")),
        ),
        (
            "attempt rows since 2025-06, >= 50 a side",
            "all",
            (5, 50, 50, day("2025-06-01")),
        ),
        (
            "attempt rows since 2025-06, >= 20 a side",
            "all",
            (2, 20, 20, day("2025-06-01")),
        ),
    ):
        ev = [switch(r[key], *args) for r in R]
        ev = [e for e in ev if e]
        print(f"{name}: {len(ev)} of {len(R)}; pre/post counts {[e[1:] for e in ev]}")
