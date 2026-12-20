#!/usr/bin/env python3
"""Bias and coverage table from bias.<engine>.<scenario>.<seed>.csv files. `summarise.py FILE...`"""

import collections
import csv
import sys

import numpy as np

NAME = {
    "sim0": "simulated, random switch date",
    "sim1": "simulated, switch on a streak",
    "sim2": "simulated, streak, 3x longer overwriting",
    "sim4": "simulated, streak, 30% of plays repeated later",
    "sim3": "simulated, streak, re-grinding old maps",
    "real0": "real accuracy, fake switch date",
}
for path in sys.argv[1:]:
    R = collections.defaultdict(dict)
    for r in csv.DictReader(open(path)):
        R[r["design"], float(r["delta"])][int(r["rep"])] = [
            float(r[c]) for c in ("est", "se", "rows", "players")
        ]
    key = path.split("/")[-1].split(".")
    reps = len(R["0 all attempts (benchmark)", 0.0])
    print(
        f"\n### {NAME[key[1] + key[2]]} ({reps} reps x {r['N']} players)\n\n"
        "| design | true | bias | ± MC | bias vs all attempts | ± MC | mean SE | sd | 95% cover |\n|---|---|---|---|---|---|---|---|---|"
    )
    for (design, delta), v in sorted(R.items()):
        a = np.array([v[i] for i in sorted(v)])
        b = np.array([R["0 all attempts (benchmark)", delta][i] for i in sorted(v)])
        e = a[:, 0] - delta
        d = a[:, 0] - b[:, 0]
        ok = np.isfinite(e)
        n = ok.sum()
        if n < 3:
            continue
        mc = lambda x: np.std(x[ok], ddof=1) / np.sqrt(n)
        print(
            f"| {design} | {delta:g} | {np.mean(e[ok]):+.3f} | {mc(e):.3f} | {np.mean(d[ok]):+.3f} | {mc(d):.3f} | "
            f"{np.mean(a[ok, 1]):.3f} | {np.std(e[ok], ddof=1):.3f} | {np.mean(np.abs(e[ok]) < 1.96 * a[ok, 1]):.2f} |"
        )
