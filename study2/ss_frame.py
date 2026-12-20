#!/usr/bin/env python3
"""Count-only yield of qualifying Quest 2 -> Quest 3 switchers per sampling frame. `ss_frame.py active|everyone N SEED`.

Keeps timestamps and headsets only, in memory. A player is read in full only if a Quest 3 is in their latest 100 scores.
"""

import collections
import random
import sys
import time

import ss_counts
from ss_summary import Q3, switch

RULES = {
    "20 a side": (2, 20, 20),
    "54 a side": (2, 23, 54),
    "100 a side": (2, 100, 100),
}


def page(rng, total, extra, c):
    """Five random players from one random listing page, as (position in the rank-ordered listing, id)."""
    pg = rng.randrange(1, total // 100 + 1)
    d = ss_counts.get(f"/v2/players?limit=100&page={pg}{extra}").get("data")
    c["pages" if d else "failed pages"] += 1
    return [(pg * 100 / total, x["id"]) for x in rng.sample(d, min(5, len(d)))] if d else []


def main(frame, n, seed):
    rng = random.Random(f"{frame}{seed}")
    extra = "&includeInactive=true" if frame == "everyone" else ""
    total = ss_counts.get(f"/v2/players/count?x=1{extra}")["count"]
    c = collections.Counter()
    sides = []
    t0 = time.time()
    queue = []
    while c['players'] + c['no scores page'] < n:
        if not queue:
            queue = page(rng, total, extra, c)
            continue
        pos, pid = queue.pop()
        d = ss_counts.get(f"/v2/players/{pid}/scores?limit=100&sort=recent").get("data")
        if d is None:
            c["no scores page"] += 1
            continue
        heads = [
            (
                x["score"]["createdAt"][:16],
                (x["score"].get("device") or {}).get("hmd")
                or f"legacy{x['score'].get('legacyHmdId')}",
            )
            for x in d
        ]
        del d
        c["players"] += 1
        if c["players"] % 100 == 0:
            print(dict(c), flush=True)
        c["full first page"] += len(heads) == 100
        c["played since 2023-12"] += any(t >= "2023-12" for t, _ in heads)
        if sum(h in Q3 for _, h in heads) < 10:
            continue
        c["Quest 3 in latest 100"] += 1
        rows, _ = ss_counts.rows(pid, "")
        for name, r in RULES.items():
            e = switch(rows, *r)
            c[name] += e is not None
            if e and name == "20 a side":
                sides.append((round(pos, 2), *e[1:]))
    print(
        f"{frame}: frame {total}; {dict(c)}; (listing position, scores per side) in +-28 weeks {sides}; "
        f"requests {ss_counts.calls} in {time.time() - t0:.0f}s; {time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime())}"
    )


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
