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

## Where each result in the paper comes from

Paths are relative to this folder. Some outputs are printed rather than saved, so each row names the command that prints them.

| Paper item | Script and command | Output file |
|---|---|---|
| Fig. 1 (`fig:es`), event studies | `cd figures && python3 joint_figs.py` (writes `figures/event_study_joint.pdf`; copy to the paper's `figs/`) | Reads `study1/results/tables/delta_acc.csv` (group `Q2>Q3`) and `study2/results/results.json` (`event_study`) |
| Table `tab:bias` | `study2/bias.py` simulations, then `python3 study2/summarise.py FILE...` (bias, coverage) and `python3 study2/lmm_summary.py` (scores surviving; it reads `bias.*.1.csv` from `~/beatsaber/study2/`, so copy the shipped files there) | `study2/results/bias_sims/`: random switch date `bias.sim.0.1.csv`; good form `bias.sim.1.1.csv`; replaying old maps `bias.sim.3.1.csv`; more overwriting later `bias.sim.4.1.csv`; extreme overwriting `bias.sim.2.1.csv`. All values match, including the surviving shares (48, 48, 44, 38, 10%) |
| Table `tab:s2funnel` | `python3 study2/eligible.py OUT_DIR` (after `download.py`, `relist.py` and `batches.sh`) | `study2/results/counts.json` (all rows match). Frame sizes: 37,082 active and 100,805 inactive are the `players` table rows in `scoresaber.sqlite`, and are printed by `relist.py` and `batches.sh` (logged as `run/relist.log`, `run/batches.log`) |
| Table `tab:dev` | Documentation only; no script produces it | None |
| Table `tab:s2rob` | `python3 study2/analyse.py OUT_DIR` (blinded), then `BLIND=0 python3 study2/analyse.py OUT_DIR` | `study2/results/results.json` (`H1`, `placebo`, `robustness`); `results.blind.json` is the blinded run |
| Table `tab:n` | `cd samplesize && python3 samplesize.py` | Printed to the terminal (no file); reads `study2/results/results.json` (`H1`). All twelve values reproduce |
| Figure `fig:census` | `cd figures && python3 joint_figs.py` (writes `figures/census.pdf`) | Reads `census/census.csv`, made by `python3 census/census.py scoresaber.sqlite census.csv` |
| Table `tab:s1sample` | `study1/run_prereg.sh` (`prep.py`) with `BLIND=0` | `study1/results/exclusions.csv`, `study1/results/pairs.csv`. The 17,936 active players, 683 public logs and 456 candidates are printed by `study1/screen.py screen.sqlite` (last line of its `screen.log`) |
| Table `tab:s1rob` | `study1/run_prereg.sh` (`analysis.R`) | `study1/results/tables/robustness.csv`; primary pass/fail and late-quit rows from `theta_pf.csv`, `theta_pf_sens.csv` |

Key in-text numbers (Study 1 files are in `study1/results/tables/`, Study 2 files in `study2/results/`):

| Number | Script and command | Output file |
|---|---|---|
| Study 1 theta 0.05 (SE 0.49, p 0.92, TOST 0.34, 90% CI -0.76 to 0.86) | `study1/run_prereg.sh` (`analysis.R`) | `hypotheses.csv` (H1 row), `theta_acc.csv` |
| Study 1 pre-trend (chi2 4.62, p 0.20, largest lead 0.55) and bounds (-8.06 to 8.12) | same | `pretrend_acc.csv`, `honest_acc.csv` (manual RM row). The three leads (0.55, -0.53, -0.35): `delta_acc_ref3.csv` (bins -6, -5, -4) |
| Study 1 robustness range (-0.31 to 0.72); fixed effects -0.01 (SE 0.78) | same | `robustness.csv` |
| Study 1 pass/fail (OR 2.79, CI 1.23 to 6.30, p 0.014; lead 0.44; late-quit OR 1.24, p 0.46) | same | `theta_pf.csv`, `pretrend_pf.csv`, `theta_pf_sens.csv` |
| Study 1 outcome shares (fails 19.0% to 8.4%, quits 33.4% to 41.7%, restarts 20.3% to 25.0%, clears 27.3% and 24.9%) | `study1/prep.py` | `bin_counts.csv` in the `prep.py` output folder (not shipped here). Sum `n` for pair `Q2>Q3`, `first` = 1, bins -6 to -3 against +2 to +5, by `endType` (1 clear, 2 fail, 3 restart, 4 quit). All values reproduce |
| Study 1 sample (58,392 clears, 82 players, mean 90.4%, SD 7.3) | `study1/run_prereg.sh` | `convergence.csv` (n, players). Mean and SD are not printed by any script: take `acc` over rows of `analysis.csv.gz` (`prep.py` output) with `first` = 1 and `end` = 1, which gives 58,392 rows, mean 90.41, SD 7.29 |
| Study 2 H1 -0.73 pp (SE 0.80), p 0.36, widened CIs, 9,395 scores, 2,885 dropped | `analyse.py` as above | `results.json` (`H1`, `scores_without_maximum`). The p value is the two-sided normal p from estimate/SE in `results.json` |
| Study 2 pre-trend (leads -0.94, -0.77, -0.24; chi2 3.22, p 0.36) | same | `results.json` (`pretrend`) |
| Study 2 placebo -0.36 (SE 0.22, n 1,043) | same | `results.json` (`placebo`). The CI (-0.79 to 0.07) is the estimate plus or minus 1.96 SE |
| Replay noise check (43 switchers, head -0.01 mm, CI -0.06 to 0.04) | `replays/pick_events.py`, `fetch.py`, `noise.py DIR > noise.csv`, then `python3 replays/analyse.py manifest.csv noise.csv` | Printed by `analyse.py` (row `b10_20_head`: median -0.014, CI -0.060 to 0.037, n = 43); no results file is saved. The bootstrap is seeded, so it reproduces |
| Census shares (Dec 2023: 39/23/12%; Dec 2026: 27/11/29%; Quest 3S 7%; Steam Frame 8%) | `census/census.py` | `census/census.csv` (`players_main`); all match. Players per month: January 2024 to November 2026 range 10,050 to 13,177; December 2023 has 7,537 |
| Shortfall diagnostics: 21% of scores on rated maps and 161 players with 142 a side | `study2/funnel.py` (run in the Study 2 folder) | Printed only; no log saved. About 174 switchers on all maps: `study2/count_allmaps.py OUT_DIR ...` writes `counts.json` (`eligible_switchers`: 174). SE 0.58 and 0.98, 174 and 38 players, mean estimates -0.18 and -0.22: printed by `study2/allmaps_sim.py run REPS` (log `run/allmaps_sim.log`). Power 34% and 15% is not printed: it is Phi((1 - 0.1)/SE - 1.96) for SE 0.58 and 0.98 |

## Checking the code without the real data

Score-level data are not shared. `cd study2 && python3 test_study2.py` runs download, eligibility and the blinded and unblinded analysis on a synthetic ScoreSaber with a known 2 pp effect. `python3 study2/test_pairs.py`, `python3 study2/bias.py selftest` and `python3 study1/test_prep.py` check the other steps; `study1/sim_attempts.py` makes synthetic Study 1 attempt logs. The `code` folder is a link to `study1`, which the registered Study 2 scripts expect.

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
