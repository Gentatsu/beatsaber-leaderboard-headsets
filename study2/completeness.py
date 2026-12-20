#!/usr/bin/env python3
"""Does ScoreSaber keep every attempt? Match its time stamps to BeatLeader's full logs for Study 1's 82 players.

Those players are excluded from Study 2. Only time stamps are read from ScoreSaber; attempt types come from BeatLeader.
"""

import collections
import datetime as dt
import gzip
import json
import os
import sqlite3
import sys
import time

sys.path.insert(0, os.path.expanduser("~/beatsaber/code"))
import prep
import ss_counts

HOME = os.path.expanduser("~/beatsaber")
KIND = {1: "clear", 2: "fail", 3: "restart", 4: "quit", 5: "practice"}


def study1(db):
    """(pid, sorted attempts) for each player with a kept switch event."""
    for pid in sorted(json.load(open(f"{HOME}/out/player_flags.json"))):
        att = {}
        for (b,) in db.execute(
            "select body from attempts_raw where player_id=?", (pid,)
        ):
            for a in json.loads(gzip.decompress(b)).get("data") or []:
                att[a["id"]] = prep.norm(a)
        att = sorted(att.values(), key=lambda a: (a["t"], a["id"]))
        if any(not e["drop"] for e, _ in prep.process(pid, att, collections.Counter())):
            yield pid, att


def stamps(pid, mode):
    out = []
    for page in range(1, 400):
        q = f"/v2/players/{pid}/scores?limit=100&sort=recent&from=2025-06-01T00:00:00Z&page={page}"
        d = ss_counts.get(q + (f"&personalBest={mode}" if mode else "")).get("data")
        if d is None:
            return None if page == 1 else out
        out += [
            dt.datetime.fromisoformat(
                x["score"]["createdAt"].replace("Z", "+00:00")
            ).timestamp()
            for x in d
        ]
        if len(d) < 100:
            return out
    return out


def match(bl, ss, tol=60):
    """Greedy one-to-one nearest match of sorted time stamps; returns the matched BeatLeader indices."""
    pairs = sorted(
        (abs(b - s), i, j)
        for i, b in enumerate(bl)
        for j, s in enumerate(ss)
        if abs(b - s) <= tol
    )
    ub, us = set(), set()
    for _, i, j in pairs:
        if i not in ub and j not in us:
            ub.add(i)
            us.add(j)
    return ub, us


def main():
    db = sqlite3.connect(f"file:{HOME}/screen.sqlite?mode=ro", uri=True)
    T = collections.defaultdict(collections.Counter)
    t0 = dt.datetime(2025, 6, 1, tzinfo=dt.UTC).timestamp()
    found = 0
    for pid, att in study1(db):
        ss, best = stamps(pid, "all"), stamps(pid, "")
        if not ss:
            print("no ScoreSaber rows since 2025-06", flush=True)
            continue
        found += 1
        bl = [a for a in att if a["t"] >= t0]
        last = max((a["t"] for a in bl), default=0)
        months = collections.defaultdict(lambda: ([], []))
        for a in bl:
            months[time.strftime("%Y-%m", time.gmtime(a["t"]))][0].append(a)
        for s in ss:
            if s <= last + 60:
                months[time.strftime("%Y-%m", time.gmtime(s))][1].append(s)
        for m, (b, s) in months.items():
            if not s:
                continue
            ub, us = match([a["t"] for a in b], s)
            T[m]["players"] += 1
            T[m]["ss_rows"] += len(s)
            T[m]["ss_unmatched"] += len(s) - len(us)
            for i, a in enumerate(b):
                T[m][KIND.get(a["end"], "?")] += 1
                T[m][KIND.get(a["end"], "?") + "_in_ss"] += i in ub
        print(
            f"BeatLeader {len(bl)} | ScoreSaber best {len(best or [])} all {len(ss)}",
            flush=True,
        )
    print("players on ScoreSaber since 2025-06:", found)
    for m in sorted(T):
        c = T[m]
        print(
            m,
            f"players {c['players']} ss {c['ss_rows']} unmatched {c['ss_unmatched']} |",
            " ".join(f"{k} {c[k + '_in_ss']}/{c[k]}" for k in KIND.values() if k in c),
        )


if __name__ == "__main__":
    assert match([0, 100, 130], [101, 500]) == ({1}, {0})
    main()
