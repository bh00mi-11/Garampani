# Garam Pani

**Fair, explainable hot-water scheduling for student hostels.**

## Built for Winter Hacks vs. New for GenHacks

| | Built for Winter Hacks | New for GenHacks |
| --- | --- | --- |
| **Backend & Hosting** | AWS Lambda, API Gateway, DynamoDB, Amplify, Secrets Manager | Single **FastAPI** app serving both `/api/*` and `web/`, deployable on **Deployxa** |
| **Persistence** | In-memory `MemoryStore` locally / DynamoDB on AWS | **`SqlStore`** via `DATABASE_URL` (SQLite locally, PostgreSQL in production) with atomic optimistic version locking |
| **Fairness** | 7-day missed-day counter via `next-day` | **Fairness memory** tracking per-student dissatisfaction from approved rosters (once per date, replaced on repair), with a Warden on/off toggle and plain student reason |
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

*All benchmark numbers below are from synthetic cohorts (`SEED = 2026`, 7-day simulation); no real hostel data is used.*

| Students | Method | Assigned (7d) | First-Choice Rate | Worst-Off Missed Days | Bookings Changed | Runtime (ms) |
| --- | --- | --- | --- | --- | --- | --- |
| 30 | FCFS | 140 | 0.5333 | 7 | 0 | 2.79 |
| 30 | Plain Min-Cost Flow | 154 | 0.4333 | 7 | 0 | 12.51 |
| 30 | Fairness-Aware Flow | 154 | 0.3905 | 4 | 0 | 12.66 |
| 100 | FCFS | 560 | 0.7400 | 7 | 0 | 7.67 |
| 100 | Plain Min-Cost Flow | 623 | 0.6600 | 7 | 0 | 89.87 |
| 100 | Fairness-Aware Flow | 623 | 0.6114 | 2 | 0 | 92.08 |
| 300 | FCFS | 1729 | 0.7267 | 7 | 0 | 21.54 |
| 300 | Plain Min-Cost Flow | 1841 | 0.7100 | 7 | 0 | 731.39 |
| 300 | Fairness-Aware Flow | 1841 | 0.6581 | 2 | 0 | 737.54 |

#### Failure Recovery: Minimum-Change Repair vs. Full Re-solve (Slot `S01` Closed)

*In this synthetic test, Full Re-solve and Repair (Min-Change) tied on both assigned count and bookings changed.*

| Students | Method | Assigned | Bookings Changed | Runtime (ms) |
| --- | --- | --- | --- | --- |
| 30 | Repair (Min-Change) | 20 | 2 | 1.78 |
| 30 | Full Re-solve | 20 | 2 | 1.63 |
| 100 | Repair (Min-Change) | 82 | 7 | 13.17 |
| 100 | Full Re-solve | 82 | 7 | 12.28 |
| 300 | Repair (Min-Change) | 239 | 24 | 110.05 |
| 300 | Full Re-solve | 239 | 24 | 101.80 |

## Libraries & AI Tools

- **Libraries**: FastAPI, Uvicorn, SQLAlchemy, psycopg2-binary, pytest, httpx, matplotlib.
- **AI Tools**: Antigravity (Gemini) assisted with FastAPI/SqlStore migration, fairness memory integration, benchmark extension, and tests.

## Limitations

- Synthetic scheduling prototype; no real hostel pilot, geyser hardware control, or water temperature sensing.
- Student/Warden switch is a role preview, not authenticated user accounts.
- Assumes truthful availability and warden-confirmed physical capacity.
