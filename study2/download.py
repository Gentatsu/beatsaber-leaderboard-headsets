#!/usr/bin/env python3
"""ScoreSaber best scores for the registered frame. `OSF_URL=https://osf.io/xxxxx download.py active|inactive`. Resumable.

Names, avatars, ranks and pp are discarded on receipt. Scores go to table `outcome`, which eligible.py never opens.
Prints counts only. At most 4 requests a second.
"""

import collections
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request

API = "https://scoresaber.com/api/v2"
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("SS_DB", f"{HERE}/scoresaber.sqlite")
MIN_TOTAL = 40  # the loosest analysis needs 20 scores a side, so shorter lists cannot qualify
BATCH, CAP = 5000, 100_000  # inactive players are added in batches, up to a cap
DIFF = {1: "Easy", 3: "Normal", 5: "Hard", 7: "Expert", 9: "ExpertPlus"}
lock, last = threading.Lock(), [0.0]


def get(path, gap=0.25):
    """Parsed JSON, or None after four failed tries."""
    for wait in (2, 10, 30, 60):
        with lock:
            time.sleep(max(0, last[0] + gap - time.time()))
            last[0] = time.time()
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "research-client/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                return None
            time.sleep(max(wait, int(e.headers.get("Retry-After") or 0) if str(e.headers.get("Retry-After") or 0).isdigit() else 0))
        except Exception:
            time.sleep(wait)
    return None


def slim(x):
    """API item -> ((id, time, headset name or '', map, mods, outcome), (id, score, max score))."""
    s, lb = x["score"], x["leaderboard"]
    d = lb["difficulty"]
    mode = re.sub("^Solo", "", d.get("gameMode") or "")
    key = f"{lb['map']['hash'].upper()}|{mode}|{DIFF.get(d.get('difficulty'), d.get('difficulty'))}"
    t = int(dt.datetime.fromisoformat(s["createdAt"].replace("Z", "+00:00")).timestamp())
    hmd = (s.get("device") or {}).get("hmd") or ""
    return (
        (s["id"], t, hmd, key, ",".join(s.get("mods") or []), s.get("playOutcome") or ""),
        (s["id"], s.get("unmodifiedScore"), lb.get("maxScore")),
    )


def player(pid, fetch=get):
    """(total, pages, failed pages, meta rows, outcome rows). Short lists stop after page 1 and keep no rows."""
    q = f"/players/{pid}/scores?limit=100&sort=oldest&page="
    first = fetch(q + "1")
    if first is None:
        return None, 1, 1, [], []
    total = first["metadata"]["totalItems"]
    if total < MIN_TOTAL:
        return total, 1, 0, [], []
    n, bad, meta, out = -(-total // 100), 0, {}, {}
    for p in range(1, n + 1):
        d = first if p == 1 else fetch(q + str(p))
        if d is None:
            bad += 1
            continue
        for x in d["data"]:
            a, b = slim(x)
            meta[a[0]], out[b[0]] = a, b
    return total, n, bad, list(meta.values()), list(out.values())


def connect(path):
    db = sqlite3.connect(path)
    db.executescript("""
      create table if not exists run(osf text, started text, frame text);
      create table if not exists listing(frame text, page int, ok int, primary key(frame, page));
      create table if not exists players(id text primary key, pos int, frame text, banned int, done int default 0,
        total int, pages int, bad int);
      create table if not exists meta(pid text, sid int, t int, hmd text, map text, mods text, end text, primary key(pid, sid)) without rowid;
      create table if not exists outcome(sid int primary key, score int, maxscore int);
    """)
    return db


def list_players(db, frame, fetch=get, want=None):
    """Store IDs in listing order. Pages are requested once; a failed page is retried on the next start."""
    extra = "&includeInactive=true" if frame == "inactive" else ""
    page = (db.execute("select max(page) from listing where frame=? and ok=1", (frame,)).fetchone()[0] or 0) + 1
    new = 0
    while want is None or new < want:
        d = fetch(f"/players?limit=100&page={page}{extra}")
        if d is None:
            raise SystemExit(f"listing page {page} failed; start again to resume")
        for j, x in enumerate(d["data"]):
            if frame == "active" or x.get("inactive"):
                new += db.execute(
                    "insert or ignore into players(id, pos, frame, banned) values(?,?,?,?)",
                    (x["id"], page * 100 + j, frame, int(bool(x.get("banned")))),
                ).rowcount
        db.execute("insert or replace into listing values(?,?,1)", (frame, page))
        db.commit()
        if page >= d["metadata"]["totalPages"]:
            break
        page += 1
    return new


def crawl(db, fetch=get, workers=4):
    todo = [r[0] for r in db.execute("select id from players where done=0 and banned=0 order by pos")]
    c = collections.Counter()
    with cf.ThreadPoolExecutor(workers) as ex:
        for i in range(0, len(todo), 200):
            jobs = {ex.submit(player, p, fetch): p for p in todo[i : i + 200]}
            for f in cf.as_completed(jobs):
                total, pages, bad, meta, out = f.result()
                db.executemany("insert or replace into meta values(?,?,?,?,?,?,?)", [(jobs[f], *m) for m in meta])
                db.executemany("insert or replace into outcome values(?,?,?)", out)
                db.execute("update players set done=1,total=?,pages=?,bad=? where id=?", (total, pages, bad, jobs[f]))
                c["players"] += 1
                c["pages"] += pages
                c["failed pages"] += bad
                c["scores kept"] += len(meta)
            db.commit()
            print(time.strftime("%F %T"), f"{c['players']}/{len(todo)}", dict(c), flush=True)


def main(frame):
    osf = os.environ.get("OSF_URL", "")
    if not re.fullmatch(r"https://osf\.io/\w{5,}/?", osf):
        raise SystemExit("Refusing to run: set OSF_URL to the registration. No data before registration.")
    db = connect(DB)
    db.execute("insert into run values(?,?,?)", (osf, time.strftime("%FT%TZ", time.gmtime()), frame))
    db.commit()
    if frame == "active":
        print("new players", list_players(db, frame))
    else:
        had = db.execute("select count(*) from players where frame='inactive'").fetchone()[0]
        if had >= CAP:
            raise SystemExit("inactive cap reached")
        print("new inactive players", list_players(db, frame, want=BATCH))
    crawl(db)


if __name__ == "__main__":
    main(sys.argv[1])
