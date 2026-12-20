#!/usr/bin/env python3
"""Polite, resumable BeatLeader crawler: random active players -> PB score histories (+ public attempt logs)."""

import gzip
import json
import random
import sqlite3
import sys
import time
import urllib.error
import urllib.request

API = "https://api.beatleader.com"
UA = "beatsaber-hardware-research/0.1 (academic, aggregate-only)"
MIN_GAP = 0.35  # <= ~29 req/10s; documented limit is 50/10s on GET:/*
PLAYERS_GAP = 2.0  # /players is limited to 10/10s
ACTIVE_SECS = 90 * 86400
TARGET = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
DB = sys.argv[1] if len(sys.argv) > 1 else "beatsaber.sqlite"

_last = 0.0


def get(path, gap=MIN_GAP):
    global _last
    for attempt in range(8):
        wait = _last + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _last = time.time()
        req = urllib.request.Request(
            API + path, headers={"User-Agent": UA, "Accept-Encoding": "gzip"}
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                rem = r.headers.get("x-rate-limit-remaining")
                if rem is not None and int(rem) < 3:
                    time.sleep(10)
                return json.loads(body) if body else None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After") or 15) + 1)
                continue
            if e.code in (401, 403, 404):
                return e.code
            if e.code >= 500 and attempt >= 3:
                break  # persistent server error on this page
            time.sleep(2**attempt)
        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
            json.JSONDecodeError,
        ):
            time.sleep(2**attempt)
    raise RuntimeError(f"giving up on {path}")


SCHEMA = """
create table if not exists players(id text primary key, sampled_at int, profile text, all_hmds text,
  top_hmd int, show_stats_public int, first_score int, n_scores int, pages_done int default 0,
  scores_done int default 0, attempts_status text);
create table if not exists scores(id int primary key, player_id text, leaderboard_id text, timeset int,
  accuracy real, base_score int, modified_score int, modifiers text, pp real, hmd int, controller int,
  platform text, missed int, bad_cuts int, bomb_cuts int, walls_hit int, pauses int, full_combo int,
  max_combo int, replay text, imp_timeset int, imp_accuracy real, imp_score int);
create table if not exists leaderboards(id text primary key, song_hash text, song_name text, mapper text,
  bpm real, duration real, difficulty text, mode text, status int, stars real, pass_rating real,
  acc_rating real, tech_rating real, predicted_acc real, njs real, nps real, notes int,
  ranked_time int, qualified_time int, nominated_time int);
create table if not exists attempts_raw(player_id text, page int, body blob, primary key(player_id, page));
create table if not exists sample_pages(page int primary key);
create index if not exists scores_player on scores(player_id, timeset);
"""


def sample_players(db):
    have = db.execute("select count(*) from players").fetchone()[0]
    if have >= TARGET:
        return
    meta = get(f"/players?count=1&activityPeriod={ACTIVE_SECS}", PLAYERS_GAP)[
        "metadata"
    ]
    pages = list(range(1, meta["total"] // 50 + 2))
    random.seed(20261214)
    random.shuffle(pages)
    done = {r[0] for r in db.execute("select page from sample_pages")}
    for pg in pages:
        if have >= TARGET:
            break
        if pg in done:
            continue
        d = get(
            f"/players?count=50&page={pg}&activityPeriod={ACTIVE_SECS}", PLAYERS_GAP
        )
        # ponytail: take ~10 random players per page (not all 50) so the sample spreads over the skill range
        rows = random.sample(d["data"], min(10, len(d["data"])))
        for p in rows:
            if have >= TARGET:
                break
            if db.execute(
                "insert or ignore into players(id, sampled_at) values(?,?)",
                (p["id"], int(time.time())),
            ).rowcount:
                have += 1
        db.execute("insert into sample_pages values(?)", (pg,))
        db.commit()
        print(f"sampled {have}/{TARGET}", flush=True)


def save_lb(db, lb):
    d, s = lb["difficulty"], lb["song"]
    db.execute(
        "insert or replace into leaderboards values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            lb["id"],
            s.get("hash"),
            s.get("name"),
            s.get("mapper"),
            s.get("bpm"),
            s.get("duration"),
            d.get("difficultyName"),
            d.get("modeName"),
            d.get("status"),
            d.get("stars"),
            d.get("passRating"),
            d.get("accRating"),
            d.get("techRating"),
            d.get("predictedAcc"),
            d.get("njs"),
            d.get("nps"),
            d.get("notes"),
            d.get("rankedTime"),
            d.get("qualifiedTime"),
            d.get("nominatedTime"),
        ),
    )


def crawl_player(db, pid):
    row = db.execute(
        "select profile, pages_done, show_stats_public, attempts_status from players where id=?",
        (pid,),
    ).fetchone()
    if row[0] is None:
        prof = get(f"/player/{pid}")
        if not isinstance(prof, dict):
            db.execute(
                "update players set profile='{}', scores_done=1, attempts_status='gone' where id=?",
                (pid,),
            )
            db.commit()
            return
        ss, ps = prof.get("scoreStats") or {}, prof.get("profileSettings") or {}
        slim = {
            k: prof.get(k)
            for k in ("platform", "country", "pp", "rank", "level", "role")
        }
        db.execute(
            "update players set profile=?, all_hmds=?, top_hmd=?, show_stats_public=?, first_score=?, n_scores=? where id=?",
            (
                json.dumps(slim),
                ss.get("allHMDs"),
                ss.get("topHMD"),
                int(bool(ps.get("showStatsPublic"))),
                ss.get("firstScoreTime"),
                ss.get("totalPlayCount"),
                pid,
            ),
        )
        db.commit()
        row = db.execute(
            "select profile, pages_done, show_stats_public, attempts_status from players where id=?",
            (pid,),
        ).fetchone()
    page = row[1] + 1
    while True:
        d = get(
            f"/player/{pid}/scores?count=100&page={page}&sortBy=date&order=1&includeIO=true"
        )
        data = d.get("data", []) if isinstance(d, dict) else []
        for s in data:
            save_lb(db, s["leaderboard"])
            imp = s.get("scoreImprovement") or {}
            db.execute(
                "insert or replace into scores values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    s["id"],
                    pid,
                    s["leaderboardId"],
                    int(s["timeset"]),
                    s["accuracy"],
                    s["baseScore"],
                    s["modifiedScore"],
                    s["modifiers"],
                    s["pp"],
                    s["hmd"],
                    s["controller"],
                    s.get("platform"),
                    s["missedNotes"],
                    s["badCuts"],
                    s["bombCuts"],
                    s["wallsHit"],
                    s["pauses"],
                    int(s["fullCombo"]),
                    s["maxCombo"],
                    s.get("replay"),
                    int(imp["timeset"]) if imp.get("timeset") else None,
                    imp.get("accuracy"),
                    imp.get("score"),
                ),
            )
        db.execute("update players set pages_done=? where id=?", (page, pid))
        db.commit()
        if len(data) < 100:
            break
        page += 1
    # full attempt log (every play, not just PBs) is public only for players who opted in
    if row[2] and row[3] != "done":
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
                    f"/player/{pid}/scoresstats?count=100&page={apage}&sortBy=0&order=1"
                )
            except RuntimeError:
                fails += 1  # some deep pages 500 permanently; skip them
                db.execute("update players set attempts_status=? where id=?", (f"partial:{apage}", pid))
                if fails >= 3:
                    break
                apage += 1
                continue
            if not isinstance(d, dict):
                db.execute(
                    "update players set attempts_status=? where id=?", (str(d), pid)
                )
                break
            db.execute(
                "insert or replace into attempts_raw values(?,?,?)",
                (pid, apage, gzip.compress(json.dumps(d).encode())),
            )
            db.commit()
            if len(d.get("data", [])) < 100:
                db.execute(
                    "update players set attempts_status='done' where id=?", (pid,)
                )
                break
            apage += 1
    db.execute("update players set scores_done=1 where id=?", (pid,))
    db.commit()


def main():
    db = sqlite3.connect(DB)
    db.executescript(SCHEMA)
    sample_players(db)
    todo = [
        r[0]
        for r in db.execute("select id from players where scores_done=0 order by rowid")
    ]
    for i, pid in enumerate(todo, 1):
        try:
            crawl_player(db, pid)
        except RuntimeError as e:
            print(f"skip {pid}: {e}", flush=True)  # left scores_done=0, retried on next run
        n = db.execute("select count(*) from scores").fetchone()[0]
        print(
            f"{time.strftime('%H:%M:%S')} player {i}/{len(todo)} scores={n}", flush=True
        )
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
