#!/usr/bin/env python3
"""Switchers needed for 80% power (paper table "Switchers needed"). `python3 samplesize.py` (run from this folder).

Per-player SD = Study 2's primary SE x sqrt(N). Detect: widened 95% CI excludes 0 when the effect equals the SESOI.
Rule out: widened 90% CI inside +-SESOI when the effect is 0. Bias allowance shrinks the margin by 0.1 pp.
"""

import json
import math
h1 = json.load(open("../study2/results/results.json"))["H1"]
SD = round(h1["se"], 4) * math.sqrt(h1["n"])  # SE 0.7978 pp, N 40
Z95, Z80, Z90, Z90P = 1.96, 0.8416, 1.645, 1.2816  # two-sided 5%, power 80%; one-sided 5%, power 80% for both TOST sides


def n_needed(margin, za, zb):
    return math.ceil(((za + zb) * SD / margin) ** 2)


if __name__ == "__main__":
    print(f"per-player SD {SD:.2f} pp")
    print("SESOI  detect(0.1)  rule-out(0.1)  detect(0)  rule-out(0)")
    for d in (1, 0.5, 0.25):
        row = [n_needed(d - b, *zz) for b in (0.1, 0) for zz in ((Z95, Z80), (Z90, Z90P))]
        print(f"{d:<6}", *(f"{n:>10,}" for n in row))
