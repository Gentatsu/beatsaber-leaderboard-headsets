#!/usr/bin/env python3
"""Fill OUT_DIR/RESULTS.md from the pipeline's tables. `report.py OUT_DIR`."""

import csv
import json
import os
import sys
import time


def read(path):
    return list(csv.DictReader(open(path))) if os.path.exists(path) else []


def fmt(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return v or ""
    if x == int(x) and abs(x) < 1e9 and "." not in v:
        return f"{int(x):,}"
    return f"{x:.2g}" if abs(x) < 0.001 and x != 0 else f"{x:.3f}"


def table(rows, cols=None):
    if not rows:
        return "_(not produced)_\n"
    cols = cols or list(rows[0])
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(fmt(r.get(c, "")) for c in cols) + " |" for r in rows]
    return "\n".join(out) + "\n"


def main(out):
    t = lambda n: read(f"{out}/tables/{n}.csv")
    meta = json.load(open(f"{out}/prep_meta.json"))
    hyp = {r["hypothesis"]: r for r in t("hypotheses")}
    pre = {(r["model"], r["group"]): r for r in t("pretrend_acc") + t("pretrend_pf")}
    ident = pre.get(("accuracy", "Q2>Q3"), {}).get("point_identified")
    md = [
        "# Results: headset switch and Beat Saber performance",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} by `run_prereg.sh` following PREREG.md "
        "(committed 2026-12-14T14:06Z). Every number below is filled automatically.",
        "",
    ]
    if meta.get("blind"):
        md += [
            "> **BLINDED RUN.** Event-time bins are permuted within player; every effect, pre-trend and bound "
            "below is meaningless. Counts, exclusions and convergence are real.",
            "",
        ]
    if meta.get("sim"):
        md += ["> **SIMULATED DATA** (`sim_attempts.py`, known injected effects).", ""]
    md += [
        "## 1. Sample and exclusions (PREREG s2-4)",
        "",
        table(read(f"{out}/exclusions.csv")),
        "Switch events by directed pair (primary = each player's first kept switch):",
        "",
        table(read(f"{out}/pairs.csv")),
        "## 2. Power at the SESOI (computed before model fitting, s7)",
        "",
        table(t("power")),
        "## 3. Confirmatory hypotheses (s1, s5, s7)",
        "",
    ]
    md += [
        f"Pre-trend test for Q2>Q3 accuracy (bin -3 reference, 3-df Wald on bins -6..-4): "
        f"p = {fmt(pre.get(('accuracy', 'Q2>Q3'), {}).get('p'))}; largest |lead| = "
        f"{fmt(pre.get(('accuracy', 'Q2>Q3'), {}).get('max_abs_lead'))} pp. "
        f"H1 is **{'point-identified' if ident == 'TRUE' else 'NOT point-identified: report the Rambachan-Roth bounds in 3b as the H1 result'}**.",
        "",
    ]
    md += [
        table(
            list(hyp.values()),
            [
                "hypothesis",
                "contrast",
                "est",
                "se",
                "p",
                "p_tost",
                "ci90_lo",
                "ci90_hi",
                "verdict",
            ],
        ),
        "Accuracy effects are percentage points; H3 is log-odds of a clear (odds ratio = exp(est)). "
        "SESOI: ±0.25 pp; OR 0.87-1.15. SEs are player-clustered (CR1) sandwich.",
        "",
        "### 3b. Pre-trend tests and Rambachan-Roth bounds (relative magnitudes, M-bar = 1)",
        "",
        table(t("pretrend_acc") + t("pretrend_pf")),
        table(t("honest_acc")),
        table(t("honest_pf")),
        "## 4. All headset pairs: theta = mean(delta +2..+5)",
        "",
        "Accuracy (pp):",
        "",
        table(t("theta_acc"), ["group", "role", "players", "est", "se", "p", "p_holm"]),
        "Pass/fail (log-odds; OR):",
        "",
        table(
            t("theta_pf"),
            [
                "group",
                "role",
                "players",
                "est",
                "se",
                "p",
                "p_holm",
                "OR",
                "OR_lo",
                "OR_hi",
            ],
        ),
        "Average marginal effect on P(clear), pp, bins +2..+5:",
        "",
        table(t("ame_pf")),
        "Sensitivity: restarts/quits after >= 50% of the map count as fails:",
        "",
        table(t("theta_pf_sens"), ["group", "players", "est", "se", "p", "OR"]),
        "Event-study plots: `figs/event_study_acc.png`, `figs/event_study_pf.png`.",
        "",
        "## 5. Robustness (a)-(g), reported regardless of result",
        "",
        table(
            t("robustness"),
            ["model", "group", "players", "est", "se", "p", "AIC", "best_by_AIC"],
        ),
        "Practice-shape profile for (b):",
        "",
        table(t("practice_profile")),
        "## 6. PB arm (secondary) and opt-in selection check",
        "",
        table(t("pb_theta")),
        table(t("selection")),
        "## 7. Convergence",
        "",
        table(t("convergence")),
        "## Deviations from PREREG",
        "",
        "See PREREG.md, Deviations section.",
        "",
    ]
    open(f"{out}/RESULTS.md", "w").write("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1])
