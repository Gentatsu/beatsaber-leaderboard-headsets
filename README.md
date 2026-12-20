# Headset switching in Beat Saber: analysis code

Code for "Can Public Leaderboards Answer Hardware Questions? Two Within-Player Studies of Headset Switching in Beat Saber" (Naval Bhandari, 2026). Study 2 registration: https://osf.io/8kvem.

## Folders

- `study1/` - Study 1 (BeatLeader attempt logs): crawling, switch detection, models, report. `PREREG.md` is the analysis plan. `results/` holds the aggregate output tables.
- `study2/` - Study 2 (ScoreSaber personal bests, preregistered): download, count-only eligibility, analysis, exploratory pairs, pre-registration simulations and diagnostics. `PREREG-STUDY2.md` is the registered plan. `ratings.csv.gz` holds the frozen BeatLeader map ratings (keyed by map hash). `results/` holds the blinded and unblinded results JSON, the eligibility counts and the bias simulation outputs.
- `census/` - headset adoption among ScoreSaber players (`census.csv` is monthly counts only).
- `samplesize/` - the table of switchers needed for 80% power, from Study 2's primary standard error.
- `replays/` - exploratory replay tracking-noise check on Study 1 switchers.
- `figures/` - the paper's two figures, from the aggregate files above.

## Setup

- Python 3.11+ with numpy, scipy, pandas and matplotlib.
- R 4.x with data.table, lme4, fixest, jsonlite, nlme, clubSandwich, MASS and HonestDiD.
- Collection scripts expect the working layout `~/beatsaber/` with Study 1 code in `~/beatsaber/code/` (copy `study1/` there), Study 2 in `~/beatsaber/study2/`, and the databases `~/beatsaber/screen.sqlite` and `~/beatsaber/beatsaber.sqlite`.

## Order of steps

Study 1 (in `code/`): `crawl.py beatsaber.sqlite` (personal-best pilot crawl), `screen.py screen.sqlite` (screen active players and fetch public attempt logs), `recrawl.py screen.sqlite K N` (refetch failed log pages), then `run_prereg.sh` (`prep.py`, `power.py`, `analysis.R`, `report.py`), first with `BLIND=1`, then once with `BLIND=0`. `sim.py` and `sim_attempts.py` are the planning simulations; `pb_scale.py` scales thresholds for the personal-best analysis; `analyse.py` gives the feasibility counts. Checks: `python3 test_prep.py`, `Rscript test_sandwich.R`.

Study 2 (in `study2/`):
1. Before registration: `freeze_inputs.py` (map ratings and the Study 1 overlap index), then the bias simulations (`extract.py`, `bias.py`, `lmm_data.py`, `lmm.R`, `pool.py`, `validate.py`, `validate.R`, `summarise.py`, `power2.py`) and the count-only probes (`ss_counts.py`, `ss_frame.py`, `ss_summary.py`, `completeness.py`, `labels.py`).
2. `OSF_URL=https://osf.io/8kvem download.py active`, then `relist.py`.
3. `eligible.py OUT_DIR` (never reads accuracy), then `batches.sh` for the inactive listing under the stopping rule, and `pairs.py count OUT_DIR`.
4. `analyse.py OUT_DIR` (blinded), then `BLIND=0 analyse.py OUT_DIR` once; `pairs.py analyse OUT_DIR`.
5. Unregistered count-only diagnostics reported in the paper: `funnel.py`, `count_allmaps.py`, `allmaps_sim.py`.
Checks without network: `python3 test_study2.py`, `python3 test_pairs.py`.

Census: `census.py scoresaber.sqlite census.csv`. Sample size: `cd samplesize && python3 samplesize.py`. Replays: `pick_events.py`, `fetch.py`, `noise.py DIR > noise.csv`, `analyse.py manifest.csv noise.csv` (`noise.py selftest` checks the metric). Figures: `cd figures && python3 joint_figs.py`.

## Registered files

All files in the Study 2 registration are included unchanged. Their SHA-256 in this package and in the registration are identical:

| File | SHA-256 (here and registered) |
|---|---|
| `study1/analysis.R` | `794dea565dff307f1ef50a9ce9786b905f09ad0cc8655dcb3da3c0e2a2e05222` |
| `study1/hmd.json` | `1fb0566048944d645d763050ef46b90e2c76cc47d57e13f6e7642f8b9aa74451` |
| `study1/prep.py` | `236653fa67a404dae957d31eb451619d30a83dea59d41a4b3468835270e500a1` |
| `study2/PREREG-STUDY2.md` | `900dd98b298965715c6c11e0bfc7e0eef6fe4a805a3c70cf80f92d6a83ae5ac2` |
| `study2/analyse.py` | `7603e43b2d0e6862be62c8805966f50ea516ea32476fd886815084a08b329336` |
| `study2/bias.py` | `b08bb6b4e3a28e9b337d101f129a91a83b667a37eafe3d5ac2eff92269a06da3` |
| `study2/download.py` | `b43e6e9738fd314cf95f94360828530a35addc2e94696276eac66e951f6f6f05` |
| `study2/eligible.py` | `6584d07b4a323d334d5440066662f0a1e6e1d9903a60af7a72619b63b0a66c62` |
| `study2/freeze_inputs.py` | `53a24080e50bf0e3e21b96eeba6d97e492b53cfc46f0b190b4b865958098cea0` |
| `study2/lmm.R` | `40e306bd9fb621a6777ee227ebf9311231c14dc282d9885a24923ec4646750ac` |
| `study2/lmm_data.py` | `147c7099780008b5c59f097a914f969f6badbb3754f959483ace3317295948f7` |
| `study2/pairs.py` | `131b6a7272a59ab675c1af90241e39d9ba61faef6c13be9da6c58a9befa73337` |
| `study2/ratings.csv.gz` | `d5fb59eef7336908b6f63c9bbb7ff75b46fcf35fed81910ff1c1676e2f0ac812` |
| `study2/test_pairs.py` | `8c14bc5ae2996d17ccf62d5181db2462774cb6c0266fd4fd6226c908f9b0bcbd` |
| `study2/test_study2.py` | `c2206d6d0798537a3282ce51401133c40e1815acae9b6fef7b744f2410371305` |

The registration placed Study 1's `prep.py`, `analysis.R` and `hmd.json` under `code/`; here they are in `study1/`. Every other file in `study2/` was not part of the registration.

## Data

Score-level data are not included. The registered plan promises that no player IDs, names, individual scores or replays are published. Both leaderboards are public, and the download scripts can re-collect the data (later downloads will differ as players add and overwrite scores). The analysis data can be shared confidentially with the journal's reproduction team on request.

## Licence

MIT (see `LICENSE`).
