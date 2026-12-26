"""Generate publication-quality 300-DPI charts directly from benchmark CSVs."""
from __future__ import annotations

import csv
import json
import statistics
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#cbd5e1",
    "axes.grid": True,
    "grid.color": "#e2e8f0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
    "font.family": "sans-serif",
    "font.size": 10,
})

GREY_LIGHT = "#94a3b8"
GREY_DARK = "#64748b"
TEAL = "#0d9488"
COHORTS = [30, 100, 300]


def load_fairness():
    with open("benchmark_fairness.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_failure():
    with open("benchmark_failure_recovery.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plot_fairness_comparison(rows):
    x = np.arange(len(COHORTS))
    width = 0.34
    plain_means, plain_stds, fair_means, fair_stds = [], [], [], []
    for n in COHORTS:
        p_vals = [float(r["worst_missed_days"]) for r in rows if int(r["students"]) == n and r["method"] == "Plain Min-Cost Flow"]
        f_vals = [float(r["worst_missed_days"]) for r in rows if int(r["students"]) == n and r["method"] == "Fairness-Aware Flow"]
        plain_means.append(statistics.mean(p_vals))
        plain_stds.append(statistics.pstdev(p_vals))
        fair_means.append(statistics.mean(f_vals))
        fair_stds.append(statistics.pstdev(f_vals))

    fig, ax = plt.subplots(figsize=(8, 4.8))
    b1 = ax.bar(x - width / 2, plain_means, width, yerr=plain_stds, capsize=4, label="Plain Min-Cost Flow", color=GREY_DARK)
    b2 = ax.bar(x + width / 2, fair_means, width, yerr=fair_stds, capsize=4, label="Fairness-Aware Flow (GaramPaani)", color=TEAL)

    for i in range(len(COHORTS)):
        ax.text(b1[i].get_x() + b1[i].get_width() / 2, plain_means[i] + plain_stds[i] + 0.2, f"{plain_means[i]:.1f}", ha="center", va="bottom", fontsize=9)
        red = (plain_means[i] - fair_means[i]) / plain_means[i] * 100
        ax.text(b2[i].get_x() + b2[i].get_width() / 2, fair_means[i] + fair_stds[i] + 0.2, f"{fair_means[i]:.1f}\n(-{red:.1f}%)", ha="center", va="bottom", fontsize=9, fontweight="bold", color=TEAL)

    ax.set_xticks(x)
    ax.set_xticklabels([f"{n} students" for n in COHORTS])
    ax.set_ylabel("Worst-Off Missed Days (7-Day Mean ± Std)")
    ax.set_ylim(0, 8.8)
    ax.set_title("Synthetic 7-Day Fairness Comparison (5 Seeds)", fontweight="bold")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig("fairness_comparison_chart.png", dpi=300)
    plt.close(fig)


def plot_allocation_efficiency(rows):
    x = np.arange(len(COHORTS))
    width = 0.25
    methods = [("FCFS", GREY_LIGHT), ("Plain Min-Cost Flow", GREY_DARK), ("Fairness-Aware Flow", TEAL)]
    fig, ax = plt.subplots(figsize=(8.5, 4.8))

    for idx, (m, col) in enumerate(methods):
        means, stds = [], []
        for n in COHORTS:
            vals = [float(r["allocation_rate"]) * 100 for r in rows if int(r["students"]) == n and r["method"] == m]
            means.append(statistics.mean(vals))
            stds.append(statistics.pstdev(vals))
        bars = ax.bar(x + (idx - 1) * width, means, width, yerr=stds, capsize=3, label=m, color=col)
        for i, b in enumerate(bars):
            ax.text(b.get_x() + b.get_width() / 2, means[i] + stds[i] + 1.0, f"{means[i]:.1f}%", ha="center", va="bottom", fontsize=8)

    ax.set_xticks(x)
    ax.set_xticklabels([f"{n} students" for n in COHORTS])
    ax.set_ylabel("Allocation Rate (% ± Std)")
    ax.set_ylim(0, 105)
    ax.set_title("Synthetic Allocation Efficiency (Identical Plain vs. Fairness-Aware Across All 15 Pairs)", fontweight="bold")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig("benchmark_chart.png", dpi=300)
    plt.close(fig)


def plot_failure_recovery(rows):
    fig, axes = plt.subplots(1, 3, figsize=(14, 5.2), sharey=True)
    for ax, n in zip(axes, COHORTS):
        sub = [r for r in rows if int(r["students"]) == n]
        scenarios = []
        rep_vals, full_vals = [], []
        for i in range(0, len(sub), 2):
            scenarios.append(sub[i]["scenario"].replace("_", " "))
            rep_vals.append(int(sub[i]["total_disruptions"]))
            full_vals.append(int(sub[i + 1]["total_disruptions"]))
        y = np.arange(len(scenarios))
        h = 0.36
        ax.barh(y + h / 2, full_vals, h, label="Full Re-solve", color=GREY_DARK)
        ax.barh(y - h / 2, rep_vals, h, label="Repair (Min-Change)", color=TEAL)
        ax.set_yticks(y)
        ax.set_yticklabels(scenarios, fontsize=8)
        ax.invert_yaxis()
        ax.set_xlabel("Total Disruptions (Moved + Lost)")
        ax.set_title(f"{n} Students", fontweight="bold")

    axes[0].legend(frameon=False, loc="lower right")
    fig.suptitle("Synthetic Failure Recovery: 8 Wins, 13 Ties, 0 Losses · 46 Disruptions Prevented · 0 Violations (42 Runs)", fontweight="bold", fontsize=11)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig("failure_recovery_chart.png", dpi=300)
    plt.close(fig)


def plot_fairness_tradeoff(rows):
    x = np.arange(len(COHORTS))
    width = 0.34
    plain_fc, fair_fc = [], []
    for n in COHORTS:
        plain_fc.append(statistics.mean(float(r["first_choice_rate"]) * 100 for r in rows if int(r["students"]) == n and r["method"] == "Plain Min-Cost Flow"))
        fair_fc.append(statistics.mean(float(r["first_choice_rate"]) * 100 for r in rows if int(r["students"]) == n and r["method"] == "Fairness-Aware Flow"))

    fig, ax = plt.subplots(figsize=(8, 4.8))
    b1 = ax.bar(x - width / 2, plain_fc, width, label="Plain Min-Cost Flow", color=GREY_DARK)
    b2 = ax.bar(x + width / 2, fair_fc, width, label="Fairness-Aware Flow (GaramPaani)", color=TEAL)
    for i in range(len(COHORTS)):
        diff = fair_fc[i] - plain_fc[i]
        ax.text(b1[i].get_x() + b1[i].get_width() / 2, plain_fc[i] + 1.0, f"{plain_fc[i]:.1f}%", ha="center", va="bottom", fontsize=9)
        ax.text(b2[i].get_x() + b2[i].get_width() / 2, fair_fc[i] + 1.0, f"{fair_fc[i]:.1f}%\n({diff:+.1f} pp)", ha="center", va="bottom", fontsize=9, color=TEAL, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([f"{n} students" for n in COHORTS])
    ax.set_ylabel("First-Choice Satisfaction Rate (%)")
    ax.set_ylim(0, 82)
    ax.set_title("Synthetic Fairness vs. First-Choice Trade-Off (Total Allocations Unchanged)", fontweight="bold")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig("fairness_tradeoff_chart.png", dpi=300)
    plt.close(fig)


def plot_missed_days_distribution(rows):
    days = [str(k) for k in range(8)]
    x = np.arange(len(days))
    width = 0.36
    plain_dist = {k: 0 for k in days}
    fair_dist = {k: 0 for k in days}
    for r in rows:
        d = json.loads(r["missed_dist"])
        if r["method"] == "Plain Min-Cost Flow":
            for k in days:
                plain_dist[k] += d.get(k, 0)
        elif r["method"] == "Fairness-Aware Flow":
            for k in days:
                fair_dist[k] += d.get(k, 0)

    p_vals = [plain_dist[k] for k in days]
    f_vals = [fair_dist[k] for k in days]

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    ax.bar(x - width / 2, p_vals, width, label="Plain Min-Cost Flow", color=GREY_DARK)
    ax.bar(x + width / 2, f_vals, width, label="Fairness-Aware Flow (GaramPaani)", color=TEAL)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{k} days" for k in days])
    ax.set_ylabel("Total Synthetic Students (All 5 Seeds & Cohorts)")
    ax.set_title("Synthetic 7-Day Missed-Days Distribution (Repeated Exclusion Substantially Reduced)", fontweight="bold")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig("missed_days_distribution.png", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    fair_rows = load_fairness()
    fail_rows = load_failure()
    plot_fairness_comparison(fair_rows)
    plot_allocation_efficiency(fair_rows)
    plot_failure_recovery(fail_rows)
    plot_fairness_tradeoff(fair_rows)
    plot_missed_days_distribution(fair_rows)
    print("Generated all 5 300-DPI charts.")
