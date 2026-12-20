#!/usr/bin/env bash
# Full PREREG pipeline on the analysis server. BLIND=1 (default) or BLIND=0; OUT defaults to ~/beatsaber/out (blinded: out_blind).
set -euo pipefail
cd "$(dirname "$0")"
export BLIND="${BLIND:-1}"
OUT="${OUT:-$HOME/beatsaber/$([ "$BLIND" = 0 ] && echo out || echo out_blind)}"
ENV="$HOME/micromamba/envs/bsr/bin"
mkdir -p "$OUT/tables" "$OUT/figs"
[ -f "$HOME/beatsaber/out/player_flags.json" ] && [ ! -f "$OUT/player_flags.json" ] && cp "$HOME/beatsaber/out/player_flags.json" "$OUT/"
echo "== prep (BLIND=$BLIND) -> $OUT"
python3 prep.py "$OUT" "${SCREEN_DB:-$HOME/beatsaber/screen.sqlite}"
echo "== power (counts only, before any outcome model)"
"$ENV/python" power.py "$OUT" "${POWER_REPS:-50}"
echo "== models"
"$ENV/Rscript" analysis.R "$OUT"
"$ENV/python" report.py "$OUT"
echo "== done: $OUT/RESULTS.md"
