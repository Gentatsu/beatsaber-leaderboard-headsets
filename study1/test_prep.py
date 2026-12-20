"""Self-check for prep.py run/switch/window logic on a toy player. `python3 test_prep.py`."""

import collections
import os

os.environ["BLIND"] = "0"
import prep

W = prep.WEEK


def att(hmd, t0_week, n, weeks, start_id):
    return [
        dict(
            id=start_id + i,
            t=int((t0_week + weeks * i / n) * W),
            hmd=hmd,
            end=1,
            acc=0.9,
            mode="Standard",
            mods="",
            stars=5.0,
            accr=5.0,
            passr=5.0,
            techr=5.0,
            dur=100,
            time=100,
            plat="oculus",
            lb="x",
        )
        for i in range(n)
    ]


# Q2 30 weeks, 10-attempt Rift blip, Q2 again, then Q3 30 weeks, then Index 10 weeks (Q3 -> Index is a 2nd switch)
a = (
    att(256, 0, 400, 20, 0)
    + att(1, 20, 10, 0.1, 1000)
    + att(256, 20.2, 300, 10, 2000)
    + att(512, 31, 600, 30, 3000)
    + att(64, 61, 300, 10, 4000)
)
ev, blips = prep.player_events(sorted(a, key=lambda x: x["t"]))
assert len(blips) == 10
assert [(e["a"], e["b"]) for e in ev] == [(256, 512), (512, 64)]
assert (
    ev[0]["ts"] == 31 * W and ev[0]["lo"] == 3 * W and ev[0]["hi"] == (31 + 61) / 2 * W
)
tally = collections.Counter()
(e1, rows1), (e2, _) = prep.process("p", a, tally)
assert e1["pair"] == "Q2>Q3" and e2["pair"] == "Quest>Index" and not e1["drop"]
assert (
    all(-7 <= k <= 6 for _, k, *_ in rows1)
    and e1["tally"]["attempt: blip run (<20)"] == 10
)
assert (
    prep.pair_group(16, 256) == "Rift/RiftS>Q2"
    and prep.pair_group(512, 70) == "Q3>Beyond/PSVR2"
)
prep.BLIND = True
p = prep.blind_perm("x")
assert (
    sorted(p.values()) == list(prep.BINS)
    and p == prep.blind_perm("x")
    and p != prep.blind_perm("y")
)
print("ok")
