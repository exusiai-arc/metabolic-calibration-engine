# Metabolic Calibration Engine -- Detailed Subtask Breakdown

---

## Sprint 1: Foundation + Core Math + Generators (Week 1)

---

### S1.1 -- Repository Initialization
**Files:** `.gitignore`, `backend/pyproject.toml`, `frontend/package.json`
**Depends on:** Nothing (first task)
**Steps:**
1. `git init` in the project root `/metabolic-mgmt/`
2. Create `.gitignore` covering Python (`__pycache__`, `.venv`, `*.pyc`, `.ruff_cache`), Node (`node_modules`, `.next`, `out`), SQLite (`*.db`, `*.db-wal`, `*.db-shm`), OS (`.DS_Store`), data files (`data/`, `*.xml`)
3. `cd backend && uv init --name mce --python 3.11`
4. Add runtime dependencies to `pyproject.toml`: `fastapi`, `uvicorn[standard]`, `numpy`, `pandas`, `lxml`, `pydantic>=2.0`, `typer[all]`, `rich`
5. Add dev dependencies: `pytest`, `pytest-asyncio`, `httpx`, `ruff`
6. Run `uv sync` to create lock file and `.venv`
7. Create `backend/src/mce/__init__.py` (empty)
8. `npx create-next-app@latest frontend --typescript --tailwind --eslint --app --src-dir=false`
9. `cd frontend && npm install recharts`
10. Verify `uv run python -c "import fastapi; print('OK')"` succeeds
11. Verify `cd frontend && npm run build` succeeds
12. Make initial commit

**Test cases:**
- `uv run python -c "import fastapi, numpy, pandas, lxml, pydantic, typer, rich"` --> exits 0, no ImportError
- `cd frontend && npx tsc --noEmit` --> exits 0
- `git log --oneline` --> shows at least 1 commit

**Verification:** Both `uv run pytest --co` (collect 0 tests, no error) and `cd frontend && npm run build` exit with status 0. Project structure matches the plan tree.

---

### S1.2 -- Database Schema
**Files:** `backend/src/mce/schema.sql`
**Depends on:** S1.1
**Steps:**
1. Create `schema.sql` with `daily_summary` table: `date` DATE PRIMARY KEY, `w_raw` FLOAT, `w_smooth` FLOAT, `delta_w` FLOAT, `body_fat_pct` FLOAT, `lean_body_mass` FLOAT, `calibrated_bf_pct` FLOAT, `calibrated_lean_mass` FLOAT, `calibration_confidence` FLOAT, `aw_basal` FLOAT, `aw_active` FLOAT, `steps` INTEGER, `exercise_min` INTEGER, `stand_hours` INTEGER, `avg_hr` FLOAT, `resting_hr` FLOAT, `distance_km` FLOAT, `bmr_estimate` FLOAT, `tdee` FLOAT, `intake_inferred` FLOAT, `intake_ma_7d` FLOAT, `calibration_phase` TEXT DEFAULT 'cold_start', `data_quality_score` FLOAT, `data_quality_flags` TEXT -- 23 columns total
2. Create `dexa_scans` table: `scan_date` DATE PRIMARY KEY, `fat_mass_kg` FLOAT NOT NULL, `ffm_kg` FLOAT NOT NULL, `bmc_kg` FLOAT NOT NULL, `body_fat_pct` FLOAT NOT NULL, `notes` TEXT, `interval_days` INTEGER, `epsilon_effective` FLOAT, `bmr_empirical` FLOAT, `partition_ratio` FLOAT, `inbody_bf_pct_on_scan` FLOAT, `inbody_lean_on_scan` FLOAT, `bf_pct_offset` FLOAT, `lean_mass_offset` FLOAT, `inbody_match_date` DATE, `inbody_match_gap_days` INTEGER -- 16 columns total
3. Create `user_profile` table: `sex` TEXT NOT NULL CHECK(sex IN ('male','female')), `date_of_birth` DATE NOT NULL, `height_cm` FLOAT NOT NULL, `region_ns` INTEGER NOT NULL DEFAULT 0, `region_ur` INTEGER NOT NULL DEFAULT 0 -- 5 columns
4. Verify all measurement columns in `daily_summary` are nullable (no NOT NULL) except `date`
5. Add `PRAGMA foreign_keys = ON;` and `PRAGMA journal_mode = WAL;` comments at top (applied in db.py, not DDL)

**Test cases:**
- Execute `schema.sql` against a fresh in-memory SQLite --> no SQL errors
- `SELECT COUNT(*) FROM pragma_table_info('daily_summary')` --> 23
- `SELECT COUNT(*) FROM pragma_table_info('dexa_scans')` --> 16
- `SELECT COUNT(*) FROM pragma_table_info('user_profile')` --> 5
- Insert a `daily_summary` row with only `date='2025-01-01'` and all other columns NULL --> succeeds
- Insert a `dexa_scans` row missing `fat_mass_kg` --> fails (NOT NULL constraint)

**Verification:** Schema loads without error, column counts match, nullable/non-nullable constraints behave correctly.

---

### S1.3 -- Database Access Layer
**Files:** `backend/src/mce/db.py`
**Depends on:** S1.2
**Steps:**
1. Implement `get_connection(db_path: str | Path) -> sqlite3.Connection` -- opens SQLite with WAL mode (`PRAGMA journal_mode=WAL`), foreign keys (`PRAGMA foreign_keys=ON`), sets `row_factory = sqlite3.Row`
2. Implement `init_db(db_path: str | Path)` -- reads `schema.sql`, executes it via `executescript`
3. Implement `upsert_daily_summary(conn, date, **fields)` -- INSERT OR REPLACE
4. Implement `get_daily_summaries(conn, start_date=None, end_date=None) -> list[dict]` -- date range filtering with optional bounds
5. Implement `upsert_user_profile(conn, sex, dob, height_cm, region_ns, region_ur)`
6. Implement `get_user_profile(conn) -> dict | None`
7. Implement `insert_dexa_scan(conn, **fields)`, `get_dexa_scans(conn) -> list[dict]`, `get_dexa_scan(conn, scan_date) -> dict | None`, `delete_dexa_scan(conn, scan_date)`
8. All functions accept a connection object (not a path) for testability with `:memory:` databases

**Test cases:**
- `init_db(':memory:')` --> creates all 3 tables, subsequent `SELECT 1 FROM daily_summary` succeeds
- `upsert_daily_summary(conn, '2025-01-01', w_raw=72.5, aw_active=300.0)` then `get_daily_summaries(conn)` --> returns 1 row with `w_raw=72.5`, `aw_active=300.0`, all other fields None
- Upsert same date with `w_smooth=72.3` --> row count still 1, `w_smooth=72.3`, `w_raw=72.5` preserved (OR REPLACE semantics)
- `get_daily_summaries(conn, start_date='2025-01-02')` --> returns 0 rows (the only row is Jan 1)
- `upsert_user_profile(conn, 'male', '1994-05-15', 172.0, 1, 1)` then `get_user_profile(conn)` --> returns dict with `sex='male'`, `height_cm=172.0`
- `insert_dexa_scan(conn, scan_date='2025-01-05', fat_mass_kg=12.5, ffm_kg=58.2, bmc_kg=2.8, body_fat_pct=17.7)` then `get_dexa_scan(conn, '2025-01-05')` --> returns the row
- `delete_dexa_scan(conn, '2025-01-05')` then `get_dexa_scans(conn)` --> returns 0 rows
- WAL mode verification: `conn.execute("PRAGMA journal_mode").fetchone()[0]` --> `'wal'`

**Verification:** All CRUD operations round-trip correctly. WAL mode is confirmed active. In-memory SQLite works for test isolation.

---

### S1.4 -- BMR Formula Library
**Files:** `backend/src/mce/bmr.py`, `backend/tests/test_bmr.py`
**Depends on:** S1.1
**Steps:**
1. Implement `mifflin_st_jeor(w: float, h: float, a: float, sex: str) -> float` -- `10*w + 6.25*h - 5*a + 5` for male, `- 161` for female
2. Implement `liu(w: float, h: float, a: float, sex: str) -> float` -- `13.88*w + 4.16*h - 3.43*a - 112.40*sex_val + 54.34` where sex_val = 0 for male, 1 for female
3. Implement `mao(w: float, region_ns: int, region_ur: int, sex: str) -> float` -- male: `(2625.201 + 60.003*w - 707.702*region_ns) / 4.184`, female: `(-7141.710 + 82.444*h - 1437.918*region_ur) / 4.184` (note: female formula needs `h` not `w`)
4. Implement `katch_mcardle(ffm: float) -> float` -- `370 + 21.6 * ffm`
5. Implement `apple_watch_basal(aw_basal: float) -> float` -- passthrough, returns `aw_basal`
6. Implement `cold_start_bmr(w, h, a, sex, region_ns, delta_pop=0.873) -> float` -- `delta_pop * mean(mifflin, liu, mao)`
7. Write `test_bmr.py` with all test cases below

**Test cases (reference: 30-year-old, 70 kg, 172 cm male, region_ns=1, region_ur=1):**
- `mifflin_st_jeor(70, 172, 30, 'male')` --> `10*70 + 6.25*172 - 5*30 + 5 = 700 + 1075 - 150 + 5 = 1630.0`
- `mifflin_st_jeor(60, 165, 25, 'female')` --> `10*60 + 6.25*165 - 5*25 - 161 = 600 + 1031.25 - 125 - 161 = 1345.25`
- `liu(70, 172, 30, 'male')` --> `13.88*70 + 4.16*172 - 3.43*30 - 112.40*0 + 54.34 = 971.6 + 715.52 - 102.9 + 0 + 54.34 = 1638.56`
- `liu(60, 165, 25, 'female')` --> `13.88*60 + 4.16*165 - 3.43*25 - 112.40*1 + 54.34 = 832.8 + 686.4 - 85.75 - 112.40 + 54.34 = 1375.39`
- `mao(70, 1, 1, 'male')` --> `(2625.201 + 60.003*70 - 707.702*1) / 4.184 = (2625.201 + 4200.21 - 707.702) / 4.184 = 6117.709 / 4.184 = 1462.31` (approx, verify to 2 decimal places)
- `mao(70, 0, 0, 'male')` --> `(2625.201 + 4200.21 - 0) / 4.184 = 6825.411 / 4.184 = 1631.41` (approx)
- `katch_mcardle(58.2)` --> `370 + 21.6 * 58.2 = 370 + 1257.12 = 1627.12`
- `katch_mcardle(50.0)` --> `370 + 21.6 * 50.0 = 370 + 1080 = 1450.0`
- `apple_watch_basal(1510.0)` --> `1510.0`
- `cold_start_bmr(70, 172, 30, 'male', 1, 0.873)`:
  - F1 = 1630.0, F2 = 1638.56, F3 = 1462.31
  - mean = (1630.0 + 1638.56 + 1462.31) / 3 = 4576.87 / 3 = 1525.62
  - result = 0.873 * 1525.62 = 1331.87 (approx)
- Verify all return types are `float`
- Verify `katch_mcardle(0)` --> `370.0` (edge case: zero FFM)

**Verification:** `uv run pytest tests/test_bmr.py -v` passes all cases. Each formula output matches hand-calculated values within 0.01 tolerance.

---

### S1.5 -- Weight Smoothing Library
**Files:** `backend/src/mce/smoothing.py`, `backend/tests/test_smoothing.py`
**Depends on:** S1.1
**Steps:**
1. Implement `ema_smooth(weights: list[float | None], beta: float = 0.1) -> list[float]` -- EMA with carry-forward on None values. First non-None value initializes the series. Returns list same length as input.
2. Implement `moving_average(values: list[float | None], window: int) -> list[float | None]` -- trailing moving average, None-aware (skip Nones in window calculation)
3. Implement `compute_delta(smoothed: list[float]) -> list[float]` -- day-over-day differences, first element is 0.0

**Test cases:**
- `ema_smooth([70.0, 71.0, 70.5, 69.8, 70.2], 0.1)`:
  - s[0] = 70.0
  - s[1] = 0.1*71.0 + 0.9*70.0 = 7.1 + 63.0 = 70.1
  - s[2] = 0.1*70.5 + 0.9*70.1 = 7.05 + 63.09 = 70.14
  - s[3] = 0.1*69.8 + 0.9*70.14 = 6.98 + 63.126 = 70.106
  - s[4] = 0.1*70.2 + 0.9*70.106 = 7.02 + 63.0954 = 70.1154
  - Verify each to 4 decimal places

- `ema_smooth([70.0, None, 70.5], 0.1)`:
  - s[0] = 70.0
  - s[1] = 70.0 (carry-forward, input is None)
  - s[2] = 0.1*70.5 + 0.9*70.0 = 70.05
  - Verify s[1] == 70.0

- `ema_smooth([None, None, 70.0, 71.0], 0.1)`:
  - First two: undefined until first non-None. s[0]=None, s[1]=None, s[2]=70.0, s[3]=70.1
  - Or: raise on leading Nones / handle by returning Nones until first real value (check design choice)

- `moving_average([100, 200, 300, 400, 500], 3)`:
  - [100, 150, 200, 300, 400] -- for trailing MA, window=3: index 0 has only itself, index 1 = mean(100,200)=150, index 2 = mean(100,200,300)=200, index 3 = mean(200,300,400)=300, index 4 = mean(300,400,500)=400

- `moving_average([100, None, 300, 400, 500], 3)`:
  - Index 2: mean(100, 300) = 200 (skipping None), or behavior depends on design
  - Index 3: mean(300, 400) = 350 (skipping None at index 1)

- `compute_delta([70.0, 70.1, 70.14, 70.106])`:
  - [0.0, 0.1, 0.04, -0.034]
  - Verify each element is `smoothed[i] - smoothed[i-1]`, first is 0.0

- `compute_delta([])` --> `[]`
- `compute_delta([70.0])` --> `[0.0]`

**Verification:** `uv run pytest tests/test_smoothing.py -v` passes. EMA carry-forward on None confirmed. Delta first element is always 0.0.

---

### S1.6 -- Core Engine (compute_daily_summary + run_pipeline)
**Files:** `backend/src/mce/engine.py`, `backend/tests/test_engine.py`
**Depends on:** S1.3, S1.4, S1.5
**Steps:**
1. Implement `compute_daily_summary(w_smooth, delta_w, aw_active, bmr, epsilon=7700) -> dict` -- applies the core equation: `intake = (bmr + aw_active + delta_w * epsilon) / 0.9`, returns dict with `tdee`, `intake_inferred`
2. Implement `determine_calibration_phase(data_span_days: int, dexa_count: int) -> str`:
   - `data_span_days < 28` --> `'cold_start'`
   - `dexa_count < 2` --> `'empirical'`
   - else --> `'dexa_anchored'`
3. Implement `run_pipeline(db_path)`:
   - Read raw daily data from DB
   - Apply EMA smoothing (beta=0.1)
   - Compute deltas
   - Select BMR source by phase (cold_start_bmr for phase A, formula average for B, katch_mcardle/empirical for C)
   - Compute daily summaries (TDEE + intake)
   - Compute 7-day moving average of intake
   - Write results back to DB
4. Write `test_engine.py` with unit tests for the core equation

**Test cases:**
- Core intake equation (stable weight, 0 delta_w):
  - `compute_daily_summary(w_smooth=70.0, delta_w=0.0, aw_active=300.0, bmr=1423.0, epsilon=7700)`:
    - `tdee = 1423 + 300 = 1723`
    - `intake = (1423 + 300 + 0 * 7700) / 0.9 = 1723 / 0.9 = 1914.44`
    - Verify `intake_inferred` is approximately 1914.4

- Core intake equation (losing weight):
  - `compute_daily_summary(w_smooth=69.9, delta_w=-0.1, aw_active=300.0, bmr=1423.0, epsilon=7700)`:
    - `intake = (1423 + 300 + (-0.1) * 7700) / 0.9 = (1723 - 770) / 0.9 = 953 / 0.9 = 1058.89`
    - This is a heavy deficit day

- Core intake equation (gaining weight):
  - `compute_daily_summary(w_smooth=70.1, delta_w=+0.1, aw_active=300.0, bmr=1423.0, epsilon=7700)`:
    - `intake = (1423 + 300 + 0.1 * 7700) / 0.9 = (1723 + 770) / 0.9 = 2493 / 0.9 = 2770.0`

- Sanity reference from plan: 70kg, 172cm, 30yo male, stable weight, 300 kcal active:
  - Using cold_start_bmr: approximately 1331.87 (from S1.4)
  - `intake = (1331.87 + 300) / 0.9 = 1813.19`
  - Using Mao-based empirical approximation of 1423: `intake = (1423 + 300) / 0.9 = 1914.44`
  - Plan says "approximately 1914" -- matches

- `determine_calibration_phase(14, 0)` --> `'cold_start'`
- `determine_calibration_phase(30, 0)` --> `'empirical'`
- `determine_calibration_phase(30, 1)` --> `'empirical'`
- `determine_calibration_phase(90, 2)` --> `'dexa_anchored'`
- `determine_calibration_phase(27, 2)` --> `'cold_start'` (data span too short regardless of DEXA count)

**Verification:** `uv run pytest tests/test_engine.py -v` passes. Core equation verified against hand calculations. Phase determination covers all boundary conditions.

---

### S1.7 -- Python Synthetic Data Generator
**Files:** `backend/src/mce/generate.py`, `backend/tests/conftest.py`
**Depends on:** S1.3, S1.5
**Steps:**
1. Define `GeneratorConfig` dataclass with fields: `scenario`, `days`, `start_date`, `start_weight`, `weekly_weight_change`, `bmr_base`, `activity_pattern`, `missing_weight_pct`, `missing_watch_pct`, `noise_amplitude`, `seed`
2. Define 6 preset scenarios as constants:
   - `QUICK_CHECK`: 14 days, start_weight=72.5, weekly_change=0.0, bmr_base=1385, moderate activity, 0% missing
   - `STEADY_CUT`: 60 days, weekly_change=-0.5, moderate activity, 5% missing weight
   - `AGGRESSIVE_CUT`: 90 days, weekly_change=-1.0, active activity, 10% missing
   - `LEAN_BULK`: 90 days, weekly_change=+0.25, athlete activity, 5% missing
   - `MAINTENANCE`: 30 days, weekly_change=0.0, moderate activity, 0% missing
   - `INCONSISTENT`: 60 days, weekly_change=-0.3, moderate, 30% missing weight, 20% missing watch
3. Implement `generate_synthetic_data(config: GeneratorConfig) -> list[dict]`:
   - Use seeded random for reproducibility
   - Weight: `start_weight + (weekly_change / 7) * day + noise` where noise is normal(0, noise_amplitude)
   - Apply EMA for w_smooth
   - Activity patterns: rest days (Sunday), hard days (Tue/Thu), normal days
   - Active energy ranges: sedentary 80-180, moderate 200-420, active 350-680, athlete 400-750
   - Steps: rest 2000-5000, hard 10000-15000, normal 6000-10000
   - HR: resting 55-65, avg on hard days 82-97, normal 68-78
   - Exercise minutes: rest 0, hard 40-75, normal 10-30
   - Stand hours: 6-14
   - Generate InBody body_fat_pct with smart-scale noise (base 18% + trend, +/- 3-5% noise)
   - Generate InBody lean_body_mass from weight minus fat mass, +/- 1-2 kg noise
   - Null out weight on `missing_weight_pct` fraction of days (random selection)
   - Null out watch data on `missing_watch_pct` fraction of days
4. Implement `generate_to_db(config, db_path)` -- calls generate + writes to SQLite
5. Implement `generate_dexa_scans(config, scan_interval_days=90) -> list[dict]` -- synthetic DEXA scans at regular intervals with realistic values derived from the generated daily data
6. Create `conftest.py` with `@pytest.fixture` providing each scenario

**Test cases:**
- `generate_synthetic_data(QUICK_CHECK)` --> exactly 14 entries
- `generate_synthetic_data(STEADY_CUT)` --> exactly 60 entries, final w_smooth < start_weight (downward trend)
- `generate_synthetic_data(LEAN_BULK)` --> exactly 90 entries, final w_smooth > start_weight (upward trend)
- `generate_synthetic_data(INCONSISTENT)` --> 60 entries, at least 15 days with `w_raw=None` (~30% of 60), at least 10 days with `aw_active=None` (~20% of 60)
- `generate_synthetic_data(MAINTENANCE)` with seed=42 --> same output every time (deterministic)
- All active energy values are non-negative (no negative active energy)
- All weights are positive (> 0)
- All steps are non-negative integers
- Body fat percentage values are between 5% and 40%

**Verification:** `uv run pytest tests/test_generate.py -v` passes. Each scenario produces expected day count, trend direction, and missing data percentages. Deterministic with seed.

---

### S1.8 -- TypeScript Synthetic Data Generator
**Files:** `frontend/lib/mock/generate-data.ts`, `frontend/lib/mock/scenarios.ts`, `frontend/lib/types/index.ts`
**Depends on:** S1.1
**Steps:**
1. Define TypeScript interfaces in `lib/types/index.ts`: `DailySummary` (matching all daily_summary DB columns), `DexaScan`, `UserProfile`, `SummaryStats`
2. Define `GeneratorConfig` type in `generate-data.ts` matching the Python counterpart
3. Implement `generateData(config: GeneratorConfig): DailySummary[]` -- same generation logic as Python, including 7-day MA computation and confidence interval bands (`ciBandUp`, `ciBandLo`), including `bodyFatPct` and `leanBodyMass` with noise
4. In `scenarios.ts`, export `SCENARIOS` object with 6 preset configs: `quickCheck`, `steadyCut`, `aggressiveCut`, `leanBulk`, `maintenance`, `inconsistent`
5. Include mock DEXA scan generation: `generateMockDexaScans(data: DailySummary[]): DexaScan[]`

**Test cases:**
- `generateData(SCENARIOS.quickCheck).length` --> 14
- `generateData(SCENARIOS.steadyCut).length` --> 60
- `generateData(SCENARIOS.steadyCut)` --> last entry's `wSmooth` < first entry's `wSmooth`
- `generateData(SCENARIOS.leanBulk)` --> last entry's `wSmooth` > first entry's `wSmooth`
- Every entry has `intakeMA` computed (not undefined/NaN)
- Every entry has `ciBandUp > intakeInferred > ciBandLo` (or `ciBandUp >= intakeInferred >= ciBandLo`)
- `cd frontend && npx tsc --noEmit` --> exits 0 (type-checks)

**Verification:** `npx tsc --noEmit` passes. Manual inspection confirms `generateData(SCENARIOS.steadyCut)` produces reasonable values (intake 1500-2500 range, weights declining).

---

## Sprint 1 Verification Gate

**What must pass before starting Sprint 2:**

1. `cd backend && uv run pytest` -- all tests pass (test_bmr.py, test_smoothing.py, test_engine.py, test_generate.py)
2. `cd frontend && npm run build` -- compiles without errors
3. Database round-trip: create in-memory DB, insert 14 days of synthetic data via `generate_to_db(QUICK_CHECK, ':memory:')`, run `run_pipeline(':memory:')`, verify `get_daily_summaries` returns 14 rows with non-null `intake_inferred`
4. Math sanity check: for a stable-weight day with bmr=1423, aw_active=300, delta_w=0: `intake = (1423+300)/0.9 = 1914.4` -- must match to within 1 kcal
5. EMA sanity check: `ema_smooth([72.5, 73.5, 71.5], 0.1)` produces `[72.5, 72.6, 72.49]` -- verify the smoothed line is much less volatile than raw
6. All 5 BMR formulas produce outputs within the plausible range 1000-2500 kcal for a 70kg, 172cm, 30yo male

---

## Sprint 2: Privacy Preprocessor + XML Parser + CLI + API (Week 2)

---

### S2.1 -- Privacy Preprocessor (strip.py)
**Files:** `backend/src/mce/strip.py`, `backend/tests/test_strip.py`
**Depends on:** S1.1
**Steps:**
1. Define the 10 kept record types as a constant set (matching `RecordType` enum from S2.3)
2. Implement `strip_health_export(input_path, output_path, keep_metadata=False) -> StripSummary`:
   - Use `lxml.etree.iterparse` with `events=("end",)` on `<Record>` elements
   - Build output XML tree incrementally: copy `<HealthData>` root, `<ExportDate>`, `<Me>` element
   - For each `<Record>`: check `type` attribute against the 10 allowed types; if match, copy to output tree; if no match, skip and increment counter
   - Strip `<ClinicalRecord>`, `<Workout>`, `<ActivitySummary>`, `<Correlation>` elements entirely
   - Unless `keep_metadata=True`, strip device serial numbers from `sourceName` and `device` attributes
   - Call `elem.clear()` after processing to maintain constant memory
   - Write output tree to `output_path`
3. Implement `StripSummary` dataclass: `original_records`, `kept_records`, `stripped_records`, `types_stripped` (dict of type->count), `original_size_bytes`, `output_size_bytes`
4. Write `test_strip.py` using a small synthetic XML fixture

**Test cases:**
- Given an XML with 20 records: 5 BodyMass, 5 ActiveEnergyBurned, 5 BloodPressureSystolic, 5 OxygenSaturation:
  - Output contains exactly 10 records (BodyMass + ActiveEnergy)
  - `summary.kept_records == 10`
  - `summary.stripped_records == 10`
  - `summary.types_stripped == {'HKQuantityTypeIdentifierBloodPressureSystolic': 5, 'HKQuantityTypeIdentifierOxygenSaturation': 5}`
- `<Me>` element is preserved in output (contains DOB and sex)
- `<ClinicalRecord>` elements are removed: input with 3 ClinicalRecords --> output has 0
- `<Workout>` elements are removed
- Default mode: device serial numbers are stripped from output (verify `sourceName` does not contain hardware identifiers)
- `keep_metadata=True`: device info is preserved
- Output is valid XML: `lxml.etree.parse(output_path)` succeeds without errors
- Empty input (no records) --> output has root element only, `kept_records == 0`

**Verification:** `uv run pytest tests/test_strip.py -v` passes. Output XML validates. Sensitive record types are confirmed absent.

---

### S2.2 -- Record Type Enum + Data Quality Types
**Files:** `backend/src/mce/parser.py` (top-level definitions)
**Depends on:** S1.1
**Steps:**
1. Define `RecordType(str, Enum)` with 10 members:
   - `BODY_MASS = "HKQuantityTypeIdentifierBodyMass"`
   - `BODY_FAT_PCT = "HKQuantityTypeIdentifierBodyFatPercentage"`
   - `LEAN_BODY_MASS = "HKQuantityTypeIdentifierLeanBodyMass"`
   - `BASAL_ENERGY = "HKQuantityTypeIdentifierBasalEnergyBurned"`
   - `ACTIVE_ENERGY = "HKQuantityTypeIdentifierActiveEnergyBurned"`
   - `STEP_COUNT = "HKQuantityTypeIdentifierStepCount"`
   - `HEART_RATE = "HKQuantityTypeIdentifierHeartRate"`
   - `EXERCISE_TIME = "HKQuantityTypeIdentifierAppleExerciseTime"`
   - `STAND_HOUR = "HKQuantityTypeIdentifierAppleStandHour"`
   - `DISTANCE = "HKQuantityTypeIdentifierDistanceWalkingRunning"`
2. Define `DataQualityFlag(str, Enum)` with 7 members: `MISSING_WEIGHT`, `MISSING_WATCH`, `LOW_WATCH_WEAR`, `MISSING_ACTIVE_ENERGY`, `MISSING_BASAL_ENERGY`, `MISSING_HR`, `NO_DATA`
3. Define `DayDataQuality` dataclass with `score: float` and `flags: list[DataQualityFlag]`
4. Implement `compute_data_quality(w_raw, aw_active, aw_basal, avg_hr, steps, exercise_min) -> DayDataQuality`:
   - Weight present: +0.3
   - Active energy present: +0.25
   - Basal energy present: +0.15
   - Heart rate present: +0.1
   - Steps present: +0.1
   - Exercise/stand/distance present: +0.1
   - Total possible: 1.0
5. Define `DailySummaryRaw` dataclass (raw parsed values before engine processing)
6. Define `ParseResult` dataclass: `records: list[DailySummaryRaw]`, `total_parsed`, `total_skipped`, `date_range`, `warnings`

**Test cases:**
- `len(RecordType)` --> 10
- `RecordType.BODY_MASS.value` --> `"HKQuantityTypeIdentifierBodyMass"`
- `compute_data_quality(w_raw=72.5, aw_active=300, aw_basal=1400, avg_hr=72, steps=8000, exercise_min=30)`:
  - score = 0.3 + 0.25 + 0.15 + 0.1 + 0.1 + 0.1 = 1.0
  - flags = [] (empty)
- `compute_data_quality(w_raw=None, aw_active=None, aw_basal=None, avg_hr=None, steps=None, exercise_min=None)`:
  - score = 0.0
  - flags contains `NO_DATA`
- `compute_data_quality(w_raw=72.5, aw_active=None, aw_basal=None, avg_hr=None, steps=None, exercise_min=None)`:
  - score = 0.3
  - flags contains `MISSING_WATCH`, `MISSING_ACTIVE_ENERGY`, `MISSING_BASAL_ENERGY`, `MISSING_HR`
- `compute_data_quality(w_raw=None, aw_active=300, aw_basal=1400, avg_hr=72, steps=8000, exercise_min=30)`:
  - score = 0.7
  - flags contains `MISSING_WEIGHT`
- `compute_data_quality(w_raw=72.5, aw_active=40, aw_basal=1400, avg_hr=72, steps=8000, exercise_min=0)`:
  - score = 1.0 (active energy is present even if low)
  - flags contains `LOW_WATCH_WEAR` (active energy < 50 kcal)

**Verification:** All enum values match HealthKit identifiers. Quality score computation is deterministic and additive. Flag assignment covers all defined conditions.

---

### S2.3 -- Streaming XML Parser
**Files:** `backend/src/mce/parser.py`, `backend/tests/test_parser.py`, `backend/tests/fixtures/sample_export.xml`
**Depends on:** S2.2
**Steps:**
1. Create `fixtures/sample_export.xml` -- synthetic Apple Health XML with:
   - `<HealthData>` root with `<ExportDate>` and `<Me>` elements
   - Records spanning 2025-01-01 to 2025-01-15 (15 days)
   - All 10 record types present on most days
   - 2 extra types that should be ignored (e.g., BloodPressureSystolic, OxygenSaturation)
   - Jan 3 and Jan 8 have no records at all (for gap-fill testing)
   - Jan 5 has weight only, no Watch data (for partial quality testing)
   - Multiple records per day for sum-aggregated types (steps, active energy)
   - Multiple weight readings on Jan 10 (for last-of-day testing)
2. Implement `parse_health_export(source, *, start_date=None, end_date=None, record_types=None) -> ParseResult`:
   - Use `lxml.etree.iterparse` with `events=("end",)` on `<Record>` elements
   - Filter by date: compare `startDate` attribute (ISO prefix `YYYY-MM-DD`) against `start_date`/`end_date`
   - Filter by type: check `type` attribute against `record_types` set (default: all 10)
   - Aggregation per day: SUM for energy/steps/exercise/distance, MEAN for heart rate, LAST-OF-DAY for weight/body fat %/lean body mass
   - Call `elem.clear()` + delete preceding siblings for constant memory
   - Source accepts `str | Path | BinaryIO`
3. Implement date gap filling:
   - After aggregation, generate a `DailySummaryRaw` for every calendar date in the range
   - If both start_date and end_date provided: fill that exact range
   - If only start_date: fill from start_date to latest record
   - If only end_date: fill from earliest record to end_date
   - If neither: fill from earliest to latest record found
   - Missing dates get all measurement fields = None
4. Compute `DayDataQuality` for each day (using `compute_data_quality` from S2.2)
5. Populate `ParseResult` with summary stats

**Test cases:**
- Full parse (no filters) of `sample_export.xml`:
  - Returns 15 `DailySummaryRaw` records (Jan 1 - Jan 15, contiguous)
  - `total_parsed` > 0, `total_skipped` > 0 (BloodPressure + OxygenSaturation records skipped)
  - Jan 1 record has non-null weight, active energy, steps, etc.

- Date-filtered parse (`start_date='2025-01-05', end_date='2025-01-10'`):
  - Returns exactly 6 records (Jan 5-10, contiguous)
  - Records outside range are not included

- Type-filtered parse (`record_types={RecordType.BODY_MASS, RecordType.ACTIVE_ENERGY}`):
  - 15 records returned (full date range)
  - Only `w_raw` and `aw_active` are non-null; all other fields are None
  - `steps` is None for all days, `avg_hr` is None for all days

- Combined filter (`start_date='2025-01-01', end_date='2025-01-07', record_types={RecordType.BODY_MASS}`):
  - 7 records, only `w_raw` populated

- Gap filling: Jan 3 (no data) --> record exists with all fields None, `data_quality_score = 0.0`, flags contain `NO_DATA`

- Partial day: Jan 5 (weight only, no Watch) --> `w_raw` is non-null, `aw_active=None`, `data_quality_score = 0.3`, flags contain `MISSING_WATCH`

- Last-of-day aggregation: Jan 10 with two weight readings (72.3 at 08:00, 72.1 at 20:00) --> `w_raw = 72.1` (last reading)

- Sum aggregation: Jan 1 with step records of 3000 and 5000 --> `steps = 8000`

- Mean aggregation: Jan 1 with HR readings of 68, 72, 70 --> `avg_hr = 70.0`

- Empty result: `parse_health_export(source, start_date='2026-01-01')` (future) --> 0 records or empty ParseResult

**Verification:** `uv run pytest tests/test_parser.py -v` passes. Contiguous date output confirmed. All aggregation strategies verified. Gap filling produces correct None placement.

---

### S2.4 -- CLI (typer)
**Files:** `backend/src/mce/cli.py`
**Depends on:** S2.1, S2.3, S1.3, S1.6, S1.7
**Steps:**
1. Create typer app with `app = typer.Typer(name="mce")`
2. Add global option `--db` (default `data/mce.db`) and `--verbose/-v`
3. Implement `strip` command: accepts input path and `-o` output path, calls `strip_health_export`, prints rich summary panel
4. Implement `import` command: accepts XML path, optional `--start`, `--end`, `--types`, calls `parse_health_export`, writes to DB via `upsert_daily_summary`, prints import summary
5. Implement `profile set` command: `--sex`, `--dob`, `--height`, `--region-ns`, `--region-ur`, calls `upsert_user_profile`
6. Implement `profile show` command: calls `get_user_profile`, prints rich table
7. Implement `compute` command: calls `run_pipeline`, prints summary panel; with `-v` prints per-day table and BMR formula comparison
8. Implement `summary` command: `--days` (default 14), computes rolling averages, prints rich panel
9. Implement `generate` command: `--scenario`, `--days`, `--seed`, calls `generate_to_db`
10. Implement `serve` command: `--port` (default 8000), starts uvicorn with the FastAPI app

**Test cases:**
- `mce generate --scenario steady-cut --days 60 --seed 42` --> exits 0, DB file exists at `data/mce.db`, contains 60 daily_summary rows
- `mce profile set --sex male --dob 1994-05-15 --height 172 --region-ns 1 --region-ur 1` --> exits 0
- `mce profile show` --> output contains "male", "172", "1994-05-15"
- `mce compute` --> exits 0, prints summary with "Avg Intake" line showing a numeric value
- `mce compute -v` --> output contains a multi-row per-day table
- `mce summary --days 7` --> output contains rolling averages over 7 days
- `mce strip fixtures/sample_export.xml -o /tmp/stripped.xml` --> exits 0, output file exists, contains only 10 record types
- `mce import /tmp/stripped.xml --start 2025-01-01 --end 2025-01-15` --> exits 0, prints "15 days"
- `mce serve --port 9000` --> starts server (verify by hitting `/docs` endpoint, then kill)

**Verification:** All CLI commands exit 0 with synthetic data. Verbose output includes additional tables. `typer.testing.CliRunner` tests confirm exit codes and output content.

---

### S2.5 -- Pydantic Models
**Files:** `backend/src/mce/models.py`
**Depends on:** S1.1
**Steps:**
1. `DailySummaryResponse` -- all fields from `daily_summary` table, appropriate types (date as `date`, floats as `float | None`, calibration_phase as `str`)
2. `DexaScanCreate` -- `scan_date: date`, `fat_mass_kg: float`, `ffm_kg: float`, `bmc_kg: float`, `body_fat_pct: float`, `notes: str | None = None`. Add validators:
   - `scan_date` not in the future
   - `fat_mass_kg > 0`, `ffm_kg > 0`, `bmc_kg > 0`
   - `body_fat_pct` between 3.0 and 60.0
   - `bmc_kg < ffm_kg`
3. `DexaScanResponse` -- all fields from `dexa_scans` table
4. `DexaScanCreateResponse` -- scan record + `days_recomputed: int`, `avg_intake_before: float | None`, `avg_intake_after: float | None`
5. `UserProfileCreate` -- `sex`, `date_of_birth`, `height_cm`, `region_ns`, `region_ur`
6. `UserProfileResponse` -- same fields
7. `HealthExportUploadResponse` -- `records_parsed`, `records_skipped`, `date_range_start`, `date_range_end`, `days_total`, `days_with_no_data`, `avg_quality_score`, `warnings`
8. `DashboardDataResponse` -- `daily_summaries: list[DailySummaryResponse]`, `summary_stats: SummaryStats`

**Test cases:**
- `DexaScanCreate(scan_date=date(2025, 4, 1), fat_mass_kg=12.5, ffm_kg=58.2, bmc_kg=2.8, body_fat_pct=17.7)` --> valid, no error
- `DexaScanCreate(scan_date=date(2099, 1, 1), ...)` --> validation error (future date)
- `DexaScanCreate(..., body_fat_pct=65.0)` --> validation error (> 60%)
- `DexaScanCreate(..., bmc_kg=60.0, ffm_kg=58.2)` --> validation error (bmc >= ffm)
- `DexaScanCreate(..., fat_mass_kg=-1.0)` --> validation error (negative)
- `DailySummaryResponse` can be constructed with all-None optional fields (only `date` required)

**Verification:** All valid inputs construct without error. All invalid inputs raise `ValidationError`. Model serialization to JSON produces correct field names.

---

### S2.6 -- FastAPI Routes
**Files:** `backend/src/mce/api.py`, `backend/tests/test_api.py`
**Depends on:** S2.3, S2.5, S1.3, S1.6
**Steps:**
1. Create FastAPI app with CORS middleware
2. `POST /api/upload-health-export` -- accepts multipart file upload, optional query params `start_date`, `end_date`, `types`. Calls parser, stores results, runs pipeline. Returns `HealthExportUploadResponse`
3. `GET /api/daily-summaries` -- query params `start`, `end`, `min_quality`. Returns `list[DailySummaryResponse]`
4. `GET /api/summary-stats` -- query param `days` (default 14). Returns aggregated stats excluding days with `data_quality_score < 0.3`
5. `GET /api/user-profile` -- returns profile or 404
6. `PUT /api/user-profile` -- accepts `UserProfileCreate`, upserts
7. Dependency injection: use a `get_db` dependency that yields a connection
8. Write `test_api.py` using `httpx.AsyncClient` with `TestClient` pattern and in-memory SQLite

**Test cases:**
- `GET /api/daily-summaries` with empty DB --> `[]` (200 OK)
- After generating synthetic data: `GET /api/daily-summaries` --> returns list of dicts with `date`, `w_raw`, etc.
- `GET /api/daily-summaries?start=2025-01-05&end=2025-01-10` --> returns 6 entries
- `GET /api/daily-summaries?min_quality=0.5` --> excludes days with score < 0.5
- `GET /api/summary-stats?days=7` --> returns object with `avg_intake`, `avg_tdee`, `current_weight`, `avg_steps`
- `PUT /api/user-profile` with valid body --> 200 OK
- `GET /api/user-profile` after PUT --> returns the profile
- `GET /api/user-profile` with no profile set --> 404

**Verification:** `uv run pytest tests/test_api.py -v` passes. All endpoints return correct HTTP status codes. JSON response shapes match Pydantic models.

---

### S2.7 -- End-to-End CLI Pipeline Verification
**Files:** No new files (integration testing of S2.1-S2.6)
**Depends on:** S2.1, S2.3, S2.4, S2.6
**Steps:**
1. Run the full CLI pipeline with synthetic data: `mce generate --scenario steady-cut --days 60 --seed 42` --> `mce profile set ...` --> `mce compute` --> `mce summary`
2. Run the full CLI pipeline with sample XML: `mce strip fixtures/sample_export.xml -o /tmp/stripped.xml` --> `mce import /tmp/stripped.xml` --> `mce compute`
3. Start `mce serve` and hit `/api/daily-summaries` --> verify JSON response matches CLI output
4. Verify verbose output: `mce compute -v` produces BMR formula comparison and per-day table

**Test cases:**
- After `mce generate --scenario steady-cut --days 60`: DB contains 60 rows in `daily_summary`
- After `mce compute`: all 60 rows have non-null `intake_inferred`, `tdee`, `bmr_estimate`, `w_smooth`
- `mce summary --days 14`: output shows avg intake in 1500-2500 kcal range (plausible for a cut)
- After `mce import sample_export.xml --start 2025-01-01 --end 2025-01-15`: DB contains 15 rows, contiguous dates, Jan 3 has `data_quality_score=0.0`
- `GET /api/daily-summaries` returns same data as `mce summary`

**Verification:** Full pipeline from data generation/import through computation to API serving works without errors. Computed values are plausible.

---

## Sprint 2 Verification Gate

**What must pass before starting Sprint 3:**

1. `cd backend && uv run pytest` -- all tests pass (test_bmr, test_smoothing, test_engine, test_parser, test_strip, test_api, test_generate)
2. CLI full workflow with synthetic data: `mce generate` --> `mce profile set` --> `mce compute` --> `mce summary` -- all exit 0 with plausible output
3. CLI full workflow with fixture XML: `mce strip` --> `mce import` --> `mce compute` -- all exit 0
4. Privacy verification: `mce strip fixtures/sample_export.xml -o /tmp/stripped.xml` -- output contains exactly 10 record types, no BloodPressure/OxygenSaturation/ClinicalRecord
5. Parser date gap fill: import XML with known 2-day gap --> `GET /api/daily-summaries` returns contiguous dates with quality_score=0.0 for gap days
6. Data quality: day with weight only --> score=0.3; day with all data --> score=1.0; day with no data --> score=0.0
7. API responds at `http://localhost:8000/api/daily-summaries` with JSON array after `mce serve`
8. Verbose CLI output: `mce compute -v` shows per-day table with at least 10 rows visible

---

## Sprint 3: Frontend Dashboard (Week 3)

---

### S3.1 -- Tailwind + Next.js Configuration
**Files:** `frontend/tailwind.config.ts`, `frontend/app/globals.css`, `frontend/next.config.ts`
**Depends on:** S1.1
**Steps:**
1. Extend Tailwind config with semantic colors:
   - `accent.green: '#a3e635'`, `accent.blue: '#60a5fa'`, `accent.purple: '#c084fc'`, `accent.red: '#f85050'`, `accent['red-light']: '#f87171'`
   - `surface.DEFAULT: 'rgba(255,255,255,0.014)'`, `surface.raised: 'rgba(255,255,255,0.018)'`
   - `border.subtle: 'rgba(255,255,255,0.045)'`, `border.faint: 'rgba(255,255,255,0.05)'`
2. Add font families: `mono: ['DM Mono', 'monospace']`, `sans: ['Inter', 'system-ui', 'sans-serif']`
3. Set `globals.css`: body background `#08080d`, color `#e0e0e0`, Tailwind directives
4. Configure `next.config.ts` with API proxy: `rewrites()` mapping `/api/*` to `http://localhost:8000/api/*`

**Test cases:**
- `npm run build` --> succeeds
- `npm run dev` --> serves at localhost:3000, page background is dark (#08080d)
- API proxy: with backend running, `fetch('/api/daily-summaries')` from frontend hits FastAPI

**Verification:** `npm run build` passes. Dev server renders a dark-themed page. API proxy confirmed by manual test or by inspecting network requests.

---

### S3.2 -- Layout + Navigation
**Files:** `frontend/app/layout.tsx`, `frontend/components/nav.tsx`
**Depends on:** S3.1
**Steps:**
1. Create `nav.tsx`: two links -- "Dashboard" (`/`) and "DEXA" (`/dexa`), dark theme, minimal styling with Tailwind
2. Create `layout.tsx`: imports DM Mono + Inter fonts, sets dark background, renders `<Nav />` + children
3. Metadata: title "Metabolic Calibration Engine"

**Test cases:**
- `npm run build` --> succeeds
- Layout renders Nav with two clickable links
- Both `/` and `/dexa` routes are accessible (dexa may show "not found" placeholder until Sprint 4)

**Verification:** Navigation bar visible on all pages. Clicking "Dashboard" goes to `/`, clicking "DEXA" goes to `/dexa`.

---

### S3.3 -- Shared Components (stat-card, section, activity-rings, tooltip)
**Files:** `frontend/components/stat-card.tsx`, `frontend/components/section.tsx`, `frontend/components/activity-rings.tsx`, `frontend/components/ui/tooltip-style.ts`
**Depends on:** S3.1
**Steps:**
1. `stat-card.tsx`: accepts `title: string`, `value: string | number`, `unit: string`, `color: string`, `subtitle?: string`. Renders a card with surface background, border, monospace value. Adapted from the reference JSX `Stat` component.
2. `section.tsx`: accepts `title: string`, `children: ReactNode`. Renders a bordered section with header. Adapted from the reference JSX `Section` component.
3. `activity-rings.tsx`: accepts `move: number` (0-1 fill), `exercise: number`, `stand: number`. Renders 3 concentric SVG rings. Adapted from reference `ActivityRings` component.
4. `tooltip-style.ts`: exports the shared Recharts tooltip `contentStyle` object: `{ backgroundColor: 'rgba(12,12,18,0.96)', border: '1px solid rgba(255,255,255,0.07)', borderRadius: 8, fontSize: 12, color: '#e0e0e0' }`

**Test cases:**
- `<StatCard title="Avg Intake" value={1914} unit="kcal/d" color="#a3e635" />` renders without error
- `<Section title="Weight">...</Section>` renders title text and children
- `<ActivityRings move={0.8} exercise={0.6} stand={0.9} />` renders 3 SVG circles with appropriate stroke-dasharray values
- `tooltipStyle.backgroundColor` equals `'rgba(12,12,18,0.96)'`
- All components: `npx tsc --noEmit` --> no type errors

**Verification:** Components render without errors in dev mode. Visual output matches reference JSX aesthetic (dark surfaces, subtle borders, monospace numerics).

---

### S3.4 -- Chart Components (8 charts)
**Files:** `frontend/components/charts/weight-chart.tsx`, `intake-chart.tsx`, `energy-chart.tsx`, `steps-chart.tsx`, `active-energy-chart.tsx`, `exercise-chart.tsx`, `heart-rate-chart.tsx`, `body-composition-chart.tsx`
**Depends on:** S3.3, S1.8
**Steps:**
1. `weight-chart.tsx`: ComposedChart with raw weight as scatter dots (low opacity) + EMA-smoothed as solid green line. Tight Y-axis domain.
2. `intake-chart.tsx`: ComposedChart with bar chart for daily intake (colored by surplus/deficit relative to TDEE), line for 7-day MA, area for confidence interval band.
3. `energy-chart.tsx`: stacked bar chart -- BMR (base) + active energy on top, overlaid with TDEE line.
4. `steps-chart.tsx`: bar chart for daily steps, green coloring.
5. `active-energy-chart.tsx`: bar chart for active calories.
6. `exercise-chart.tsx`: bar chart for exercise minutes.
7. `heart-rate-chart.tsx`: line chart for average HR, with resting HR as a lower reference line.
8. `body-composition-chart.tsx`: two stacked sub-charts:
   - Sub-chart 1: body fat % with InBody daily line (dashed, faint green) + DEXA anchor dots (amber). Calibrated line added in Sprint 4.
   - Sub-chart 2: lean body mass with same pattern (dashed faint purple + DEXA amber dots).
   - Handle 3 initial states: both sources, InBody only, DEXA only, hidden if neither.

**Test cases:**
- Each chart accepts `data: DailySummary[]` prop and renders without crashing when given `generateData(SCENARIOS.steadyCut)` output
- Each chart accepts empty `data=[]` and renders without crashing (empty state)
- Weight chart Y-axis domain: for data with weights 69.5-72.5, Y-axis shows approximately 69.1-72.9 (tight domain)
- Intake chart: bars above TDEE are colored red, bars below TDEE are colored green (verify with at least one data point in each category)
- Body composition chart: when `bodyFatPct` is null for all data points, the chart section is hidden
- `npx tsc --noEmit` --> no type errors

**Verification:** All 8 charts render with mock data. No console errors. Visual inspection confirms chart types match reference JSX design.

---

### S3.5 -- API Client + Hooks + Theme
**Files:** `frontend/lib/api/client.ts`, `frontend/lib/hooks/use-daily-summary.ts`, `frontend/lib/hooks/use-dexa-scans.ts`, `frontend/lib/theme/colors.ts`
**Depends on:** S3.1, S1.8
**Steps:**
1. `colors.ts`: export semantic color constants matching Tailwind config (for use in Recharts chart props where Tailwind classes don't apply)
2. `client.ts`: fetch wrapper functions:
   - `fetchDailySummaries(start?: string, end?: string, minQuality?: number): Promise<DailySummary[]>`
   - `fetchSummaryStats(days?: number): Promise<SummaryStats>`
   - `fetchDexaScans(): Promise<DexaScan[]>`
   - Base URL: `/api` (proxied by Next.js)
   - Error handling: throw on non-2xx responses
3. `use-daily-summary.ts`: React hook that:
   - Fetches from API on mount and when date range changes
   - Falls back to TypeScript mock generator on fetch failure (or when `NEXT_PUBLIC_USE_MOCK=true`)
   - Returns `{ data, stats, isLoading, error, dateRange, setDateRange }`
   - Date range options: '2W', '1M', '2M', 'ALL'
4. `use-dexa-scans.ts`: stub hook (full implementation in Sprint 4)

**Test cases:**
- `fetchDailySummaries()` with backend running --> returns array of objects with `date`, `wRaw`, `wSmooth`, etc.
- `fetchDailySummaries()` with backend down --> throws error
- `useDailySummary()` with `NEXT_PUBLIC_USE_MOCK=true` --> returns mock data (non-empty array)
- `useDailySummary()` returns different data lengths for '2W' vs '1M' vs 'ALL'
- `colors.accentGreen` equals `'#a3e635'`

**Verification:** API client correctly fetches from backend when available, hook falls back to mock data when unavailable. Type-checks pass.

---

### S3.6 -- Dashboard Page Assembly
**Files:** `frontend/app/page.tsx`, `frontend/components/dashboard.tsx`
**Depends on:** S3.2, S3.3, S3.4, S3.5
**Steps:**
1. `dashboard.tsx`: main layout component that orchestrates all sections in order:
   - 4 summary stat cards (Avg Intake, Avg TDEE, Current Weight, Avg Steps)
   - DEXA dashboard widget placeholder (stub until Sprint 4)
   - Date range selector (2W / 1M / 2M / ALL button group)
   - Weight chart
   - Body composition chart
   - Intake chart
   - Energy chart
   - Weekly activity snapshot (activity rings + summary)
   - Steps, active energy, exercise, heart rate charts
2. `page.tsx`: uses `useDailySummary` hook, passes data to `<Dashboard />`
3. All components receive data from the single hook (single source of truth)

**Test cases:**
- `npm run dev` + open `localhost:3000` --> full dashboard renders with mock data
- Date range selector: clicking "2W" shows ~14 data points, "1M" shows ~30, "2M" shows ~60
- All 4 stat cards show numeric values (not NaN, not undefined)
- All charts render with data points visible
- No console errors or React warnings
- `NEXT_PUBLIC_USE_MOCK=true npm run dev` --> works fully offline (no backend needed)

**Verification:** Dashboard renders all sections with mock data. Date range selector controls chart data. No JavaScript errors in console. All stat cards display plausible values.

---

### S3.7 -- DEXA Dashboard Widget
**Files:** `frontend/components/dexa/dexa-dashboard-widget.tsx`
**Depends on:** S3.3, S3.5
**Steps:**
1. Compact card showing:
   - Last scan date + body fat % (or "No scans yet")
   - Days since last scan with color coding: green < 90d, amber 90-120d, red > 120d
   - Current calibration phase badge
   - Next scan suggestion date (last scan + 90 days)
   - Link to `/dexa` page
2. Handles empty state (no DEXA scans) gracefully with a prompt to add first scan

**Test cases:**
- With no DEXA scans: shows "No scans yet" and "Add your first DEXA scan" link
- With mock DEXA scan 30 days ago: shows green "30 days", body fat %, next scan date
- With mock DEXA scan 100 days ago: shows amber "100 days"
- With mock DEXA scan 130 days ago: shows red "130 days"
- Link to `/dexa` navigates correctly

**Verification:** Widget renders in all 3 data states (no scans, recent scan, overdue scan). Color coding matches threshold rules.

---

## Sprint 3 Verification Gate

**What must pass before starting Sprint 4:**

1. `cd frontend && npm run build` -- compiles without TypeScript errors
2. Mock mode works fully: `NEXT_PUBLIC_USE_MOCK=true npm run dev` renders complete dashboard with all charts for all 6 scenarios
3. Date range selector changes chart data: '2W' shows 14 points, '1M' shows 30, '2M' shows 60, 'ALL' shows all
4. Body composition chart handles all initial states: shows InBody-only data (dashed lines), hidden when no composition data exists
5. All stat cards show non-NaN numeric values
6. Navigation between `/` and `/dexa` works (dexa page can show placeholder)
7. With backend running + synthetic data: `npm run dev` fetches real data and renders identical layout to mock mode
8. No console errors in any scenario
9. Weight chart shows raw dots + smoothed line, Y-axis is tight around data range
10. Intake chart bars are colored by surplus (red) vs deficit (green) relative to TDEE

---

## Sprint 4: DEXA Page + InBody Calibration + Backend Integration (Week 4-5)

---

### S4.1 -- DEXA Core Computations
**Files:** `backend/src/mce/dexa.py`, `backend/tests/test_dexa.py`
**Depends on:** S1.4
**Steps:**
1. Implement `compute_epsilon_effective(fm1, fm2, ffm1, ffm2) -> float`:
   - `delta_fm = fm2 - fm1`
   - `delta_ffm = ffm2 - ffm1`
   - `e_stored = delta_fm * 8200 + delta_ffm * 1800`
   - `epsilon = e_stored / (delta_fm + delta_ffm)`
   - Guard: if `delta_fm + delta_ffm == 0`, return `7700.0` (default)
2. Implement `compute_partition_ratio(fm1, fm2, ffm1, ffm2) -> float`:
   - `p = (fm2 - fm1) / ((fm2 - fm1) + (ffm2 - ffm1))`
   - Guard: denominator = 0 --> return 0.5
3. Implement `derive_empirical_bmr(e_stored, sum_aw_active, sum_delta_w, epsilon_eff, n_days) -> float`:
   - Algebraic solution from the energy balance equation summed over n_days
   - `bmr = (e_stored - sum_delta_w * epsilon_eff) / n_days - (sum_aw_active / n_days) * ... `
   - Actually: from the design doc, over N days the total energy stored equals the sum of daily (Intake - TDEE). With TDEE = BMR + AW_active and Intake = (BMR + AW_active + delta_w * epsilon) / 0.9:
     - Summing: E_stored = sum[(Intake_i - BMR - AW_active_i)]
     - Substituting: E_stored = sum[(BMR + AW_active_i + delta_w_i * epsilon) / 0.9 - BMR - AW_active_i]
     - Simplifying: E_stored = sum[(BMR + AW_active_i + delta_w_i * epsilon - 0.9*BMR - 0.9*AW_active_i) / 0.9]
     - = sum[(0.1*BMR + 0.1*AW_active_i + delta_w_i * epsilon) / 0.9]
     - = (N * 0.1 * BMR + 0.1 * sum_AW + epsilon * sum_delta_w) / 0.9
     - So: 0.9 * E_stored = N * 0.1 * BMR + 0.1 * sum_AW + epsilon * sum_delta_w
     - BMR = (0.9 * E_stored - 0.1 * sum_AW - epsilon * sum_delta_w) / (0.1 * N)
     - BMR = (9 * E_stored - sum_AW - 10 * epsilon * sum_delta_w) / N
4. Implement `interpolate_ffm(ffm1, ffm2, t1, t2, t) -> float` -- linear interpolation
5. Implement `validate_scan_interval(prev_date, new_date) -> list[str]`:
   - Interval < 60 days --> warning about signal-to-noise
   - Interval > 120 days --> warning about interpolation reliability

**Test cases:**
- `compute_epsilon_effective(fm1=15.0, fm2=12.5, ffm1=57.0, ffm2=58.2)`:
  - delta_fm = -2.5, delta_ffm = +1.2
  - e_stored = (-2.5)*8200 + 1.2*1800 = -20500 + 2160 = -18340
  - epsilon = -18340 / (-2.5 + 1.2) = -18340 / -1.3 = 14107.69 kcal/kg
  - (This is the energy density of the net weight change composition)

- `compute_epsilon_effective(fm1=15.0, fm2=13.0, ffm1=57.0, ffm2=57.0)`:
  - Pure fat loss: delta_fm=-2.0, delta_ffm=0
  - e_stored = -2.0*8200 + 0 = -16400
  - epsilon = -16400 / -2.0 = 8200.0 kcal/kg (pure fat energy density)

- `compute_epsilon_effective(fm1=15.0, fm2=15.0, ffm1=57.0, ffm2=57.0)`:
  - No change: delta = 0 --> returns default 7700.0

- `compute_partition_ratio(fm1=15.0, fm2=13.0, ffm1=57.0, ffm2=56.5)`:
  - p = (13-15) / ((13-15)+(56.5-57)) = -2 / (-2 + -0.5) = -2 / -2.5 = 0.8
  - Interpretation: 80% of weight loss was fat (good for a cut)

- `compute_partition_ratio(fm1=15.0, fm2=15.0, ffm1=57.0, ffm2=57.0)`:
  - denominator = 0 --> returns 0.5

- `derive_empirical_bmr(e_stored=-18340, sum_aw_active=26100, sum_delta_w=-1.3, epsilon_eff=14107.69, n_days=87)`:
  - BMR = (9 * (-18340) - 26100 - 10 * 14107.69 * (-1.3)) / 87
  - = (-165060 - 26100 + 183400) / 87
  - = (-7760) / 87 = -89.2 (this result seems wrong, need to re-derive)
  - Alternatively, the formula derivation needs to account for the fact that E_stored is the energy change in body tissue, and the sign convention matters. Let me use the formula from the plan more carefully:
  - With the convention where E_stored = delta_fm * 8200 + delta_ffm * 1800 (negative for weight loss = energy released), and sum_delta_w = total smoothed weight change over the interval:
  - Need to verify the algebraic derivation against the design doc
  - **Key test**: for a known scenario where BMR=1423, sum_aw_active=300*87=26100, stable weight (sum_delta_w=0, e_stored=0): BMR = (9*0 - 26100 - 0) / 87 = -300 (wrong sign)
  - This indicates the derivation needs careful sign handling. The correct derivation from the energy balance:
  - E_stored = sum[Intake_i] - sum[TDEE_i] where TDEE_i = BMR + AW_active_i + 0.1*Intake_i
  - This is the correct physics: energy stored = intake minus expenditure
  - Re-deriving properly is critical for implementation

- `interpolate_ffm(ffm1=57.0, ffm2=58.2, t1=0, t2=87, t=43)`:
  - = 57.0 + (58.2 - 57.0) * (43/87) = 57.0 + 1.2 * 0.4943 = 57.593
  - Verify to 3 decimal places

- `interpolate_ffm(ffm1=57.0, ffm2=58.2, t1=0, t2=87, t=0)` --> `57.0`
- `interpolate_ffm(ffm1=57.0, ffm2=58.2, t1=0, t2=87, t=87)` --> `58.2`

- `validate_scan_interval(date(2025,1,5), date(2025,2,15))` --> interval=41 days, warnings list contains "short interval" warning
- `validate_scan_interval(date(2025,1,5), date(2025,5,20))` --> interval=135 days, warnings list contains "long interval" warning
- `validate_scan_interval(date(2025,1,5), date(2025,4,5))` --> interval=90 days, warnings list is empty

**Verification:** `uv run pytest tests/test_dexa.py -v` passes. Pure fat loss gives epsilon=8200. Zero change returns default 7700. Partition ratio of 0.8 for mostly-fat loss. Interpolation is exact at endpoints and linear at midpoint.

---

### S4.2 -- InBody-to-DEXA Calibration Functions
**Files:** `backend/src/mce/dexa.py` (additional functions), `backend/tests/test_dexa.py` (additional tests)
**Depends on:** S4.1
**Steps:**
1. Define `CalibrationOffset` dataclass: `scan_date`, `bf_pct_offset`, `lean_mass_offset`, `inbody_date`, `days_gap`
2. Implement `match_inbody_to_dexa(scan_date, daily_summaries, max_gap=2) -> tuple[dict | None, int]`:
   - Search daily_summaries for the closest day to scan_date (within +/- max_gap days) that has non-null `body_fat_pct` and `lean_body_mass`
   - Return the matched record and the gap in days
   - If no match found, return (None, -1)
3. Implement `compute_calibration_offset(dexa_bf, dexa_ffm, inbody_bf, inbody_lean) -> CalibrationOffset`:
   - `bf_pct_offset = inbody_bf - dexa_bf`
   - `lean_mass_offset = inbody_lean - dexa_ffm`
4. Implement `blend_offsets(offset1, offset2, t1, t2, t) -> tuple[float, float]`:
   - `w2 = (t - t1) / (t2 - t1)`
   - `w1 = 1 - w2`
   - `blended_bf = w1 * offset1.bf_pct_offset + w2 * offset2.bf_pct_offset`
   - `blended_lean = w1 * offset1.lean_mass_offset + w2 * offset2.lean_mass_offset`
5. Implement `calibrate_daily_composition(inbody_bf, inbody_lean, w_smooth, blended_bf_offset, blended_lean_offset) -> tuple[float, float, float]`:
   - `calibrated_bf = inbody_bf - blended_bf_offset`
   - `calibrated_lean = inbody_lean - blended_lean_offset`
   - `calibrated_fat = w_smooth - calibrated_lean`
   - Return `(calibrated_bf, calibrated_lean, calibrated_fat)`
6. Implement `detect_calibration_drift(offsets: list[CalibrationOffset]) -> list[str]`:
   - For consecutive offsets, if `|delta_bf_offset| > 2.0` or `|delta_lean_offset| > 1.5`, generate drift warning

**Test cases:**
- `match_inbody_to_dexa(date(2025,4,1), summaries, max_gap=2)` where summaries has an entry for April 1 with `body_fat_pct=20.0` --> returns that entry with gap=0
- `match_inbody_to_dexa(date(2025,4,1), summaries, max_gap=2)` where April 1 has null bf but April 2 has `body_fat_pct=19.8` --> returns April 2 entry with gap=1
- `match_inbody_to_dexa(date(2025,4,1), summaries, max_gap=2)` where no entry within +/-2 days has body composition --> returns `(None, -1)`

- `compute_calibration_offset(dexa_bf=17.7, dexa_ffm=58.2, inbody_bf=20.0, inbody_lean=59.3)`:
  - `bf_pct_offset = 20.0 - 17.7 = 2.3` (InBody overestimates BF%)
  - `lean_mass_offset = 59.3 - 58.2 = 1.1` (InBody overestimates lean mass)

- `blend_offsets(offset_T1, offset_T2, t1=date(2025,1,5), t2=date(2025,4,1), t=date(2025,2,19))`:
  - T1=Jan 5, T2=Apr 1 --> interval = 86 days
  - t=Feb 19 --> days from T1 = 45
  - w2 = 45/86 = 0.5233
  - w1 = 0.4767
  - Given offset_T1.bf_pct_offset=2.1, offset_T2.bf_pct_offset=2.3:
  - blended_bf = 0.4767*2.1 + 0.5233*2.3 = 1.001 + 1.204 = 2.205
  - Given offset_T1.lean_mass_offset=0.9, offset_T2.lean_mass_offset=1.1:
  - blended_lean = 0.4767*0.9 + 0.5233*1.1 = 0.429 + 0.576 = 1.005

- At T1 exactly: `blend_offsets(offset_T1, offset_T2, t1, t2, t=t1)` --> w2=0, returns offset_T1 values exactly
- At T2 exactly: `blend_offsets(offset_T1, offset_T2, t1, t2, t=t2)` --> w2=1, returns offset_T2 values exactly
- At midpoint (43 days of 86): w2=0.5, returns average of two offsets

- `calibrate_daily_composition(inbody_bf=20.0, inbody_lean=59.3, w_smooth=71.0, blended_bf_offset=2.3, blended_lean_offset=1.1)`:
  - calibrated_bf = 20.0 - 2.3 = 17.7
  - calibrated_lean = 59.3 - 1.1 = 58.2
  - calibrated_fat = 71.0 - 58.2 = 12.8
  - Verify all three values

- `detect_calibration_drift([offset_T1, offset_T2])` where bf offsets are 2.1 and 2.3 --> no drift (delta=0.2 < 2.0 threshold)
- `detect_calibration_drift([offset_T1, offset_T2])` where bf offsets are 2.0 and 4.5 --> drift warning (delta=2.5 > 2.0)
- `detect_calibration_drift([offset_T1, offset_T2])` where lean offsets are 0.9 and 2.8 --> drift warning (delta=1.9 > 1.5)

**Verification:** `uv run pytest tests/test_dexa.py -v` passes all calibration tests. Blend at endpoints returns exact offsets. Drift detection triggers at correct thresholds.

---

### S4.3 -- DEXA CLI Commands
**Files:** `backend/src/mce/cli.py` (additions)
**Depends on:** S4.1, S4.2, S2.4
**Steps:**
1. Add `dexa` sub-command group to typer app
2. `mce dexa add --date --fm --ffm --bmc --bf [--notes]`:
   - Validate inputs (calls Pydantic model validation)
   - Compute derived fields from previous scan if exists
   - Match InBody reading, compute calibration offset
   - Store scan in DB
   - Trigger retroactive recomputation of daily summaries
   - Print rich panel with all derived metrics
   - With `-v`: print validation checks, comparison table, InBody matching details, before/after intake
3. `mce dexa list`: print rich table of all scans
4. `mce dexa show <date>`: print detailed view of one scan
5. `mce dexa delete <date>`: delete with confirmation, recompute downstream

**Test cases:**
- `mce dexa add --date 2025-01-05 --fm 15.0 --ffm 57.0 --bmc 2.8 --bf 20.8`:
  - First scan: exits 0, output shows "First scan", derived fields show "---"
- `mce dexa add --date 2025-04-01 --fm 12.5 --ffm 58.2 --bmc 2.8 --bf 17.7`:
  - Second scan: exits 0, output shows interval_days=86, epsilon_effective value, bmr_empirical, partition_ratio, recomputation summary
- `mce dexa list`: shows 2 rows, most recent first
- `mce dexa show 2025-04-01`: shows full detail for that scan
- `mce dexa delete 2025-01-05`: removes first scan, output confirms deletion
- `mce dexa add --date 2099-01-01 ...`: exits with error (future date)

**Verification:** All DEXA CLI commands work with synthetic data. Rich panels display correctly. Derived metrics are computed for second+ scans.

---

### S4.4 -- DEXA API Routes
**Files:** `backend/src/mce/api.py` (additions), `backend/tests/test_api.py` (additions)
**Depends on:** S4.1, S4.2, S2.6
**Steps:**
1. `POST /api/dexa-scans` -- accepts `DexaScanCreate` body, validates, computes derived fields, stores, recomputes, returns `DexaScanCreateResponse`
2. `GET /api/dexa-scans` -- returns list of all scans with derived fields
3. `GET /api/dexa-scans/{scan_date}` -- returns single scan detail or 404
4. `DELETE /api/dexa-scans/{scan_date}` -- deletes scan, recomputes downstream, returns 204
5. Add validation logic: date not future, chronological order, weight consistency check (FM+FFM vs latest smoothed weight, warn if > 2kg diff), interval warnings

**Test cases:**
- `POST /api/dexa-scans` with valid first scan --> 201 Created, response has null derived fields
- `POST /api/dexa-scans` with valid second scan 87 days later --> 201 Created, response has `interval_days=87`, `epsilon_effective` non-null, `days_recomputed=87`
- `POST /api/dexa-scans` with future date --> 422 Validation Error
- `POST /api/dexa-scans` with date before existing scan --> 422 Error (chronological order violated)
- `GET /api/dexa-scans` after 2 scans --> returns array of 2 scans
- `GET /api/dexa-scans/2025-04-01` --> returns single scan with all fields
- `GET /api/dexa-scans/1999-01-01` --> 404
- `DELETE /api/dexa-scans/2025-04-01` --> 204 No Content
- `GET /api/dexa-scans` after delete --> returns 1 scan
- Weight consistency: `POST` with `fm=12.5, ffm=58.2` (total=70.7) when latest smoothed weight is 71.0 --> response includes no warning (diff=0.3 < 2kg)
- Weight consistency: `POST` with `fm=12.5, ffm=58.2` when latest smoothed weight is 68.0 --> response includes warning (diff=2.7 > 2kg)

**Verification:** `uv run pytest tests/test_api.py -v` passes all DEXA endpoint tests. Validation rejects bad inputs. Derived fields are computed correctly for second scan.

---

### S4.5 -- Engine Update for InBody Integration
**Files:** `backend/src/mce/engine.py` (modifications), `backend/tests/test_engine.py` (additions)
**Depends on:** S4.1, S4.2, S1.6
**Steps:**
1. Update `run_pipeline` to check for DEXA scans and calibrated InBody data
2. When calibrated InBody available: use `calibrated_lean_mass(t)` for daily Katch-McArdle BMR instead of DEXA-interpolated FFM
3. Implement daily epsilon blending: `epsilon_blend(t) = 0.7 * epsilon_dexa + 0.3 * daily_epsilon(t)` where `daily_epsilon(t) = (calibrated_fat_mass(t) * 8200 + calibrated_lean_mass(t) * 1800) / w_smooth(t)`
4. Update `determine_calibration_phase` to use `'dexa_anchored'` when 2+ DEXA scans present
5. Implement `recompute_from_dexa(db_path, scan_date)` -- retroactive recomputation after new DEXA scan, including InBody calibration

**Test cases:**
- With calibrated lean mass of 58.2 kg:
  - `katch_mcardle(58.2)` = 1627.12
  - Compare to using DEXA-interpolated FFM: if interpolated FFM at same point is 57.5, KM = 1611.8
  - The calibrated value should be used when available

- Daily epsilon blend:
  - Given `epsilon_dexa = 7412.0`, `calibrated_fat_mass = 12.8`, `calibrated_lean_mass = 58.2`, `w_smooth = 71.0`:
  - `daily_epsilon = (12.8 * 8200 + 58.2 * 1800) / 71.0 = (104960 + 104760) / 71.0 = 209720 / 71.0 = 2953.8`
  - Wait, that's kcal/kg averaged over body weight, not a meaningful energy density for weight change. Let me re-check.
  - The design doc says: `daily_epsilon(t) = [calibrated_fat_mass(t) * 8200 + calibrated_lean_mass(t) * 1800] / w_smooth(t)`
  - This computes the average energy density per kg of body mass, not per kg of weight change.
  - `epsilon_blend = 0.7 * 7412 + 0.3 * 2953.8 = 5188.4 + 886.1 = 6074.5`
  - Hmm, this seems low. The formula in the design doc might be intended differently. Need to verify against the exact design doc text at Section 4.9.4.
  - Actually re-reading: the daily_epsilon is the composition-weighted energy density of the body at time t, which serves as a proxy for what a kg of weight change would consist of. It's meant to be blended with the DEXA-derived epsilon.

- Phase determination with DEXA data:
  - `determine_calibration_phase(90, 0)` --> `'empirical'`
  - `determine_calibration_phase(90, 1)` --> `'empirical'`
  - `determine_calibration_phase(90, 2)` --> `'dexa_anchored'`

- Full pipeline test: generate 90-day synthetic data with 2 DEXA scans, run pipeline, verify:
  - Calibration phase is `'dexa_anchored'` for dates after second scan
  - `calibrated_bf_pct` and `calibrated_lean_mass` are non-null for dates with InBody readings between scans
  - `bmr_estimate` uses Katch-McArdle with calibrated FFM (verify it differs from cold-start BMR)

**Verification:** `uv run pytest tests/test_engine.py -v` passes. Pipeline correctly switches BMR source based on phase. Calibrated values are used when available.

---

### S4.6 -- DEXA Management Page (Frontend)
**Files:** `frontend/app/dexa/page.tsx`, `frontend/components/dexa/dexa-form.tsx`, `frontend/components/dexa/dexa-history.tsx`, `frontend/components/dexa/dexa-scan-detail.tsx`
**Depends on:** S3.2, S3.5, S4.4
**Steps:**
1. `dexa-form.tsx`:
   - Input fields: Scan Date (date picker, default today), Fat Mass (kg), Fat-Free Mass (kg), BMC (kg), Body Fat %, Notes (optional)
   - Inline validation: FM+FFM vs scale weight warning, interval warnings, BF% cross-check
   - Collapsible "How to read your DEXA report" guide
   - On submit: POST to `/api/dexa-scans`, show recomputation summary on success
2. `dexa-history.tsx`:
   - Table with columns: Date, BF%, FM, FFM, Interval, epsilon_effective, BMR, Partition Ratio
   - Clickable/expandable rows
3. `dexa-scan-detail.tsx`:
   - Full detail view with all fields
   - Comparison with previous scan (delta FM, delta FFM, delta BF%)
   - Calibration offset display
   - Delete button with confirmation modal
4. `page.tsx`: layout combining form + history, fetches scans via `use-dexa-scans.ts` hook
5. Update `use-dexa-scans.ts` hook: full CRUD operations

**Test cases:**
- Form renders all input fields
- Submit with valid data --> success message with recomputation summary
- Submit with future date --> validation error displayed inline
- Submit with BF% that doesn't match FM/(FM+FFM) --> warning shown
- History table renders scan rows correctly
- Detail view shows derived metrics for second scan (interval, epsilon, BMR, partition ratio)
- Delete triggers confirmation dialog; confirming deletes and re-fetches
- With no scans: history shows "No scans yet" message
- `npm run build` --> succeeds with DEXA page included

**Verification:** DEXA management page fully functional with backend. Form validation prevents bad data. History table displays all scans. Delete workflow includes confirmation.

---

### S4.7 -- Body Composition Chart 3-Layer Update
**Files:** `frontend/components/charts/body-composition-chart.tsx` (update)
**Depends on:** S3.4, S4.4
**Steps:**
1. Add calibrated InBody line (solid, green for BF%, purple for lean mass)
2. Add raw InBody line (dashed, low opacity) -- already present from Sprint 3
3. Add DEXA anchor dots (amber, larger radius, full opacity)
4. Add confidence band around calibrated line (area with low opacity, width based on `calibration_confidence`)
5. Add "Show raw" toggle in section header
6. Handle all 5 visual states:
   - No DEXA, no InBody: section hidden
   - InBody only, no DEXA: raw lines only (dashed), label "uncalibrated"
   - DEXA only, no InBody: DEXA dots with dashed interpolation lines
   - 1 DEXA + InBody: raw + calibrated (constant offset), note about needing 2nd scan
   - 2+ DEXA + InBody: full 3-layer with rolling blend and confidence bands

**Test cases:**
- With mock data having no composition data: chart section is not rendered (hidden)
- With mock data having InBody only (no DEXA scans): chart shows dashed lines, no calibrated line, shows "uncalibrated" label
- With mock data having 1 DEXA scan + InBody: chart shows raw (dashed) + calibrated (solid), note about 2nd scan
- With mock data having 2+ DEXA scans + InBody: chart shows all 3 layers (raw dashed, calibrated solid, DEXA dots)
- Toggle "Show raw" hides/shows the dashed raw InBody line
- Confidence band is wider far from DEXA scans, narrower near them
- `npm run build` --> succeeds

**Verification:** Body composition chart renders correctly in all 5 visual states. Toggle works. DEXA anchor dots are visually prominent (amber, larger).

---

### S4.8 -- Calibration Phase Indicator + Confidence Bands
**Files:** `frontend/components/dashboard.tsx` (updates), `frontend/components/charts/intake-chart.tsx` (updates)
**Depends on:** S3.6, S4.5
**Steps:**
1. Add calibration phase badge to dashboard header:
   - Cold Start: amber badge, "Calibrating..."
   - Empirical: blue badge, "Empirical"
   - DEXA-Anchored: green badge, "DEXA-Anchored"
2. Update intake chart with confidence interval band:
   - Area fill between `ciBandUp` and `ciBandLo`
   - Band width varies by phase: +/-480 (cold start), +/-320 (empirical), +/-140 (DEXA-anchored)
   - Lower opacity fill behind the intake bars/line

**Test cases:**
- With cold_start phase data: badge shows amber "Calibrating...", intake CI band is wide (~960 kcal total width)
- With dexa_anchored phase data: badge shows green "DEXA-Anchored", intake CI band is narrow (~280 kcal total width)
- Badge color matches phase: amber for cold_start, blue for empirical, green for dexa_anchored
- Confidence band area is rendered behind (not on top of) intake bars

**Verification:** Phase indicator visible on dashboard. Color matches phase. Confidence bands display on intake chart with appropriate widths.

---

## Sprint 4 Verification Gate

**What must pass before starting Sprint 5:**

1. `cd backend && uv run pytest` -- all tests pass, including test_dexa.py with calibration tests
2. `cd frontend && npm run build` -- compiles without errors, including DEXA page and updated charts
3. DEXA full workflow:
   - `mce dexa add --date 2025-01-05 --fm 15.0 --ffm 57.0 --bmc 2.8 --bf 20.8` (first scan, derived fields null)
   - `mce dexa add --date 2025-04-01 --fm 12.5 --ffm 58.2 --bmc 2.8 --bf 17.7` (second scan):
     - `interval_days = 86`
     - `epsilon_effective` is computed (not null)
     - `bmr_empirical` is computed (plausible range 1200-1600)
     - `partition_ratio` is computed (expected ~0.8 for mostly-fat loss)
     - Output shows recomputation summary
   - `mce dexa list` shows 2 scans
4. InBody calibration verified:
   - After DEXA entry with InBody match: calibration offset is computed
   - `mce compute -v` shows calibrated values in per-day table
   - Katch-McArdle BMR uses calibrated lean mass (different from pre-calibration value)
5. API DEXA endpoints all functional: POST/GET/GET-by-date/DELETE return correct responses
6. Frontend DEXA page:
   - Form submission creates scan via API
   - History table shows scans with derived metrics
   - Body composition chart shows all 3 layers with 2 DEXA scans + InBody data
7. Calibration phase badge changes from amber to green after 2 DEXA scans
8. Confidence bands on intake chart narrow from +/-480 (cold start) to +/-140 (DEXA-anchored)
9. Rolling blend at midpoint between scans: offset = average of the two scan offsets (verified numerically)
10. Pure fat loss between DEXA scans: epsilon_effective = 8200 kcal/kg

---

## Sprint 5: Validation + Polish (Week 6)

---

### S5.1 -- Real Data Workflow
**Files:** No new files (testing with real Apple Health export)
**Depends on:** All prior sprints
**Steps:**
1. Run `mce strip export.xml -o export_stripped.xml` with real Apple Health export
2. Verify strip summary: ~90-95% size reduction, only 10 types kept
3. Run `mce import export_stripped.xml`
4. Run `mce profile set --sex male --dob <DOB> --height <H> --region-ns 1 --region-ur 1`
5. Run `mce compute`
6. Run `mce compute -v` and inspect output for plausibility
7. Fix any edge cases found (unexpected None values, date parsing issues, timezone handling)
8. Run `mce serve` and open dashboard

**Test cases:**
- Strip reduces file size by > 85%
- Import processes without errors, reports coverage statistics
- After compute: intake values are in 1200-3500 kcal range for most days (flag outliers)
- Weight EMA tracks a visually smooth trend
- Days with no data have `data_quality_score = 0.0`
- Dashboard renders real data without JavaScript errors

**Verification:** Full real-data pipeline completes without errors. Computed values pass plausibility checks. Dashboard renders the actual data.

---

### S5.2 -- Anomaly Detection
**Files:** `backend/src/mce/engine.py` (additions)
**Depends on:** S1.6
**Steps:**
1. Add anomaly detection flags to `compute_daily_summary`:
   - `intake < 800 kcal` --> flag as "implausibly_low_intake"
   - `intake > 4500 kcal` --> flag as "implausibly_high_intake"
   - `|delta_w| > 2.0 kg` in a single day --> flag as "large_weight_swing" (likely water/glycogen, not real mass change)
2. Store anomaly flags in a new column or append to `data_quality_flags`
3. Dashboard shows anomaly indicators on affected days

**Test cases:**
- Day with delta_w = -3.0 kg (crash diet + dehydration): intake = (1423 + 300 + (-3.0)*7700) / 0.9 = (1723 - 23100) / 0.9 = -23753 kcal --> flagged as implausibly low (actually negative, which is physically impossible)
- Day with delta_w = +2.5 kg (post-refeed water retention): intake = (1723 + 2.5*7700) / 0.9 = (1723 + 19250) / 0.9 = 23303 kcal --> flagged as implausibly high
- Normal day with delta_w = -0.05, intake = 1800 --> no anomaly flag

**Verification:** Anomaly flags are set for extreme values. Dashboard visually indicates flagged days.

---

### S5.3 -- CSV Export
**Files:** `backend/src/mce/cli.py` (additions), `backend/src/mce/api.py` (additions)
**Depends on:** S2.4, S2.6
**Steps:**
1. Add `mce export csv --start <date> --end <date> -o output.csv` command
2. Add `GET /api/export?start=&end=&format=csv` endpoint
3. CSV includes all daily_summary columns with headers
4. Date formatting: ISO 8601 (YYYY-MM-DD)

**Test cases:**
- `mce export csv -o /tmp/test.csv` --> file created, first line is header, subsequent lines are data
- CSV has correct number of columns (matching daily_summary table)
- Date column format is `YYYY-MM-DD`
- `mce export csv --start 2025-01-01 --end 2025-01-15 -o /tmp/test.csv` --> exactly 15 data rows
- `GET /api/export?format=csv` --> response Content-Type is `text/csv`

**Verification:** CSV files are valid (parseable by pandas/Excel). Column count matches schema. Date filtering works.

---

### S5.4 -- Production Build + Static Serving
**Files:** `frontend/next.config.ts` (updates), `backend/src/mce/api.py` (updates)
**Depends on:** S3.1, S2.6
**Steps:**
1. Configure Next.js for static export: `output: 'export'` in `next.config.ts`
2. Run `cd frontend && npm run build` --> generates static files in `out/` directory
3. Mount `StaticFiles(directory="frontend/out")` in FastAPI app
4. `mce serve` now serves both API and frontend from a single process

**Test cases:**
- `cd frontend && npm run build` --> `out/` directory created with `index.html` and assets
- `mce serve` at `http://localhost:8000/` --> serves the dashboard HTML
- `mce serve` at `http://localhost:8000/api/daily-summaries` --> returns JSON
- Navigation between `/` and `/dexa` works in production build (static routing)

**Verification:** Single `mce serve` command serves both frontend and API. All pages and API endpoints accessible from one port.

---

### S5.5 -- Data Quality Warnings in Dashboard
**Files:** `frontend/components/dashboard.tsx` (updates)
**Depends on:** S3.6
**Steps:**
1. Display warning banner at top of dashboard when recent days have poor data:
   - "X of last 14 days have missing weight data"
   - "X of last 14 days have low Apple Watch wear time"
2. Add subtle background tint on chart days with `data_quality_score < 0.3`
3. Add data quality tooltip: hover on a low-quality day shows the specific flags

**Test cases:**
- With `INCONSISTENT` scenario mock data: warning banner appears (30% missing weight days)
- With `STEADY_CUT` scenario: no warning banner (< 10% missing data)
- Low-quality days in charts have visible visual differentiation (background tint or marker)
- Tooltip on a day with `MISSING_WEIGHT` flag shows "Missing weight measurement"

**Verification:** Warnings display when data quality is poor. Clean scenarios show no warnings. Visual differentiation is visible on low-quality days.

---

### S5.6 -- CLI Test Suite
**Files:** `backend/tests/test_cli.py`
**Depends on:** S2.4, S4.3
**Steps:**
1. Write tests using `typer.testing.CliRunner`
2. Test each command with synthetic data
3. Verify exit codes, output content, and verbose output

**Test cases:**
- `CliRunner.invoke(app, ["generate", "--scenario", "steady-cut", "--days", "60", "--seed", "42"])` --> exit_code=0
- `CliRunner.invoke(app, ["profile", "set", ...])` --> exit_code=0, profile stored
- `CliRunner.invoke(app, ["profile", "show"])` --> exit_code=0, output contains "male", "172"
- `CliRunner.invoke(app, ["compute"])` --> exit_code=0, output contains "Avg Intake"
- `CliRunner.invoke(app, ["compute", "--verbose"])` --> exit_code=0, output contains column headers for per-day table
- `CliRunner.invoke(app, ["dexa", "add", "--date", "2025-01-05", "--fm", "15.0", "--ffm", "57.0", "--bmc", "2.8", "--bf", "20.8"])` --> exit_code=0
- `CliRunner.invoke(app, ["dexa", "add", "--date", "2020-01-01", ...])` with date before existing scan --> exit_code != 0 or output contains error
- `CliRunner.invoke(app, ["dexa", "list"])` --> exit_code=0, output contains scan date
- `CliRunner.invoke(app, ["summary", "--days", "7"])` --> exit_code=0, output contains numeric values

**Verification:** `uv run pytest tests/test_cli.py -v` passes. All commands tested. Error cases handled gracefully.

---

## Sprint 5 Verification Gate (Final Gate)

**What must pass before declaring the project complete:**

1. `cd backend && uv run pytest` -- ALL tests pass (test_bmr, test_smoothing, test_engine, test_parser, test_strip, test_dexa, test_api, test_cli)
2. `cd frontend && npm run build` -- compiles without errors, static export succeeds
3. Real data workflow: `mce strip` --> `mce import` --> `mce profile set` --> `mce compute` --> `mce serve` -- full pipeline with real Apple Health export
4. Math sanity check (with real data): `mce compute -v` for the actual user shows:
   - Intake 14-day rolling average in 1500-2500 kcal range
   - BMR estimate in 1200-1600 kcal range (Chinese male)
   - Mifflin-St Jeor overestimates by 10-15% relative to empirical (if DEXA data available)
5. CSV export produces valid file: `mce export csv -o /tmp/test.csv` --> parseable, correct columns
6. Production mode: `mce serve` serves dashboard + API from single port
7. All 6 mock scenarios render correctly in frontend: `NEXT_PUBLIC_USE_MOCK=true npm run dev`
8. DEXA workflow end-to-end: add 2 scans via API, verify derived fields, body composition chart shows 3 layers
9. Data quality: inconsistent scenario shows warnings in dashboard, clean scenarios show no warnings
10. Anomaly detection: extreme weight swings produce appropriate flags
11. Privacy: stripped XML contains zero records of non-required types
12. Performance: `mce import` of a 100MB+ XML file completes in < 60 seconds (streaming parser, constant memory)

---

### Critical Files for Implementation
- `docs/plan.md` - Complete implementation plan with sprint structure, module designs, testing strategy, and verification criteria
- `docs/design.md` - Full product design spec with mathematical model (all formulas, calibration phases, InBody-DEXA rolling blend), data model (3 tables with column specs), and architecture
- `docs/metabolic-dashboard-mobile.jsx` - Reference React dashboard (mobile layout) with chart configurations, color values, data generation logic
- `docs/metabolic-dashboard-wide.jsx` - Reference React dashboard (wide-screen 3-column layout)