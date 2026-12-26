# Garam Pani

**Fair, explainable hot-water scheduling for student hostels.** Built for **GenHacks** by **Bhoomi Gulabani** and **Aadi Harale**.

---

## The Problem

Hostel residents need hot water before morning classes, but geyser capacity is limited to a few service positions per 15-minute period. With **first-come, first-served (FCFS)** booking:
- Flexible students often take early slots that constrained students *must* use, leaving later slots empty.
- Waitlisted students never learn **why** they didn't fit.
- If a geyser or slot breaks mid-morning, a full re-solve shuffles everyone's confirmed booking.

## How We Approach It

1. **Integer Min-Cost Flow (`garam_pani/engine.py`)**: Maximizes total students served first, then minimizes preference distance.
2. **7-Day Fairness Memory (`garam_pani/api.py`)**: Tracks each student's approved dissatisfaction over the last 7 days (`10` if unassigned, otherwise distance from preferred slot) and gives priority to students who had worse outcomes—without ever reducing total capacity served.
3. **Minimum-Change Repair**: When a slot closes, repairs the roster by maximizing served students first, then minimizing moved bookings (`old → new`).
4. **Explainable UI (`web/`)**: Students see their confirmed slot, waitlist bottleneck, or fairness priority reason; Wardens get a 7-day fairness grid, a fairness on/off toggle, and a **Copy roster** button.

```mermaid
flowchart TD
    A["Student submits availability & preference"] --> B["Min-Cost Flow + 7-Day Fairness"]
    B --> C["Warden reviews draft & bottlenecks"]
    C -->|Approve| D["Published roster + 7-day history updated"]
    C -->|Slot breaks| E["Minimum-change repair (old → new)"]
    E --> C
```

## Why This Is Useful & Future Scope

- **Useful today**: Turns an opaque, unfair morning rush into a transparent, capacity-feasible schedule that wardens can inspect, repair, and copy in one click.
- **Future scope**: Real hostel pilot with live student accounts, automated notifications, and multi-block/multi-geyser scheduling.

---

## Setup & Run Locally (Windows)

```powershell
git clone -b genhacks https://github.com/bh00mi-11/Garampani.git
cd Garampani
pip install -r requirements.txt
uvicorn garam_pani.app:app --reload
```

Open **`http://localhost:8000`** in your browser. Data is stored in a local SQLite file (`garam_pani.db`).

Run tests:

```powershell
python -m pytest -v
```

---

## Visuals & Synthetic Benchmark (`python benchmark.py && python generate_charts.py`)

*All benchmark numbers and charts below are from synthetic cohorts (`SEEDS = [2026, 2027, 2028, 2029, 2030]`, 7-day simulation); no real hostel data is used. The original `seed-2026` demonstration is preserved in `benchmark.py` as a historical reference alongside the expanded 5-seed evaluation.*

- **74.3% reduction** in average worst-off missed days for 100 and 300 students (`7.0` → `1.8`).
- **Identical allocations** in all 15 paired fairness experiments (`Plain Min-Cost Flow` vs `Fairness-Aware Flow`).
- **46 booking disruptions prevented** across 21 paired failure scenarios (**8 wins, 13 ties, 0 losses**; **0 violations** across 42 runs).
- **32 automated tests and 6 subtests passed**.

![Synthetic 7-Day Fairness Comparison](fairness_comparison_chart.png)

![Synthetic Allocation Efficiency](benchmark_chart.png)

![Synthetic Failure Recovery](failure_recovery_chart.png)

![Synthetic Fairness vs. First-Choice Trade-Off](fairness_tradeoff_chart.png)

![Synthetic 7-Day Missed-Days Distribution](missed_days_distribution.png)

### Multi-Seed 7-Day Fairness (Mean ± Std across 5 Seeds)

*Denominators: `Alloc Rate` and `First-Choice Rate` are divided by `7 × Students`. Outputs saved to `benchmark_fairness.csv` and `benchmark_results.json`.*

| Students | Method | Assigned Mean ± Std | Alloc Rate | First-Choice Rate | Worst Missed (Mean) | Mean Missed | Runtime (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | FCFS | 140.00 ± 8.85 | 0.6667 | 0.5133 | 7.00 | 2.333 | 4.07 |
| 30 | Plain Min-Cost Flow | 154.00 ± 7.67 | 0.7333 | 0.5067 | 7.00 | 1.867 | 17.95 |
| 30 | Fairness-Aware Flow | 154.00 ± 7.67 | 0.7333 | 0.3971 | 3.40 | 1.867 | 17.96 |
| 100 | FCFS | 567.00 ± 21.23 | 0.8100 | 0.7180 | 7.00 | 1.330 | 11.79 |
| 100 | Plain Min-Cost Flow | 620.20 ± 19.09 | 0.8860 | 0.6680 | 7.00 | 0.798 | 127.87 |
| 100 | Fairness-Aware Flow | 620.20 ± 19.09 | 0.8860 | 0.5872 | 1.80 | 0.798 | 127.87 |
| 300 | FCFS | 1724.80 ± 18.57 | 0.8213 | 0.7613 | 7.00 | 1.251 | 31.69 |
| 300 | Plain Min-Cost Flow | 1878.80 ± 31.18 | 0.8947 | 0.6600 | 7.00 | 0.737 | 1025.84 |
| 300 | Fairness-Aware Flow | 1878.80 ± 31.18 | 0.8947 | 0.5990 | 1.80 | 0.737 | 1016.10 |

### Failure Recovery (7 Scenarios × 3 Cohort Sizes = 21 Pairs)

*Saved to `benchmark_failure_recovery.csv`. Both `Repair (Min-Change)` and `Full Re-solve` achieved identical post-failure allocation counts in all 21 pairs with 0 capacity/availability violations. Across all 21 pairs: **8 wins, 13 ties, 0 losses**, preventing **46** total booking disruptions (largest improvement: **17** disruptions prevented in `300 / 7_cancellation_10pct`, 7 vs. 24).*

---

## Student Validation (`n = 5` Preliminary Student Feedback)

*Separate from the synthetic algorithm benchmarks above, we collected **5 preliminary student feedback responses** via Google Forms (3 Boys' Hostel residents, 2 Girls' Hostel residents). Full aggregate report: [docs/STUDENT_FEEDBACK_REPORT.md](docs/STUDENT_FEEDBACK_REPORT.md) (individual responses are kept private).*

- **Problem**: **4/5** face daily or frequent hot-water difficulties; **4/5** wait 5–30 minutes; **5/5** report it has affected their college schedule.
- **Acceptance**: **5/5** rated the prototype `5/5` for ease of understanding; **4/5** prefer GaramPaani over FCFS (`1/5` no preference); **4/5** would use it (`1/5` maybe).
- **Conditions**: **2/5** support historical fairness unconditionally (`3/5` *Depends*); **3/5** accept ±15 min alternatives unconditionally (`2/5` *Depends*), reinforcing the need for availability constraints, consent, and warden oversight.
- **Disclosures**: Small convenience sample (`n = 5`), self-reported experiences, prototype walkthrough feedback rather than operational usage, no real hostel deployment, and **0/5** open-ended suggestions submitted.

![Preliminary Anonymous Student Feedback](student_feedback_chart.png)

---

## Libraries & AI Tools

- **Libraries**: FastAPI, Uvicorn, SQLAlchemy, psycopg2-binary, pytest, httpx, matplotlib.
- **AI Tools**: Antigravity (Gemini) assisted with FastAPI/SqlStore migration, fairness memory integration, benchmark extension, and tests.

## Limitations

- Synthetic scheduling prototype; no real hostel pilot, geyser hardware control, or water temperature sensing.
- Student/Warden switch is a role preview, not authenticated user accounts.
- Assumes truthful availability and warden-confirmed physical capacity.
