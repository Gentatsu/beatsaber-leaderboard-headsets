#!/usr/bin/env python3
"""sim.py histories as BeatLeader-shaped attempts with known effects, for prep.py SIM=. `sim_attempts.py OUT.jsonl.gz`."""

import gzip
import json
import sys

import numpy as np
import sim

WEEK = 7 * 86400
T0 = 1_600_000_000
# (from hmd, to hmd, players, accuracy effect pp, pass/fail log-odds effect)
PAIRS = [(256, 512, 160, 0.5, 0.3), (512, 256, 60, -0.5, -0.3), (64, 512, 40, 0.0, 0.0)]


def main(path, seed=7):
    rng = np.random.default_rng(seed)
    pid = 0
    with gzip.open(path, "wt") as f:
        for a_hmd, b_hmd, n, delta, lor in PAIRS:
            player, t, rel, cum, stars, mapid, acc = sim.simulate(
                rng, n, delta, sim.STREAK_SLOPE
            )
            for p in range(n):
                m = player == p
                tp, post, cp, sp, ap, mp = (
                    t[m],
                    rel[m] >= 0,
                    cum[m],
                    stars[m],
                    acc[m],
                    mapid[m],
                )
                u = rng.normal(0, 0.5)
                logit = (
                    1.7 + u + 0.1 * np.log1p(cp) - 0.4 * (sp - sp.mean()) + lor * post
                )
                clear = rng.random(len(tp)) < 1 / (1 + np.exp(-logit))
                kind = rng.random(
                    len(tp)
                )  # noise rows that prep.py must exclude or route correctly
                hmd = np.where(post, b_hmd, a_hmd)
                hmd[kind < 0.01] = 0
                blip = np.flatnonzero(~post)[
                    50:60
                ]  # a 10-attempt borrowed-headset blip pre-switch
                hmd[blip] = 1
                att = []
                for i in range(len(tp)):
                    end = 1 if clear[i] else 2
                    if 0.01 <= kind[i] < 0.06:
                        end = 5  # practice
                    elif 0.06 <= kind[i] < 0.16:
                        end = 3 if kind[i] < 0.11 else 4
                    att.append(
                        dict(
                            id=pid * 10**6 + i,
                            t=int(T0 + tp[i] * WEEK),
                            hmd=int(hmd[i]),
                            end=end,
                            acc=float(ap[i]) / 100 if end == 1 else 0.5,
                            mode="Standard",
                            mods="NF" if 0.16 <= kind[i] < 0.19 else "",
                            stars=float(sp[i]),
                            accr=float(sp[i] + rng.normal(0, 0.5)),
                            passr=float(sp[i]),
                            techr=float(sp[i]),
                            dur=120,
                            time=float(rng.uniform(0, 120)) if end in (3, 4) else 120,
                            plat="steam",
                            lb=f"m{p}_{mp[i]}",
                        )
                    )
                f.write(json.dumps({"pid": f"sim{pid}", "attempts": att}) + "\n")
                pid += 1


if __name__ == "__main__":
    main(sys.argv[1])
