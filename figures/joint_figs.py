"""Joint-paper figures from existing outputs. `python3 joint_figs.py` (run from this folder)."""

import collections
import csv
import json

import matplotlib

matplotlib.use("pdf")
import matplotlib.pyplot as plt

BLUE, VERM, GREEN, GREY, INK, PURP, YEL = (
    "#0072B2",
    "#D55E00",
    "#009E73",
    "#8A8A8A",
    "#222222",
    "#CC79A7",
    "#E69F00",
)
plt.rcParams.update(
    {
        "font.family": "Helvetica",
        "font.size": 8,
        "axes.labelsize": 8,
        "axes.titlesize": 8.5,
        "xtick.labelsize": 7.5,
        "ytick.labelsize": 7.5,
        "pdf.fonttype": 42,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#555555",
        "axes.linewidth": 0.6,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
    }
)
REF = range(-6, -2)
TICKS = list(range(-7, 7))
TICKLAB = [f"{k:+d}".replace("-", "−") if k else "0" for k in TICKS]

# Figure: accuracy event studies, Study 1 (BeatLeader) and Study 2 (ScoreSaber)
s1 = {
    int(r["k"]): (float(r["est"]), float(r["se"]))
    for r in csv.DictReader(open("../study1/results/tables/delta_acc.csv"))
    if r["group"] == "Q2>Q3"
}
s2 = {
    b["bin"]: (b["est"], b["se"])
    for b in json.load(open("../study2/results/results.json"))["event_study"]
}
fig, axs = plt.subplots(1, 2, figsize=(7.0, 2.6), sharey=True)
for ax, d, title, band in (
    (axs[0], s1, "(a) Study 1: BeatLeader, 41 players", 0.25),
    (axs[1], s2, "(b) Study 2: ScoreSaber, 40 players", 1.0),
):
    ax.axhline(0, color=GREY, lw=0.6, ls=(0, (3, 2)))
    ax.axhspan(-band, band, color=GREY, alpha=0.15, lw=0)
    ax.axvspan(1.5, 5.5, color=BLUE, alpha=0.08, lw=0)
    ks = sorted(d)
    ax.errorbar(
        ks,
        [d[k][0] for k in ks],
        yerr=[1.96 * d[k][1] for k in ks],
        fmt="o",
        ms=4,
        color=BLUE,
        elinewidth=1,
        capsize=0,
    )
    ax.plot(list(REF), [0] * 4, "o", ms=4, mfc="white", mec=GREY, mew=1)
    ax.set_xticks(TICKS, TICKLAB)
    ax.set_xlim(-7.6, 6.6)
    ax.set_xlabel("Event time (4-week bins; 0 = first bin on the Quest 3)")
    ax.set_title(title, loc="left", fontweight="bold")
    ax.text(
        -6.4, -band - 0.08, f"SESOI ±{band:g} pp", va="top", fontsize=7, color="#555555"
    )
axs[0].set_ylabel("Accuracy on clears (pp)")
fig.tight_layout()
fig.savefig("event_study_joint.pdf")

# Figure: share of ScoreSaber players by main headset per month
share = collections.defaultdict(collections.Counter)
for r in csv.DictReader(open("../census/census.csv")):
    if r["month"] >= "2023-12":
        share[r["month"]][r["headset"]] += int(r["players_main"])
months = sorted(share)
SHOW = (
    ("Quest 2", BLUE),
    ("Quest 3", VERM),
    ("Valve Index", GREEN),
    ("Quest 3S", PURP),
    ("Steam Frame", YEL),
)
x = range(len(months))
fig, ax = plt.subplots(figsize=(5.2, 2.8))
for h, c in SHOW:
    y = [100 * share[m][h] / sum(share[m].values()) for m in months]
    ax.plot(x, y, color=c, lw=1.6)
    nudge = {"Steam Frame": 1.0, "Quest 3S": -1.0}.get(h, 0)
    ax.text(len(months) - 0.6, y[-1] + nudge, h, va="center", fontsize=7, color=c)
other = [
    100 - sum(100 * share[m][h] / sum(share[m].values()) for h, _ in SHOW)
    for m in months
]
ax.plot(x, other, color=GREY, lw=1.2, ls=(0, (3, 2)))
ax.text(len(months) - 0.6, other[-1], "All others", va="center", fontsize=7, color=GREY)
ticks = [i for i, m in enumerate(months) if m.endswith(("-01", "-07"))]
ax.set_xticks(ticks, [months[i] for i in ticks])
ax.set_xlim(-0.5, len(months) + 3.5)
ax.set_ylim(0, None)
ax.set_ylabel("Players whose main headset it was (%)")
fig.tight_layout()
fig.savefig("census.pdf")
