#!/usr/bin/env python3
"""pairs.py on invented data: other pairs are counted and fitted, and Quest 2 -> Quest 3 matches eligible.py exactly. No network."""

import csv
import gzip
import os
import sqlite3
import tempfile

import download
import eligible
import numpy as np
import pairs
import test_study2 as T


def main():
    for i in range(110):
        T.person(f"v{i}", True, old="Vive", new="Valve Index")
    for i in range(12):
        T.person(f"i{i}", True, old="Valve Index", new="Quest 3")
    for i in range(15):
        T.person(f"q{i}", True, gap=i % 8)
    T.person("generic", True, old="SteamVR Lighthouse HMD", new="Quest 3")
    T.person("known", True, old="Vive", new="Valve Index")
    T.person("twin", True, old="Vive", new="Valve Index")
    T.person("gap", True, gap=6, old="Vive", new="Valve Index")
    T.person("banned", True, banned=True, old="Vive", new="Valve Index")
    with tempfile.TemporaryDirectory() as tmp:
        path = f"{tmp}/ss.sqlite"
        db = download.connect(path)
        download.list_players(db, "active", T.fetch)
        download.crawl(db, T.fetch)
        with gzip.open(f"{tmp}/ratings.csv.gz", "wt", newline="") as f:
            csv.writer(f).writerows(
                [
                    ["map", "stars", "accr"],
                    *(
                        [f"{h}|Standard|ExpertPlus", T.STARS[i], 8 + i % 3]
                        for i, h in enumerate(T.MAPS)
                    ),
                ]
            )
        o = sqlite3.connect(f"{tmp}/overlap.sqlite")
        o.execute("create table plays(map text, t int, pid text)")
        o.execute("create table ids(pid text)")
        o.execute("insert into ids values('known')")
        for x in T.PL["twin"]["s"][:20]:
            a, _ = download.slim(x)
            o.execute("insert into plays values(?,?,'bl1')", (a[3], a[1]))
        o.commit()

        kept = db.execute("select * from outcome").fetchall()
        db.execute("drop table outcome")  # counting must not need scores
        db.commit()
        n = pairs.count(
            f"{tmp}/out", path, f"{tmp}/overlap.sqlite", f"{tmp}/ratings.csv.gz"
        )
        assert n == {("Vive", "Valve Index"): 110, ("Valve Index", "Quest 3"): 12}, n

        with gzip.open(f"{tmp}/ratings.csv.gz", "rt") as f:
            ratings = {
                r["map"]: (float(r["stars"]), float(r["accr"]))
                for r in csv.DictReader(f)
            }
        same = 0
        for pid in T.PL:
            att = eligible.attempts(
                db.execute(
                    "select sid,t,hmd,map,mods,end from meta where pid=?", (pid,)
                ),
                ratings,
            )
            ev, rows, why = eligible.switch(pid, att)
            mine = pairs.switches(pid, att).get(pairs.MAIN)
            assert (why == "eligible") == (mine is not None), (pid, why)
            if mine:
                same += 1
                assert mine[1] == rows and all(
                    mine[0][k] == ev[k] for k in ("ts", "n_pre", "n_post")
                )
        assert 5 < same < 15, same  # some gaps are over the limit

        db.execute("create table outcome(sid int primary key, score int, maxscore int)")
        db.executemany("insert into outcome values(?,?,?)", kept)
        db.commit()
        r = pairs.run(f"{tmp}/out", path, blind=False)
        b = pairs.run(f"{tmp}/out", path, blind=True)
        print(r, "\nblind", b[0]["est"])
        assert [x["pair"] for x in r] == [
            "Vive -> Valve Index"
        ]  # 12 switchers is below the minimum
        assert (
            abs(r[0]["est"] - T.EFFECT) < 4 * r[0]["se"]
            and r[0]["p_holm"] == r[0]["p"] < 0.05
            and r[0]["n"] == 110
        )
        assert (r[0]["p"] < 0.05) == (
            r[0]["ci95_widened"][0] > 0 or r[0]["ci95_widened"][1] < 0
        )
        assert abs(b[0]["est"]) < T.EFFECT / 2
        both = pairs.run(f"{tmp}/out", path, blind=False, least=12)
        assert len(both) == 2 and all(x["p_holm"] >= x["p"] for x in both)
    assert np.allclose(pairs.holm([0.04, 0.01, 0.03]), [0.06, 0.03, 0.06])
    print("all ok")


if __name__ == "__main__":
    os.environ.pop("OSF_URL", None)
    main()
