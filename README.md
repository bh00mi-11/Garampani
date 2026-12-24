# Garam Pani

**Fair, explainable hot-water scheduling for student hostels.**

## Built for Winter Hacks vs. New for GenHacks

| | Built for Winter Hacks | New for GenHacks |
| --- | --- | --- |
| **Backend & Hosting** | AWS Lambda, API Gateway, DynamoDB, Amplify, Secrets Manager | Single **FastAPI** app serving both `/api/*` and `web/`, deployable on **Deployxa** |
| **Persistence** | In-memory `MemoryStore` locally / DynamoDB on AWS | **`SqlStore`** via `DATABASE_URL` (SQLite locally, PostgreSQL in production) with atomic optimistic version locking |
| **Fairness** | Missed-day fairness via `next-day` | Extends missed-day fairness to **7-day approved dissatisfaction** (unassigned = 10, otherwise preference distance), with a Warden on/off toggle and plain student reason |
| **Benchmarking** | Single 40-student / 7-day script | Extended `benchmark.py` for **30, 100, and 300 synthetic students** (fixed seeds), exporting `benchmark_results.csv` and `benchmark_chart.png` |

## Architecture

- **Frontend (`web/`)**: Vanilla HTML/CSS/JavaScript with Student and Warden role views, same-origin `/api` calls, and a Fairness memory toggle.
- **API (`garam_pani/app.py`, `garam_pani/api.py`)**: FastAPI serves `web/` and proxies `/api/*` to `dispatch()` with `SqlStore`.
- **Database (`garam_pani/sql_store.py`)**: Reads `DATABASE_URL` (defaults to `sqlite:///garam_pani.db`; supports `postgres://` and `postgresql://`). Uses atomic `UPDATE ... WHERE pk = :pk AND version = :expected` for optimistic concurrency.
- **Solver (`garam_pani/engine.py`)**: Custom integer minimum-cost flow (`Flow.min_cost`) with strict lexicographic priorities:
  - **Generate**: `(1) most students assigned`, `(2) fairness-weighted preference cost`.
  - **Repair**: `(1) most students assigned`, `(2) fewest bookings changed`, `(3) fairness-weighted preference cost`.

## Setup & Run Locally

```bash
pip install -r requirements.txt
uvicorn garam_pani.app:app --reload
# Visit http://127.0.0.1:8000
```

Run tests:

```bash
python -m pytest -v
```

## Deploy on Deployxa

1. Connect the repository (`genhacks` branch) in Deployxa (uses `Dockerfile` / `Procfile`).
2. Provision a PostgreSQL database and set `DATABASE_URL` in environment variables.
3. Deployxa injects `PORT`; the container starts `uvicorn garam_pani.app:app --host 0.0.0.0 --port ${PORT:-8000}`.

## Synthetic Benchmark (`python benchmark.py`)

*All benchmark numbers below are from synthetic cohorts (`SEED = 2026`, 7-day simulation); no real hostel data is used. Note the trade-off: Fairness-Aware Flow keeps the exact same total assigned count as Plain Min-Cost Flow and cuts worst-off missed days from 7 down to 2–4, at the cost of a ~4–6 percentage point drop in overall first-choice rate.*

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

## Libraries & AI Tools

- **Libraries**: FastAPI, Uvicorn, SQLAlchemy, psycopg2-binary, pytest, httpx, matplotlib.
- **AI Tools**: Antigravity (Gemini) assisted with FastAPI/SqlStore migration, fairness memory integration, benchmark extension, and tests.

## Limitations

- Synthetic scheduling prototype; no real hostel pilot, geyser hardware control, or water temperature sensing.
- Student/Warden switch is a role preview, not authenticated user accounts.
- Assumes truthful availability and warden-confirmed physical capacity.
