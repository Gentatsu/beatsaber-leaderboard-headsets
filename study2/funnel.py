"""Count-only diagnosis of the eligibility shortfall. Never opens `outcome`."""
import collections, csv, gzip, sqlite3
import eligible as E
db = sqlite3.connect("file:scoresaber.sqlite?mode=ro", uri=True)
odb = sqlite3.connect("file:overlap.sqlite?mode=ro", uri=True)
known = {p for (p,) in odb.execute("select pid from ids")}
R = {r["map"]: (float(r["stars"]), float(r["accr"])) for r in csv.DictReader(gzip.open("ratings.csv.gz", "rt"))}
c, rej, share, seen = collections.Counter(), collections.Counter(), [], collections.Counter()
for (pid,) in db.execute("select id from players where total>=40").fetchall():
    att = E.attempts(db.execute("select sid,t,hmd,map,mods,end from meta where pid=?", (pid,)), R)
    c["players"] += 1
    ev = [(e, rows) for e, rows in E.prep.process(pid, att, collections.Counter()) if e["pair"] == "Q2>Q3"]
    if not ev: continue
    k = "S1 " if pid in known else "new "
    c[k + "any Q2>Q3 switch (runs 23+, 4 weeks)"] += 1
    best = collections.Counter()
    for e, _ in ev:
        w = [a for a in att if e["lo"] <= a["t"] < e["hi"] and a["hmd"] in (256, 512)]
        def m(f):
            n = [0, 0]
            for a in w:
                if f(a): n[a["t"] >= e["ts"]] += 1
            return min(n)
        best["all"] = max(best["all"], m(lambda a: True))
        best["standard"] = max(best["standard"], m(lambda a: a["mode"] == "Standard"))
        best["std, no mods"] = max(best["std, no mods"], m(lambda a: a["mode"] == "Standard" and not a["mods"]))
        best["std, no mods, clear"] = max(best["std, no mods, clear"], m(E.usable))
        best["rated"] = max(best["rated"], m(lambda a: E.usable(a) and a["rate"] is not None))
        if m(lambda a: True) >= 142:
            for a in w:
                seen["scores"] += 1
                seen["mode " + a["mode"]] += 1
                seen["mods"] += bool(a["mods"]); seen["end %s" % a["end"]] += 1
                seen["rated map"] += a["rate"] is not None
    for q, n in best.items():
        for th in (54, 142): c[f"{k}{q} >= {th} a side"] += n >= th
for x in sorted(c): print(x, c[x])
print(dict(seen))
keys = {x for (x,) in db.execute("select distinct map from meta")}
print("distinct maps", len(keys), "rated table", len(R), "rated maps present in downloads", len(keys & set(R)))
print("headset names", db.execute("select hmd,count(*) n from meta group by hmd order by n desc limit 14").fetchall())

