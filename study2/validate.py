#!/usr/bin/env python3
"""Study 1's 82 real switchers cut to best-only (over their whole log), for validate.R; plus a fixed-effect jackknife.

`validate.py clears.npz STUDY1_OUT DEST`. Practice in the best-only file is the number of bests so far, as ScoreSaber shows.
"""

import csv
import gzip
import os
import shutil
import sys

import bias
import numpy as np


def subset(r, players):
    m = np.isin(r["g"], players)
    out = {c: v[m] if isinstance(v, np.ndarray) else v for c, v in r.items()}
    out["g"] = np.unique(out["g"], return_inverse=True)[1]
    return {**out, "G": len(players)}


def main(path, study1, dest):
    d = bias.load(path)
    r = {c: d[c] for c in ("t", "map", "stars", "accr", "acc", "n")}
    r.update(g=d["player"], G=len(d["len"]), rel=d["t"] - d["sw"][d["player"]])
    for label, who in (
        ("Q2>Q3", d["kind"] == "Q2>Q3"),
        ("all pairs", ~np.isnan(d["sw"])),
    ):
        ids = np.flatnonzero(who & ~np.isnan(d["sw"]))
        full = subset(r, ids)
        best = bias.best_only(full)
        a, b = bias.fit(full), bias.fit(best)
        diff = []
        for p in range(len(ids)):
            keep = np.delete(np.arange(len(ids)), p)
            diff.append(
                bias.fit(subset(best, keep))[0] - bias.fit(subset(full, keep))[0]
            )
        n = len(diff)
        se = np.sqrt((n - 1) / n * np.sum((np.array(diff) - np.mean(diff)) ** 2))
        print(
            f"FE {label}: all {a[0]:+.3f} (SE {a[1]:.3f}, {a[2]} rows, {a[3]} players) | "
            f"best-only {b[0]:+.3f} (SE {b[1]:.3f}, {b[2]} rows, {b[3]} players) | difference {b[0] - a[0]:+.3f} (jackknife SE {se:.3f})"
        )
    best = bias.best_only(subset(r, np.flatnonzero(~np.isnan(d["sw"]))))
    nth = {
        (int(t), round(a, 3)): n for t, a, n in zip(best["t"], best["acc"], best["n"])
    }
    os.makedirs(f"{dest}/tables", exist_ok=True)
    for f in ("pairs.csv", "events.csv", "prep_meta.json"):
        shutil.copy(f"{study1}/{f}", dest)
    kept = total = 0
    with (
        gzip.open(f"{study1}/analysis.csv.gz", "rt") as i,
        gzip.open(f"{dest}/analysis.csv.gz", "wt", newline="") as o,
    ):
        rd = csv.DictReader(i)
        w = csv.DictWriter(o, rd.fieldnames)
        w.writeheader()
        for row in rd:
            if row["first"] != "1" or row["end"] != "1" or not row["acc"]:
                continue
            total += 1
            n = nth.get((int(row["t"]), round(float(row["acc"]), 3)))
            if n is not None:
                w.writerow({**row, "lpr": round(np.log1p(n), 5)})
                kept += 1
    print(f"best-only rows kept in the window: {kept} of {total} clears")


if __name__ == "__main__":
    main(*sys.argv[1:])
