#!/usr/bin/env python3
"""Study 2 power: Study 1's realised fixed-effect SE on its 41 switchers (validate.py), scaled by 1/sqrt(N).

0.87 pp = all attempts (best-only gave 0.83). 1.00 pp = best-only resampling of 310 players (0.37 pp at N = 300).
The test is bias-aware: an effect counts only if |estimate| > 0.1 + 1.96 SE, with 0.1 pp the worst realistic bias.
"""

from statistics import NormalDist

Z = NormalDist()
BIAS = 0.1


def detect(d, se, bias=BIAS):
    c = bias + 1.96 * se
    return Z.cdf((d - c) / se) + Z.cdf((-d - c) / se)


def equiv(bound, se, bias=BIAS):
    """Chance of showing |effect| < bound when it is 0, with the bound tightened by the bias allowance."""
    return max(0.0, 2 * Z.cdf((bound - bias) / se - 1.645) - 1)


assert (
    abs(detect(1.0, 0.486 * (41 / 76) ** 0.5, 0) - 0.80) < 0.02
)  # OSF-FOLLOWUP.md's 76 for 1 pp

if __name__ == "__main__":
    for se41 in (0.87, 1.00):
        print(f"\nSE {se41} pp at 41 switchers\n")
        print(
            "| N | SE | 80% MDE | 0.25 pp | 0.5 pp | 0.75 pp | 1 pp | equivalence ±0.75 | equivalence ±1 |"
        )
        print("|---|---|---|---|---|---|---|---|---|")
        for n in (100, 200, 300, 400, 500, 600, 800, 1000, 1500, 2000, 3000, 5000):
            se = se41 * (41 / n) ** 0.5
            p = [detect(d, se) for d in (0.25, 0.5, 0.75, 1)] + [
                equiv(b, se) for b in (0.75, 1)
            ]
            print(
                f"| {n:,} | {se:.2f} | {BIAS + 2.8 * se:.2f} | "
                + " | ".join(f"{100 * x:.0f}%" for x in p)
                + " |"
            )
