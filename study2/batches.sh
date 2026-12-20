#!/bin/bash
# Registered stopping rule: inactive players, 5,000 at a time, until 300 eligible, 100,000 added, or the listing ends.
cd ~/beatsaber/study2 || exit 1
P=~/micromamba/envs/bsr/bin/python
export OSF_URL=https://osf.io/8kvem
for b in $(seq 1 25); do
  $P -u download.py inactive > run/inactive-$b.log 2>&1 || { echo "batch $b stopped: $(tail -1 run/inactive-$b.log)"; break; }
  $P eligible.py run/batch-$b > run/eligible-$b.log 2>&1 || { echo "count $b failed"; break; }
  N=$($P -c "import json;print(json.load(open('run/batch-$b/counts.json'))['eligible_switchers'])")
  echo "$(date -u +%FT%TZ) batch $b: $(head -1 run/inactive-$b.log); $(tail -1 run/inactive-$b.log); eligible $N"
  grep -q "new inactive players 0$" run/inactive-$b.log && { echo "listing ended"; break; }
  [ "$N" -ge 300 ] && { echo "reached 300"; break; }
done
echo finished
