#!/usr/bin/env python3
"""Phase 2: screen all active BeatLeader players for opt-in switchers, then pull their full attempt logs.

Usage: python3 screen.py screen.sqlite   (resumable; reuses crawl.get / crawl.save_lb)
Runs alongside the pilot crawl (<= 29 req/10s), so this job stays at <= 15/10s overall
and <= 4/10s on /players (pilot uses <= 5/10s there; shared limit is 10/10s).
"""

import gzip
import json
import sqlite3
import sys
import time

from crawl import ACTIVE_SECS, get, save_lb

DB = sys.argv[1] if len(sys.argv) > 1 else "screen.sqlite"
GAP = 0.75  # per worker; 3 workers <= 40 req/10s (pilot crawl stopped)
PLAYERS_GAP = 2.5  # <= 4 req/10s on /players

SCHEMA = """
create table if not exists screened(id text primary key, platform text, country text, pp real,
  rank int, all_hmds text, top_hmd int, top_platform text, show_stats_public int, first_score int,
  last_score int, total_plays int, switcher int, attempts_status text, attempts_total int);
create table if not exists screen_pages(page int primary key);
create table if not exists attempts_raw(player_id text, page int, body blob, primary key(player_id, page));
create table if not exists leaderboards(id text primary key, song_hash text, song_name text, mapper text,
  bpm real, duration real, difficulty text, mode text, status int, stars real, pass_rating real,
  acc_rating real, tech_rating real, predicted_acc real, njs real, nps real, notes int,
  ranked_time int, qualified_time int, nominated_time int);
"""


def is_switcher(all_hmds):
    """>= 2 distinct known headsets on the profile (0 = unknown). Switch events are defined later from the logs."""
    return (
        len({h for h in (all_hmds or "").split(",") if h.strip() not in ("", "0")}) >= 2
    )


def screen(db):
    total = get(f"/players?count=1&activityPeriod={ACTIVE_SECS}", PLAYERS_GAP)[
        "metadata"
    ]["total"]
    done = {r[0] for r in db.execute("select page from screen_pages")}
    # ponytail: list is pp-ordered and shifts while paging (~25 min), so a few players can be missed;
    # a second pass (clear screen_pages) picks them up if it matters
    for pg in range(1, total // 100 + 2):
        if pg in done:
            continue
        d = get(
            f"/players?count=100&page={pg}&activityPeriod={ACTIVE_SECS}", PLAYERS_GAP
        )
        for p in d["data"]:
            ss, ps = p.get("scoreStats") or {}, p.get("profileSettings") or {}
            db.execute(
                "insert or ignore into screened(id, platform, country, pp, rank, all_hmds, top_hmd, top_platform,"
                " show_stats_public, first_score, last_score, total_plays, switcher) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    p["id"],
                    p.get("platform"),
                    p.get("country"),
                    p.get("pp"),
                    p.get("rank"),
                    ss.get("allHMDs"),
                    ss.get("topHMD"),
                    ss.get("topPlatform"),
                    int(bool(ps.get("showStatsPublic"))),
                    ss.get("firstScoreTime"),
                    ss.get("lastScoreTime"),
                    ss.get("totalPlayCount"),
                    int(is_switcher(ss.get("allHMDs"))),
                ),
            )
        db.execute("insert into screen_pages values(?)", (pg,))
        db.commit()
        n = db.execute(
            "select count(*), sum(show_stats_public), sum(show_stats_public*switcher) from screened"
        ).fetchone()
        print(
            f"{time.strftime('%H:%M:%S')} screen page {pg}/{total // 100 + 1} players={n[0]} optin={n[1]} optin_switchers={n[2]}",
            flush=True,
        )


def pull_attempts(db, pid):
    apage = (
        db.execute(
            "select max(page) from attempts_raw where player_id=?", (pid,)
        ).fetchone()[0]
        or 0
    ) + 1
    fails = 0
    while True:
        try:
            d = get(
                f"/player/{pid}/scoresstats?count=100&page={apage}&sortBy=0&order=1",
                GAP,
            )
        except RuntimeError:
            fails += 1  # some deep pages 500 permanently; skip and record the gap
            db.execute(
                "update screened set attempts_status=? where id=?",
                (f"partial:{apage}", pid),
            )
            if fails >= 3:
                return
            apage += 1
            continue
        if not isinstance(d, dict):  # 401 = opted out since the screen
            db.execute(
                "update screened set attempts_status=? where id=?", (str(d), pid)
            )
            db.commit()
            return
        for a in d.get("data", []):
            if a.get("leaderboard"):
                save_lb(db, a["leaderboard"])
        db.execute(
            "insert or replace into attempts_raw values(?,?,?)",
            (pid, apage, gzip.compress(json.dumps(d).encode())),
        )
        db.execute(
            "update screened set attempts_total=? where id=?",
            (d["metadata"]["total"], pid),
        )
        db.commit()
        if len(d.get("data", [])) < 100:
            db.execute(
                "update screened set attempts_status=coalesce(attempts_status, 'done') where id=?",
                (pid,),
            )
            db.commit()
            return
        apage += 1


def main():
    db = sqlite3.connect(DB, timeout=60)
    db.executescript(SCHEMA)
    if len(sys.argv) <= 3 or sys.argv[2] == "0":
        screen(db)
    todo = [
        r[0]
        for r in db.execute(
            "select id from screened where show_stats_public=1 and switcher=1 and attempts_status is null order by rowid"
        )
    ]
    k, n_workers = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (0, 1)
    todo = todo[k::n_workers]
    if k:
        time.sleep(5 * k)  # worker 0 runs the (already finished) screen step first
    for i, pid in enumerate(todo, 1):
        pull_attempts(db, pid)
        n = db.execute("select count(*) from attempts_raw").fetchone()[0]
        print(
            f"{time.strftime('%H:%M:%S')} switcher {i}/{len(todo)} attempt_pages={n}",
            flush=True,
        )
    print("DONE", flush=True)


if __name__ == "__main__":
    assert (
        is_switcher("1,512,256")
        and not is_switcher("256")
        and not is_switcher("0,256")
        and not is_switcher(None)
    )
    main()
