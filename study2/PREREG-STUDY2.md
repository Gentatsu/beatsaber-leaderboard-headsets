# OSF preregistration: Study 2, ScoreSaber

Written 15 December 2026. OSF case: *secondary data that exist but have not been analysed*.

## Title
Does switching from Meta Quest 2 to Meta Quest 3 change skilled Beat Saber accuracy? A preregistered within-player study of ScoreSaber best scores

## Authors
Naval Bhandari (independent researcher, UK; ORCID 0000-0001-5943-4434)

## What is already known
- **Study 1** (BeatLeader, every attempt, plan frozen before unblinding but not publicly registered) had 41 Quest 2 → Quest 3 switchers and was inconclusive. Accuracy changed by +0.05 pp (SE 0.49, 90% CI −0.76 to +0.86). Pre-switch drift exceeded its ±0.25 pp limit, so the effect was not point-identified.
- **Reverse switches** could not be tested: there was one Quest 3 → Quest 2 switcher.
- **Clear rate** rose (odds ratio 2.79, p = 0.014), but the rise disappeared when late quits counted as fails (1.25, p = 0.46).
- **Model choice.** While planning Study 2 we re-ran Study 1's mixed model on 310 BeatLeader players, with made-up switch dates placed in stretches where they used one headset. It found an "effect" of +0.41 pp on all attempts (typical SE 0.29) and +0.58 pp on best scores (SE 0.23), where the truth is zero. The fixed-effect version gave −0.08 (SE 0.24) and −0.04 (SE 0.20). Study 2 therefore uses the fixed-effect version.

## Overlap with Study 1
Many people upload the same plays to both sites, so some ScoreSaber scores describe plays we may have seen on BeatLeader.
- **Excluded by player ID:** all 669 players whose BeatLeader scores we hold. This includes the 82 analysed in Study 1.
- **Excluded by matching:** any other ScoreSaber player with at least 20 scores on the same map within 60 seconds of a play by one of those 669. This catches people with a different ID on each site. The match uses map and time only.

## Data
- **Source:** ScoreSaber public API v2, `/players/{id}/scores`, default listing (each player's current best score per map).
- **Frame:** every player in the active listing on the download date (36,945 on 15 December 2026).
- **Accuracy:** 100 × unmodified score / the map's maximum score. Scores on maps with no recorded maximum are dropped and counted.
- **Map difficulty:** BeatLeader star and accuracy ratings for 4,485 rated maps, joined on song hash, mode and difficulty. These are the covariates Study 1 used. The table (`ratings.csv.gz`) was frozen before registration.
- **The main limitation:** ScoreSaber replaced a score whenever the player beat it, so older scores are the survivors. Since mid-June 2026 it has also kept most other attempts, but we use the best-score listing throughout so that every period is treated alike.

## Hypothesis
**H1 (confirmatory, the only one):** switching from Quest 2 to Quest 3 changes accuracy on cleared maps. Two-sided, α = 0.05.

Clear rate is not tested. ScoreSaber did not store fails before June 2026, and its fail records since then match BeatLeader's poorly.

## Definitions
- **Headset:** the API's device name. Scores with only an old numeric code are treated as unknown, because one code (32) covered Quest 1, 2 and 3. Most are from before December 2023.
- **Runs:** consecutive scores on one headset, ignoring unknown labels. Runs of one score are dropped, then neighbours merged.
- **Switch:** a Quest 2 run followed by a Quest 3 run, each with at least 23 scores over at least 4 weeks. The switch time is the first Quest 3 score. Only a player's first eligible switch counts.
- **Window:** 28 weeks each side, cut at the midpoint to any neighbouring switch. Event time is in 4-week bins from −7 to +6.
- **Practice:** log(1 + number of surviving best scores set before this one).

These are Study 1's rules, with count thresholds scaled to best scores as in its logged deviation of 15 December 2026.

## Exclusions
- **Scores:** unknown headset; any modifier; any mode but Standard; no BeatLeader rating for the map; not a clear; outside the window. A score with no recorded outcome counts as a clear, because older records were only stored for clears.
- **Switches:** fewer than 54 eligible scores on either side; no device-labelled score at least 12 weeks before the switch; more than 5 unknown-headset scores between the last Quest 2 score and the first Quest 3 score, because the switch date would then be uncertain.
- **Players:** the overlap rules above; banned accounts; accounts with over 10% of pages still failing after four tries.

## Model
Ordinary least squares on score-level accuracy (percentage points):

accuracy = stars + accRating + event-time bins + calendar period (30.44 days) + player intercept + player × practice slope + error

- Intercepts and practice slopes are fixed effects, removed within each player. Standard errors are clustered by player.
- **Reference:** bins −6 to −3 pooled. **Estimate θ:** the mean of bins +2 to +5, weeks 8 to 24 after the switch. Bins −2 to +1 are estimated but not used.
- **Code:** `download.py`, `eligible.py`, `analyse.py` and, for the exploratory pairs, `pairs.py`, frozen at registration (hashes in `SHA256SUMS`). `analyse.py` gives the same estimate and standard error as the simulated estimator in `bias.py`. `test_study2.py` and `test_pairs.py` run them on invented data with a known effect.

## Why this survives the best-score problem
We cut complete histories down to best-only and compared the estimate with the truth (300 players per run).

| Scenario | Scores surviving | Bias at 0 / 0.25 / 1 pp | 95% CI coverage |
|---|---|---|---|
| Random switch date | 48% | −0.02 / −0.02 / −0.01 | 93–95% |
| Switch on a hot streak | 48% | −0.04 / −0.03 / −0.02 | 93–94% |
| Streak, then re-grinding old maps | 44% | −0.07 / −0.07 / −0.07 | 94–95% |
| Streak, plus more overwriting later | 38% | −0.09 / −0.09 / −0.06 | 98% |
| Streak, plus extreme overwriting | 10% | +0.01 / −0.09 / **−0.45** | 97–98% |

ScoreSaber itself keeps about 42% (Study 1 players, matched by time), inside the first four rows. If overwriting were far heavier than that, a real effect would be *understated*, not invented. The simulations used at least 20 scores a side. Repeating three of them with the 54-a-side rule gave the same picture (bias −0.09 to +0.02 pp, coverage 93–95%).

**Check on real accuracy:** for 310 BeatLeader players given fake switch dates, best-only data gave −0.04 pp (SE 0.20), and differed from all attempts by +0.04 pp (SE 0.12). That agrees with a small bias but can't prove one below about 0.25 pp. On Study 1's 41 real switchers the two differ by +0.54 pp (SE 1.06), which is too noisy to tell us anything.

Extra controls for map difficulty or exposure did not help, and newly ranked maps alone gave far too little data.

## Smallest effect of interest and inference
- **SESOI: ±1 pp.** It is resource-based: an effect this size has roughly 75–85% power at the sample we expect, and about ten times the worst realistic bias. It is also the value in our draft registration for new switches. Study 1's ±0.25 pp is out of reach, because at that size the bias would be a third of the effect.
- **Bias allowance: 0.1 pp.** Every interval is widened by 0.1 pp at each end.

| Result | Label |
|---|---|
| 95% interval (widened) excludes 0 | effect |
| 90% interval (widened) lies within ±1 pp | no effect as large as 1 pp |
| both | real but smaller than 1 pp |
| neither | inconclusive |

## Checks that can overrule H1
- **Pre-trend:** refit with bin −3 as reference and test bins −6 to −4 jointly. If p < 0.05 *or* any of them exceeds 1 pp, H1 is reported as not point-identified, and Rambachan–Roth bounds (relative magnitudes, M̄ = 1) replace θ. They are the estimate against bin −3, plus or minus 6.5 times the largest change between neighbouring bins from −6 to −3, plus or minus a further 1.96 standard errors.
- **Placebo:** ScoreSaber players with a single headset throughout each get one random switch week (fixed seed) and go through the same exclusions and model. If the placebo θ is beyond ±0.25 pp and its 95% interval excludes 0, H1 is reported as not identified. Otherwise it is reported beside θ.

## Robustness (reported whatever it shows)
- (a) Placebo-adjusted θ.
- (b) Study 1's mixed model.
- (c) Added map-difficulty and exposure controls.
- (d) All maps, with difficulty estimated from other players' scores instead of BeatLeader ratings.
- (e) Windows of 4 and 12 weeks around the switch.
- (f) At least 20, and at least 100, scores a side.
- (g) Each player weighted equally.
- (h) Leaving out switches where Quest 3 and 3S labels both appear, because ScoreSaber labelled many Quest 3S plays as Quest 3.

## Exploratory: other headset pairs
Every other directed pair of named headsets, for example Valve Index → Quest 3, is analysed if at least 100 players have an eligible switch. The definitions, exclusions, model, pre-trend rule and 0.1 pp allowance are the same as for H1, using each player's first eligible switch of that pair.

- **p-values** are Holm-adjusted across the pairs analysed. These results cannot change the H1 conclusion and are labelled exploratory.
- **Pairs below 100** are reported as counts only.
- **What a pair measures:** a switch between brands usually changes controllers and tracking too, so a result describes the whole change of equipment, not the display alone.
- **Quest 3 ↔ Quest 3S** is reported with a warning, because ScoreSaber labelled many Quest 3S plays as Quest 3 and some "switches" may only be a change of label.
- **Coverage:** ScoreSaber names headsets only from about December 2023, so earlier switches, including most from older Vive and Rift models, cannot be seen. Generic driver names (`Windows MR`, `SteamVR Lighthouse HMD`) are not counted as a headset pair.

## Sample size and stopping
- **Expected N:** about 345 (95% interval roughly 140 to 710), before removing overlapping players. In count-only samples of 750 active players, 7 had at least 142 scores a side, which is what 54 *rated* scores needs if about 38% of maps are rated, as in Study 1. The overlap rules will remove some of these.
- **Power:** computed from the fixed-effect SE realised on Study 1's 41 switchers (0.87 pp), including the 0.1 pp allowance. The second figure uses a more cautious SE (1.00 pp).

| N | power for 1 pp | power for 0.5 pp | chance of showing "smaller than 1 pp" if the effect is 0 |
|---|---|---|---|
| 200 | 63% / 51% | 17% / 14% | 48% / 27% |
| 300 | 80% / 68% | 24% / 19% | 75% / 57% |
| 400 | 90% / 80% | 30% / 24% | 89% / 76% |
| 600 | 98% / 93% | 42% / 33% | 98% / 93% |
| 1,000 | 100% / 99% | 62% / 51% | 100% / 99% |

- **Rule:** one download of the whole active frame, then a count-only eligibility run.
  - At least 300 eligible switchers: analyse once.
  - Fewer than 300: add players from the inactive listing, in listing order and in batches of 5,000, until 300 are found, 100,000 have been added, or the listing ends. The eligibility count is repeated after each batch. We don't know how many this will add: the listing was too slow to sample. Then analyse once, whatever the N.
- There are no interim looks at accuracy.

## Blinding
1. The downloader refuses to start without a registration link. It keeps only the fields needed, puts scores in a separate table, and prints counts only. Players with fewer than 40 scores are not kept, because they can't qualify for any analysis.
2. The eligibility script never opens the table of scores. It reads headset, time, map and modifiers, and whether a score is a clear. It writes the final player list and N, and `pairs.py count` does the same for the other pairs without opening the table of scores. The counts and a SHA-256 hash of each list are posted to OSF before step 3. The lists themselves are not, because they describe individual players.
3. The full pipeline runs with each player's event-time bins shuffled within each side, and the two sides swapped at random.
4. Code is frozen and hashed, then run once with the true bins. Any later change is reported as a deviation.

## What will not be done
- No change to windows, exclusions, reference bins or the SESOI after unblinding.
- No other headset pair is promoted to confirmatory.
- No player IDs, names or individual scores are published.

## Ethics
Secondary analysis of public, pseudonymous data, with no contact with players. The author has no institutional ethics committee. We found no published ScoreSaber data terms; `robots.txt` allows access.
