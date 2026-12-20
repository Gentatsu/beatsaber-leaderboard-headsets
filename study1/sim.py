#!/usr/bin/env python3
"""PREREG.md simulation check: the planned model recovers a known switch effect from full histories, not from PBs.

Estimator is the preregistered fixed-effect analogue (see PREREG.md section 5). Usage: python3 sim.py [reps]
"""

import sys

import numpy as np
from scipy.stats import chi2

WEEKS, SWITCH_FROM, SWITCH_BY = 104, 20, 95
BINS = np.arange(-7, 8)  # -7 = "<= -7", +7 = ">= +7"
MAIN_REF, PRE_REF, POST = (-6, -5, -4, -3), (-3,), (2, 3, 4, 5)
STREAK_BASE, STREAK_SLOPE = 4.6, 1.2


def simulate(rng, n_players, delta, streak, lam_scale=1.0):
    rows = []
    for p in range(n_players):
        a, b, lam = rng.normal(88, 3), rng.uniform(0.5, 1.2), lam_scale * rng.uniform(10, 40)
        form = np.zeros(WEEKS)
        form[0] = rng.normal()
        for w in range(1, WEEKS):
            form[w] = 0.7 * form[w - 1] + rng.normal(0, np.sqrt(1 - 0.49))
        # upgrade-on-streak: ~1%/week base hazard, ~6x higher in a +1.5 sd week; the rest switch at random
        ts = rng.integers(SWITCH_FROM, SWITCH_BY)
        for w in range(SWITCH_FROM, SWITCH_BY):
            if rng.random() < 1 / (1 + np.exp(STREAK_BASE - streak * form[w])):
                ts = w
                break
        per_week = rng.poisson(lam, WEEKS)
        t = np.repeat(np.arange(WEEKS), per_week) + rng.random(per_week.sum())
        t.sort()
        n = len(t)
        cum = np.arange(n)
        skill = a + b * np.log1p(cum)
        stars = np.empty(n)
        mapid = np.empty(n, int)
        pool = []
        for i in range(n):
            if not pool or rng.random() < 0.3:
                pool.append(np.clip(rng.normal((skill[i] - 80) / 2, 1), 1, 13))
                mapid[i] = len(pool) - 1
            else:
                mapid[i] = rng.integers(len(pool))
            stars[i] = pool[mapid[i]]
        post = t >= ts
        acc = skill + form[t.astype(int)] - stars + delta * post + rng.normal(0, 2, n)
        rows.append((np.full(n, p), t, (t - ts), cum, stars, mapid, acc))
    return [np.concatenate(c) for c in zip(*rows)]


def pb_only(player, t, rel, cum, stars, mapid, acc):
    """What /player/{id}/scores shows: one row per (player, map), the best attempt, stamped with its time."""
    order = np.lexsort((-acc, mapid, player))
    key = player[order] * 10**6 + mapid[order]
    keep = order[np.r_[True, key[1:] != key[:-1]]]
    keep = keep[np.lexsort((t[keep], player[keep]))]
    # PB data has no play counts, so practice = number of PBs set so far
    pbcum = np.concatenate([np.arange(c) for c in np.bincount(player[keep])])
    return player[keep], t[keep], rel[keep], pbcum, stars[keep], mapid[keep], acc[keep]


def within(player, x, cols):
    """Residualise each column on [1, x] separately within each player."""
    g = player
    n = np.bincount(g)
    mx = np.bincount(g, x) / n
    xd = x - mx[g]
    sxx = np.bincount(g, xd * xd)
    out = []
    for v in cols:
        mv = np.bincount(g, v) / n
        beta = np.bincount(g, xd * v) / np.where(sxx > 0, sxx, 1)
        out.append(v - mv[g] - beta[g] * xd)
    return np.column_stack(out)


def fit(player, rel, cum, stars, acc, ref):
    b = np.clip(np.floor(rel / 4), -7, 7).astype(int)
    keep_bins = [k for k in BINS if k not in ref]
    D = [(b == k).astype(float) for k in keep_bins]
    R = within(player, np.log1p(cum), [acc, stars, *D])
    y, X = R[:, 0], R[:, 1:]
    XtX_inv = np.linalg.inv(X.T @ X)
    coef = XtX_inv @ X.T @ y
    e = y - X @ coef
    S = np.zeros((player.max() + 1, X.shape[1]))
    np.add.at(S, player, X * e[:, None])
    V = XtX_inv @ (S.T @ S) @ XtX_inv
    idx = {k: i + 1 for i, k in enumerate(keep_bins)}  # +1 skips stars
    return coef, V, idx


def main_contrast(data):
    player, t, rel, cum, stars, mapid, acc = data
    coef, V, idx = fit(player, rel, cum, stars, acc, MAIN_REF)
    c = np.zeros(len(coef))
    c[[idx[k] for k in POST]] = 1 / len(POST)
    est, se = c @ coef, np.sqrt(c @ V @ c)
    coef2, V2, idx2 = fit(player, rel, cum, stars, acc, PRE_REF)
    j = [idx2[k] for k in (-6, -5, -4)]
    wald = coef2[j] @ np.linalg.solve(V2[np.ix_(j, j)], coef2[j])
    return est, se, chi2.sf(wald, 3) < 0.05


def run(reps=10, n_players=200, seed=20261214):
    rng = np.random.default_rng(seed)
    res = {}
    for streak in (0.0, STREAK_SLOPE):
        for delta in (0.0, 0.5):
            for r in range(reps):
                full = simulate(rng, n_players, delta, streak)
                for name, data in (("full history", full), ("PB only", pb_only(*full))):
                    res.setdefault((streak, delta, name), []).append(
                        main_contrast(data)
                    )
    print(
        f"{reps} reps x {n_players} players; accuracy pp; main contrast = bins +2..+5 vs -6..-3"
    )
    print(
        f"{'streak':>6} {'true':>5} {'data':<13} {'bias':>7} {'sd':>6} {'mean se':>8} {'95% cover':>9} {'pretrend rej':>12}"
    )
    bias = {}
    for (streak, delta, name), v in res.items():
        est, se, rej = map(np.array, zip(*v))
        bias[(streak, delta, name)] = est.mean() - delta
        cover = np.mean(np.abs(est - delta) < 1.96 * se)
        print(
            f"{streak:6.1f} {delta:5.2f} {name:<13} {est.mean() - delta:+7.3f} {est.std(ddof=1):6.3f} {se.mean():8.3f} {cover:9.2f} {rej.mean():12.2f}"
        )
    return bias


if __name__ == "__main__":
    bias = run(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
    for (streak, delta, name), b in bias.items():
        if name == "full history":
            assert abs(b) < 0.1, (
                f"full history should recover the effect within 0.1 pp (got {b:+.3f})"
            )
        else:
            assert b < -0.05, f"PB-only should be biased down (got {b:+.3f})"
