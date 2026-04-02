# Local Testing Guide

This guide walks through setting up the Metabolic Calibration Engine (MCE) for local development and testing — both the Python backend and the Next.js dashboard.

## Prerequisites

- Python >= 3.11
- Node.js >= 18 (with npm)
- macOS (tested on Darwin)

## 1. Backend Setup

All backend commands are run from the `backend/` directory.

```bash
cd backend
```

### Create a virtual environment and install dependencies

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

This installs the `mce` CLI tool along with dev dependencies (pytest, httpx, ruff).

### Verify the install

```bash
mce --help
```

You should see subcommands: `generate`, `profile`, `compute`, `summary`, `delete`, `serve`, `import`, `export`, `strip`, `dexa`.

## 2. Seed the Database with Synthetic Data

Before running the API or dashboard, you need data in the SQLite database. The generator creates realistic synthetic data without needing a real Apple Health export.

### Generate data

```bash
mce generate --scenario steady_cut --days 60
```

This writes 60 days of data to `data/mce.db` (created automatically). The date range always ends on today, so a 60-day generation covers the last 60 days.

Available scenarios:

| Scenario | Days | Description |
|---|---|---|
| `quick_check` | 14 | Short maintenance window, no missing data |
| `steady_cut` | 60 | Moderate caloric deficit (-0.5 kg/week) |
| `aggressive_cut` | 90 | Large deficit (-1.0 kg/week), 10% missing weights |
| `lean_bulk` | 90 | Slow surplus (+0.25 kg/week), athlete activity |
| `maintenance` | 30 | Weight-stable, moderate activity |
| `inconsistent` | 60 | 30% missing weights, 20% missing watch data |

### Set a user profile

The computation pipeline needs a profile for BMR formulas:

```bash
mce profile set --sex male --dob 1990-05-15 --height 175
```

### Run the computation pipeline

```bash
mce compute
```

This applies EMA smoothing, BMR estimation, and intake inference to all daily records. Add `-v` for a per-day table:

```bash
mce compute -v
```

### (Optional) Add DEXA scans

To test DEXA-anchored calibration (Phase C), you need at least two scans with daily data between them. The scan dates must fall within your generated data range (the last N days up to today).

For a 60-day `steady_cut`, the data covers roughly the last 2 months. Pick two dates within that window — for example, ~2 weeks into the range and ~6 weeks in:

```bash
# Compute dates relative to today (macOS date command)
SCAN1=$(date -v-45d +%Y-%m-%d)
SCAN2=$(date -v-15d +%Y-%m-%d)

mce dexa add --date "$SCAN1" --fm 12.5 --ffm 57.0 --bmc 3.0 --bf 17.2
mce dexa add --date "$SCAN2" --fm 11.8 --ffm 57.5 --bmc 3.0 --bf 16.5
mce compute   # re-run to pick up DEXA calibration
```

Verify with:

```bash
mce dexa list
```

## 3. Start the Backend API

```bash
mce serve
```

The FastAPI server starts on `http://localhost:8000`. You can verify it's working:

```bash
curl http://localhost:8000/api/daily-summaries | head -c 200
```

Key endpoints to test manually:

| Endpoint | Method | Description |
|---|---|---|
| `/api/daily-summaries` | GET | All daily records (supports `?start=&end=&min_quality=`) |
| `/api/daily-summaries` | DELETE | Delete summaries (supports `?start=&end=`) |
| `/api/all-data` | DELETE | Delete all data from all tables |
| `/api/summary-stats` | GET | Rolling averages (supports `?days=14`) |
| `/api/user-profile` | GET | Current profile |
| `/api/dexa-scans` | GET | All DEXA scans |
| `/api/export` | GET | CSV download |

Interactive API docs are available at `http://localhost:8000/docs` (Swagger UI).

## 4. Frontend Setup

Open a **separate terminal** — the backend must keep running. All frontend commands are from the `frontend/` directory.

```bash
cd frontend
```

### Install dependencies

```bash
npm install
```

### Start the dev server

```bash
npm run dev
```

The dashboard starts on `http://localhost:3000`. It proxies all `/api/*` requests to `http://localhost:8000` via the rewrite rule in `next.config.ts`.

### Mock data mode

If you want to run the frontend **without** the backend (e.g. for UI-only work), set the mock flag:

```bash
NEXT_PUBLIC_USE_MOCK=true npm run dev
```

This uses the TypeScript synthetic data generator (`lib/mock/generate-data.ts`) instead of API calls. The frontend also automatically falls back to mock data if the backend is unreachable.

## 5. Running the Backend Tests

From the `backend/` directory (with the venv active):

```bash
pytest
```

This runs the full suite (~175 tests). Useful flags:

```bash
pytest -v                       # verbose — show each test name
pytest -x                       # stop on first failure
pytest tests/test_api.py        # run a single module
pytest -k "test_dexa"           # run tests matching a pattern
```

The test suite covers:
- **test_bmr.py** — BMR formula validation against published values
- **test_smoothing.py** — EMA and moving average correctness
- **test_engine.py** — Core pipeline logic
- **test_db.py** — Database CRUD operations
- **test_generate.py** — Synthetic data generator
- **test_parser.py** — Apple Health XML parsing
- **test_strip.py** — XML stripping utility
- **test_api.py** — API endpoint integration tests (uses httpx async client)
- **test_cli.py** — CLI command tests
- **test_dexa.py** — DEXA integration and calibration math
- **test_audit_fixes.py** — Regression tests for recent bug fixes

### Linting

```bash
ruff check src/ tests/
```

## 6. Frontend Linting

```bash
cd frontend
npm run lint
```

## 7. Testing with Real Apple Health Data

If you have an Apple Health export:

1. **Export from iPhone**: Health app > profile picture > Export All Health Data. This produces a ZIP containing `export.xml`.

2. **(Recommended) Strip the export** to reduce file size — the full XML can be several GB:
   ```bash
   mce strip export.xml -o stripped.xml
   ```

3. **Import into the database**:
   ```bash
   mce import stripped.xml
   ```
   Optionally filter by date:
   ```bash
   mce import stripped.xml --start 2024-06-01 --end 2025-03-01
   ```

4. **Set your profile and compute**:
   ```bash
   mce profile set --sex male --dob 1990-05-15 --height 175
   mce compute
   ```

5. **Start the stack** and open the dashboard:
   ```bash
   mce serve &
   cd ../frontend && npm run dev
   ```
   Navigate to `http://localhost:3000`.

## 8. End-to-End Workflow Checklist

A quick checklist to verify the full stack is working:

- [ ] `mce generate` completes without errors
- [ ] `mce profile set` and `mce profile show` round-trip correctly
- [ ] `mce compute` prints a summary with non-zero intake/TDEE
- [ ] `mce serve` starts and `curl localhost:8000/api/daily-summaries` returns JSON
- [ ] `npm run dev` starts and `http://localhost:3000` loads the dashboard
- [ ] Dashboard shows weight chart, intake chart, energy chart, and stat cards
- [ ] Date range selector (2W / 1M / 2M / ALL) filters the charts
- [ ] DEXA page (`/dexa`) loads and the form accepts new scans
- [ ] `pytest` passes all tests

## 9. Clearing Data

To reset the database for a fresh test run, use the `mce delete` command.

### Delete all daily summaries

```bash
mce delete --yes
```

### Delete a specific date range

```bash
mce delete --start 2025-01-05 --end 2025-01-10
```

### Delete everything (summaries + DEXA scans + user profile)

```bash
mce delete --all --yes
```

### API equivalents

```bash
# Delete daily summaries (optional date filter)
curl -X DELETE "http://localhost:8000/api/daily-summaries"
curl -X DELETE "http://localhost:8000/api/daily-summaries?start=2025-01-01&end=2025-01-31"

# Nuclear: delete all data from all tables
curl -X DELETE "http://localhost:8000/api/all-data"
```

## 10. Common Issues

**"No data to compute"** — You haven't generated or imported data yet. Run `mce generate` first.

**Dashboard shows mock data despite backend running** — Check that `NEXT_PUBLIC_USE_MOCK` is not set to `true`. Also verify the backend is accessible at `http://localhost:8000`.

**API returns 500** — Check that you've run `mce compute` after generating/importing data. The pipeline must run to populate computed fields (smoothed weight, TDEE, intake).

**Port already in use** — The backend defaults to port 8000 and the frontend to 3000. If either is taken:
```bash
mce serve --port 8001                    # backend on different port
```
Note: if you change the backend port, update the rewrite in `frontend/next.config.ts` to match.

**Database path** — All CLI commands default to `data/mce.db` relative to the working directory. Run commands from the `backend/` directory, or pass `--db /absolute/path/to/mce.db` explicitly.
