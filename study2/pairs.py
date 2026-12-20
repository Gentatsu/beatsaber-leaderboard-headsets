#!/usr/bin/env python3
"""Exploratory headset pairs. `pairs.py count|analyse OUT_DIR`. `count` never opens `outcome`; BLIND defaults to 1.

Every directed pair except Quest 2 -> Quest 3, under eligible.py's rules and analyse.py's model, unchanged.
"""

import collections
import csv
import gzip
import json
import os
import sqlite3
import sys

import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # ahead of Study 1's code/, which also has an analyse.py
import analyse
import eligible

MAIN, MIN_PAIR = ("Quest 2", "Quest 3"), 100
NAME = {256: "Quest 2", 512: "Quest 3"}
GENERIC = {"SteamVR Lighthouse HMD", "Windows MR"}  # a driver name, not one headset
# ScoreSaber labelled many Quest 3S plays as Quest 3, so these can be a change of label only
LABEL_RISK = {("Quest 3", "Quest 3S"), ("Quest 3S", "Quest 3")}


def switches(pid, att):
    """{(from, to): (event, rows)}: the player's first eligible switch of each directed pair."""
    found = {}
    first = next((a["t"] for a in att if a["hmd"]), None)
    for e, rows in eligible.prep.process(pid, att, collections.Counter()):
        pair = tuple(NAME.get(e[x], e[x]) for x in "ab")
        if pair in found or GENERIC & set(pair):
            continue
        rows = [(a, a["t"] - e["ts"], i) for a, _, i, _ in rows if eligible.usable(a)]
        n = eligible.sides(rows)
        before = [
            i for i, a in enumerate(att) if a["hmd"] == e["a"] and a["t"] < e["ts"]
        ]
        gap = sum(not a["hmd"] for a in att[before[-1] :] if a["t"] < e["ts"])
        if (
            first <= e["ts"] - eligible.prep.MIN_LOG
            and gap <= eligible.GAP
            and min(n) >= eligible.SIDE
        ):
            found[pair] = dict(ts=e["ts"], n_pre=n[0], n_post=n[1]), rows
    return found


def count(out, db_path=None, overlap=None, ratings_path=None):
    """Player filters as in eligible.main. Writes OUT/pairs/{sample.csv.gz, events.csv, counts.json}."""
    os.makedirs(f"{out}/pairs", exist_ok=True)
    db = sqlite3.connect(
        f"file:{db_path or os.environ.get('SS_DB', HERE + '/scoresaber.sqlite')}?mode=ro",
        uri=True,
    )
    odb = sqlite3.connect(
        f"file:{overlap or HERE + '/overlap.sqlite'}?mode=ro", uri=True
    )
    known = {p for (p,) in odb.execute("select pid from ids")}
    with gzip.open(ratings_path or f"{HERE}/ratings.csv.gz", "rt") as f:
        ratings = {
            r["map"]: (float(r["stars"]), float(r["accr"])) for r in csv.DictReader(f)
        }
    maps, events, n = {}, [], collections.Counter()
    players = db.execute(
        "select id, total, pages, bad from players where banned=0 and done=1 order by pos"
    ).fetchall()
    with gzip.open(f"{out}/pairs/sample.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["q", "sid", "rel", "t", "n", "map", "stars", "accr", "end"])
        for pid, total, pages, bad in players:
            if pid in known or bad > 0.1 * pages or (total or 0) < 40:
                continue
            att = eligible.attempts(
                db.execute(
                    "select sid,t,hmd,map,mods,end from meta where pid=?", (pid,)
                ),
                ratings,
            )
            found = switches(pid, att)
            found.pop(MAIN, None)
            if not found or eligible.overlaps(att, odb) >= eligible.SAME:
                continue
            for pair, (ev, rows) in sorted(found.items()):
                n[pair] += 1
                events.append(dict(q=len(events) + 1, old=pair[0], new=pair[1], **ev))
                for a, rel, i in rows:
                    s = a["rate"] or ("", "")
                    w.writerow(
                        [
                            len(events),
                            a["id"],
                            rel,
                            a["t"],
                            i,
                            maps.setdefault(a["map"], len(maps)),
                            *s,
                            att[-1]["t"],
                        ]
                    )
    with open(f"{out}/pairs/events.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["q", "old", "new", "ts", "n_pre", "n_post"])
        w.writeheader()
        w.writerows(events)
    with open(f"{out}/pairs/counts.json", "w") as f:
        json.dump({f"{a} -> {b}": c for (a, b), c in n.most_common()}, f, indent=1)
    print(open(f"{out}/pairs/counts.json").read())
    return n


def holm(p):
    """Holm-adjusted p-values, in the order given."""
    adj, top = [0.0] * len(p), 0.0
    for rank, i in enumerate(np.argsort(p)):
        top = adj[i] = max(top, min(1.0, float(p[i]) * (len(p) - rank)))
    return adj


def run(out, db_path, blind=True, least=MIN_PAIR):
    """One fit per pair with at least `least` eligible switchers. p-values include the 0.1 pp bias allowance."""
    d, _ = analyse.load(f"{out}/pairs", db_path)
    if blind:
        d = analyse.shuffle_bins(d)
    by = collections.defaultdict(list)
    with open(f"{out}/pairs/events.csv") as f:
        for e in csv.DictReader(f):
            by[e["old"], e["new"]].append(int(e["q"]))
    res = []
    for pair, qs in sorted(by.items()):
        if len(qs) < least:
            continue
        s = analyse.subset(d, np.isin(d["q"], qs) & ~np.isnan(d["stars"]))
        r = {
            "pair": " -> ".join(pair),
            "eligible": len(qs),
            "may_be_label_change": pair in LABEL_RISK,
        }
        m = analyse.fit(s) if s["G"] else None
        if m:
            t = max(abs(m["est"]) - analyse.ALLOW, 0) / m["se"]
            r.update(
                est=m["est"],
                se=m["se"],
                n=m["n"],
                p=float(2 * stats.t.sf(t, m["n"] - 1)),
                **analyse.verdict(m["est"], m["se"], m["n"]),
            )
            try:
                r["pretrend"] = analyse.pretrend(s)
            except (TypeError, ValueError):  # a lead bin is empty
                r["pretrend"] = None
        res.append(r)
    fitted = [r for r in res if "p" in r]
    for r, p in zip(fitted, holm([r["p"] for r in fitted])):
        r["p_holm"] = p
    with open(f"{out}/pairs/{'results.blind' if blind else 'results'}.json", "w") as f:
        json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    if sys.argv[1] == "count":
        count(sys.argv[2])
    else:
        print(
            json.dumps(
                run(
                    sys.argv[2],
                    os.environ.get("SS_DB", f"{HERE}/scoresaber.sqlite"),
                    os.environ.get("BLIND", "1") != "0",
                ),
                indent=1,
            )
        )
