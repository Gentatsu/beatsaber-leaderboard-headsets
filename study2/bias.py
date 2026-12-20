#!/usr/bin/env python3
"""Bias of the switch effect when only the best score per map survives. Every history is cut to best-only, then windowed.

`sim`: accuracy simulated on Study 1's real schedules, with switching on a hot streak. `real`: real accuracy, fake switch date.
`bias.py clears.npz params` | `bias.py clears.npz sim|real REPS N SEED [streak]` (appends to bias.csv) | `bias.py selftest`
"""

import csv
import os
import sys

import numpy as np

W = 7 * 86400
REF, POST = (-6, -5, -4, -3), (2, 3, 4, 5)
BINS = [k for k in range(-7, 8) if k not in REF]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bias.csv")


def load(path):
    z = np.load(path)
    d = {k: z[k] for k in z.files}
    d["t"] = d["t"].astype(float)
    d["n"] = d["n"].astype(float)
    _, d["start"], d["len"] = np.unique(
        d["player"], return_index=True, return_counts=True
    )
    return d


def group_mean(g, v):
    return (np.bincount(g, v) / np.maximum(np.bincount(g), 1))[g]


def plays_before(player, mp):
    """How many times this player had already cleared this map (rows in time order within player)."""
    key = player.astype(np.int64) * 10**7 + mp
    o = np.argsort(key, kind="stable")
    k = key[o]
    idx = np.arange(len(k))
    first = np.r_[True, k[1:] != k[:-1]]
    out = np.empty(len(k))
    out[o] = idx - np.maximum.accumulate(np.where(first, idx, 0))
    return out


def params(d):
    """Variance components and slopes of the real clears; map and week spread come from repeat plays."""
    p, acc = d["player"], d["acc"]
    fam = np.log1p(plays_before(p, d["map"]))
    lp = np.log1p(d["n"])
    X = within(p, lp, [acc, d["stars"], d["accr"], fam])
    b = np.linalg.lstsq(X[:, 1:], X[:, 0], rcond=None)[0]
    r = X[:, 0] - X[:, 1:] @ b
    g = np.bincount(p)
    y = acc - np.column_stack([d["stars"], d["accr"], fam]) @ b
    xd, yd = lp - group_mean(p, lp), y - group_mean(p, y)
    slope = np.bincount(p, xd * yd) / np.maximum(np.bincount(p, xd * xd), 1e-9)
    slope = slope[g > 500]
    key = np.unique(p.astype(np.int64) * 10**7 + d["map"], return_inverse=True)[1]
    c = np.bincount(key)
    m = np.bincount(key, r) / c
    s2_in = np.sum((r - m[key]) ** 2) / np.sum(c - 1)
    var_map = np.average((m**2 - s2_in / c)[c > 1], weights=c[c > 1])
    rep = c[key] > 1
    wk, wi = np.unique(
        p[rep].astype(np.int64) * 10**5 + (d["t"][rep] // W).astype(np.int64),
        return_inverse=True,
    )
    n = np.bincount(wi)
    mw = np.bincount(wi, (r - m[key])[rep]) / n
    var_wk = max(np.average(mw**2 - s2_in / n, weights=n), 1e-6)
    nxt = np.flatnonzero(np.diff(wk) == 1)
    nxt = nxt[(n[nxt] >= 5) & (n[nxt + 1] >= 5)]
    return dict(
        b_stars=b[0],
        b_accr=b[1],
        b_fam=b[2],
        slope_med=np.median(slope),
        slope_sd=np.subtract(*np.percentile(slope, [75, 25])) / 1.35,
        sd_map=np.sqrt(var_map),
        sd_week=np.sqrt(var_wk),
        rho_week=np.clip(np.mean(mw[nxt] * mw[nxt + 1]) / var_wk, 0, 0.95),
        sd_resid=np.sqrt(max(s2_in - var_wk, 0.1)),
        clears_per_best=len(p) / len(c),
        players=len(g),
    )


def within(g, x, cols):
    """Residualise columns on [1, x] separately within each g."""
    n = np.maximum(np.bincount(g), 1)
    xd = x - (np.bincount(g, x) / n)[g]
    sxx = np.maximum(np.bincount(g, xd * xd), 1e-9)
    out = np.empty((len(g), len(cols)))
    for j, v in enumerate(cols):
        v = v.astype(float)
        out[:, j] = (
            v - (np.bincount(g, v) / n)[g] - (np.bincount(g, xd * v) / sxx)[g] * xd
        )
    return out


def best_only(d):
    """Each (player, map)'s best attempt with its own time stamp; practice becomes the number of bests so far."""
    key = d["g"].astype(np.int64) * 10**7 + d["map"]
    o = np.lexsort((-d["acc"], key))
    k = key[o]
    keep = np.sort(o[np.r_[True, k[1:] != k[:-1]]])
    r = {c: v[keep] if isinstance(v, np.ndarray) else v for c, v in d.items()}
    r["n"] = np.concatenate([np.arange(x) for x in np.bincount(r["g"])]).astype(float)
    return r


def fit(d, extra=(), mask=None, side=20):
    """(theta, player-clustered SE, rows, players) on +-28 weeks, players with >= side rows each side."""
    k = np.floor(d["rel"] / (4 * W))
    m = np.abs(d["rel"]) < 28 * W
    if mask is not None:
        m &= mask
    pre = np.bincount(d["g"][m & (k < 0)], minlength=d["G"])
    post = np.bincount(d["g"][m & (k >= 0)], minlength=d["G"])
    m &= ((pre >= side) & (post >= side))[d["g"]]
    if m.sum() < 500:
        return np.nan, np.nan, int(m.sum()), 0
    g = np.unique(d["g"][m], return_inverse=True)[1]
    k = np.clip(k[m], -7, 7).astype(int)
    month = np.unique((d["t"][m] // (30.44 * 86400)).astype(int), return_inverse=True)[
        1
    ]
    cols = [d["acc"][m], *[k == b for b in BINS], d["stars"][m], d["accr"][m]]
    cols += [d[e][m] for e in extra] + [month == j for j in range(1, month.max() + 1)]
    R = within(g, np.log1p(d["n"][m]), cols)
    y, X = R[:, 0], R[:, 1:]
    A = np.linalg.pinv(X.T @ X, rcond=1e-10)
    b = A @ (X.T @ y)
    L = np.zeros(X.shape[1])
    L[[BINS.index(p) for p in POST]] = 1 / len(POST)
    s = np.bincount(g, (X @ (A @ L)) * (y - X @ b))
    n = g.max() + 1
    return L @ b, np.sqrt(np.sum(s**2) * n / (n - 1)), int(m.sum()), n


def longer(r, lens, times=2, share=1.0, rng=None):
    """Scenario 2: all plays are repeated for `times` more log-lengths after the log ends. Scenario 4: once, a share of them."""
    g = r["g"]
    first = np.r_[0, np.cumsum(lens)[:-1]]
    span = (r["t"][first + lens - 1] - r["t"][first] + W)[g]
    out = {
        c: np.concatenate([v] * (times + 1))
        for c, v in r.items()
        if isinstance(v, np.ndarray)
    }
    m = len(g)
    for j in range(1, times + 1):
        out["t"][j * m : (j + 1) * m] += j * span
        out["n"][j * m : (j + 1) * m] += j * lens[g]
    if share < 1:
        keep = (np.arange(len(out["g"])) < m) | (rng.random(len(out["g"])) < share)
        out = {c: v[keep] for c, v in out.items()}
    o = np.lexsort((out["t"], out["g"]))
    return {**{c: v[o] for c, v in out.items()}, "G": r["G"]}


def regrind(rng, r, share=0.5, weeks=12):
    """Scenario 3: for 12 weeks after the switch, half of all plays go to maps first played before it."""
    pre = np.flatnonzero(r["rel"] < 0)
    lo, hi = np.searchsorted(r["g"][pre], [r["g"], r["g"] + 1])
    pick = (r["rel"] >= 0) & (r["rel"] < weeks * W) & (hi > lo)
    pick &= rng.random(len(pick)) < share
    src = pre[rng.integers(lo[pick], hi[pick])]
    for c in ("map", "stars", "accr", "ranked"):
        r[c] = r[c].copy()
        r[c][pick] = r[c][src]


def draw(rng, d, P, N, engine, streak, who=None):
    """N resampled histories with a switch date each, before any effect is added. streak: 0 random, 1 hot streak
    (Study 1's sim.py hazard), 2 = 1 + longer(), 3 = 1 + regrind(), 4 = milder 2; -2, -4 = same without the streak."""
    who = rng.choice(d["pool"], N) if who is None else who
    idx = np.concatenate(
        [np.arange(d["start"][w], d["start"][w] + d["len"][w]) for w in who]
    )
    g = np.repeat(np.arange(N), d["len"][who])
    r = {c: d[c][idx] for c in ("t", "map", "stars", "accr", "acc", "n", "ranked")}
    r.update(g=g, G=N)
    if abs(streak) == 2:
        r = longer(r, d["len"][who])
    if abs(streak) == 4:
        r = longer(r, d["len"][who], 1, 0.3, rng)
    g = r["g"]
    t0 = d["t"][d["start"][who]]
    wk = ((r["t"] - t0[g]) // W).astype(int)
    form = np.zeros((N, wk.max() + 1))
    if engine == "sim":
        rho = P["rho_week"]
        form[:, 0] = rng.normal(size=N)
        for j in range(1, form.shape[1]):
            form[:, j] = rho * form[:, j - 1] + np.sqrt(1 - rho**2) * rng.normal(size=N)
    ts = np.empty(N)
    for i, w in enumerate(who):
        cand = d["cand"][w]
        ts[i] = rng.choice(cand)
        if engine == "sim" and streak > 0:
            h = 1 / (1 + np.exp(4.6 - 1.2 * form[i, ((cand - t0[i]) // W).astype(int)]))
            hit = np.flatnonzero(rng.random(len(cand)) < h)
            if len(hit):
                ts[i] = cand[hit[0]]
    r["rel"] = r["t"] - ts[g]
    if engine == "sim":
        if streak == 3:
            regrind(rng, r)
        key = np.unique(g.astype(np.int64) * 10**7 + r["map"], return_inverse=True)[1]
        r["acc"] = (
            P["b_stars"] * r["stars"]
            + P["b_accr"] * r["accr"]
            + P["b_fam"] * np.log1p(plays_before(g, r["map"]))
            + rng.normal(P["slope_med"], P["slope_sd"], N)[g] * np.log1p(r["n"])
            + rng.normal(0, P["sd_map"], key.max() + 1)[key]
            + P["sd_week"] * form[g, wk]
            + rng.normal(0, P["sd_resid"], len(g))
        )
    return r


def switch_candidates(d, side=100, stray=10):
    """Weeks where a switch could fall: >= 12 weeks in, >= side clears each side, one headset bar `stray` odd flips."""
    d["cand"], pool = {}, []
    for w in range(len(d["len"])):
        s = slice(d["start"][w], d["start"][w] + d["len"][w])
        t, h = d["t"][s], d["hmd"][s]
        c = np.arange(t[0] + 12 * W, t[-1] - 8 * W, W)
        lo, at, hi = (np.searchsorted(t, c + x) for x in (-28 * W, 0, 28 * W))
        flips = np.r_[0, np.cumsum(h[1:] != h[:-1])]
        ok = (at - lo >= side) & (hi - at >= side)
        ok &= flips[hi - 1] - flips[np.minimum(lo, len(t) - 1)] <= stray
        if ok.any():
            d["cand"][w] = c[ok]
            pool.append(w)
    d["pool"] = np.array(pool)


def designs(full, delta):
    """{design: (est, se, rows, players)}. mapdiff = other players' mean centred score; expo = time left to be beaten."""
    f = dict(full, acc=full["acc"] + delta * (full["rel"] >= 0))
    b = best_only(f)
    end = np.zeros(b["G"])
    np.maximum.at(end, f["g"], f["t"])
    b["expo"] = np.log1p((end[b["g"]] - b["t"]) / W)
    c = b["acc"] - group_mean(b["g"], b["acc"])
    mp = np.unique(b["map"], return_inverse=True)[1]
    n, s = np.bincount(mp)[mp], np.bincount(mp, c)[mp]
    b["mapdiff"] = np.where(n > 1, (s - c) / np.maximum(n - 1, 1), 0)
    b["nomap"] = (n == 1).astype(float)
    age = (b["t"] - b["ranked"]) / 86400
    fresh = (b["ranked"] > 0) & (age >= 0) & (age < 60)
    return {
        "0 all attempts (benchmark)": fit(f, side=100),
        "1 Study 1 design on best-only": fit(b),
        "2 + map difficulty": fit(b, ("mapdiff", "nomap")),
        "3 + exposure": fit(b, ("expo",)),
        "4 + map difficulty + exposure": fit(b, ("mapdiff", "nomap", "expo")),
        "5 maps ranked < 60 days before": fit(b, mask=fresh, side=8),
    }


def run(path, engine, reps, N, seed, streak=1):
    """Placebo-adjusted designs subtract the same estimate from same-headset players given random fake dates."""
    d = load(path)
    P = params(d)
    switch_candidates(d)
    rng = np.random.default_rng(seed)
    out = OUT.replace(".csv", f".{engine}.{streak}.{seed}.csv")
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["engine", "streak", "N", "seed", "rep", "delta", "design", "est", "se", "rows", "players"])
        for rep in range(reps):
            full = draw(rng, d, P, N, engine, streak)
            pl = designs(draw(rng, d, P, N, engine, -streak if streak in (2, 4) else 0), 0.0)
            for delta in (0.0, 0.25, 1.0):
                D = designs(full, delta)
                for k in list(D)[1:5]:
                    a, c = D[k], pl[k]
                    D[f"6 placebo-adjusted {k[0]}"] = (
                        a[0] - c[0],
                        np.hypot(a[1], c[1]),
                        a[2],
                        a[3],
                    )
                for k, v in D.items():
                    w.writerow([engine, streak, N, seed, rep, delta, k, *v])
            fh.flush()


def selftest():
    """One play per map: best-only must equal all attempts and recover the effect. Then 16 plays per map."""
    rng = np.random.default_rng(1)
    N, T = 60, 800
    g = np.repeat(np.arange(N), T)
    t = np.tile(np.linspace(0, 104 * W, T), N)
    r = dict(g=g, G=N, t=t, map=np.arange(N * T), n=np.tile(np.arange(T), N) * 1.0)
    r.update(stars=rng.normal(8, 1, N * T), accr=rng.normal(8, 1, N * T))
    r["rel"] = t - rng.uniform(40, 64, N)[g] * W
    r["acc"] = 90 - r["stars"] + rng.normal(0, 2, N * T) + 1.0 * (r["rel"] >= 0)
    a, b = fit(r), fit(best_only(r))
    assert abs(a[0] - 1) < 4 * a[1] < 1.2 and np.allclose(a[:2], b[:2]), (a, b)
    r["map"] = np.tile(np.arange(T) % 50, N)
    assert len(best_only(r)["g"]) == N * 50
    got = plays_before(np.array([0, 0, 0, 1]), np.array([5, 6, 5, 5])).tolist()
    assert got == [0, 0, 1, 0], got
    print("selftest ok", a[:2])


if __name__ == "__main__":
    if sys.argv[1] == "selftest":
        selftest()
    elif sys.argv[2] == "params":
        d = load(sys.argv[1])
        for k, v in params(d).items():
            print(f"{k} {v:.4g}")
        switch_candidates(d)
        print("pool", len(d["pool"]), "| ranked date known", np.mean(d["ranked"] > 0))
    else:
        run(sys.argv[1], sys.argv[2], *map(int, sys.argv[3:]))
