#!/usr/bin/env python3
"""Before registration: freeze map ratings and the overlap index from the BeatLeader data we hold. `freeze_inputs.py`.

ratings.csv.gz (map key, stars, accRating) is shareable. overlap.sqlite holds player IDs and play times: private.
"""

import csv
import gzip
import json
import os
import sqlite3

HOME = os.path.expanduser("~/beatsaber")
HERE = os.path.dirname(os.path.abspath(__file__))


def key(song_hash, mode, diff):
    return f"{song_hash.upper()}|{mode}|{diff}"


def main():
    dbs = [sqlite3.connect(f"file:{HOME}/{f}?mode=ro", uri=True) for f in ("screen.sqlite", "beatsaber.sqlite")]
    ids, plays, rated = {}, set(), {}
    for db in dbs:
        for i, h, d, m, s, a in db.execute("select id,song_hash,difficulty,mode,stars,acc_rating from leaderboards"):
            if h and m and d:
                ids[str(i)] = key(h, m, d)
                if s and a:
                    rated[ids[str(i)]] = (s, a)
        for pid, body in db.execute("select player_id, body from attempts_raw"):
            for x in json.loads(gzip.decompress(body)).get("data") or []:
                lb = x.get("leaderboard") or {}
                d = lb.get("difficulty") or {}
                i = str(x.get("leaderboardId") or lb.get("id"))
                h = (lb.get("song") or {}).get("hash")
                k = key(h, d["modeName"], d["difficultyName"]) if h and d.get("modeName") and d.get("difficultyName") else ids.get(i)
                if not k:
                    continue
                if d.get("stars") and d.get("accRating"):
                    rated.setdefault(k, (d["stars"], d["accRating"]))
                plays.add((k, x.get("timepost") or x.get("timeset") or 0, pid))
    for pid, i, t in dbs[1].execute("select player_id, leaderboard_id, timeset from scores"):
        if str(i) in ids:
            plays.add((ids[str(i)], t, pid))
    with gzip.open(f"{HERE}/ratings.csv.gz", "wt", newline="") as f:
        csv.writer(f).writerows([["map", "stars", "accr"], *([k, *v] for k, v in sorted(rated.items()))])
    path = f"{HERE}/overlap.sqlite"
    if os.path.exists(path):
        raise SystemExit("overlap.sqlite exists; move it first")
    o = sqlite3.connect(path)
    o.execute("create table plays(map text, t int, pid text)")
    o.executemany("insert into plays values(?,?,?)", plays)
    o.execute("create index i on plays(map, t)")
    o.execute("create table ids(pid text primary key)")
    held = {p for *_, p in plays} | {p for db in dbs for (p,) in db.execute("select distinct player_id from attempts_raw")}
    o.executemany("insert into ids values(?)", [(p,) for p in held])
    o.commit()
    print("rated maps", len(rated), "| plays", len(plays), "| players", len(held))


if __name__ == "__main__":
    main()
