#!/usr/bin/env python3
"""Count-only eligibility: who switched, when, and which rows are analysed. `eligible.py OUT_DIR`. Never opens `outcome`.

Study 1's run, window and exclusion code (prep.py) with its best-score thresholds. Writes sample.csv.gz, events.csv, counts.json.
"""

import bisect
import collections
import csv
import gzip
import hashlib
import json
import os
import random
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [f"{HERE}/../code", os.path.expanduser("~/beatsaber/code")]
import prep

W = prep.WEEK
prep.BLIP, prep.RUN_N, prep.MIN_CLEARS = 2, 23, 20  # 20 is the loosest robustness check; the primary needs SIDE
SIDE, LOOSE, GAP, SAME = 54, 20, 5, 20
CODE = {"Quest 2": 256, "Quest 3": 512, "": 0, "Unknown": 0, "Quest (Unknown)": 0}
END = {"": 1, "CLEAR": 1,  # older records have no outcome; only clears were stored then
        "FAIL": 2, "RESTART": 3, "QUIT": 4}


def attempts(rows, ratings):
    att = []
    for sid, t, hmd, mp, mods, end in rows:
        att.append(dict(id=sid, t=t, hmd=CODE.get(hmd, hmd), name=hmd, map=mp, mods=mods, end=END.get(end), mode=mp.split("|")[1],
                        stars=1, rate=ratings.get(mp), dur=None, time=None, plat=None, lb=mp))
    return sorted(att, key=lambda a: (a["t"], a["id"]))


def usable(a):
    return bool(a["hmd"]) and a["mode"] == "Standard" and not a["mods"] and a["end"] == 1


def sides(rows):
    """Rated clears before and after."""
    n = [0, 0]
    for a, rel, _ in rows:
        n[rel >= 0] += a["rate"] is not None
    return n


def switch(pid, att):
    """(event, rows, reason) for the first eligible Quest 2 -> Quest 3 switch, else the last reason it failed."""
    why, loose = "no Quest 2 to Quest 3 switch", None
    first = next((a["t"] for a in att if a["hmd"]), None)
    for e, rows in prep.process(pid, att, collections.Counter()):
        if e["pair"] != "Q2>Q3":
            continue
        rows = [(a, a["t"] - e["ts"], i) for a, _, i, _ in rows if usable(a)]
        n = sides(rows)
        before = [i for i, a in enumerate(att) if a["hmd"] == 256 and a["t"] < e["ts"]]
        gap = sum(not a["hmd"] for a in att[before[-1] :] if a["t"] < e["ts"])
        if first > e["ts"] - prep.MIN_LOG:
            why = "labelled log starts < 12 weeks before the switch"
        elif gap > GAP:
            why = f"> {GAP} scores without a headset name between the two headsets"
        elif min(n) < LOOSE:
            why = f"< {LOOSE} eligible scores on a side"
        else:
            both = any(a["name"] == "Quest 3S" for a in att if a["t"] >= e["ts"])
            ev = dict(ts=e["ts"], n_pre=n[0], n_post=n[1], q3s=int(both))
            if min(n) >= SIDE:
                return ev, rows, "eligible"
            loose = loose or (ev, rows, f"{LOOSE}-{SIDE - 1} eligible scores on a side (robustness only)")
    return loose or (None, [], why)


def placebo(pid, att):
    """Players with one headset throughout get one random switch week, drawn with a fixed seed."""
    runs, _ = prep.runs(att)
    if len(runs) != 1:
        return None, []
    ok = [(i, a) for i, a in enumerate(att) if usable(a)]
    t = [a["t"] for _, a in ok if a["rate"]]
    lo, hi = runs[0]["t0"] + 12 * W, runs[0]["t1"]
    at = lambda x: bisect.bisect_left(t, x)
    cand = [c for c in range(int(lo), int(hi), W) if min(at(c) - at(c - 28 * W), at(c + 28 * W) - at(c)) >= SIDE]
    if not cand:
        return None, []
    ts = random.Random(hashlib.sha256(f"study2-placebo:{pid}".encode()).digest()).choice(cand)
    rows = [(a, a["t"] - ts, i) for i, a in ok if -28 * W <= a["t"] - ts < 28 * W]
    n = sides(rows)
    return dict(ts=ts, n_pre=n[0], n_post=n[1], q3s=0), rows


def overlaps(att, odb):
    """Largest number of this player's scores that match one known BeatLeader player's plays (same map, within 60 s)."""
    c = collections.Counter()
    for a in att:
        c.update({p for (p,) in odb.execute("select pid from plays where map=? and t between ? and ?", (a["map"], a["t"] - 60, a["t"] + 60))})
    return max(c.values(), default=0)


def main(out, db_path=None, overlap=None, ratings_path=None):
    os.makedirs(out, exist_ok=True)
    db = sqlite3.connect(f"file:{db_path or os.environ.get('SS_DB', HERE + '/scoresaber.sqlite')}?mode=ro", uri=True)
    odb = sqlite3.connect(f"file:{overlap or HERE + '/overlap.sqlite'}?mode=ro", uri=True)
    known = {p for (p,) in odb.execute("select pid from ids")}
    with gzip.open(ratings_path or f"{HERE}/ratings.csv.gz", "rt") as f:
        ratings = {r["map"]: (float(r["stars"]), float(r["accr"])) for r in csv.DictReader(f)}
    tally, maps, q, events = collections.Counter(), {}, 0, []
    players = db.execute("select id, banned, done, total, pages, bad from players order by pos").fetchall()
    with gzip.open(f"{out}/sample.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["q", "sid", "rel", "t", "n", "map", "stars", "accr", "end"])
        for pid, banned, done, total, pages, bad in players:
            why = ("banned" if banned else "not downloaded" if not done else "known from Study 1" if pid in known
                   else "> 10% of pages failed" if bad > 0.1 * pages else "fewer than 40 scores" if (total or 0) < 40 else "")
            if why:
                tally[why] += 1
                continue
            att = attempts(db.execute("select sid,t,hmd,map,mods,end from meta where pid=?", (pid,)), ratings)
            ev, rows, why = switch(pid, att)
            arm = "switch"
            if not ev:
                ev, rows = placebo(pid, att)
                arm = "placebo"
            if not ev:
                tally[why] += 1
                continue
            if overlaps(att, odb) >= SAME:
                tally[f"{arm}: same plays as a Study 1 player"] += 1
                continue
            tally["switch: " + why if arm == "switch" else "placebo: eligible"] += 1
            q += 1
            events.append(dict(q=q, arm=arm, primary=int(min(ev["n_pre"], ev["n_post"]) >= SIDE), **ev))
            for a, rel, i in rows:
                s = a["rate"] or ("", "")
                w.writerow([q, a["id"], rel, a["t"], i, maps.setdefault(a["map"], len(maps)), *s, att[-1]["t"]])
    with open(f"{out}/events.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["q", "arm", "primary", "ts", "n_pre", "n_post", "q3s"])
        w.writeheader()
        w.writerows(events)
    n = sum(e["arm"] == "switch" and e["primary"] for e in events)
    json.dump({"eligible_switchers": n, "tally": dict(sorted(tally.items()))}, open(f"{out}/counts.json", "w"), indent=1)
    print(open(f"{out}/counts.json").read())
    print("N =", n, "->", "analyse" if n >= 300 else "below 300: add a batch of inactive players")
    return n


if __name__ == "__main__":
    main(sys.argv[1])
