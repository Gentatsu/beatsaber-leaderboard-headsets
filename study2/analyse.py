#!/usr/bin/env python3
"""Registered analysis. `[BLIND=0] analyse.py OUT_DIR`. BLIND defaults to 1: each player's event-time bins are shuffled.

Main model = bias.py's fit(): within-player OLS with player intercepts and practice slopes, month effects, CR1 by player.
"""

import csv
import gzip
import hashlib
import json
import os
import random
import sqlite3
import subprocess
import sys

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bias

W, SESOI, ALLOW, SIDE = bias.W, 1.0, 0.1, 54
REF, POST = bias.REF, bias.POST


def load(out, db_path):
    """Join accuracy to the frozen sample. Scores without a usable maximum are dropped and counted."""
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    acc = {}
    with gzip.open(f"{out}/sample.csv.gz", "rt") as f:
        rows = list(csv.DictReader(f))
    for i in range(0, len(rows), 900):
        ids = [int(r["sid"]) for r in rows[i : i + 900]]
        for s, a, m in db.execute(f"select sid, score, maxscore from outcome where sid in ({','.join('?' * len(ids))})", ids):
            if a is not None and m and 0 <= a <= m:
                acc[s] = 100 * a / m
    keep = [r for r in rows if int(r["sid"]) in acc]
    d = {c: np.array([float(r[c] or "nan") for r in keep]) for c in ("rel", "t", "n", "stars", "accr", "end")}
    d["acc"] = np.array([acc[int(r["sid"])] for r in keep])
    d["map"] = np.array([int(r["map"]) for r in keep])
    d["q"] = np.array([int(r["q"]) for r in keep])
    return d, len(rows) - len(keep)


def shuffle_bins(d):
    """Move whole 4-week bins around within each player, so sample sizes stay real and effects do not."""
    k = np.floor(d["rel"] / (4 * W)).astype(int)
    new = k.copy()
    for q in np.unique(d["q"]):
        m = d["q"] == q
        for half in (range(-7, 0), range(0, 7)):  # within a side, so the minimum-scores rule still holds
            lab = list(half)
            random.Random(hashlib.sha256(f"study2-blind:{q}:{half[0]}".encode()).digest()).shuffle(lab)
            for a, b in zip(half, lab):
                new[m & (k == a)] = b
    # a fair coin swaps the two sides, so the average before/after difference is hidden too
    flip = {q: random.Random(f"study2-flip:{q}").random() < 0.5 for q in np.unique(d["q"])}
    f = np.array([flip[q] for q in d["q"]])
    new[f] = -1 - new[f]
    return dict(d, rel=(new + 0.5) * 4 * W)


def subset(d, m):
    s = {c: v[m] for c, v in d.items()}
    s["g"] = np.unique(s["q"], return_inverse=True)[1]
    s["G"] = int(s["g"].max() + 1) if len(s["g"]) else 0
    return s


def fit(d, ref=REF, post=POST, side=SIDE, covs=("stars", "accr"), equal=False):
    """Estimate, SE, and the event-time coefficients with their cluster-robust covariance."""
    k = np.floor(d["rel"] / (4 * W)).astype(int)
    pre, aft = (np.bincount(d["g"][s], minlength=d["G"]) for s in (k < 0, k >= 0))
    m = ((pre >= side) & (aft >= side))[d["g"]]
    if not m.any():
        return None
    g = np.unique(d["g"][m], return_inverse=True)[1]
    k = k[m]
    n = g.max() + 1
    bins = [b for b in range(-7, 7) if b not in ref and (k == b).any()]
    if n < 10 or not set(post) <= set(bins):
        return None
    month = np.unique((d["t"][m] // (30.44 * 86400)).astype(int), return_inverse=True)[1]
    cols = [d["acc"][m], *[k == b for b in bins], *[d[c][m] for c in covs], *[month == j for j in range(1, month.max() + 1)]]
    R = bias.within(g, np.log1p(d["n"][m]), cols)
    w = (1 / np.bincount(g))[g] if equal else np.ones(len(g))
    y, X = R[:, 0], R[:, 1:]
    A = np.linalg.pinv((X * w[:, None]).T @ X, rcond=1e-10)
    b = A @ (X.T @ (w * y))
    e = w * (y - X @ b)
    S = np.column_stack([np.bincount(g, X[:, j] * e) for j in range(X.shape[1])])
    V = A @ (S.T @ S) @ A * n / (n - 1)
    L = np.zeros(len(b))
    L[[bins.index(p) for p in post]] = 1 / len(post)
    j = len(bins)
    return dict(est=float(L @ b), se=float(np.sqrt(L @ V @ L)), n=int(n), rows=int(m.sum()), bins=bins, b=b[:j], V=V[:j, :j])


def verdict(est, se, n):
    t = lambda p: stats.t.ppf(p, n - 1) * se + ALLOW
    ci95, ci90 = (est - t(0.975), est + t(0.975)), (est - t(0.95), est + t(0.95))
    effect, small = ci95[0] > 0 or ci95[1] < 0, -SESOI < ci90[0] and ci90[1] < SESOI
    label = {(1, 1): "real but smaller than 1 pp", (1, 0): "effect", (0, 1): "no effect as large as 1 pp", (0, 0): "inconclusive"}
    return dict(ci95_widened=ci95, ci90_widened=ci90, label=label[effect, small])


def pretrend(d):
    """Leads against bin -3, and relative-magnitude bounds (Mbar = 1) as in Study 1."""
    r = fit(d, ref=(-3,))
    ix = [r["bins"].index(k) for k in (-6, -5, -4)]
    b = r["b"][ix]
    wald = float(b @ np.linalg.solve(r["V"][np.ix_(ix, ix)], b))
    p = float(stats.chi2.sf(wald, 3))
    m0 = float(np.abs(np.diff([*b, 0])).max())
    slack = m0 * np.mean([k + 3 for k in POST])
    half = slack + 1.96 * r["se"]
    return dict(leads=b.tolist(), wald=wald, p=p, passed=bool(p >= 0.05 and np.abs(b).max() <= SESOI), M0=m0,
                identified_set=(r["est"] - slack, r["est"] + slack), bounds_ci95=(r["est"] - half, r["est"] + half))


def map_difficulty(d):
    """Mean within-player score of everyone else on the same map; nomap = nobody else played it."""
    g = np.unique(d["q"], return_inverse=True)[1]
    c = d["acc"] - bias.group_mean(g, d["acc"])
    mp = np.unique(d["map"], return_inverse=True)[1]
    n, s = np.bincount(mp)[mp], np.bincount(mp, c)[mp]
    return dict(d, mapdiff=np.where(n > 1, (s - c) / np.maximum(n - 1, 1), 0), nomap=(n == 1) * 1.0, expo=np.log1p((d["end"] - d["t"]) / W))


def mixed(d, out):
    """Study 1's mixed model, through its own R code. None if R or its files are missing."""
    path = f"{out}/lmm"
    os.makedirs(path, exist_ok=True)
    x = dict(d)
    np.savetxt(f"{path}/best.0.csv", __import__("lmm_data").table(x, SIDE), fmt="%.5g", delimiter=",",
               header="pid,k,month,acc,stars,accr,lpr,mapdiff", comments="")
    base = os.path.expanduser("~/beatsaber")
    r = subprocess.run([os.environ.get("RSCRIPT", "Rscript"), f"{HERE}/lmm.R", f"{base}/code/analysis.R", f"{base}/out", path, "best"],
                       capture_output=True, text=True)
    for line in r.stdout.splitlines():
        if line.startswith("RES"):
            v = line.split(",")
            return dict(est=float(v[4]), se=float(v[5]), n=int(v[3]))
    return None


def analyse(out, db_path, blind=True, r_model=True):
    d, lost = load(out, db_path)
    if blind:
        d = shuffle_bins(d)
    with open(f"{out}/events.csv") as f:
        ev = list(csv.DictReader(f))
    ids = lambda test: np.isin(d["q"], [int(e["q"]) for e in ev if test(e)])
    d = map_difficulty(d)
    sw, pl, rated = ids(lambda e: e["arm"] == "switch"), ids(lambda e: e["arm"] == "placebo"), ~np.isnan(d["stars"])
    S, P = subset(d, sw & rated), subset(d, pl & rated)
    main = fit(S)
    if main is None:
        raise SystemExit("too few eligible switchers to fit the model")
    res = dict(blind=blind, scores_without_maximum=lost, H1={k: main[k] for k in ("est", "se", "n", "rows")})
    res["H1"].update(verdict(main["est"], main["se"], main["n"]))
    res["event_study"] = [dict(bin=k, est=float(b), se=float(np.sqrt(v))) for k, b, v in zip(main["bins"], main["b"], np.diag(main["V"]))]
    res["pretrend"] = pretrend(S)
    short = lambda r: r and {k: r[k] for k in ("est", "se", "n")}
    p = fit(P) if P["G"] else None
    res["placebo"] = short(p)
    if p:
        c = stats.t.ppf(0.975, p["n"] - 1) * p["se"]
        res["placebo"]["passed"] = not (abs(p["est"]) > 0.25 and abs(p["est"]) > c)
    ok = res["pretrend"]["passed"] and (p is None or res["placebo"]["passed"])
    res["H1"]["identified"] = bool(ok)
    res["H1"]["reported_as"] = res["H1"]["label"] if ok else "not identified"
    h = subset(d, sw & rated & ~ids(lambda e: e["q3s"] == "1"))
    res["robustness"] = {
        "a placebo-adjusted": p and dict(est=main["est"] - p["est"], se=float(np.hypot(main["se"], p["se"])), n=main["n"]),
        "b Study 1 mixed model": mixed(S, out) if r_model else None,
        "c map difficulty and exposure": short(fit(S, covs=("stars", "accr", "mapdiff", "nomap", "expo"))),
        "d all maps, difficulty from other players": short(fit(subset(d, sw), covs=("mapdiff", "nomap"))),
        "e window 4 weeks": short(fit(S, ref=(-6, -5, -4, -3, -2), post=(1, 2, 3, 4, 5))),
        "e window 12 weeks": short(fit(S, ref=(-6, -5, -4), post=(3, 4, 5))),
        "f at least 20 a side": short(fit(S, side=20)),
        "f at least 100 a side": short(fit(S, side=100)),
        "g players weighted equally": short(fit(S, equal=True)),
        "h without Quest 3S labels": short(fit(h)) if h["G"] else None,
    }
    name = "results.blind.json" if blind else "results.json"
    with open(f"{out}/{name}", "w") as f:
        json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    r = analyse(sys.argv[1], os.environ.get("SS_DB", f"{HERE}/scoresaber.sqlite"), os.environ.get("BLIND", "1") != "0")
    print(json.dumps(r, indent=1))
