#!/usr/bin/env python3
"""PREREG s3-4: attempt logs -> runs, switch events, bins, exclusions. `prep.py OUT [screen.sqlite]`; env BLIND, SIM.

BLIND=1 (default) permutes each player's 15 bin labels (fixed seed): real rows, meaningless bin effects.
"""

import collections
import csv
import gzip
import hashlib
import json
import math
import os
import random
import sqlite3
import sys
import time

WEEK = 7 * 86400
WIN = 28 * WEEK
BLIP, RUN_N, RUN_SPAN = 20, 200, 4 * WEEK
MIN_CLEARS, MIN_LOG, MAX_FAILED_PAGES = 100, 12 * WEEK, 0.10
BINS = range(-7, 8)
BLIND = os.environ.get("BLIND", "1") != "0"
SEED = "beatsaber-prereg-2026-12-14"
HERE = os.path.dirname(os.path.abspath(__file__))
HMD = {d["value"]: d["name"] or d["key"] for d in json.load(open(f"{HERE}/hmd.json"))}
QUEST = {32, 256, 512, 513, 61}


def pair_group(a, b):
    """PREREG section 6 named pairs; anything else is its raw directed pair (pooled to 'other' if < 20)."""
    if (a, b) == (256, 512):
        return "Q2>Q3"
    if (a, b) == (512, 256):
        return "Q3>Q2"
    if (a, b) == (256, 513):
        return "Q2>Q3S"
    if a in (1, 16) and b == 256:
        return "Rift/RiftS>Q2"
    if a in QUEST and b == 64:
        return "Quest>Index"
    if a == 64 and b in QUEST:
        return "Index>Quest"
    if a == 512 and b in (66, 70):
        return "Q3>Beyond/PSVR2"
    return f"{HMD.get(a, a)}>{HMD.get(b, b)}"


def plat_class(p):
    return {"steam": "pc", "oculuspc": "pc", "oculus": "standalone"}.get(
        (p or "").split(",")[0], "unknown"
    )


def blind_perm(pid):
    if not BLIND:
        return {k: k for k in BINS}
    lab = list(BINS)
    random.Random(hashlib.sha256(f"{SEED}:{pid}".encode()).digest()).shuffle(lab)
    return dict(zip(BINS, lab))


def norm(a):
    """BeatLeader /scoresstats item -> flat attempt dict."""
    lb = a.get("leaderboard") or {}
    d = lb.get("difficulty") or {}
    return dict(
        id=a["id"],
        t=a.get("timepost") or a.get("timeset") or 0,
        hmd=a.get("hmd") or 0,
        end=a.get("endType"),
        acc=a.get("accuracy"),
        mode=d.get("modeName"),
        mods=a.get("modifiers") or "",
        stars=d.get("stars"),
        accr=d.get("accRating"),
        passr=d.get("passRating"),
        techr=d.get("techRating"),
        dur=d.get("duration") or (lb.get("song") or {}).get("duration"),
        time=a.get("time"),
        plat=a.get("platform"),
        lb=a.get("leaderboardId") or lb.get("id"),
    )


def runs(att):
    """Merged headset runs over attempts with hmd != 0; blips (< 20) dropped before merging."""
    raw = []
    for i, a in enumerate(att):
        if not a["hmd"]:
            continue
        if raw and raw[-1]["hmd"] == a["hmd"]:
            raw[-1]["idx"].append(i)
        else:
            raw.append({"hmd": a["hmd"], "idx": [i]})
    blips = {i for r in raw if len(r["idx"]) < BLIP for i in r["idx"]}
    merged = []
    for r in raw:
        if len(r["idx"]) < BLIP:
            continue
        if merged and merged[-1]["hmd"] == r["hmd"]:
            merged[-1]["idx"] += r["idx"]
        else:
            merged.append({"hmd": r["hmd"], "idx": list(r["idx"])})
    for r in merged:
        r["n"], r["t0"], r["t1"] = (
            len(r["idx"]),
            att[r["idx"][0]]["t"],
            att[r["idx"][-1]]["t"],
        )
        r["ok"] = r["n"] >= RUN_N and r["t1"] - r["t0"] >= RUN_SPAN
    return merged, blips


def player_events(att):
    """Switch events (qualifying run A then qualifying run B) with ±28w windows cut at neighbour midpoints."""
    rs, blips = runs(att)
    ev = [
        {"a": r0["hmd"], "b": r1["hmd"], "ts": r1["t0"]}
        for r0, r1 in zip(rs, rs[1:])
        if r0["ok"] and r1["ok"]
    ]
    for j, e in enumerate(ev):
        e["lo"] = max(
            e["ts"] - WIN, (ev[j - 1]["ts"] + e["ts"]) / 2 if j else -math.inf
        )
        e["hi"] = min(
            e["ts"] + WIN,
            (e["ts"] + ev[j + 1]["ts"]) / 2 if j + 1 < len(ev) else math.inf,
        )
    return ev, blips


def attempt_reason(a, i, blips, e):
    """First section-4 attempt exclusion that applies, or None."""
    for bad, why in (
        (not a["hmd"], "hmd=0"),
        (i in blips, f"blip run (<{BLIP})"),
        (a["mode"] != "Standard", "non-Standard mode"),
        (bool(a["mods"]), "modifiers"),
        (a["end"] == 5, "practice (endType 5)"),
        (not a["stars"], "no star rating"),
        (not (e["lo"] <= a["t"] < e["hi"]), "outside window (±28w / midpoint)"),
        (a["end"] not in (1, 2, 3, 4), "unknown endType"),
    ):
        if bad:
            return why
    return None


def process(pid, att, tally):
    """[(event, rows)] for every switch event of one player."""
    att.sort(key=lambda a: (a["t"], a["id"]))
    ev, blips = player_events(att)
    if not ev:
        tally["player: no switch event"] += 1
        return []
    out = []
    for j, e in enumerate(ev):
        rows, clears, e["tally"] = [], [0, 0], collections.Counter()
        for i, a in enumerate(att):
            r = attempt_reason(a, i, blips, e)
            if r:
                e["tally"]["attempt: " + r] += 1
                continue
            k = max(-7, min(7, math.floor((a["t"] - e["ts"]) / (4 * WEEK))))
            clears[k >= 0] += a["end"] == 1
            rows.append(
                (a, k, i, bool(a["dur"] and a["time"] and a["time"] >= 0.5 * a["dur"]))
            )
        e.update(
            j=j,
            n_pre=clears[0],
            n_post=clears[1],
            pair=pair_group(e["a"], e["b"]),
            raw=f"{HMD.get(e['a'], e['a'])}>{HMD.get(e['b'], e['b'])}",
        )
        e["drop"] = (
            "log starts < 12 weeks before switch"
            if att[0]["t"] > e["ts"] - MIN_LOG
            else f"< {MIN_CLEARS} eligible clears on a side"
            if min(clears) < MIN_CLEARS
            else ""
        )
        out.append((e, rows))
    return out


def sqlite_players(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=60)
    meta = {
        r[0]: r[1:]
        for r in db.execute(
            "select id, attempts_status, attempts_total, rank from screened"
        )
    }
    pages = dict(
        db.execute("select player_id, count(*) from attempts_raw group by player_id")
    )
    for pid in sorted(pages):
        att = {}
        for (body,) in db.execute(
            "select body from attempts_raw where player_id=?", (pid,)
        ):
            for a in json.loads(gzip.decompress(body)).get("data") or []:
                att[a["id"]] = norm(a)  # dedupe: pages can shift while paging
        status, total, rank = meta.get(pid, (None, None, None))
        npages = max(1, math.ceil((total or 0) / 100))
        yield dict(
            pid=pid,
            att=list(att.values()),
            status=status,
            failed=max(0, npages - pages[pid]) / npages,
            rank=rank,
            optin=1,
        )


def sim_players(path):
    for line in gzip.open(path, "rt"):
        p = json.loads(line)
        yield dict(
            pid=p["pid"], att=p["attempts"], status="done", failed=0.0, rank=0, optin=1
        )


def flags(pids, path):
    """Bot / banned flags from /player/{id}, cached in `path`; new players are fetched at 1 req / 2.5 s."""
    cache = json.load(open(path)) if os.path.exists(path) else {}
    todo = [p for p in pids if p not in cache]
    if todo:
        sys.path.insert(0, HERE)
        sys.argv = sys.argv[:1]  # crawl.py reads argv at import
        from crawl import get

        for p in todo:
            d = get(f"/player/{p}?stats=false", 2.5)
            cache[p] = (
                {k: d.get(k) for k in ("bot", "banned")}
                if isinstance(d, dict)
                else {"err": d}
            )
        json.dump(cache, open(path, "w"))
    return cache


COLS = [
    "pid",
    "ev",
    "first",
    "pair",
    "raw",
    "k",
    "t",
    "month",
    "lpr",
    "stars",
    "accr",
    "passr",
    "techr",
    "lb",
    "end",
    "acc",
    "y_clear",
    "y_sens",
    "plat",
    "cohort",
]


def write(out, players, tally, bad=lambda pid: None, prefix=""):
    """process() every player; write {prefix}analysis.csv.gz (one row per attempt x kept event) and side tables."""
    events, counts = [], collections.Counter()
    with gzip.open(f"{out}/{prefix}analysis.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for p in players:
            if p["status"] is None:
                tally["player: attempt log not yet downloaded"] += 1
                continue
            if p["failed"] > MAX_FAILED_PAGES:
                tally["player: > 10% attempt pages failed"] += 1
                continue
            res = process(p["pid"], p["att"], tally)
            if res and bad(p["pid"]):
                tally["player: " + bad(p["pid"])] += 1
                continue
            for e, _ in res:
                tally["event: " + (e["drop"] or "kept")] += 1
            kept = [r for r in res if not r[0]["drop"]]
            if kept:
                tally.update(
                    kept[0][0]["tally"]
                )  # attempt exclusions, counted for the primary event
            perm = blind_perm(p["pid"])
            q = len({e["pid"] for e in events}) + 1  # anonymised player index
            for n, (e, rows) in enumerate(kept):
                eid = f"{q}.{e['j']}"
                d = time.gmtime(e["ts"])
                cohort = f"{d.tm_year}Q{(d.tm_mon - 1) // 3 + 1}"
                plats = collections.Counter(
                    plat_class(a["plat"]) for a, k, *_ in rows if k >= 0
                )
                events.append(
                    dict(
                        pid=q,
                        ev=eid,
                        first=int(n == 0),
                        pair=e["pair"],
                        raw=e["raw"],
                        ts=e["ts"],
                        n_pre=e["n_pre"],
                        n_post=e["n_post"],
                        plat=plats.most_common(1)[0][0],
                        cohort=cohort,
                        rank=p["rank"],
                        optin=p["optin"],
                    )
                )
                for a, k, i, late in rows:
                    end = a["end"]
                    counts[(e["pair"], n == 0, k, end)] += 1
                    w.writerow(
                        [
                            q,
                            eid,
                            int(n == 0),
                            e["pair"],
                            e["raw"],
                            perm[k],
                            a["t"],
                            time.strftime("%Y-%m", time.gmtime(a["t"])),
                            round(math.log1p(i), 5),
                            a["stars"],
                            a["accr"],
                            a["passr"],
                            a["techr"],
                            a["lb"],
                            end,
                            round(100 * a["acc"], 4)
                            if end == 1 and a["acc"] is not None
                            else "",
                            {1: 1, 2: 0}.get(end, ""),
                            1
                            if end == 1
                            else 0
                            if end == 2 or (end in (3, 4) and late)
                            else "",
                            plat_class(a["plat"]),
                            cohort,
                        ]
                    )
    return events, counts


def save(out, events, counts, tally, prefix=""):
    """events/pairs/bin counts/exclusions CSVs. Pairs < 20 primary switchers pool to 'other' (s6)."""
    n = collections.Counter(e["pair"] for e in events if e["first"])
    alln = collections.Counter(e["pair"] for e in events)
    keep = {p for p, c in n.items() if c >= 20} | {"Q2>Q3", "Q3>Q2"}
    with open(f"{out}/{prefix}pairs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["pair", "primary_switchers", "all_switch_events", "model_group"])
        w.writerows(
            [p, n[p], alln[p], p if p in keep else "other"]
            for p in sorted(alln, key=lambda p: -alln[p])
        )
    with open(f"{out}/{prefix}events.csv", "w", newline="") as f:
        w = csv.DictWriter(f, [*events[0], "group"] if events else ["pid"])
        w.writeheader()
        w.writerows(
            {**e, "group": e["pair"] if e["pair"] in keep else "other"} for e in events
        )
    with open(
        f"{out}/{prefix}bin_counts.csv", "w", newline=""
    ) as f:  # real bins, counts only
        w = csv.writer(f)
        w.writerow(["pair", "first", "k_real", "endType", "n"])
        w.writerows(
            [p, int(fi), k, end, c]
            for (p, fi, k, end), c in sorted(counts.items(), key=str)
        )
    with open(f"{out}/{prefix}exclusions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["reason", "n"])
        w.writerows(sorted(tally.items()))
        w.writerow(
            ["primary events (first per player)", sum(e["first"] for e in events)]
        )


def pb_players(path):
    """Phase-1 PBs as attempts: every PB is a clear; practice = PBs so far (as in sim.py pb_only)."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    meta = {}
    for pid, prof, optin in db.execute(
        "select id, profile, show_stats_public from players"
    ):
        try:
            rank = json.loads(prof or "{}").get("rank")
        except ValueError:
            rank = None
        meta[pid] = (rank, optin or 0)
    by = collections.defaultdict(list)
    for r in db.execute(
        """select s.id, s.player_id, s.timeset, s.hmd, s.accuracy, s.modifiers, s.platform, s.leaderboard_id,
           l.mode, l.stars, l.acc_rating, l.pass_rating, l.tech_rating from scores s
           left join leaderboards l on l.id = s.leaderboard_id"""
    ):
        by[r[1]].append(
            dict(
                id=r[0],
                t=r[2],
                hmd=r[3] or 0,
                end=1,
                acc=r[4],
                mods=r[5] or "",
                plat=r[6],
                lb=r[7],
                mode=r[8],
                stars=r[9],
                accr=r[10],
                passr=r[11],
                techr=r[12],
                dur=None,
                time=None,
            )
        )
    for pid in sorted(by):
        rank, optin = meta.get(pid, (None, 0))
        yield dict(
            pid=pid, att=by[pid], status="done", failed=0.0, rank=rank, optin=optin
        )


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    tally = collections.Counter()
    json.dump(
        {"blind": BLIND, "sim": os.environ.get("SIM", ""), "time": time.time()},
        open(f"{out}/prep_meta.json", "w"),
    )
    if os.environ.get("SIM"):
        events, counts = write(out, sim_players(os.environ["SIM"]), tally)
        save(out, events, counts, tally)
        return
    src = (
        sys.argv[2]
        if len(sys.argv) > 2
        else os.path.expanduser("~/beatsaber/screen.sqlite")
    )
    cand = [
        p["pid"]
        for p in sqlite_players(src)
        if p["status"]
        and p["failed"] <= MAX_FAILED_PAGES
        and player_events(sorted(p["att"], key=lambda a: (a["t"], a["id"])))[0]
    ]
    fl = flags(cand, f"{out}/player_flags.json")
    bad = lambda pid: (
        "bot"
        if fl.get(pid, {}).get("bot")
        else "banned"
        if fl.get(pid, {}).get("banned")
        else None
    )
    events, counts = write(out, sqlite_players(src), tally, bad)
    save(out, events, counts, tally)
    pb_tally = collections.Counter()
    pb = os.path.expanduser(os.environ.get("PB_DB", "~/beatsaber/beatsaber.sqlite"))
    # PB-scaled count thresholds (PREREG deviation 2026-12-15): x0.113 PBs/attempt, x0.543 PBs/clear (pb_scale.py)
    global BLIP, RUN_N, MIN_CLEARS
    BLIP, RUN_N, MIN_CLEARS = 2, 23, 54
    events, counts = write(out, pb_players(pb), pb_tally, prefix="pb_")
    save(out, events, counts, pb_tally, prefix="pb_")


if __name__ == "__main__":
    main()
