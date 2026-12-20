"""Would counting unrated maps work? Study 1's BeatLeader data only; no ScoreSaber score is opened.

`allmaps_sim.py extract` | `allmaps_sim.py run REPS`. Real accuracy, fake switch dates, best-only, thinned to the
per-side counts of the ScoreSaber switchers (run/allmaps-count, run/batch-1). Fits use the registered analyse.fit().
"""

import array
import collections
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NPZ = f"{HERE}/run/clears_all.npz"


def extract():
    sys.path.insert(0, os.path.expanduser("~/beatsaber/code"))
    import prep

    cols, maps, q = collections.defaultdict(lambda: array.array("d")), {}, 0
    for p in prep.sqlite_players(os.path.expanduser("~/beatsaber/screen.sqlite")):
        if p["failed"] > prep.MAX_FAILED_PAGES:
            continue
        n0 = len(cols["t"])
        for i, a in enumerate(sorted(p["att"], key=lambda a: (a["t"], a["id"]))):
            if (
                a["end"] != 1
                or not a["acc"]
                or not 0 < a["acc"] <= 1
                or a["mode"] != "Standard"
                or a["mods"]
                or not a["hmd"]
            ):
                continue
            rated = bool(a["stars"] and a["accr"])
            row = dict(
                player=q,
                t=a["t"],
                map=maps.setdefault(a["lb"], len(maps)),
                stars=a["stars"] if rated else np.nan,
                accr=a["accr"] if rated else np.nan,
                acc=100 * a["acc"],
                n=i,
                hmd=a["hmd"],
                ranked=0,
            )
            for c, v in row.items():
                cols[c].append(v)
        q += len(cols["t"]) > n0
    np.savez_compressed(
        NPZ,
        **{
            c: np.array(v).astype(int) if c in ("player", "map", "hmd") else np.array(v)
            for c, v in cols.items()
        },
    )
    print(
        q,
        "players",
        len(cols["t"]),
        "clears; rated share",
        round(1 - np.isnan(np.array(cols["stars"])).mean(), 3),
    )


def sizes(path):
    with open(f"{HERE}/run/{path}/events.csv") as f:
        return np.array(
            [
                (int(r["n_pre"]), int(r["n_post"]))
                for r in csv.DictReader(f)
                if r["arm"] == "switch" and r["primary"] == "1"
            ]
        )


def thin(rng, b, want):
    """Keep at most want[g] = (before, after) random rows in the window, for each player."""
    after = (b["rel"] >= 0).astype(int)
    cell = b["g"] * 2 + after
    o = np.lexsort((rng.random(len(cell)), cell))
    rank = np.empty(len(cell), int)
    c = cell[o]
    first = np.maximum.accumulate(
        np.where(np.r_[True, c[1:] != c[:-1]], np.arange(len(c)), 0)
    )
    rank[o] = np.arange(len(c)) - first
    return rank < want[b["g"], after]


def run(reps):
    import analyse
    import bias

    d = bias.load(NPZ)
    bias.switch_candidates(d)
    pool = d["pool"]
    print(
        "pool",
        len(pool),
        "rated share",
        round(1 - np.isnan(d["stars"]).mean(), 3),
        flush=True,
    )
    every, rated_n = sizes("allmaps-count"), sizes("batch-1")
    rng = np.random.default_rng(16)
    res = collections.defaultdict(list)
    for rep in range(reps):
        f = bias.draw(rng, d, {}, len(pool), "real", 0, who=rng.permutation(pool))
        for delta in (0.0, 1.0):
            x = dict(f, acc=f["acc"] + delta * (f["rel"] >= 0))
            b = bias.best_only(x)
            b["q"], b["end"] = b["g"], b["t"]
            b = {
                **b,
                **{
                    k: v
                    for k, v in analyse.map_difficulty(b).items()
                    if k in ("mapdiff", "nomap")
                },
            }  # from every other player
            win = np.abs(b["rel"]) < 28 * bias.W
            cut = lambda m: analyse.subset(
                {k: v for k, v in b.items() if isinstance(v, np.ndarray)}, m
            )
            rated = ~np.isnan(b["stars"])

            def pick(want, base, N):
                """First N players with enough rows, thinned to ScoreSaber-like counts."""
                m = np.zeros(len(b["t"]), bool)
                i = np.flatnonzero(win & base)
                m[i[thin(rng, {k: b[k][i] for k in ("rel", "g")}, want)]] = True
                n = np.array(
                    [
                        np.bincount(b["g"][m & (b["rel"] < 0)], minlength=b["G"]),
                        np.bincount(b["g"][m & (b["rel"] >= 0)], minlength=b["G"]),
                    ]
                )
                ok = np.flatnonzero(n.min(0) >= 54)[:N]
                return m & np.isin(b["g"], ok)

            G = b["G"]
            s = cut(
                pick(
                    every[rng.integers(0, len(every), G)], np.ones(len(win), bool), 174
                )
            )
            for name, covs in (
                ("all maps, no difficulty", ()),
                ("all maps, others' scores", ("mapdiff", "nomap")),
            ):
                res[name, delta].append(analyse.fit(s, covs=covs))
            s = cut(pick(rated_n[rng.integers(0, len(rated_n), G)], rated, 38))
            res["rated maps only (registered)", delta].append(analyse.fit(s))
        if (rep + 1) % 25 == 0:
            report(res)


def report(res):
    print(f"\n{'design':32s} effect reps  players  mean est  SD  mean SE  coverage")
    for (name, delta), r in res.items():
        r = [x for x in r if x]
        e, se, n = (np.array([x[k] for x in r]) for k in ("est", "se", "n"))
        print(
            f"{name:32s} {delta:.0f}     {len(r):4d}  {n.mean():5.0f}  {e.mean():+.3f}  {e.std():.3f}  {se.mean():.3f}  "
            f"{np.mean(np.abs(e - delta) < 1.96 * se):.2f}",
            flush=True,
        )


if __name__ == "__main__":
    t = thin(
        np.random.default_rng(0),
        dict(rel=np.array([-1, -1, -1, 1, 1, -1]), g=np.array([0, 0, 0, 0, 0, 1])),
        np.array([[2, 1], [5, 5]]),
    )
    assert t[:3].sum() == 2 and t[3:5].sum() == 1 and t[5]
    extract() if sys.argv[1] == "extract" else run(int(sys.argv[2]))
