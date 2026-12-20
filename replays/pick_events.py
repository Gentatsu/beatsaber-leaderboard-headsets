#!/usr/bin/env python3
"""Study 1 Q2>Q3 switch events (via prep.py) -> replays/events.json on the analysis server. Private: holds player IDs."""
import json, os, sys
sys.path.insert(0, os.path.expanduser("~/beatsaber/code"))
import prep, collections

out, tally = [], collections.Counter()
for p in prep.sqlite_players(os.path.expanduser("~/beatsaber/screen.sqlite")):
    for e, rows in prep.process(p["pid"], p["att"], tally):
        if (e["a"], e["b"]) == (256, 512) and not e["drop"]:
            withrep = sum(1 for a in p["att"] if a.get("replay"))
            out.append(dict(player=p["pid"], ts=e["ts"], lo=e["lo"], hi=e["hi"], j=e["j"]))
os.makedirs(os.path.expanduser("~/beatsaber/replays"), exist_ok=True)
json.dump(out, open(os.path.expanduser("~/beatsaber/replays/events.json"), "w"))
print(len(out), "Q2>Q3 events,", len({e["player"] for e in out}), "players")
