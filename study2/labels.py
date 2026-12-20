#!/usr/bin/env python3
"""Are ScoreSaber headset labels right? Compare with BeatLeader's on the same plays, for Study 1's 82 excluded players.

Reads only time stamps and headset labels from ScoreSaber; plays are matched within 60 s. Also prints log length after switch.
"""

import bisect
import collections
import datetime as dt
import os
import sqlite3
import time

import completeness
import prep
import ss_counts

T = collections.defaultdict(collections.Counter)
tot = collections.Counter()
switches = collections.Counter()
db = sqlite3.connect(
    f"file:{os.path.expanduser('~/beatsaber/screen.sqlite')}?mode=ro", uri=True
)
for pid, att in completeness.study1(db):
    rows, _ = ss_counts.rows(pid, "", seconds=True)
    bl = [(a["t"], a["hmd"]) for a in att if a["end"] == 1 and a["hmd"]]
    ts = [t for t, _ in bl]
    best = []
    for s, h in rows:
        s = dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        if not ts or not ts[0] <= s <= ts[-1]:
            continue
        i = min(
            range(
                max(0, bisect.bisect(ts, s) - 1), min(len(ts), bisect.bisect(ts, s) + 1)
            ),
            key=lambda i: abs(ts[i] - s),
        )
        tot["in log span"] += 1
        if abs(ts[i] - s) <= 60:
            tot["matched"] += 1
            T[time.strftime("%Y", time.gmtime(s)), prep.HMD.get(bl[i][1], bl[i][1])][
                h
            ] += 1
            best.append((s, h))
    ev = [e for e, _ in prep.process(pid, att, collections.Counter()) if not e["drop"]][
        0
    ]
    win = [a for a in att if a["end"] == 1 and not a["mods"] and abs(a["t"] - ev["ts"]) < prep.WIN]
    top = {}
    for a in att:
        if a["end"] == 1 and not a["mods"] and a["acc"] is not None and a["acc"] > top.get(a["lb"], (0, 0))[0]:
            top[a["lb"]] = (a["acc"], a["id"])
    keep = {i for _, i in top.values()}
    if rows:
        tot["window: BeatLeader clears"] += len(win)
        tot["window: of those, best in BeatLeader log"] += sum(a["id"] in keep for a in win)
        tot["window: ScoreSaber bests"] += sum(abs(s - ev["ts"]) < prep.WIN for s, _ in best)
    if ev["pair"] == "Q2>Q3" and best:
        pre = collections.Counter(
            h for s, h in best if ev["ts"] - prep.WIN <= s < ev["ts"]
        )
        post = collections.Counter(
            h for s, h in best if ev["ts"] <= s < ev["ts"] + prep.WIN
        )
        print(
            f"Q2>Q3 {time.strftime('%Y-%m', time.gmtime(ev['ts']))} | log continues {(att[-1]['t'] - ev['ts']) / prep.WEEK:.0f} weeks after | "
            f"before {dict(pre.most_common(3))} | after {dict(post.most_common(3))}",
            flush=True,
        )
print(dict(tot))
for k in sorted(T):
    if sum(T[k].values()) >= 20:
        print(*k, dict(T[k].most_common(5)))
