# Preregistration: does switching VR headset change skilled Beat Saber performance?

**Committed: 2026-12-14T14:06Z (UTC).** Written before any outcome (accuracy or pass/fail) in the phase-2 attempt logs was examined. At this point only the screen's counts were seen (players, opt-ins, profile headset lists). The pilot PB data (FEASIBILITY.md section 4) was seen, which is why the PB arm is secondary. To be registered on OSF unchanged; any later change goes in a dated deviations section at the end, never edited in place.

## 1. Question and hypotheses
Within players, does performance change when they switch headset, beyond practice and map difficulty?

- **H1 (confirmatory):** Meta Quest 2 (256) → Meta Quest 3 (512) changes accuracy on passed attempts. Two-sided, α = 0.05.
- **H2 (confirmatory, symmetry):** the Quest 3 → Quest 2 effect equals minus the Quest 2 → Quest 3 effect (test: sum = 0).
- **H3 (confirmatory):** same as H1 for pass/fail.
- Every other pair is **exploratory** (section 6).

## 2. Data
- **Source:** BeatLeader public API, `/player/{id}/scoresstats` (every attempt, for players with `showStatsPublic`), crawled 2026-12-14 by `code/screen.py`. Map metadata (star, pass, acc and tech ratings) comes embedded in each attempt.
- **Sampling frame:** all 17.9k players active in the last 90 days; those who opted in and whose profile `allHMDs` lists ≥ 2 known headsets.
- **PB arm (secondary):** the phase-1 PB data (`code/crawl.py`), analysed with the same model, reported as a contrast and not as evidence for H1–H3.

## 3. Definitions
- **Attempt types (`endType`):** 1 clear, 2 fail, 3 restart, 4 quit, 5 practice.
- **Headset runs:** consecutive attempts with the same `hmd` (≠ 0). Runs of < 20 attempts are blips (borrowed headset, misreport) and are dropped before runs are merged.
- **Switch event:** a run of ≥ 200 attempts spanning ≥ 4 weeks on headset A, followed by such a run on headset B. Switch time = first attempt on B.
- **Players with several switches:** each player's **first** qualifying switch is primary. Observations are kept only within ±28 weeks, and only up to the midpoint to any neighbouring switch.
- **Event time:** 4-week bins, k = floor((t − t_switch) / 4 weeks), for k = −6 … +6. The end bins pool ≤ −7 and ≥ +7.
- **Practice:** cumulative attempts of any type before this one, from the player's first logged attempt, as log(1 + n).

## 4. Exclusions (fixed now)
- **Attempts:**
  - non-Standard modes;
  - any modifier string other than empty;
  - practice attempts (endType 5);
  - `hmd` = 0;
  - maps without a BeatLeader star rating (stars null or 0);
  - attempts outside ±28 weeks.
- **Accuracy outcome:** clears only (endType 1).
- **Pass/fail outcome:** clears vs fails (endType 1 or 2). Restarts and quits are excluded. Sensitivity analysis: count restarts or quits after ≥ 50% of the map's duration as fails.
- **Switch events:** dropped if either side has < 100 eligible clears within ±28 weeks, if the attempt log starts < 12 weeks before the switch, or if > 10% of the player's attempt pages failed to download (`attempts_status` partial).
- **Players:** bots, and BeatLeader-banned or suspended accounts.

## 5. Model
- **Primary (accuracy, percentage points):** a linear mixed model on attempt-level accuracy,

  acc = β·stars + γ·accRating + Σ_k δ_k·1[bin = k] + calendar-month FE + u_p + v_p·log(1 + n) + ε

  - u_p and v_p are correlated player random effects (an intercept, and a slope on the practice curve).
  - The **reference is bins −6 … −3 pooled**. Bins −2 and −1 are an anticipation window, and 0 and +1 an adaptation window. Both are estimated and reported, but excluded from the main contrast.
  - Fit in R lme4 (REML), with player-clustered sandwich SEs for the contrasts.
- **Primary (pass/fail):** the same structure as a logistic GLMM; effects are reported as odds ratios and average marginal effects.
- **Main contrast, per headset pair:** θ = mean(δ_+2 … δ_+5), the settled effect at weeks 8–24 after the switch. Pairs enter as a pair × event-bin interaction in one model, with the Quest 2 → Quest 3 contrast as H1.
  - Why the windows: `code/sim.py` shows that with upgrade-on-streak switching, the ±8 weeks around the switch are contaminated by streaks that decay over time. A reference and post window outside them recover the effect.
- **Pre-trend test:** refit with bin −3 as the reference, then Wald-test δ_−6 = δ_−5 = δ_−4 = 0 (3 df).
  - If p < 0.05, or any of those leads exceeds the SESOI in absolute value, H1 is reported as **not point-identified**. Instead we report Rambachan–Roth honest bounds (relative-magnitudes M̄ = 1).
- **Robustness (reported regardless of result):**
  - (a) Fixed-effect analogue: player-specific intercept and practice slope partialled out within player (the estimator in `sim.py`).
  - (b) A power-law vs exponential practice curve (the better one by AIC is reported, and both are shown).
  - (c) Map random effects instead of star ratings.
  - (d) A Sun–Abraham interaction-weighted estimator with quarterly switch cohorts and not-yet-switched controls.
  - (e) Windows of ±4 and ±12 weeks around the switch.
  - (f) All switches stacked, not just the first.
  - (g) Standalone vs PC-link `platform` kept separate.
- **Selection check:** compare opt-in vs non-opt-in switchers on the PB data (PB-arm θ, pre-switch level, rank). Report the difference; it doesn't gate H1.
- **Multiplicity:** H1–H3 are each tested at α = 0.05. Exploratory pairs are reported with Holm-adjusted p-values and labelled exploratory.

## 6. Headset-pair contrasts
- **Confirmatory:**
  - Quest 2 → Quest 3 (H1, H3);
  - Quest 3 → Quest 2 (H2, symmetry placebo).
- **Exploratory, each reported if ≥ 20 qualifying switchers:**
  - Quest 2 → Quest 3S;
  - Rift / Rift S → Quest 2;
  - Quest family → Valve Index, and the reverse;
  - Quest 3 → Bigscreen Beyond / PSVR2;
  - any other pair.
- Pairs below 20 are pooled into "other" and reported descriptively only.

## 7. Smallest effect size of interest
- **Accuracy:** ±0.25 percentage points on passed attempts.
- **Pass/fail:** an odds ratio of 0.87 to 1.15 (about ±2 pp at an 85% pass rate).
- **Why these values:** this is a judgement call, not derived from data. It is below what a player would notice session to session, and roughly what a few weeks of practice buys an established player.
- **Inference:** H1 and H3 are tested two-sided against 0 *and* by TOST equivalence against ±SESOI. A result that is significant but inside the SESOI band is reported as "real but negligible"; one that is non-significant but outside equivalence as "inconclusive".
- **Power:** computed from the realised N per pair before the outcome model is fitted, by simulation (`sim.py` parameters, rescaled to the realised attempts per player). It is reported whatever it shows.

## 8. What we will not do
- No outcome-dependent changes to the windows, exclusions or reference bins.
- No headset pairs promoted from exploratory to confirmatory after seeing results.
- No individual player IDs, names or replays are published; aggregates only.

## Deviations
(none yet)

### 2026-12-14 (pipeline build, blinded; no outcome estimates seen)
- **Fixed practice slope added.** The section 5 formula lists only the random slope v_p·log(1 + n). A zero-mean random slope with no fixed slope would force the average practice curve to be flat, so the model also has a fixed log(1 + n) term (v_p is the player deviation from it). Decided before any unblinded fit.

### 2026-12-15 (blinded; no outcome estimates seen)
- **PB-arm count thresholds rescaled.** Section 3's count thresholds are in attempts, and PBs are much sparser, so the literal rules leave 3 PB-arm switch events and the selection check can't be estimated. For the PB arm only, each count threshold is scaled by how many PBs a player sets per attempt (or per clear). The ratios come from the 9 players present in both datasets, over the span of their attempt logs, using counts only (`code/pb_scale.py`): median 0.113 PBs per attempt, 0.543 PBs per clear. Blip < 2 PBs (was 20), run ≥ 23 PBs (was 200), ≥ 54 eligible PBs per side (was 100). Time rules (≥ 4 weeks per run, ≥ 12 weeks of history, ±28 weeks) are unchanged. Fixed before any PB-arm fit. The primary analysis is unaffected.

### 2026-12-15 (blinded; no outcome estimates seen; entry added after unblinding)
- **Missing pages re-requested.** After the first blinded run, 61 players were over the 10% missing-page limit in section 4. All their missing pages were requested again under the same rule; 58 players then met it and 3 stayed excluded. Primary switch events went from 70 to 82, and Quest 2 to Quest 3 switchers from 34 to 41. No rule changed.
- **GLMM approximation.** Section 5 does not specify the approximation; the logistic models use nAGQ = 0 for run time.

### 2026-12-15 (after unblinding)
- **Sun-Abraham check (d) corrected.** The estimator stopped with an error because the only Quest 3 to Quest 2 switcher had no reference-period attempts. Groups with no reference-period attempts are now skipped. All models were rerun; the H1 to H3 estimates were unchanged.
