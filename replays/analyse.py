#!/usr/bin/env python3
"""Within-player after-before tracking-noise differences. `analyse.py manifest.csv noise.csv`."""

import sys

import numpy as np
import pandas as pd

m = pd.read_csv(sys.argv[1]).merge(pd.read_csv(sys.argv[2]), on="score")
m = m[
    m.side.eq("before") & m.hmd_str.str.contains(r"Quest.?2")
    | m.side.eq("after") & m.hmd_str.str.contains(r"Quest.?3(?!S)")
]  # replay header must agree with the score's hmd side
m["link"] = m.hmd_str.str.contains("Link").astype(float)
per = (
    m.drop(columns=["hmd_str"])
    .groupby(["q", "side"])
    .mean(numeric_only=True)
    .unstack("side")
)
per = per[per[("n", "before")].notna() & per[("n", "after")].notna()]
cnt = m.groupby(["q", "side"]).size().unstack()
print(
    f"players with both sides: {len(per)}; replays/side median {cnt.median().to_dict()}; total {len(m)}"
)
rng = np.random.default_rng(1)


def summ(d):
    d = d.dropna().to_numpy()
    b = np.median(rng.choice(d, (5000, len(d))), axis=1)
    return f"median {np.median(d):+.3f} [{np.percentile(b, 2.5):+.3f}, {np.percentile(b, 97.5):+.3f}] (n={len(d)})"


print("\nrecording rate (Hz, per-player mean):")
for c in ("rec_hz", "fps_med", "link"):
    print(
        f"  {c}: before median {per[(c, 'before')].median():.1f}, after median {per[(c, 'after')].median():.1f};"
        f" diff {summ(per[(c, 'after')] - per[(c, 'before')])}"
    )
same = (per[("rec_hz", "after")] / per[("rec_hz", "before")] - 1).abs() < 0.05
print(f"  players whose recording rate changed <5%: {same.sum()}")
print("  hmd strings:", m.groupby("side").hmd_str.value_counts().to_dict())

cols = [
    c for c in per.columns.levels[0] if c.split("_")[0] in ("b10", "b5", "g60", "g60still", "still", "naive")
]
print(
    "\nafter - before, mm (median of per-player diffs, bootstrap 95% CI); ratio = median after/before"
)
for c in cols:
    d = per[(c, "after")] - per[(c, "before")]
    r = (per[(c, "after")] / per[(c, "before")]).median()
    print(
        f"  {c:14s} before {per[(c, 'before')].median():6.3f}  {summ(d)}  ratio {r:.2f}"
        f"  | same-rate: {summ(d[same]) if same.sum() > 2 else '-'}"
    )
