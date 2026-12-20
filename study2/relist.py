#!/usr/bin/env python3
"""Not in the registration: re-read the active listing for players the single registered pass missed, then download them.

The listing order shifts between pages, so one pass skips some players. Uses the registered functions unchanged.
Prints counts only. Safe to rerun.
"""

import download as d


def relist(db, fetch=d.get, passes=5):
    for n in range(1, passes + 1):
        page = new = 0
        while True:
            page += 1
            r = fetch(f"/players?limit=100&page={page}")
            if r is None:
                raise SystemExit(f"listing page {page} failed; start again")
            for j, x in enumerate(r["data"]):
                new += db.execute(
                    "insert or ignore into players(id, pos, frame, banned) values(?,?,'active',?)",
                    (x["id"], page * 100 + j, int(bool(x.get("banned")))),
                ).rowcount
            db.commit()
            if page >= r["metadata"]["totalPages"]:
                break
        have = db.execute("select count(*) from players").fetchone()[0]
        print(
            f"pass {n}: listed {r['metadata']['totalItems']}, new {new}, stored {have}",
            flush=True,
        )
        if new == 0:
            break


if __name__ == "__main__":
    # check: a player hidden by the first pass is added by a later one, existing rows are untouched
    t = d.connect(":memory:")
    t.execute(
        "insert into players(id, pos, frame, banned, done) values('a',100,'active',0,1)"
    )
    seen = iter([["a", "a"], ["a", "b"], ["a", "b"]])
    relist(
        t,
        lambda _: {
            "data": [{"id": i} for i in next(seen)],
            "metadata": {"totalPages": 1, "totalItems": 2},
        },
        1,
    )
    relist(
        t,
        lambda _: {
            "data": [{"id": i} for i in next(seen)],
            "metadata": {"totalPages": 1, "totalItems": 2},
        },
        2,
    )
    assert t.execute("select id, done from players order by id").fetchall() == [
        ("a", 1),
        ("b", 0),
    ]
    print("self-check ok", flush=True)

    db = d.connect(d.DB)
    relist(db)
    d.crawl(db)
    print(
        "finished",
        db.execute("select count(*), sum(done), sum(bad) from players").fetchone(),
    )
