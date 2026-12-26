"""Reproducible simulation. No real residents or measured hostel outcomes."""
from copy import deepcopy
import csv
import json
import math
import os
import platform
import random
import statistics
import sys
import time
from garam_pani.demo import fixture
from garam_pani.engine import solve, fcfs, with_previous

SEED = 2026
SEEDS = [2026, 2027, 2028, 2029, 2030]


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


def _check_violations(plan, assignments):
    cap_used = {s["id"]: 0 for s in plan["slots"]}
    slots_by_id = {s["id"]: s for s in plan["slots"]}
    violations = 0
    for r in plan["requests"]:
        sid = assignments.get(r["id"])
        if sid is None:
            continue
        s = slots_by_id.get(sid)
        if s is None or s.get("closed", False) or not (r["start"] <= s["start"] and s["end"] <= r["end"]):
            violations += 1
        else:
            cap_used[sid] += 1
    for sid, used in cap_used.items():
        if used > slots_by_id[sid]["capacity"]:
            violations += (used - slots_by_id[sid]["capacity"])
    return violations


def run_scale_benchmark():
    fairness_rows = []
    for seed in SEEDS:
        for n in (30, 100, 300):
            base = _synthetic_cohort(n, seed)
            rank = {s["id"]: i for i, s in enumerate(base["slots"])}
            for method in ("FCFS", "Plain Min-Cost Flow", "Fairness-Aware Flow"):
                missed = {r["id"]: 0 for r in base["requests"]}
                dissatisfaction = {r["id"]: 0 for r in base["requests"]}
                t0 = time.perf_counter()
                total_assigned = 0
                first_choices = 0
                for _day in range(7):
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
                missed_vals = list(missed.values())
                dist = {str(k): sum(1 for v in missed_vals if v == k) for k in range(8)}
                fairness_rows.append({
                    "seed": seed,
                    "students": n,
                    "method": method,
                    "total_requests_7d": 7 * n,
                    "assigned_count": total_assigned,
                    "allocation_rate": round(total_assigned / (7 * n), 4),
                    "first_choice_rate": round(first_choices / (7 * n), 4),
                    "worst_missed_days": max(missed_vals),
                    "mean_missed_days": round(statistics.mean(missed_vals), 3),
                    "missed_dist": json.dumps(dist),
                    "runtime_ms": dt_ms,
                })

    # Multi-seed summary (mean & std across 5 seeds)
    summary_rows = []
    for n in (30, 100, 300):
        for method in ("FCFS", "Plain Min-Cost Flow", "Fairness-Aware Flow"):
            sub = [r for r in fairness_rows if r["students"] == n and r["method"] == method]
            summary_rows.append({
                "students": n,
                "method": method,
                "assigned_mean": round(statistics.mean(r["assigned_count"] for r in sub), 2),
                "assigned_std": round(statistics.pstdev(r["assigned_count"] for r in sub), 2),
                "alloc_rate_mean": round(statistics.mean(r["allocation_rate"] for r in sub), 4),
                "first_choice_mean": round(statistics.mean(r["first_choice_rate"] for r in sub), 4),
                "worst_missed_mean": round(statistics.mean(r["worst_missed_days"] for r in sub), 2),
                "mean_missed_mean": round(statistics.mean(r["mean_missed_days"] for r in sub), 3),
                "runtime_ms_mean": round(statistics.mean(r["runtime_ms"] for r in sub), 2),
            })

    with open("benchmark_fairness.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(fairness_rows[0].keys()))
        writer.writeheader()
        writer.writerows(fairness_rows)

    return fairness_rows, summary_rows


def run_failure_recovery_benchmark():
    rows = []
    for n in (30, 100, 300):
        base = _synthetic_cohort(n, SEED)
        init = solve(base)
        orig = init["assignments"]
        assigned_before = init["served"]

        # Identify peak-demand slot
        slot_counts = {s["id"]: sum(1 for v in orig.values() if v == s["id"]) for s in base["slots"]}
        peak_sid = max(slot_counts, key=lambda k: slot_counts[k])

        scenarios = []
        # 1. Early morning slot unavailable (S01)
        p1 = with_previous(base, orig); p1["slots"][0]["closed"] = True
        scenarios.append(("1_early_slot_S01_closed", p1))
        # 2. Middle slot unavailable (S06)
        p2 = with_previous(base, orig); p2["slots"][5]["closed"] = True
        scenarios.append(("2_middle_slot_S06_closed", p2))
        # 3. Peak-demand slot unavailable
        p3 = with_previous(base, orig)
        next(s for s in p3["slots"] if s["id"] == peak_sid)["closed"] = True
        scenarios.append((f"3_peak_slot_{peak_sid}_closed", p3))
        # 4. Partial capacity reduction (halve peak slot capacity)
        p4 = with_previous(base, orig)
        ps = next(s for s in p4["slots"] if s["id"] == peak_sid)
        ps["capacity"] = max(1, ps["capacity"] // 2)
        scenarios.append((f"4_partial_cap_{peak_sid}", p4))
        # 5. Two consecutive slots unavailable (S05, S06)
        p5 = with_previous(base, orig)
        p5["slots"][4]["closed"] = True; p5["slots"][5]["closed"] = True
        scenarios.append(("5_two_consecutive_S05_S06", p5))
        # 6. Student availability changes after publication (10% shift +15 min)
        p6 = with_previous(base, orig)
        for r in p6["requests"][:max(1, n // 10)]:
            if r["end"] + 15 <= 540:
                r["start"] += 15; r["end"] += 15
        scenarios.append(("6_availability_shift_10pct", p6))
        # 7. Student cancellation and waitlist recovery (remove 10% of assigned)
        p7 = with_previous(base, orig)
        assigned_ids = [rid for rid, sid in orig.items() if sid is not None][:max(1, n // 10)]
        p7["requests"] = [r for r in p7["requests"] if r["id"] not in set(assigned_ids)]
        scenarios.append(("7_cancellation_10pct", p7))

        for sc_name, broken in scenarios:
            for method in ("Repair (Min-Change)", "Full Re-solve"):
                p_in = deepcopy(broken)
                if method == "Full Re-solve":
                    for r in p_in["requests"]:
                        r.pop("previous", None)
                t0 = time.perf_counter()
                res = solve(p_in)
                dt_ms = round((time.perf_counter() - t0) * 1000, 2)
                new_asgn = res["assignments"]
                active_ids = [r["id"] for r in p_in["requests"]]
                preserved = sum(1 for rid in active_ids if orig.get(rid) is not None and new_asgn.get(rid) == orig.get(rid))
                moved = sum(1 for rid in active_ids if orig.get(rid) is not None and new_asgn.get(rid) is not None and new_asgn.get(rid) != orig.get(rid))
                lost = sum(1 for rid in active_ids if orig.get(rid) is not None and new_asgn.get(rid) is None)
                newly_alloc = sum(1 for rid in active_ids if orig.get(rid) is None and new_asgn.get(rid) is not None)
                rows.append({
                    "students": n,
                    "scenario": sc_name,
                    "method": method,
                    "assigned_before": assigned_before,
                    "assigned_after": res["served"],
                    "unassigned_after": len(active_ids) - res["served"],
                    "preserved": preserved,
                    "moved": moved,
                    "lost": lost,
                    "newly_allocated": newly_alloc,
                    "total_disruptions": moved + lost,
                    "violations": _check_violations(p_in, new_asgn),
                    "runtime_ms": dt_ms,
                })

    with open("benchmark_failure_recovery.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    fairness_rows, summary_rows = run_scale_benchmark()
    failure_rows = run_failure_recovery_benchmark()
    out = {
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "command": "python benchmark.py",
        },
        "legacy": main(),
        "fairness_summary_5_seeds": summary_rows,
        "failure_recovery": failure_rows,
    }
    with open("benchmark_results.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps({"environment": out["environment"], "fairness_summary_5_seeds": summary_rows}, indent=2))
