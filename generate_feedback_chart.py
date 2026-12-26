"""Generate 300-DPI student feedback chart from docs/student_feedback_anonymized.csv."""
from __future__ import annotations

import csv
from collections import Counter
import matplotlib.pyplot as plt

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#cbd5e1",
    "axes.grid": True,
    "grid.color": "#e2e8f0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
    "font.family": "sans-serif",
    "font.size": 9.5,
})

TEAL = "#0d9488"
GREY = "#64748b"
GREY_LIGHT = "#94a3b8"


def main():
    with open("docs/student_feedback_anonymized.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    n = len(rows)

    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))

    # 1. Difficulty frequency
    ax = axes[0, 0]
    c = Counter(r["difficulty_frequency"] for r in rows)
    cats = ["Daily", "Frequently", "Occasionally"]
    vals = [c[k] for k in cats]
    bars = ax.bar(cats, vals, color=[TEAL, TEAL, GREY_LIGHT], width=0.5)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.1, f"{v}/{n}", ha="center", va="bottom", fontweight="bold")
    ax.set_ylim(0, n + 0.8)
    ax.set_ylabel("Students")
    ax.set_title("1. Frequency of Hot-Water Difficulties", fontweight="bold")

    # 2. Wait time & schedule impact
    ax = axes[0, 1]
    cw = Counter(r["wait_time"] for r in rows)
    cs = Counter(r["schedule_impact"] for r in rows)
    cats2 = ["15-30 min\nwait", "5-15 min\nwait", "Under 5 min\nwait", "Schedule:\nFrequently", "Schedule:\nSometimes"]
    vals2 = [cw["15-30 min"], cw["5-15 min"], cw["Under 5 min"], cs["Frequently"], cs["Sometimes"]]
    cols2 = [TEAL, TEAL, GREY_LIGHT, GREY, GREY_LIGHT]
    bars = ax.bar(cats2, vals2, color=cols2, width=0.55)
    for b, v in zip(bars, vals2):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.1, f"{v}/{n}", ha="center", va="bottom", fontweight="bold")
    ax.set_ylim(0, n + 0.8)
    ax.set_title("2. Wait Time & College Schedule Impact", fontweight="bold")

    # 3. Allocation preference & willingness to use
    ax = axes[1, 0]
    cp = Counter(r["allocation_preference"] for r in rows)
    cu = Counter(r["would_use"] for r in rows)
    cats3 = ["Prefer\nGaramPaani", "No\npreference", "Would use:\nYes", "Would use:\nMaybe"]
    vals3 = [cp["GaramPaani"], cp["No preference"], cu["Yes"], cu["Maybe"]]
    cols3 = [TEAL, GREY_LIGHT, TEAL, GREY_LIGHT]
    bars = ax.bar(cats3, vals3, color=cols3, width=0.5)
    for b, v in zip(bars, vals3):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.1, f"{v}/{n}", ha="center", va="bottom", fontweight="bold")
    ax.set_ylim(0, n + 0.8)
    ax.set_ylabel("Students")
    ax.set_title("3. Allocation Preference & Willingness to Use", fontweight="bold")

    # 4. Historical fairness & alternative-slot acceptance
    ax = axes[1, 1]
    cf = Counter(r["fairness_perception"] for r in rows)
    ca = Counter(r["alternative_slot_acceptance"] for r in rows)
    cats4 = ["Fairness:\nYes", "Fairness:\nDepends", "Alt slot:\nYes", "Alt slot:\nDepends"]
    vals4 = [cf["Yes"], cf["Depends"], ca["Yes"], ca["Depends"]]
    cols4 = [TEAL, GREY, TEAL, GREY]
    bars = ax.bar(cats4, vals4, color=cols4, width=0.5)
    for b, v in zip(bars, vals4):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.1, f"{v}/{n}", ha="center", va="bottom", fontweight="bold")
    ax.set_ylim(0, n + 0.8)
    ax.set_title("4. Fairness & Alternative-Slot Acceptance", fontweight="bold")

    fig.suptitle(
        "Preliminary anonymous student feedback (n=5). Exploratory findings, not statistically representative or evidence of a live hostel deployment.",
        fontsize=10.5, fontweight="bold", y=0.98
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig("student_feedback_chart.png", dpi=300)
    plt.close(fig)
    print("Saved student_feedback_chart.png")


if __name__ == "__main__":
    main()
