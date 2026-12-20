#!/usr/bin/env python3
"""How sure is the real-data placebo bias? Each pool player once, random fake date; player-level jackknife of the mean.

`pool.py clears.npz DATES` averages theta over DATES date draws, so date noise shrinks and player noise is what is left.
Also writes lmm/pool/{all,best}.R.csv for lmm.R, one file per date draw.
"""

import os
import sys

import bias
import lmm_data
import numpy as np


def main(path, dates):
    d = bias.load(path)
    bias.switch_candidates(d)
    N = len(d["pool"])
    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lmm", "pool")
    os.makedirs(dest, exist_ok=True)
    folds = np.random.default_rng(3).permutation(N) % 20
    full = {k: [] for k in ("all", "best")}
    jack = {k: np.zeros((20, dates)) for k in full}
    for j in range(dates):
        f = bias.draw(np.random.default_rng(100 + j), d, {}, N, "real", 0, who=d["pool"])
        b = bias.best_only(f)
        for name, x, side in (("all", f, 100), ("best", b, 20)):
            full[name].append(bias.fit(x, side=side)[0])
            for q in range(20):
                jack[name][q, j] = bias.fit(x, mask=folds[x["g"]] != q, side=side)[0]
            t = lmm_data.table(x, side)
            np.savetxt(
                f"{dest}/{name}.{j}.csv",
                t,
                fmt="%.5g",
                delimiter=",",
                header="pid,k,month,acc,stars,accr,lpr,mapdiff",
                comments="",
            )
    for name in full:
        m = jack[name].mean(1)
        se = np.sqrt(19 / 20 * np.sum((m - m.mean()) ** 2))
        print(
            f"FE {name}: placebo bias {np.mean(full[name]):+.3f}, SE over players {se:.3f}"
        )
    m = (jack["best"] - jack["all"]).mean(1)
    se = np.sqrt(19 / 20 * np.sum((m - m.mean()) ** 2))
    print(
        f"FE best minus all: {np.mean(full['best']) - np.mean(full['all']):+.3f}, SE over players {se:.3f}"
    )


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]))
