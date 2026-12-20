#!/usr/bin/env python3
"""Feasibility numbers: switchers by headset pair, raw event-time accuracy, PB-survival diagnostics. Stdlib only."""

import collections
import json
import sqlite3
import statistics
import sys
import urllib.request

DB = sys.argv[1] if len(sys.argv) > 1 else "beatsaber.sqlite"
MIN_RUN = 10  # scores on a headset to count as "using" it
NOISE = 5  # runs shorter than this are treated as blips (guest, borrowed headset, misreport)
WEEK = 7 * 86400

HMD = {
    d["value"]: d["name"] or d["key"]
    for d in json.load(
        urllib.request.urlopen(
            urllib.request.Request(
                "https://api.beatleader.com/describe/hmd",
                headers={"User-Agent": "research"},
            )
        )
    )
}

db = sqlite3.connect(DB)
rows = db.execute("""select s.player_id, s.timeset, s.hmd, s.accuracy, s.leaderboard_id, s.imp_timeset, s.platform,
                     l.stars from scores s join leaderboards l on l.id = s.leaderboard_id
                     where s.hmd != 0 order by s.player_id, s.timeset""").fetchall()
by_player = collections.defaultdict(list)
for r in rows:
    by_player[r[0]].append(r[1:])

# map difficulty: accuracy residual vs the map's mean in this sample (needs >= 3 players on the map)
lb_acc = collections.defaultdict(list)
for r in rows:
    lb_acc[r[4]].append(r[3])
lb_mean = {k: statistics.fmean(v) for k, v in lb_acc.items() if len(v) >= 3}


def runs(seq):
    out = []
    for t, h, *_ in seq:
        if out and out[-1][0] == h:
            out[-1][2] += 1
        else:
            out.append([h, t, 1])
    out = [r for r in out if r[2] >= NOISE]
    merged = []
    for r in out:
        if merged and merged[-1][0] == r[0]:
            merged[-1][2] += r[2]
        else:
            merged.append(r)
    return merged


switches = []  # (player, old, new, t_switch)
for pid, seq in by_player.items():
    rs = runs(seq)
    for a, b in zip(rs, rs[1:]):
        if a[2] >= MIN_RUN and b[2] >= MIN_RUN:
            switches.append((pid, a[0], b[0], b[1]))

n_players = db.execute("select count(*) from players where scores_done=1").fetchone()[0]
n_scores = len(rows)
print(
    f"players crawled: {n_players}, scores with known hmd: {n_scores}, maps: {len(lb_acc)}"
)
print(
    f"opt-in public attempt logs: {db.execute('select count(*) from players where show_stats_public=1').fetchone()[0]}"
)
multi = db.execute("select count(*) from players where all_hmds like '%,%'").fetchone()[
    0
]
print(f"players whose profile lists >1 headset: {multi}")
print(
    f"switch events (>= {MIN_RUN} PBs each side): {len(switches)} across {len({s[0] for s in switches})} players\n"
)

pairs = collections.Counter((HMD.get(a, a), HMD.get(b, b)) for _, a, b, _ in switches)
print("top headset pairs:")
for (a, b), n in pairs.most_common(15):
    print(f"  {a} -> {b}: {n}")

# raw event-time picture: mean map-adjusted accuracy per 4-week bin around the switch
bins = collections.defaultdict(list)
pre_n, post_n, ranked_pre, ranked_post = [], [], [], []
overwritten = kept = 0
for pid, a, b, ts in switches:
    per_bin = collections.defaultdict(list)
    pre = post = rpre = rpost = 0
    for t, h, acc, lb, imp_t, plat, stars in by_player[pid]:
        if t < ts:
            pre += 1
            rpre += bool(stars)
        else:
            post += 1
            rpost += bool(stars)
            if imp_t and imp_t < ts:
                overwritten += 1  # an old-headset PB replaced after the switch (only one level is recoverable)
        if t >= ts and h == a or t < ts and h == b:
            continue
        if lb in lb_mean:
            k = int((t - ts) // (4 * WEEK))
            if -6 <= k <= 6:
                per_bin[k].append(acc - lb_mean[lb])
    for k, v in per_bin.items():
        bins[k].append(statistics.fmean(v))  # each player weighted once per bin
    pre_n.append(pre)
    post_n.append(post)
    ranked_pre.append(rpre)
    ranked_post.append(rpost)
    kept += pre

if switches:
    print(
        f"\nPBs per switch, median pre/post: {statistics.median(pre_n)}/{statistics.median(post_n)}"
        f"; ranked-map PBs median pre/post: {statistics.median(ranked_pre)}/{statistics.median(ranked_post)}"
    )
    print(
        f"old-map PBs overwritten after switch (recoverable via scoreImprovement): {overwritten}; surviving pre-switch PBs: {kept}"
    )
    print(
        "\nevent time (4-week bins, 0 = first 4 weeks on new headset): mean map-adjusted accuracy (pp), n players"
    )
    for k in range(-6, 7):
        v = bins.get(k, [])
        if v:
            m = 100 * statistics.fmean(v)
            se = (
                100 * statistics.stdev(v) / len(v) ** 0.5
                if len(v) > 1
                else float("nan")
            )
            print(
                f"  {k:+d}: {m:+6.2f} +- {se:4.2f}  n={len(v)}  "
                + "#" * max(0, int(20 + 4 * m))
            )
