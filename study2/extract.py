#!/usr/bin/env python3
"""BeatLeader (Study 1, already unblinded) opt-in logs -> eligible clears for every player, one .npz. `extract.py OUT.npz`.

Keeps players with no switch event too: they are the placebo pool. Columns: player, t, map, stars, accr, acc, n (attempts
so far), hmd, plus per-player switch time (first Q2>Q3 event that Study 1 analysed, else nan) and fresh = days since ranked.
"""

import array
import os
import sqlite3
import sys

import numpy as np

sys.path.insert(0, os.path.expanduser("~/beatsaber/code"))
import collections

import prep

DB = os.path.expanduser("~/beatsaber/screen.sqlite")


def main(out):
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    ranked = {
        str(i): t or 0
        for i, t in db.execute("select id, ranked_time from leaderboards")
    }
    maps, cols, sw, kind = {}, collections.defaultdict(lambda: array.array("d")), [], []
    q = 0
    for p in prep.sqlite_players(DB):
        if p["failed"] > prep.MAX_FAILED_PAGES:
            continue
        att = sorted(p["att"], key=lambda a: (a["t"], a["id"]))
        res = prep.process(p["pid"], att, collections.Counter())
        kept = [e for e, _ in res if not e["drop"]]
        e = kept[0] if kept else None
        nrow = 0
        for i, a in enumerate(att):
            if (
                a["end"] != 1
                or a["acc"] is None
                or a["mode"] != "Standard"
                or a["mods"]
                or not a["stars"]
                or not a["accr"]
                or not a["hmd"]
            ):
                continue
            for c, v in (
                ("player", q),
                ("t", a["t"]),
                ("map", maps.setdefault(a["lb"], len(maps))),
                ("stars", a["stars"]),
                ("accr", a["accr"]),
                ("acc", 100 * a["acc"]),
                ("n", i),
                ("hmd", a["hmd"]),
                ("ranked", ranked.get(str(a["lb"]), 0)),
            ):
                cols[c].append(v)
            nrow += 1
        if nrow:
            sw.append(e["ts"] if e else np.nan)
            kind.append(
                "Q2>Q3" if e and e["pair"] == "Q2>Q3" else "other" if res else "none"
            )
            q += 1
    np.savez_compressed(
        out,
        sw=np.array(sw),
        kind=np.array(kind),
        **{c: (np.array(v).astype(int) if c in ("player", "map", "hmd") else np.array(v)) for c, v in cols.items()},
    )
    print(q, "players", len(cols["t"]), "clears", collections.Counter(kind))


if __name__ == "__main__":
    main(sys.argv[1])
