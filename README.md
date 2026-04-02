# Metabolic Calibration Engine (MCE)

A personal health analytics system that reconstructs daily caloric intake **without a food diary**. It combines Apple Health data (weight, Apple Watch energy, activity metrics) with periodic DEXA body composition scans to derive an empirically grounded estimate of resting metabolic rate and daily food consumption.

![Dashboard Screenshot](metabolism-dashboard.png)

## How It Works

The core insight: food logging is unreliable (studies show 20-40% under-reporting). Instead of fixing logging, the MCE eliminates it entirely by inverting the energy balance equation:

```
Intake = [BMR + Active Energy + Weight Change x Energy Density] / 0.9
```

Given what the body burned (measured by Apple Watch) and how weight changed (measured by scale + DEXA), the only unknown is what went in.

## Features

- **5 BMR formulas** including Chinese-population-specific models (Mao 2020, Liu 1995) with population-level deflation correction
- **3-phase calibration**: Cold Start (formula-based) -> Empirical (weight trajectory) -> DEXA-Anchored (composition-calibrated)
- **InBody-to-DEXA calibration**: Rolling blend model that corrects daily bioimpedance readings against quarterly DEXA ground truth
- **Apple Health XML parser**: Streaming parser for multi-GB health exports with privacy preprocessor
- **Interactive dashboard**: Dark-themed Next.js frontend with 10 chart sections, responsive 3-column layout
- **CLI tooling**: Full pipeline management via `mce` commands

## Architecture

```
Apple Health XML  -->  Parser  -->  SQLite DB  -->  Compute Engine  -->  Dashboard
                                       ^
DEXA Scan Entry  ------>  Manual  -----'
```

| Component | Technology |
|-----------|-----------|
| Backend | Python 3.11+, FastAPI, SQLite (WAL mode) |
| Frontend | Next.js (App Router), TypeScript, Tailwind CSS v4, Recharts |
| Packaging | uv (Python), npm (Node) |
| CLI | Typer + Rich |

## Quick Start

### Backend

```bash
cd backend
uv sync
uv run mce generate --scenario steady-cut --days 60
uv run mce profile set --sex male --dob 1990-05-15 --height 175
uv run mce compute
uv run mce serve
```

### Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000 (proxies API to :8000)
```

Or run with mock data (no backend needed):

```bash
NEXT_PUBLIC_USE_MOCK=true npm run dev
```

## Importing Real Apple Health Data

1. **Export from iPhone**: Settings > Health > Export All Health Data. This produces a ZIP containing `export.xml`.

2. **Strip to only needed data** (recommended — the full export can be several GB):
   ```bash
   cd backend
   uv run mce strip export.xml -o stripped.xml
   ```
   Optionally filter to a date range:
   ```bash
   uv run mce strip export.xml -o stripped.xml --start 2024-06-01 --end 2025-03-31
   ```
   This removes all sensitive record types (medications, labs, clinical data) and keeps only the 10 HealthKit types the engine needs. Typical size reduction: 90-95%.

3. **Import into the database**:
   ```bash
   uv run mce import stripped.xml
   ```

4. **Set your profile and compute**:
   ```bash
   uv run mce profile set --sex male --dob 1990-05-15 --height 175
   uv run mce compute
   uv run mce serve
   ```

The stripped file contains only weight, body composition, energy, steps, heart rate, exercise, stand hours, and distance records. You can inspect it before importing to verify no sensitive data remains.

## Dashboard

The dashboard has two layout modes:

- **Mobile** (< 1280px): Single-column vertical scroll
- **Desktop** (>= 1280px): 3-column grid fitting within a single viewport

| Column 1 - Body | Column 2 - Energy | Column 3 - Activity |
|---|---|---|
| Weight trajectory | Inferred daily intake | Weekly activity snapshot |
| Body composition | Energy balance (BMR + TDEE) | Activity trends |
| Surplus / deficit | Apple Watch energy | (steps, energy, exercise, HR) |

## CLI Commands

```
mce generate    Generate synthetic test data
mce profile     Set/show user profile (sex, DOB, height, region)
mce compute     Run the computation pipeline
mce summary     Show rolling summary statistics
mce strip       Privacy-strip Apple Health XML (with optional date range)
mce import      Import Apple Health XML into the database
mce export      Export daily summaries to CSV
mce delete      Delete data (by date range or all)
mce dexa        Manage DEXA scans (add/list/show/delete)
mce serve       Start the FastAPI server
```

## API Endpoints

All JSON responses use camelCase field names.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/daily-summaries` | GET | Daily records (supports `?start=&end=&min_quality=`) |
| `/api/daily-summaries` | DELETE | Delete records (supports `?start=&end=`) |
| `/api/summary-stats` | GET | Rolling averages (`?days=14`) |
| `/api/user-profile` | GET/PUT | User profile CRUD |
| `/api/dexa-scans` | GET/POST | DEXA scan management |
| `/api/dexa-scans/{date}` | GET/DELETE | Single scan operations |
| `/api/upload-health-export` | POST | Import Apple Health XML |
| `/api/export` | GET | CSV download |
| `/api/all-data` | DELETE | Reset all data |

## Testing

```bash
cd backend
uv run pytest              # 218 tests
cd ../frontend
npx tsc --noEmit           # TypeScript strict check
npm run build              # Production build
```

## Documentation

- [`docs/design.md`](docs/design.md) - Full product design spec with mathematical model, calibration phases, and data architecture
- [`docs/plan.md`](docs/plan.md) - Implementation plan with module designs and testing strategy
- [`docs/subtask.md`](docs/subtask.md) - Sprint breakdown with test cases and verification gates
- [`docs/local-testing.md`](docs/local-testing.md) - Local development and testing guide
- [`docs/log.md`](docs/log.md) - Audit log documenting all bugs found and fixed (46 issues)

## Key Design Decisions

**Why not just use Apple Watch BMR?** Apple's algorithm is trained on Western populations and overestimates BMR for East Asian individuals by 8-16%. The MCE uses population-corrected formulas and progressively calibrates against the user's own DEXA data.

**Why DEXA?** It's the gold standard for body composition. Two DEXA scans 90 days apart provide the ground truth needed to compute energy density of weight change and calibrate daily InBody readings.

**Why no food logging?** The entire system is designed to avoid it. Intake is derived from the energy balance equation using only measured quantities (weight, activity, composition).

## License

This project is licensed under the [MIT License](LICENSE).
