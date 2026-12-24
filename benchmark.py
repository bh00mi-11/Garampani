"""Reproducible simulation. No real residents or measured hostel outcomes."""
from copy import deepcopy
import csv
import json
import random
import time
from garam_pani.demo import fixture
from garam_pani.engine import solve, fcfs, with_previous

SEED = 2026

def daily_plan():
    rng = random.Random(SEED)
    slots = [{"id": f"S{i+1:02}", "start": 360+15*i, "end": 375+15*i,
              "capacity": 3 if i<4 else 2} for i in range(12)]
    requests = []
    for i in range(40):
        if i < 14:
            start, end = 360, 390
        else:
            left = rng.randint(0, 9)
            start, end = 360+15*left, 360+15*min(12, left+rng.randint(1,3))
        requests.append({"id": f"R{i+1:02}", "start":start, "end":end, "history":0})
    rng.shuffle(requests)
    return {"slots":slots,"requests":requests}


def compare_days():
    base = daily_plan()
    output = {}
    for method in ["FCFS", "Exact without memory", "Garam Pani"]:
        missed = {r["id"]:0 for r in base["requests"]}
        daily = []
        for day in range(7):
            p = deepcopy(base)
            for r in p["requests"]:
                r["history"] = missed[r["id"]] if method=="Garam Pani" else 0
            # Deterministic synthetic day-varying capacity.
            p["slots"][day % 4]["capacity"] = 2 if day % 2 else 3
            result = fcfs(p) if method=="FCFS" else solve(p)
            for rid,sid in result["assignments"].items():
                if sid is None: missed[rid] += 1
            daily.append(result["served"])
        output[method] = {"daily_served":daily, "assigned_requests":sum(daily),
                          "total_requests":7*len(base["requests"]),
                          "students_waitlisted_more_than_twice":sum(n>2 for n in missed.values()),
                          "max_missed_days":max(missed.values())}
    return output

def main():
    p = fixture()
    x = solve(p)
    changed = with_previous(p,x["assignments"])
    next(r for r in changed["requests"] if r["id"]=="E4").update(start=390,end=405)
    rebuild = deepcopy(changed)
    for r in rebuild["requests"]: r.pop("previous",None)
    full = solve(rebuild)
    repaired = solve(changed)
    moves = sum(sid is not None and full["assignments"][rid]!=sid for rid,sid in x["assignments"].items())
    return {"synthetic":True,"seed":SEED,"example":{
        "fcfs_served":fcfs(p)["served"],"exact_served":x["served"],"requests":x["total"],
        "bottleneck_deficit":x["bottlenecks"][0]["deficit"],"repaired_served":repaired["served"],
        "minimal_disruption_movements":repaired["movements"],"full_rebuild_movements":moves},
        "seven_day_experiment":compare_days()}

def _synthetic_cohort(n_students: int, seed: int = SEED):
    rng = random.Random(seed + n_students)
    cap_per_slot = max(2, (n_students * 2) // 25)
    slots = [{"id": f"S{i+1:02}", "start": 360 + 15 * i, "end": 375 + 15 * i, "capacity": cap_per_slot}
             for i in range(12)]
    requests = []
    for i in range(n_students):
        left = rng.randint(0, 9)
        span = rng.randint(1, 3)
        start, end = 360 + 15 * left, 360 + 15 * min(12, left + span)
        pref = f"S{left+1:02}"
        requests.append({"id": f"R{i+1:03}", "start": start, "end": end, "preferred": pref, "history": 0})
    rng.shuffle(requests)
    return {"slots": slots, "requests": requests}


def run_scale_benchmark():
    rows = []
    for n in (30, 100, 300):
        base = _synthetic_cohort(n, SEED)
        rank = {s["id"]: i for i, s in enumerate(base["slots"])}
        for method in ("FCFS", "Plain Min-Cost Flow", "Fairness-Aware Flow"):
            missed = {r["id"]: 0 for r in base["requests"]}
            dissatisfaction = {r["id"]: 0 for r in base["requests"]}
            t0 = time.perf_counter()
            total_assigned = 0
            first_choices = 0
            for day in range(7):
                p = deepcopy(base)
                p["fairness_enabled"] = (method == "Fairness-Aware Flow")
                for r in p["requests"]:
                    r["history"] = min(70, dissatisfaction[r["id"]]) if method == "Fairness-Aware Flow" else 0
                res = fcfs(p) if method == "FCFS" else solve(p)
                total_assigned += res["served"]
                for r in p["requests"]:
                    sid = res["assignments"][r["id"]]
                    if sid is None:
                        missed[r["id"]] += 1
                        dissatisfaction[r["id"]] += 10
                    else:
                        pref = r.get("preferred")
                        if sid == pref:
                            first_choices += 1
                        if pref in rank:
                            dissatisfaction[r["id"]] += abs(rank[sid] - rank[pref])
            dt_ms = round((time.perf_counter() - t0) * 1000, 2)
            rows.append({
                "students": n,
                "method": method,
                "assigned_count": total_assigned,
                "first_choice_rate": round(first_choices / (7 * n), 4),
                "worst_off_missed_days": max(missed.values()),
                "bookings_changed": 0,
                "runtime_ms": dt_ms,
            })

        # Failure scenario: close slot S01 and compare Full Re-solve vs Minimum-Change Repair
        init = solve(base)
        broken = with_previous(base, init["assignments"])
        broken["slots"][0]["closed"] = True

        t0 = time.perf_counter()
        rep = solve(broken)
        rep_ms = round((time.perf_counter() - t0) * 1000, 2)
        rows.append({
            "students": n,
            "method": "Repair (Min-Change)",
            "assigned_count": rep["served"],
            "first_choice_rate": round(sum(1 for r in broken["requests"] if rep["assignments"][r["id"]] == r.get("preferred")) / n, 4),
            "worst_off_missed_days": n - rep["served"],
            "bookings_changed": rep["movements"],
            "runtime_ms": rep_ms,
        })

        rebuild = deepcopy(broken)
        for r in rebuild["requests"]:
            r.pop("previous", None)
        t0 = time.perf_counter()
        full = solve(rebuild)
        full_ms = round((time.perf_counter() - t0) * 1000, 2)
        full_moves = sum(sid is not None and full["assignments"][rid] != sid for rid, sid in init["assignments"].items())
        rows.append({
            "students": n,
            "method": "Full Re-solve",
            "assigned_count": full["served"],
            "first_choice_rate": round(sum(1 for r in rebuild["requests"] if full["assignments"][r["id"]] == r.get("preferred")) / n, 4),
            "worst_off_missed_days": n - full["served"],
            "bookings_changed": full_moves,
            "runtime_ms": full_ms,
        })

    with open("benchmark_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    try:
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 4.5))
        for m in ("FCFS", "Plain Min-Cost Flow", "Fairness-Aware Flow"):
            sub = [r for r in rows if r["method"] == m]
            ax.plot([r["students"] for r in sub], [r["worst_off_missed_days"] for r in sub], marker="o", label=m)
        ax.set_xlabel("Synthetic Students")
        ax.set_ylabel("Worst-Off Student (Missed Days / 7)")
        ax.set_title("Synthetic Benchmark: Worst-Off Student vs Cohort Size")
        ax.legend()
        fig.tight_layout()
        fig.savefig("benchmark_chart.png", dpi=150)
        plt.close(fig)
    except ImportError:
        pass
    return rows


if __name__ == "__main__":
    scale_rows = run_scale_benchmark()
    print(json.dumps({"legacy": main(), "scale_benchmark": scale_rows}, indent=2))
