#!/usr/bin/env python3
"""Count-only ScoreSaber v2 probe. Each response is reduced to (timestamp, headset) on receipt; only that
and a random player index (no ID) are written to ss_counts.jsonl.

`ss_counts.py N_PLAYERS SEED`. Never reads score, accuracy, pp, rank or playOutcome. < 5 requests/s.
"""

import collections
import json
import random
import sys
import time
import urllib.error
import urllib.request

API = "https://scoresaber.com/api"
Q2, Q3 = "Quest 2", "Quest 3"
calls = 0
limits = {}


def get(path):
    global calls
    for wait in (2, 10, 30, 60):
        time.sleep(0.3)
        calls += 1
        try:
            req = urllib.request.Request(
                API + path, headers={"User-Agent": "research-client/1.0"}
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                limits.update(
                    {k: v for k, v in r.headers.items() if "ratelimit" in k.lower()}
                )
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                return {"error": e.code}
            time.sleep(wait)
        except Exception:
            time.sleep(wait)
    return {"error": "gave up"}


def rows(pid, mode, seconds=False):
    """[(timestamp, headset)] for one player; mode '' = default listing, 'all' = every stored attempt."""
    out = []
    for page in range(1, 400):
        q = f"/v2/players/{pid}/scores?limit=100&sort=oldest&page={page}" + (
            f"&personalBest={mode}" if mode else ""
        )
        d = get(q)
        if "data" not in d:
            return out, d.get("error")
        for x in d["data"]:
            s = x["score"]
            hmd = (s.get("device") or {}).get("hmd") or f"legacy{s.get('legacyHmdId')}"
            out.append((s["createdAt"] if seconds else s["createdAt"][:16], hmd))
        if len(d["data"]) < 100:
            return out, None
    return out, "page cap"


def main(n, seed):
    rng = random.Random(seed)
    by_month = collections.defaultdict(collections.Counter)
    t0 = time.time()
    for pg in rng.sample(range(1, 739), n):
        pl = get(f"/players?page={pg}").get("players") or []
        if not pl:
            continue
        pid = rng.choice(pl)["id"]
        del pl
        best, e1 = rows(pid, "")
        every, e2 = rows(pid, "all")
        for name, r in (("best", best), ("all", every)):
            for m, _ in r:
                by_month[m[:7]][name] += 1
        with open(__file__.replace(".py", ".jsonl"), "a") as f:
            f.write(json.dumps({"seed": seed, "err": [e1, e2], "best": best, "all": every}) + "\n")
        hm = collections.Counter(h for _, h in every)
        print(
            f"best {len(best)} all {len(every)} err {e1}/{e2} headsets {dict(hm.most_common(4))}",
            flush=True,
        )
    print("month best all")
    for m in sorted(by_month):
        print(m, by_month[m]["best"], by_month[m]["all"])
    print(
        f"requests {calls} in {time.time() - t0:.0f}s; rate-limit headers {limits}; {time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime())}"
    )


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
