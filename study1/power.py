#!/usr/bin/env python3
"""PREREG s7 power at SESOI from realised N per pair (counts only): sim.py rescaled. `power.py OUT_DIR [reps]`."""

import csv
import sys
from collections import defaultdict

import numpy as np
import sim

SESOI, WINDOW_WEEKS, SIM_MEAN_RATE = 0.25, 56, 25.0


def main(out, reps=50):
    group = {
        r["pair"]: r["model_group"] for r in csv.DictReader(open(f"{out}/pairs.csv"))
    }
    players, clears = defaultdict(int), defaultdict(int)
    for r in csv.DictReader(open(f"{out}/pairs.csv")):
        players[group[r["pair"]]] += int(r["primary_switchers"])
    for r in csv.DictReader(open(f"{out}/bin_counts.csv")):
        if r["first"] == "1" and r["endType"] == "1":
            clears[group[r["pair"]]] += int(r["n"])
    rows = []
    for g in sorted(players, key=lambda g: -players[g]):
        if g == "other" or players[g] < 2:
            continue
        rate = (
            clears[g] / players[g] / WINDOW_WEEKS
        )  # eligible clears per player-week in the ±28w window
        rng = np.random.default_rng(20261214)
        res = [
            sim.main_contrast(
                sim.simulate(
                    rng, players[g], SESOI, sim.STREAK_SLOPE, rate / SIM_MEAN_RATE
                )
            )
            for _ in range(reps)
        ]
        est, se, _ = map(np.array, zip(*res))
        rows.append(
            dict(
                group=g,
                players=players[g],
                clears_per_player_week=round(rate, 1),
                reps=reps,
                power_at_sesoi=round(float(np.mean(np.abs(est / se) > 1.96)), 3),
                mean_se=round(float(se.mean()), 4),
            )
        )
        print(
            f"power {g}: n={players[g]} rate={rate:.1f}/wk power={rows[-1]['power_at_sesoi']}",
            flush=True,
        )
    with open(f"{out}/tables/power.csv", "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]) if rows else ["group"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 50)
