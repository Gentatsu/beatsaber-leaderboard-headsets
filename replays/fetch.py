#!/usr/bin/env python3
"""Pilot fetch (runs on the analysis server): for sampled Q2>Q3 switchers, list BeatLeader PB scores and download
up to K .bsor replays per side within 12 weeks of the switch. Resumable; <=2 req/s. Private: holds player IDs."""

import csv
import json
import os
import random
import time
import urllib.request

D = os.path.expanduser("~/beatsaber/replays")
API = "https://api.beatleader.com/player/{}/scores?sortBy=date&order=desc&count=100&page={}"
UA = {"User-Agent": "research-client/1.0"}
WEEK, N_PLAYERS, K, SEED = 7 * 86400, 50, 10, "replay-pilot-2026-12-18"
_last = [0.0]


def get(url):
    for attempt in range(4):
        time.sleep(max(0, _last[0] + 0.5 - time.time()))  # <= 2 req/s
        _last[0] = time.time()
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, headers=UA), timeout=60
            ) as r:
                return r.read()
        except Exception as e:
            if getattr(e, "code", None) == 404:
                return None
            time.sleep(5 * 2**attempt)
    return None


def scores(pid, since):
    path = f"{D}/scores/{pid}.json"
    if os.path.exists(path):
        return json.load(open(path))
    out, page = [], 1
    while True:
        body = get(API.format(pid, page))
        data = json.loads(body).get("data") or [] if body else []
        out += [
            dict(
                id=s["id"],
                t=int(s["timeset"]),
                hmd=s["hmd"],
                replay=s["replay"],
                mods=s["modifiers"],
                mode=s["leaderboard"]["difficulty"].get("modeName"),
                acc=s["accuracy"],
            )
            for s in data
        ]
        if len(data) < 100 or int(data[-1]["timeset"]) < since:
            break
        page += 1
    os.makedirs(f"{D}/scores", exist_ok=True)
    json.dump(out, open(path, "w"))
    return out


def main():
    events = json.load(open(f"{D}/events.json"))
    first = {}
    for e in sorted(events, key=lambda e: e["ts"]):
        first.setdefault(e["player"], e)  # one event per player
    pick = sorted(first.values(), key=lambda e: e["player"])
    random.Random(SEED).shuffle(pick)
    pick = pick[:N_PLAYERS]
    os.makedirs(f"{D}/bsor", exist_ok=True)
    rows = []
    for q, e in enumerate(pick, 1):
        ts = e["ts"]
        ss = scores(e["player"], ts - 12 * WEEK)
        for side, hmd, lo, hi in (
            ("before", 256, ts - 12 * WEEK, ts),
            ("after", 512, ts, ts + 12 * WEEK),
        ):
            ok = [
                s
                for s in ss
                if s["hmd"] == hmd
                and lo <= s["t"] < hi
                and s["replay"]
                and not s["mods"]
                and s["mode"] == "Standard"
            ]
            ok.sort(key=lambda s: s["id"])
            random.Random(f"{SEED}:{e['player']}:{side}").shuffle(ok)
            for s in ok[:K]:
                f = f"{D}/bsor/{s['id']}.bsor"
                if not os.path.exists(f):
                    b = get(s["replay"])
                    if not b:
                        continue
                    open(f + ".part", "wb").write(b)
                    os.replace(f + ".part", f)
                rows.append(
                    dict(q=q, side=side, score=s["id"], t=s["t"] - ts, acc=s["acc"])
                )
        print(q, "players done", len(rows), "replays", flush=True)
    with open(f"{D}/manifest.csv", "w") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
