#!/usr/bin/env python3
"""bias.py draws as files for lmm.R. `lmm_data.py clears.npz DEST ENGINE SCENARIO DELTA REPS N SEED`"""

import os
import sys

import bias
import numpy as np


def table(d, side):
    k = np.floor(d["rel"] / (4 * bias.W))
    m = np.abs(d["rel"]) < 28 * bias.W
    pre, post = (np.bincount(d["g"][m & s], minlength=d["G"]) for s in (k < 0, k >= 0))
    m &= ((pre >= side) & (post >= side))[d["g"]]
    month = (d["t"] // (30.44 * 86400)).astype(int)
    cols = [
        d["g"],
        k,
        month,
        d["acc"],
        d["stars"],
        d["accr"],
        np.log1p(d["n"]),
        d.get("mapdiff", d["g"] * 0.0),
    ]
    return np.column_stack(cols)[m]


def main(path, dest, engine, scenario, delta, reps, N, seed):
    d = bias.load(path)
    P = bias.params(d)
    bias.switch_candidates(d)
    rng = np.random.default_rng(int(seed))
    os.makedirs(dest, exist_ok=True)
    for r in range(int(reps)):
        f = bias.draw(rng, d, P, int(N), engine, int(scenario))
        level = rng.normal(0, 4, f["G"])[f["g"]] if engine == "sim" else 0
        f["acc"] = f["acc"] + level + float(delta) * (f["rel"] >= 0)
        b = bias.best_only(f)
        c = b["acc"] - bias.group_mean(b["g"], b["acc"])
        mp = np.unique(b["map"], return_inverse=True)[1]
        n, s = np.bincount(mp)[mp], np.bincount(mp, c)[mp]
        b["mapdiff"] = np.where(n > 1, (s - c) / np.maximum(n - 1, 1), 0)
        for name, x, side in (("all", f, 100), ("best", b, 20)):
            np.savetxt(
                f"{dest}/{name}.{r}.csv",
                table(x, side),
                fmt="%.5g",
                delimiter=",",
                header="pid,k,month,acc,stars,accr,lpr,mapdiff",
                comments="",
            )


if __name__ == "__main__":
    main(*sys.argv[1:])
