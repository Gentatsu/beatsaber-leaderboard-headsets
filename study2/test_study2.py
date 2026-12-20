#!/usr/bin/env python3
"""End-to-end check on an invented ScoreSaber: download -> eligibility -> blinded and unblinded analysis. No network."""

import csv
import datetime as dt
import gzip
import json
import os
import re
import sqlite3
import tempfile

import analyse
import bias
import download
import eligible
import numpy as np

W, T0, EFFECT = 7 * 86400, 1_704_067_200, 2.0
rng = np.random.default_rng(5)
MAPS = [f"{i:040X}" for i in range(3000)]
STARS = rng.normal(8, 1.5, 3000)
PL = {}


def score(sid, t, hmd, m, acc, mods=(), end="CLEAR", mx=1_000_000):
    return {
        "score": {"id": sid, "createdAt": dt.datetime.fromtimestamp(t, dt.UTC).isoformat().replace("+00:00", "Z"), "mods": list(mods),
                  "playOutcome": end, "unmodifiedScore": int(acc / 100 * 1_000_000), "device": {"hmd": hmd} if hmd else None},
        "leaderboard": {"map": {"hash": MAPS[m].lower()}, "difficulty": {"difficulty": 9, "gameMode": "SoloStandard"}, "maxScore": mx},
    }


def person(pid, switch, n=500, gap=0, banned=False, old="Quest 2", new="Quest 3"):
    t = np.sort(rng.integers(T0, T0 + 100 * W, n))
    ts = T0 + int(rng.uniform(40, 60) * W) if switch else T0 + 999 * W
    maps, level, out = rng.choice(3000, n, replace=False), rng.normal(92, 2), []
    for i in range(n):
        after = t[i] >= ts
        acc = level - (STARS[maps[i]] - 8) + 0.3 * np.log1p(i) + EFFECT * after + rng.normal(0, 1.5)
        out.append(score(len(PL) * 10_000 + i, int(t[i]), new if after else old, maps[i], float(np.clip(acc, 0, 100))))
    k = int(np.searchsorted(t, ts))
    for x in out[k - gap : k] if gap else []:
        x["score"]["device"] = None
    PL[pid] = dict(s=out, banned=banned, ts=ts)


def fetch(path):
    page = int(re.search(r"page=(\d+)", path)[1])
    if path.startswith("/players?"):
        ids = list(PL)
        return {"data": [{"id": p, "banned": PL[p]["banned"], "name": "x"} for p in ids[(page - 1) * 100 : page * 100]],
                "metadata": {"totalPages": -(-len(ids) // 100)}}
    s = PL[path.split("/")[2]]["s"]
    return {"data": s[(page - 1) * 100 : page * 100], "metadata": {"totalItems": len(s)}}


def main():
    for i in range(60):
        person(f"s{i}", True)
    for i in range(60):
        person(f"p{i}", False)
    person("banned", True, banned=True)
    person("known", True)
    person("twin", True)
    person("gap", True, gap=6)
    person("gap_ok", True, gap=5)
    person("reverse", True, old="Quest 3", new="Quest 2")
    person("few", True, n=39)
    person("thin", True, n=130)
    s = PL["s0"]["s"]
    s[200] = dict(s[200], leaderboard=dict(s[200]["leaderboard"], maxScore=0))
    s[201]["score"]["mods"] = ["NF"]
    s[202]["score"]["playOutcome"] = "FAIL"
    s[203]["score"]["playOutcome"] = None
    s[204]["leaderboard"]["difficulty"]["gameMode"] = "SoloLawless"

    with tempfile.TemporaryDirectory() as tmp:
        db = download.connect(f"{tmp}/ss.sqlite")
        assert download.list_players(db, "active", fetch) == len(PL)
        download.crawl(db, fetch)
        assert db.execute("select count(*) from players where done=0").fetchone()[0] == 1  # the banned one
        text = " ".join(x[0] for x in db.execute("select sql from sqlite_master where sql is not null"))
        assert "name" not in text and "pp" not in text
        download.crawl(db, lambda p: 1 / 0)  # nothing left to fetch: a restart must not re-request

        with gzip.open(f"{tmp}/ratings.csv.gz", "wt", newline="") as f:
            csv.writer(f).writerows([["map", "stars", "accr"], *([f"{h}|Standard|ExpertPlus", STARS[i], 8 + i % 3] for i, h in enumerate(MAPS))])
        o = sqlite3.connect(f"{tmp}/overlap.sqlite")
        o.execute("create table plays(map text, t int, pid text)")
        o.execute("create table ids(pid text)")
        o.execute("insert into ids values('known')")
        for x in PL["twin"]["s"][:20]:
            a, _ = download.slim(x)
            o.execute("insert into plays values(?,?,'bl1')", (a[3], a[1] + 45))
        for j, x in enumerate(PL["s1"]["s"][:38]):  # 19 matches with each of two people is not a match
            a, _ = download.slim(x)
            o.execute("insert into plays values(?,?,?)", (a[3], a[1], f"bl{j % 2}"))
        o.commit()

        kept = db.execute("select * from outcome").fetchall()
        db.execute("drop table outcome")  # eligibility must not need scores
        db.commit()
        n = eligible.main(f"{tmp}/out", f"{tmp}/ss.sqlite", f"{tmp}/overlap.sqlite", f"{tmp}/ratings.csv.gz")
        tally = json.load(open(f"{tmp}/out/counts.json"))["tally"]
        assert n == 61, n  # s0-s59 and gap_ok
        assert tally["banned"] == tally["known from Study 1"] == tally["fewer than 40 scores"] == 1
        assert tally["switch: same plays as a Study 1 player"] == 1
        assert tally["> 5 scores without a headset name between the two headsets"] == 1
        assert tally["no Quest 2 to Quest 3 switch"] == 1 and tally["placebo: eligible"] == 60
        ids = {int(r["sid"]) for r in csv.DictReader(gzip.open(f"{tmp}/out/sample.csv.gz", "rt"))}
        assert not ids & {201, 202, 204}
        ev = [int(e["ts"]) for e in csv.DictReader(open(f"{tmp}/out/events.csv"))]
        assert 0 <= ev[0] - PL["s0"]["ts"] < W

        db.execute("create table outcome(sid int primary key, score int, maxscore int)")
        db.executemany("insert into outcome values(?,?,?)", kept)
        db.commit()
        r = analyse.analyse(f"{tmp}/out", f"{tmp}/ss.sqlite", blind=False, r_model="RSCRIPT" in os.environ)
        b = analyse.analyse(f"{tmp}/out", f"{tmp}/ss.sqlite", blind=True, r_model=False)
        h = r["H1"]
        print("H1", h, "\nplacebo", r["placebo"], "\nblind", b["H1"]["est"], b["H1"]["se"], "\npre", r["pretrend"])
        for k, v in r["robustness"].items():
            print("  ", k, v)
        if "RSCRIPT" in os.environ:  # on the analysis machine, also run Study 1's R model
            assert abs(r["robustness"]["b Study 1 mixed model"]["est"] - EFFECT) < 1
        assert abs(h["est"] - EFFECT) < 4 * h["se"] and h["label"] == "effect" and h["n"] == 61
        assert abs(b["H1"]["est"]) < EFFECT / 2  # shuffling hides the effect
        assert abs(r["placebo"]["est"]) < 4 * r["placebo"]["se"]
        assert r["scores_without_maximum"] == (200 in ids)
        d, _ = analyse.load(f"{tmp}/out", f"{tmp}/ss.sqlite")
        s = analyse.subset(d, np.isin(d["q"], range(1, 60)))
        same = bias.fit(s, side=54)
        mine = analyse.fit(s)
        assert np.allclose(same[:2], (mine["est"], mine["se"])), (same, mine["est"], mine["se"])

    v = lambda e, s: analyse.verdict(e, s, 300)["label"]
    assert [v(2, 0.3), v(0, 0.3), v(0.5, 0.1), v(0.5, 0.6)] == ["effect", "no effect as large as 1 pp", "real but smaller than 1 pp", "inconclusive"]
    tries = []
    download.time.sleep, old = (lambda s: None), download.time.sleep
    download.urllib.request.urlopen = lambda *a, **k: tries.append(1) or 1 / 0
    assert download.get("/x") is None and len(tries) == 4
    download.time.sleep = old
    os.environ.pop("OSF_URL", None)
    try:
        download.main("active")
    except SystemExit as e:
        assert "Refusing" in str(e)
    else:
        raise AssertionError("download ran without a registration")
    print("all ok")


if __name__ == "__main__":
    main()
