#!/usr/bin/env python3
"""Refetch missing attempt pages for players over prep.py's 10% failed-page cut. `recrawl.py screen.sqlite K N` (shard K of N)."""

import gzip
import json
import math
import sqlite3
import sys
import time
import urllib.error
import urllib.request

sys.argv, ARGS = sys.argv[:1], sys.argv[1:]  # crawl.py reads argv at import
from crawl import API, UA, save_lb  # noqa: E402

GAP = 0.75  # per worker; 3 workers <= 40 req/10s
PASSES = 4  # one pass over every missing page, then retry passes on the failures


def todo(db):
    pages = {}
    for pid, p in db.execute("select player_id, page from attempts_raw"):
        pages.setdefault(pid, set()).add(p)
    out = []
    for pid, total in db.execute(
        "select id, attempts_total from screened where show_stats_public=1 and switcher=1"
    ):
        n = max(1, math.ceil((total or 0) / 100))
        have = pages.get(pid, set())
        if pid in pages and (n - len(have)) / n > 0.10:
            out.append((pid, [p for p in range(1, n + 1) if p not in have]))
    return out


_last = 0.0


def once(path):
    """Single try (first pass): a 5xx fails fast instead of crawl.get's ~15 s of retries; 429 still waits."""
    global _last
    while True:
        time.sleep(max(0, _last + GAP - time.time()))
        _last = time.time()
        req = urllib.request.Request(
            API + path, headers={"User-Agent": UA, "Accept-Encoding": "gzip"}
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                return json.loads(
                    gzip.decompress(body)
                    if r.headers.get("Content-Encoding") == "gzip"
                    else body
                )
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(int(e.headers.get("Retry-After") or 15) + 1)
                continue
            raise RuntimeError(path) from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            raise RuntimeError(path) from e


def main():
    path, k, n = ARGS[0], int(ARGS[1]), int(ARGS[2])
    db = sqlite3.connect(path, timeout=120)
    left = [(pid, p) for pid, missing in todo(db)[k::n] for p in missing]
    print(f"shard {k}/{n}: {len(left)} pages", flush=True)
    for rnd in range(PASSES):
        if rnd:
            time.sleep(300 * rnd)  # back off 5, 10, 15 min before each retry pass
        failed = []
        for pid, page in left:
            url = f"/player/{pid}/scoresstats?count=100&page={page}&sortBy=0&order=1"
            try:
                d = once(url)
            except (
                RuntimeError
            ):  # fail fast; the pass-level backoff below retries it later
                failed.append((pid, page))
                continue
            if not isinstance(d, dict):
                continue
            for a in d.get("data", []):
                if a.get("leaderboard"):
                    save_lb(db, a["leaderboard"])
            db.execute(
                "insert or replace into attempts_raw values(?,?,?)",
                (pid, page, gzip.compress(json.dumps(d).encode())),
            )
            db.commit()
        print(
            f"{time.strftime('%H:%M:%S')} pass {rnd + 1}: {len(left) - len(failed)}/{len(left)} recovered",
            flush=True,
        )
        left = failed
        if not left:
            break
    print(f"DONE, {len(left)} pages still failing", flush=True)


if __name__ == "__main__":
    main()
