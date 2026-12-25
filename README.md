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

## Built for Winter Hacks vs. New for GenHacks

| | Built for Winter Hacks | New for GenHacks |
| --- | --- | --- |
| **Backend & Hosting** | AWS Lambda, API Gateway, DynamoDB, Amplify, Secrets Manager | Single **FastAPI** app serving both `/api/*` and `web/` locally |
| **Persistence** | In-memory `MemoryStore` locally / DynamoDB on AWS | **`SqlStore`** via `DATABASE_URL` (local SQLite `garam_pani.db`) with atomic optimistic version locking |
| **Fairness** | Missed-day fairness via `next-day` | Extends missed-day fairness to **7-day approved dissatisfaction** (unassigned = 10, otherwise preference distance), with a Warden on/off toggle, 7-day grid, and plain student reason |
| **Benchmarking** | Single 40-student / 7-day script | Extended `benchmark.py` for **30, 100, and 300 synthetic students** (fixed seeds), exporting `benchmark_results.csv` and `benchmark_chart.png` |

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

## Visuals & Synthetic Benchmark (`python benchmark.py`)

*All benchmark numbers and charts below are from synthetic cohorts (`SEED = 2026`, 7-day simulation); no real hostel data is used. Note the trade-off: Fairness-Aware Flow keeps the exact same total assigned count as Plain Min-Cost Flow and cuts worst-off missed days from 7 down to 2–4, at the cost of a ~4–6 percentage point drop in overall first-choice rate.*

![Synthetic 7-Day Fairness Comparison](fairness_comparison_chart.png)

![Synthetic Benchmark: Worst-Off Student vs Cohort Size](benchmark_chart.png)

| Students | Method | Assigned (7d) | First-Choice Rate | Worst-Off Missed Days | Bookings Changed | Runtime (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| 30 | FCFS | 140 | 0.5333 | 7 | 0 | 3.48 |
| 30 | Plain Min-Cost Flow | 154 | 0.4333 | 7 | 0 | 17.58 |
| 30 | Fairness-Aware Flow | 154 | 0.3810 | 4 | 0 | 15.71 |
| 100 | FCFS | 560 | 0.7400 | 7 | 0 | 9.39 |
| 100 | Plain Min-Cost Flow | 623 | 0.6600 | 7 | 0 | 235.15 |
| 100 | Fairness-Aware Flow | 623 | 0.6129 | 2 | 0 | 175.58 |
| 300 | FCFS | 1729 | 0.7267 | 7 | 0 | 48.35 |
| 300 | Plain Min-Cost Flow | 1841 | 0.7100 | 7 | 0 | 1058.90 |
| 300 | Fairness-Aware Flow | 1841 | 0.6467 | 2 | 0 | 1097.52 |

#### Failure Recovery: Minimum-Change Repair vs. Full Re-solve (Slot `S01` Closed)

*In this synthetic test, Full Re-solve and Repair (Min-Change) tied on both assigned count and bookings changed.*

| Students | Method | Assigned | Bookings Changed | Runtime (ms) |
| --- | --- | --- | --- | --- |
| 30 | Repair (Min-Change) | 20 | 2 | 2.09 |
| 30 | Full Re-solve | 20 | 2 | 2.99 |
| 100 | Repair (Min-Change) | 82 | 7 | 16.91 |
| 100 | Full Re-solve | 82 | 7 | 16.11 |
| 300 | Repair (Min-Change) | 239 | 24 | 142.20 |
| 300 | Full Re-solve | 239 | 24 | 131.10 |

---

## Libraries & AI Tools

- **Libraries**: FastAPI, Uvicorn, SQLAlchemy, psycopg2-binary, pytest, httpx, matplotlib.
- **AI Tools**: Antigravity (Gemini) assisted with FastAPI/SqlStore migration, fairness memory integration, benchmark extension, and tests.

## Limitations

- Synthetic scheduling prototype; no real hostel pilot, geyser hardware control, or water temperature sensing.
- Student/Warden switch is a role preview, not authenticated user accounts.
- Assumes truthful availability and warden-confirmed physical capacity.
