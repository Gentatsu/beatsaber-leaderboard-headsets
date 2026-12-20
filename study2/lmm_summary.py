import collections
import csv
import glob
import os
import statistics as st

D = os.path.expanduser("~/beatsaber/study2/")
for f in sorted(glob.glob(D + "bias.*.1.csv")):
    R = collections.defaultdict(list)
    for r in csv.DictReader(open(f)):
        if r["delta"] == "0.0":
            R[r["design"][0]].append(float(r["rows"]))
    print(
        os.path.basename(f),
        "surviving share of window clears",
        round(st.mean(R["1"]) / st.mean(R["0"]), 3),
    )
for k in ("real0", "sim1", "sim3", "sim2", "pool"):
    p = D + f"lmm.{k}.log"
    if not os.path.exists(p):
        continue
    for kind in ("best", "all"):
        v = [
            list(map(float, x.split(",")[3:]))
            for x in open(p)
            if x.startswith("RES") and f",{kind}," in x
        ]
        if len(v) < 3:
            continue
        t = 0 if k == "pool" else 0.25
        e = [x[1] - t for x in v]
        print(
            k,
            kind,
            len(v),
            f"bias {st.mean(e):+.3f} mc {st.stdev(e) / len(e) ** 0.5:.3f} meanSE {st.mean(x[2] for x in v):.3f} sd {st.stdev(e):.3f} cover {st.mean(abs(a) < 1.96 * x[2] for a, x in zip(e, v)):.2f}",
        )
