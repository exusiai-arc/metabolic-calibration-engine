# Metabolic Calibration Engine — Implementation Plan

## Context

The MCE reconstructs daily caloric intake without food logging by inverting the energy balance equation: given measured expenditure (Apple Watch) and measured weight change (scale + DEXA), intake is the only unknown. The system targets a Chinese male subject, which matters because Western BMR formulas overestimate resting metabolism for this demographic by 8-16%.

We have a comprehensive design spec (`docs/design.md`) and a reference React dashboard (`docs/metabolic-dashboard.jsx`) with the full visual design.

**Design choices:** FastAPI backend + Next.js (App Router) frontend with Tailwind CSS v4, uv for Python packaging, lxml for XML parsing, develop against synthetic data first then validate with real Apple Health export. All API responses use camelCase JSON via Pydantic v2 `alias_generator` (`CamelModel` base class in `models.py`).

---

## Project Structure

```
metabolic-mgmt/
  docs/
    design.md                          # existing
    metabolic-dashboard-mobile.jsx     # reference: single-column mobile layout
    metabolic-dashboard-wide.jsx       # reference: 3-column wide-screen layout
  backend/
    pyproject.toml                     # uv-managed
    src/
      mce/
        __init__.py
        models.py                      # Pydantic request/response schemas
        db.py                          # SQLite connection, migrations, DAL
        schema.sql                     # DDL for 3 tables
        parser.py                      # Apple Health XML streaming parser (configurable)
        strip.py                       # privacy preprocessor — strips XML to only needed types
        smoothing.py                   # EMA, moving averages, delta
        bmr.py                         # 5 BMR formulas + cold-start logic
        engine.py                      # TDEE, inverse intake, calibration orchestrator
        dexa.py                        # DEXA integration, ε_effective, empirical BMR
        generate.py                    # synthetic data generator (CLI + fixture)
        cli.py                         # CLI entry point (click/typer) — all data operations
        api.py                         # FastAPI routes (read-heavy, serves dashboard)
    tests/
      conftest.py                      # synthetic data generator fixture
      test_parser.py
      test_smoothing.py
      test_bmr.py
      test_engine.py
      test_dexa.py
      test_api.py
      test_cli.py                      # CLI command tests (typer CliRunner)
      test_db.py                       # schema + DAL tests
      test_generate.py                 # synthetic data generator tests
      test_strip.py                    # privacy preprocessor tests
      test_audit_fixes.py             # regression tests from codebase audits
      fixtures/
        sample_export.xml              # small synthetic Apple Health XML
  frontend/
    package.json
    next.config.ts                     # Next.js config with API proxy rewrites
    tsconfig.json
    # Note: Tailwind v4 uses CSS-based config (app/globals.css), not tailwind.config.ts
    app/
      layout.tsx                       # root layout (dark theme, fonts, nav, globals)
      page.tsx                         # dashboard page
      globals.css                      # Tailwind directives + custom properties
      dexa/
        page.tsx                       # DEXA management page
    lib/
      api/
        client.ts                      # fetch wrapper for FastAPI backend
      hooks/
        use-daily-summary.ts           # data fetching + derived state
        use-dexa-scans.ts              # DEXA data fetching + mutations
      mock/
        generate-data.ts               # TypeScript synthetic data generator
        scenarios.ts                   # preset scenarios (2w cut, 2m bulk, etc.)
      types/
        index.ts                       # TS interfaces matching backend schemas
      theme/
        colors.ts                      # semantic colour constants
    components/
      dashboard.tsx                    # main layout (adapted from reference)
      stat-card.tsx                    # from Stat component
      section.tsx                      # from Section component
      activity-rings.tsx               # SVG rings (from reference)
      nav.tsx                          # minimal top nav (Dashboard / DEXA)
      charts/
        weight-chart.tsx
        body-composition-chart.tsx       # body fat % + lean mass trend with DEXA anchors
        surplus-deficit-chart.tsx         # daily intake − TDEE bar chart centred on zero
        intake-chart.tsx
        energy-chart.tsx                  # engine model: BMR area + TDEE line + intake line
        watch-energy-chart.tsx           # Apple Watch measured: resting + active stacked areas + total line
        steps-chart.tsx
        active-energy-chart.tsx
        exercise-chart.tsx
        heart-rate-chart.tsx
      dexa/
        dexa-form.tsx                  # new scan entry form with validation
        dexa-history.tsx               # table/timeline of past scans
        dexa-scan-detail.tsx           # expanded view of a single scan + derived metrics
        dexa-dashboard-widget.tsx      # compact widget for main dashboard
      ui/
        tooltip-style.ts              # shared Recharts tooltip config
```

---

## Backend Module Design

Each computation module is a pure-function library with no database or HTTP dependencies. The API layer (`api.py`) is a thin HTTP skin; the orchestrator (`engine.py`) wires modules together.

### `bmr.py` — BMR Formula Library
- 5 pure functions: `mifflin_st_jeor(w, h, a, sex)`, `liu(w, h, a, sex)`, `mao(w, h, region_ns, region_ur, sex)`, `katch_mcardle(ffm)`, `apple_watch_basal(aw_basal)`
- `cold_start_bmr(w, h, a, sex, region_ns, region_ur=0, delta_pop=0.873)` — deflated average of F1, F2, F3
- Note: `mao()` takes both `w` (weight) and `h` (height) because the male formula uses weight while the female formula uses height (design Section 4.2.3)
- Constants from design doc Section 4.2

### `smoothing.py` — Weight Smoothing & Moving Averages
- `ema_smooth(weights, beta=0.1)` — EMA with carry-forward on missing days. NaN/inf values are treated as None (missing) to prevent poison-value propagation.
- `moving_average(values, window)` — trailing MA, None-aware
- `compute_delta(smoothed)` — day-over-day differences; first element is 0.0
- All operate on plain lists/arrays, no dates

### `dexa.py` — DEXA Integration

**What is a DEXA scan and what data it provides:**

DEXA (Dual-energy X-ray Absorptiometry) is a clinical body composition scan performed at a radiology clinic or specialised body composition facility. A full-body scan takes ~7 minutes and costs ~$50–150 per session. The scan produces a multi-page report. The MCE requires the following values from the report:

| Report Field | Where to Find It | What to Enter | Unit |
|---|---|---|---|
| **Total Body Fat Mass** | "Composition" or "Total Body" section, row labeled "Fat" or "Total Fat" | The total-body fat mass value | kg |
| **Fat-Free Mass (Lean + BMC)** | Same section, row labeled "Lean" or "Lean + BMC". Some reports separate lean tissue and BMC — in that case, add them together. | Total lean mass including bone mineral | kg |
| **Bone Mineral Content** | Same section, row labeled "BMC" or "Bone Mineral Content" | Total body BMC | kg |
| **Body Fat Percentage** | Usually prominently displayed, labeled "% Fat" or "Total Body Fat %" | The whole-body percentage | % |

**Consistency check:** Fat Mass + Fat-Free Mass should equal total body weight on the report. If the report shows a "Total Mass" or "Total Weight" row, it should match FM + FFM. The system also cross-checks this sum against the user's latest smoothed scale weight.

**Tips for consistent scans (shown as guidance on the DEXA entry page):**
- Same facility and machine each time (different machines have systematic offsets)
- Morning, fasted, after voiding — minimises gut contents and hydration variance
- Same clothing (or gown) each time
- Note hydration state — heavy exercise or alcohol the day before can shift lean mass readings by 1–2 kg due to water

**DEXA data entry model:**

DEXA scans are performed roughly every 3 months at a clinical facility. The actual interval varies — it could be 80 days or 105 days. The user enters the actual scan date as printed on the DEXA report. The system adapts all interval-based calculations (ε_effective, empirical BMR) to the real number of days between scans, not a fixed 90-day assumption.

**Input schema (`DexaScanCreate`):**
```python
class DexaScanCreate(BaseModel):
    scan_date: date                # actual date from DEXA report
    fat_mass_kg: float             # total body fat mass
    ffm_kg: float                  # fat-free mass (lean + BMC)
    bmc_kg: float                  # bone mineral content
    body_fat_pct: float            # body fat percentage
    notes: str | None = None       # optional: facility name, fasting state, time of day
```

**Validation rules on entry:**
- `scan_date` must not be in the future
- `scan_date` must not precede the most recent existing scan (scans are append-only chronologically)
- `fat_mass_kg + ffm_kg` should approximately equal the latest smoothed weight (warning if >2 kg discrepancy — may indicate scale/DEXA timing mismatch)
- `fat_mass_kg / (fat_mass_kg + ffm_kg) * 100` should be within ±1 pp of `body_fat_pct` (cross-check against the user-entered percentage)
- `bmc_kg` should be < `ffm_kg` (BMC is a component of FFM)
- If interval since previous scan is < 60 days, warn that signal-to-noise ratio for ε_effective may be poor (design doc Section 8)
- If interval > 120 days, warn that inter-scan interpolation of FFM may be less reliable

**Derived fields (computed by pipeline when 2+ scans exist, stored in `dexa_scans` table):**
- `interval_days`: actual days since previous scan (null for first scan)
- `epsilon_effective`: composition-weighted energy density (null for first scan)
- `bmr_empirical`: reserved column, not populated by pipeline (see design Section 4.7 — algebraically degenerate)
- `partition_ratio`: ΔFM / ΔTotal (null for first scan)

**What happens on DEXA entry:**
1. Validate input, compute derived fields from previous scan
2. Store the scan record
3. Retroactively recompute all daily summaries in the inter-scan interval with the newly derived ε_effective and BMR
4. Update calibration phase to `dexa_anchored` if this is the 2nd+ scan
5. Return a `DexaScanResponse` with both the stored record and a summary of what changed (e.g., "Recomputed 87 days. Avg intake shifted from 2,150 to 2,020 kcal/d.")

**API:**
- `POST /api/dexa-scans` — create with validation + retroactive recompute
- `GET /api/dexa-scans` — list all scans with derived fields
- `GET /api/dexa-scans/{scan_date}` — single scan detail
- `DELETE /api/dexa-scans/{scan_date}` — remove a scan (recomputes downstream scans and daily summaries)

**Pure computation functions:**
- `compute_epsilon_effective(fm1, fm2, ffm1, ffm2)` — composition-weighted energy density (kcal/kg)
- `compute_partition_ratio(fm1, fm2, ffm1, ffm2)` — ΔFM / ΔTotal
- `derive_empirical_bmr(e_stored, sum_aw_active, sum_delta_w, epsilon_eff, n_days)` — **diagnostic only**, not used by the pipeline (see design Section 4.7 implementation note: the algebraic derivation is degenerate; BMR cancels out)
- `interpolate_ffm(ffm1, ffm2, t1, t2, t)` — linear interpolation for Katch-McArdle between scans
- `validate_scan_interval(prev_date, new_date)` — returns warnings list

### InBody-to-DEXA Calibration (Rolling Blend)

InBody (bioimpedance) scales provide daily body fat % and lean mass readings, but these are systematically biased relative to DEXA — typically overestimating lean mass and underestimating body fat by a variable amount that can drift over time as hydration patterns, muscle glycogen, and measurement conditions change. The MCE calibrates InBody readings against DEXA ground truth using a rolling blend model that adapts to this drift.

**The calibration problem:**

InBody readings and DEXA disagree. The disagreement is not constant — it varies with:
- Hydration state (InBody is sensitive to total body water; DEXA is not)
- Time of day and meal timing
- Glycogen levels (post-exercise depletion shifts InBody lean mass down)
- Body composition itself (bioimpedance accuracy degrades at extremes of body fat %)

A simple fixed offset won't track this drift. A full regression needs many data points. A rolling blend of the two most recent DEXA-derived offsets provides a practical middle ground that adapts without overfitting.

**Offset computation at each DEXA scan:**

On each DEXA scan date, if an InBody reading exists for the same day (or the closest day within ±2 days), compute:

```python
@dataclass
class CalibrationOffset:
    scan_date: date
    bf_pct_offset: float    # InBody_bf% - DEXA_bf%  (positive = InBody overestimates)
    lean_mass_offset: float # InBody_lean - DEXA_ffm  (positive = InBody overestimates)
    inbody_date: date       # actual date of the matched InBody reading
    days_gap: int           # |scan_date - inbody_date|, ideally 0
```

If no InBody reading exists within ±2 days of a DEXA scan, that scan cannot produce a calibration offset (warning to user: "No InBody reading found near your DEXA scan date. Weigh on your InBody scale on DEXA day for best calibration.").

**Rolling blend — interpolation between scans:**

For a date `t` between two consecutive DEXA scans at `T1` and `T2`, each with a computed offset:

```
w2 = (t - T1) / (T2 - T1)      # proximity weight toward T2
w1 = 1 - w2                     # proximity weight toward T1

blended_bf_offset(t)   = w1 × offset_bf_at_T1   + w2 × offset_bf_at_T2
blended_lean_offset(t) = w1 × offset_lean_at_T1 + w2 × offset_lean_at_T2
```

This linearly interpolates the correction factor, which handles gradual InBody drift between calibration points.

**Edge cases:**
- **Before first DEXA scan (no offsets):** InBody values are used raw (uncalibrated). The body composition chart labels them as "uncalibrated" and uses a distinct visual treatment (dashed line or lower opacity).
- **After first DEXA scan, before second (1 offset):** Apply the single offset as a constant correction. Accuracy degrades with time since scan — the further from the scan, the more the offset may have drifted.
- **After latest scan (extrapolation):** Use the most recent scan's offset as a constant. Do not extrapolate the inter-scan drift trend — that would assume drift is linear and unbounded, which is unreliable.
- **Missing InBody data on a given day:** No calibrated value for that day (field is null). The engine falls back to linear DEXA-to-DEXA interpolation for that day's FFM.

**Calibrated daily values:**

```python
calibrated_bf_pct(t)    = inbody_bf_pct(t)    - blended_bf_offset(t)
calibrated_lean_mass(t) = inbody_lean_mass(t) - blended_lean_offset(t)
calibrated_fat_mass(t)  = w_smooth(t) - calibrated_lean_mass(t)
```

**Full integration into the engine:**

The calibrated InBody values feed into three engine calculations:

1. **Katch-McArdle BMR (F₄):** Uses `calibrated_lean_mass(t)` as daily FFM instead of linear DEXA-to-DEXA interpolation. This makes the BMR estimate responsive to actual daily body composition changes (e.g., glycogen depletion after a hard training day temporarily reduces lean mass → slightly lower BMR that day).

2. **Daily ε_effective:** Instead of using a single inter-scan ε_effective for the entire period, the engine can estimate a daily composition-weighted energy density from the calibrated fat/lean split:
   ```
   daily_ε(t) = [calibrated_fat_mass(t) × 8200 + calibrated_lean_mass(t) × 1800] / w_smooth(t)
   ```
   This is a secondary refinement — the DEXA-anchored inter-scan ε_effective remains the primary value. The daily estimate is blended with the DEXA value using a trust weight:
   ```
   ε_blend(t) = 0.7 × ε_dexa + 0.3 × daily_ε(t)
   ```
   The 0.7/0.3 split reflects that DEXA composition is far more accurate than calibrated InBody, but the daily signal captures real intra-scan variation.

3. **Visualization:** The body composition chart shows calibrated values (solid line) with DEXA anchor points. Raw uncalibrated InBody is available as a toggle for comparison.

**Drift monitoring:**

The system tracks calibration offset history across scans. If the offset changes significantly between consecutive scans (e.g., `|Δoffset_bf| > 2 pp` or `|Δoffset_lean| > 1.5 kg`), it flags this as "InBody calibration drift" in the DEXA scan detail view, suggesting the user check measurement conditions.

**New columns in `daily_summary`:**
- `calibrated_bf_pct` FLOAT nullable — DEXA-calibrated body fat %
- `calibrated_lean_mass` FLOAT nullable — DEXA-calibrated lean mass (kg)
- `calibration_confidence` FLOAT nullable — 0.0–1.0, based on proximity to nearest DEXA scan and offset stability

**New columns in `dexa_scans`:**
- `inbody_bf_pct_on_scan` FLOAT nullable — matched InBody reading near scan date
- `inbody_lean_on_scan` FLOAT nullable — matched InBody reading near scan date
- `bf_pct_offset` FLOAT nullable — InBody - DEXA offset for body fat %
- `lean_mass_offset` FLOAT nullable — InBody - DEXA offset for lean mass
- `inbody_match_date` DATE nullable — date of the matched InBody reading
- `inbody_match_gap_days` INT nullable — days between DEXA and InBody reading

**New pure functions in `dexa.py`:**
- `match_inbody_to_dexa(scan_date, daily_summaries, max_gap=2)` — finds closest InBody reading within ±2 days
- `compute_calibration_offset(dexa_bf, dexa_ffm, inbody_bf, inbody_lean)` — returns `CalibrationOffset`
- `blend_offsets(offset1, offset2, t1, t2, t)` — rolling blend for a given date
- `calibrate_daily_composition(inbody_bf, inbody_lean, blended_offset)` — applies correction
- `detect_calibration_drift(offsets: list[CalibrationOffset])` — returns drift warnings

### `engine.py` — Calibration Orchestrator
- Core equation: `Intake = [BMR + AW_active + ΔW × ε_effective] / 0.9`
- `determine_calibration_phase(data_span_days, dexa_count)` — returns phase A/B/C
- `compute_daily_summary(w_smooth, delta_w, aw_active, bmr, epsilon)` — single-day TDEE + intake + anomaly flags
- `run_pipeline(db_path)` — full computation pipeline:
  1. Apply EMA smoothing to raw weights (beta=0.1), compute deltas
  2. Compute DEXA-derived quantities if 2+ scans (ε_effective, partition ratio, InBody calibration offsets)
  3. Per-day: apply InBody calibration if available, select BMR by phase, select ε (with daily blend), compute intake, detect anomalies
  4. Compute 7-day moving average of intake
  5. All daily writes are batched in a single transaction for atomicity
- BMR source by phase:
  - **Cold start:** `cold_start_bmr()` — deflated formula average (δ_pop × mean(F₁, F₂, F₃))
  - **Empirical:** Formula average (F₁, F₂, F₃, optionally F₅) without deflation
  - **DEXA-anchored:** Katch-McArdle with calibrated InBody lean mass (preferred) or interpolated DEXA FFM (fallback)
- `_select_epsilon()` — blends DEXA inter-scan ε with daily calibrated-composition ε (70/30 trust split) when calibrated InBody data is available
- `_apply_inbody_calibration()` — rolling blend of DEXA-anchored offsets for daily body composition correction

### `parser.py` — Apple Health XML Streaming Parser

A versatile, configurable parser that supports selective extraction by date range and data type.

**Core interface:**
```python
def parse_health_export(
    source: str | Path | BinaryIO,
    *,
    start_date: date | None = None,      # optional: only include records on/after this date
    end_date: date | None = None,         # optional: only include records on/before this date
    record_types: set[str] | None = None, # optional: subset of HK types to extract (default: all 8)
) -> Iterator[DailySummaryRaw]:
```

**Design details:**
- Uses `lxml.etree.iterparse` with `events=("end",)` on `<Record>` elements for constant-memory parsing of 1-5GB files
- **Date range filtering:** When `start_date` / `end_date` are provided, records outside the range are skipped during the parse pass (before aggregation), avoiding unnecessary memory and compute. Parses the `startDate` attribute from each `<Record>` element. Date comparison happens at the string level first (ISO prefix `YYYY-MM-DD`) for speed, falling back to full datetime parse only when needed.
- **Data type selection:** `record_types` accepts any subset of the 8 supported `HKQuantityTypeIdentifier` values. A `RecordType` enum defines the valid set:
  ```python
  class RecordType(str, Enum):
      # Weight & body composition
      BODY_MASS = "HKQuantityTypeIdentifierBodyMass"
      BODY_FAT_PCT = "HKQuantityTypeIdentifierBodyFatPercentage"
      LEAN_BODY_MASS = "HKQuantityTypeIdentifierLeanBodyMass"
      # Energy
      BASAL_ENERGY = "HKQuantityTypeIdentifierBasalEnergyBurned"
      ACTIVE_ENERGY = "HKQuantityTypeIdentifierActiveEnergyBurned"
      # Activity
      STEP_COUNT = "HKQuantityTypeIdentifierStepCount"
      HEART_RATE = "HKQuantityTypeIdentifierHeartRate"
      EXERCISE_TIME = "HKQuantityTypeIdentifierAppleExerciseTime"
      STAND_HOUR = "HKQuantityTypeIdentifierAppleStandHour"
      DISTANCE = "HKQuantityTypeIdentifierDistanceWalkingRunning"
  ```
  When `record_types=None` (default), all 10 types are extracted. Passing a subset (e.g., `{RecordType.BODY_MASS, RecordType.ACTIVE_ENERGY}`) extracts only those — useful for incremental updates or targeted analysis.
- **Aggregation strategy per type:** sum for energy/steps/exercise/distance, mean for heart rate, last-of-day for weight/body fat %/lean body mass. Aggregation is applied only to the selected types; unselected types produce `None` in the daily summary.
- **Apple Watch total energy:** After aggregation, the parser computes `aw_total = aw_basal + aw_active` when either is present. This derived field provides Apple Watch's own total energy estimate for comparison with the engine's TDEE (which uses the engine's BMR, not Apple's).
- **Body composition from Apple Health:** `BODY_FAT_PCT` and `LEAN_BODY_MASS` typically come from smart scales (Withings, Renpho, etc.) or manual entry. These are far less accurate than DEXA (bioimpedance error of ±3–5% for body fat) but provide continuous daily tracking. The parser treats them the same as weight: last-of-day value, nullable. **Unit conversion:** Apple Health stores `BodyFatPercentage` as a decimal fraction (0.18 = 18%); the parser converts values ≤ 1.0 to percentage form (× 100) for consistency with DEXA data.
- **Data robustness:** Records with NaN or inf values are rejected (`math.isfinite()` guard) to prevent poison-value propagation through downstream computations.
- **Source flexibility:** Accepts a file path (str/Path) for disk files or a `BinaryIO` for in-memory/uploaded streams (FastAPI `UploadFile`).
- Calls `elem.clear()` and deletes preceding siblings to keep memory bounded regardless of file size.
- Returns a `ParseResult` summary alongside the records: total records processed, records skipped (out of range / wrong type), date range covered, warnings (e.g., missing expected types).

**Date gap filling — every date gets a record:**

The parser generates a `DailySummaryRaw` for every calendar date in the requested range, even dates with zero HealthKit records. This is critical because downstream computation (EMA carry-forward, intake inference, dashboard rendering) needs a contiguous date series.

For a date with no data at all, the record has all measurement fields set to `None`. For a date with partial data (e.g., weight but no Watch metrics), only the present fields are populated.

```python
# Example: parsing Jan 1–15 where Jan 3 and Jan 8 have no records
# Result: 15 DailySummaryRaw records, one per date
# Jan 3:  w_raw=None, aw_basal=None, aw_active=None, steps=None, ...
# Jan 8:  w_raw=None, aw_basal=None, aw_active=None, steps=None, ...
# Jan 5:  w_raw=72.3, aw_basal=None, aw_active=None, ...  (scale only, no Watch)
```

The date range for gap filling is determined by:
1. If `start_date` and `end_date` are both provided → fill that exact range
2. If only `start_date` → fill from `start_date` to the latest record found in the XML
3. If only `end_date` → fill from the earliest record found to `end_date`
4. If neither → fill from earliest to latest record found in the XML

**Data quality scoring and flags:**

Each `DailySummaryRaw` record includes a `data_quality` assessment computed during parsing:

```python
class DataQualityFlag(str, Enum):
    MISSING_WEIGHT = "missing_weight"          # no scale reading this day
    MISSING_WATCH = "missing_watch"            # no Apple Watch data at all
    LOW_WATCH_WEAR = "low_watch_wear"          # Watch data present but active energy < 50 kcal
    MISSING_ACTIVE_ENERGY = "missing_active"   # no active energy record
    MISSING_BASAL_ENERGY = "missing_basal"     # no basal energy record
    MISSING_HR = "missing_hr"                  # no heart rate data
    NO_DATA = "no_data"                        # completely empty day

@dataclass
class DayDataQuality:
    score: float                    # 0.0 (no data) to 1.0 (all fields present)
    flags: list[DataQualityFlag]    # specific issues for this day

# Score computation:
# - Weight present: +0.3 (most critical for intake calculation)
# - Active energy present: +0.25 (second most critical)
# - Basal energy present: +0.15
# - Heart rate present: +0.1
# - Steps present: +0.1
# - Exercise/stand/distance present: +0.1
# Total possible: 1.0
```

The `daily_summary` table stores both the numeric `data_quality_score` and the flags as a comma-separated string (or JSON). The engine uses the score to:
- Skip days with `score < 0.3` from rolling average calculations (too little data to be meaningful)
- Widen confidence intervals on days with `score < 0.7`
- The dashboard renders quality indicators: a subtle background tint on low-quality days in charts, and a warning banner if recent days have poor data coverage

**API integration:**
```
POST /api/upload-health-export?start_date=2025-01-01&end_date=2025-03-31&types=BodyMass,ActiveEnergy,BasalEnergy
```
All query params are optional. Omitting them parses everything (date range auto-detected from XML, all 8 types extracted).

### `db.py` — Database Access Layer
- SQLite with WAL mode, foreign keys enabled, `check_same_thread=False` for FastAPI thread pool compatibility
- `init_db(db_path)` creates tables from `schema.sql` (idempotent via `CREATE TABLE IF NOT EXISTS`)
- `upsert_daily_summary(conn, date, *, _commit=True, **fields)` — INSERT OR REPLACE with field merging. `_commit=False` for batch mode (caller commits once at end of transaction).
- `delete_daily_summaries(conn, start_date=None, end_date=None)` — delete daily summary rows, optionally filtered by date range. Returns row count.
- `delete_all_data(conn)` — delete all rows from all three tables (daily_summary, dexa_scans, user_profile). Returns counts per table.
- CRUD functions for each table, all take a connection object (testable with in-memory SQLite)

### `models.py` — Pydantic Schemas
- `DailySummaryResponse` (includes `data_quality_score`, `data_quality_flags`, raw and calibrated body composition fields, `calibration_confidence`)
- `DexaScanCreate` (scan_date, fat_mass_kg, ffm_kg, bmc_kg, body_fat_pct, notes) with validation rules
- `DexaScanResponse` (includes derived fields: interval_days, epsilon_effective, bmr_empirical, partition_ratio, calibration offsets, drift warnings)
- `DexaScanCreateResponse` (the scan record + recomputation summary: days affected, avg intake shift, calibration offset computed)
- `UserProfileCreate/Response`
- `HealthExportUploadResponse` (records parsed, records skipped, date range, days with no data, data quality summary, warnings)
- `DashboardDataResponse` (daily summaries + summary stats for frontend)

### `strip.py` — Privacy Preprocessor

Apple Health exports contain the user's complete medical history — medications, lab results, reproductive health, clinical records, and dozens of other sensitive data types beyond what the MCE needs. The privacy preprocessor strips the export down to only the 10 required HealthKit record types before any data is stored or processed.

**CLI command:**
```
mce strip export.xml -o export_stripped.xml
mce strip export.xml -o export_stripped.xml --start 2025-01-01 --end 2025-06-30   # date range
mce strip export.xml -o export_stripped.xml --keep-metadata   # preserve device/source info
```

**What gets kept:**
- `<Record>` elements matching the 10 `RecordType` enum values (weight, body fat %, lean mass, basal/active energy, steps, HR, exercise, stand, distance)
- The `<HealthData>` root element and `<ExportDate>` metadata
- `<Me>` element (date of birth, sex — needed for BMR formulas)
- Record attributes: `type`, `sourceName`, `value`, `unit`, `startDate`, `endDate`, `creationDate`

**What gets stripped:**
- All `<Record>` elements with types not in the 10 required types (medications, labs, vitals like blood pressure/SpO2, nutrition, reproductive, clinical, etc.)
- `<ClinicalRecord>` elements (FHIR clinical data)
- `<Workout>` elements (individual workout sessions — not needed; active energy aggregate is sufficient)
- `<ActivitySummary>` elements (redundant with daily aggregation)
- `<Correlation>` elements (blood pressure, food correlations)
- Optionally: device serial numbers, hardware identifiers, and source bundle identifiers (stripped by default, `--keep-metadata` to retain for debugging)

**Date range filtering:**
Optional `--start` and `--end` parameters (YYYY-MM-DD) filter records by `startDate` attribute. Records outside the range are counted as `date_filtered_records` in the summary but not written to output. This is useful for processing only a specific time period from a multi-year health export.

**Implementation:**
- Streaming XML processing (`lxml.etree.iterparse` + `lxml.etree.Element` construction) — reads the input file element by element, writes only matching elements to the output. Constant memory regardless of file size.
- Two-pass filtering: first by record type (10 allowed types), then by date range. Records failing either filter are excluded.
- Produces a valid Apple Health XML file that can be re-imported or inspected
- Prints a summary: total records in original, records kept, records stripped (by type), records filtered (by date), output file size vs. original

**Example output (default verbosity):**
```
Stripped: export.xml → export_stripped.xml
  Original:  847,231 records (2.3 GB)
  Kept:       52,419 records (10 types)
  Stripped:  794,812 records (43 types removed)
  File size: 2.3 GB → 142 MB (94% reduction)
  Removed types: HKQuantityTypeIdentifierBloodPressureSystolic (12,401),
                 HKQuantityTypeIdentifierOxygenSaturation (8,832), ...
```

**Why a separate file, not just in-memory filtering:**
- The user can inspect `export_stripped.xml` to verify exactly what data the MCE will see before importing
- The original `export.xml` can be securely deleted after stripping
- The stripped file is much smaller (typically 90–95% reduction) — faster to parse during import, and safe to keep on disk

### `cli.py` — Command-Line Interface

The CLI is the primary interface for all data operations. The API (`api.py`) coexists for serving the dashboard but is read-heavy — the CLI handles the write path. Both read/write the same SQLite database.

**Dependency:** `typer` + `rich` (for tables, progress bars, coloured output)

**Global options:**
- `--db PATH` — database path (default: `data/mce.db`)
- `--verbose` / `-v` — detailed output with per-day breakdowns, formula comparisons, calibration details

**Commands:**

```
mce strip <input.xml> -o <output.xml> [--start DATE] [--end DATE]  # privacy preprocessor with optional date range
mce import <stripped.xml> [--start DATE] [--end DATE] [--types T1,T2,...]
mce profile set --sex male --dob 1994-05-15 --height 172 --region-ns 1 --region-ur 1
mce profile show
mce compute [--start DATE] [--end DATE]        # run the full pipeline
mce dexa add --date 2025-04-01 --fm 12.5 --ffm 58.2 --bmc 2.8 --bf 17.7
mce dexa list
mce dexa show <date>
mce dexa delete <date>
mce summary [--days 14]                        # dashboard-style summary stats
mce export [--start DATE] [--end DATE] -o output.csv
mce delete [--start DATE] [--end DATE] [--yes] # delete daily summaries (date range)
mce delete --all [--yes]                       # delete ALL data (summaries + scans + profile)
mce generate --scenario steady-cut --days 60   # synthetic data for testing
mce serve [--port 8000]                        # start FastAPI + serve dashboard
```

**Input validation:**
Every command validates inputs before processing and exits with code 1 and a clear `[red]Error:[/red]` message on failure:
- `profile set`: sex ∈ {male, female}, DOB is valid ISO and in the past, height 0–300 cm, region codes ∈ {0, 1}
- `dexa add`: date is valid ISO and not future, all masses positive, BMC < FFM, BF% 3–60%, date after latest scan
- `compute`: requires user profile (exits with the exact `mce profile set` command needed)
- `strip` / `import`: input file must exist; XML parse errors caught; both validate `--start`/`--end` date format

**Output design — two levels:**

**Default output (summary):**
Each command prints a concise summary with key metrics, warnings, and counts. Uses `rich` tables and panels for readability.

Example — `mce import`:
```
┌─ Import Summary ─────────────────────────────────────┐
│ Source:    export_stripped.xml                        │
│ Range:    2025-01-01 → 2025-03-31 (90 days)          │
│ Records:  48,219 parsed, 0 skipped                   │
│ Coverage: 87/90 days with weight, 82/90 with Watch   │
│ Quality:  avg 0.84, 3 days below 0.3 threshold       │
│ ⚠ 3 days with no data (Jan 8, Feb 14, Mar 2)        │
└──────────────────────────────────────────────────────┘
```

Example — `mce compute`:
```
┌─ Pipeline Results ───────────────────────────────────┐
│ Phase:       DEXA-Anchored (2 scans)                 │
│ BMR source:  Katch-McArdle (calibrated InBody FFM)   │
│ Avg Intake:  2,034 kcal/d (14-day rolling)           │
│ Avg TDEE:    2,285 kcal/d (14-day rolling)           │
│ Weight:      71.2 kg (smoothed), -1.6 kg total       │
│ Avg Steps:   8,432/day                               │
│ ⚠ 2 days with implausible intake (>4,500 kcal)      │
└──────────────────────────────────────────────────────┘
```

Example — `mce dexa add`:
```
┌─ DEXA Scan Saved ────────────────────────────────────┐
│ Date:       2025-04-01                               │
│ Body Fat:   17.7% (FM: 12.5 kg, FFM: 58.2 kg)       │
│ Interval:   87 days since previous scan              │
│ ε_effective: 7,412 kcal/kg                           │
│ BMR (empirical): 1,398 kcal/d                        │
│ Partition:  0.82 (mostly fat loss)                   │
│ InBody calibration: offset BF% +2.3 pp, lean -1.1 kg│
│ Recomputed: 87 days, avg intake 2,150 → 2,020 kcal/d│
│ Phase:      DEXA-Anchored                            │
└──────────────────────────────────────────────────────┘
```

**Verbose output (`-v`):**
Adds detailed tables after each summary panel. Useful for debugging and early validation.

`mce compute -v` adds:
```
BMR Formula Comparison (latest day):
┌────────────────────┬────────────┬─────────────┐
│ Formula            │ Raw (kcal) │ vs Empirical│
├────────────────────┼────────────┼─────────────┤
│ Mifflin-St Jeor    │ 1,632      │ +234 (17%)  │
│ Liu                │ 1,684      │ +286 (20%)  │
│ Mao (North)        │ 1,558      │ +160 (11%)  │
│ Katch-McArdle      │ 1,427      │ +29  (2%)   │
│ Apple Watch Basal  │ 1,510      │ +112 (8%)   │
│ Cold Start (deflated)│ 1,423    │ +25  (2%)   │
│ Empirical (DEXA)   │ 1,398      │ —           │
└────────────────────┴────────────┴─────────────┘

InBody Calibration Status:
┌─────────────┬──────────┬────────────┬───────────────┐
│ DEXA Date   │ BF% Offset│ Lean Offset│ Drift Warning │
├─────────────┼──────────┼────────────┼───────────────┤
│ 2025-01-05  │ +2.1 pp  │ -0.9 kg    │ —             │
│ 2025-04-01  │ +2.3 pp  │ -1.1 kg    │ —             │
└─────────────┴──────────┴────────────┴───────────────┘

Per-Day Summary (last 14 days):
┌──────────┬────────┬───────┬───────┬────────┬───────┬─────────┐
│ Date     │ W (kg) │ BF%   │ BMR   │ Active │ TDEE  │ Intake  │
├──────────┼────────┼───────┼───────┼────────┼───────┼─────────┤
│ Mar 18   │ 71.4   │ 17.2  │ 1,401 │ 342    │ 1,743 │ 1,936   │
│ Mar 19   │ 71.3   │ 17.1  │ 1,400 │ 512    │ 1,912 │ 2,124   │
│ ...      │ ...    │ ...   │ ...   │ ...    │ ...   │ ...     │
└──────────┴────────┴───────┴───────┴────────┴───────┴─────────┘
```

`mce dexa add -v` adds:
- Full validation checks with pass/fail
- DEXA vs. previous scan comparison table (ΔFM, ΔFFM, Δbody fat %)
- InBody matching details (which day matched, gap, raw vs DEXA values)
- Before/after comparison of recomputed intake averages

### `api.py` — FastAPI Routes

The API serves the dashboard and is primarily read-heavy. Data entry is handled by the CLI, but the API also accepts uploads and DEXA entries for dashboard-initiated operations.

- `POST /api/upload-health-export?start_date=&end_date=&types=` — multipart file upload with optional date range and type filters, streams through parser, fills date gaps, computes quality scores, triggers pipeline recomputation. Returns `HealthExportUploadResponse`.
- `GET /api/daily-summaries?start=&end=&min_quality=` — returns computed daily summaries. Optional `min_quality` filter (e.g., `0.3`) to exclude very-low-quality days from response.
- `DELETE /api/daily-summaries?start=&end=` — delete daily summary rows with optional date range filter. Returns `{"deleted": N}`.
- `DELETE /api/all-data` — delete ALL data from all tables (daily_summary, dexa_scans, user_profile). Returns per-table counts.
- `GET /api/summary-stats?days=14` — aggregated stats for stat cards (excludes days with `data_quality_score < 0.3` from averages)
- `POST /api/dexa-scans` — manual DEXA entry with validation (date not future, chronological order, weight consistency check, interval warnings). Triggers retroactive recomputation. Returns `DexaScanCreateResponse` with recomputation summary.
- `GET /api/dexa-scans` — list all scans with derived fields
- `GET /api/dexa-scans/{scan_date}` — single scan detail
- `DELETE /api/dexa-scans/{scan_date}` — remove scan, recompute downstream
- `GET /api/user-profile` / `PUT /api/user-profile`
- `GET /api/export?start=&end=` — CSV export of daily summaries

---

## Frontend — Next.js App Router + Tailwind CSS

The reference `metabolic-dashboard.jsx` gets decomposed into TypeScript components and restyled with Tailwind. The inline styles from the reference map cleanly to Tailwind utilities.

### Framework Setup
- **Next.js (App Router)** — `npx create-next-app@latest frontend --typescript --tailwind --eslint --app --src-dir=false`
- **Tailwind config** — extends the default theme with the design system's semantic colours:
  ```ts
  // tailwind.config.ts
  colors: {
    accent: { green: '#a3e635', blue: '#60a5fa', purple: '#c084fc', red: '#f85050', 'red-light': '#f87171' },
    surface: { DEFAULT: 'rgba(255,255,255,0.014)', raised: 'rgba(255,255,255,0.018)' },
    border: { subtle: 'rgba(255,255,255,0.045)', faint: 'rgba(255,255,255,0.05)' },
  },
  fontFamily: { mono: ['DM Mono', 'monospace'], sans: ['Inter', 'system-ui', 'sans-serif'] },
  ```
- **Dark-only theme** — `globals.css` sets `background: #08080d; color: #e0e0e0` on body. No light mode toggle needed.
- **API proxy** — `next.config.ts` rewrites `/api/*` to `http://localhost:8000/api/*` during development.

### Component Decomposition
**Keep from reference:** Colour values, Recharts chart configurations, SVG ring rendering, layout ordering.

**Restyle with Tailwind:** All inline `style={{...}}` objects become Tailwind utility classes. Example:
- `style={{ fontSize: 10, color: "#707070", textTransform: "uppercase", letterSpacing: "0.1em" }}` → `className="text-[10px] text-[#707070] uppercase tracking-widest"`
- `style={{ background: "rgba(255,255,255,0.018)", border: "1px solid rgba(255,255,255,0.05)", borderRadius: 12 }}` → `className="bg-surface-raised border border-border-faint rounded-xl"`

**Extract:**
- `Stat` → `stat-card.tsx`, `Section` → `section.tsx`, `ActivityRings` → `activity-rings.tsx`
- Each chart block → individual `charts/*.tsx` component
- `tt` tooltip style → `components/ui/tooltip-style.ts` (Recharts tooltip `contentStyle` must remain as a style object)
- Colour constants → `lib/theme/colors.ts`

**Display formatting rules:**
- All numeric values displayed to the user are capped at 2 decimal places (`fmtNum` in `tooltip-style.ts`). Integers (steps, calories) show no decimals; weights show 1–2.
- All chart tooltips use `labelFormatter={fmtLabel}` to render dates as "Wed, Mar 15" instead of raw "2026-03-15".
- All energy values consistently use "kcal" (not "cal"). This applies to stat cards, tooltips, subtitles, and axis labels. All energy Y-axes (intake, energy expenditure, active energy) include a "kcal" label via `<YAxis label={{ value: "kcal", position: "insideTopLeft" }}>`.
- All energy and activity chart Y-axes use `domain={[0, "auto"]}` to prevent negative axis values. Energy, steps, and exercise minutes are physically non-negative. Exceptions: weight chart (tight data-relative domain), heart rate chart (fixed `[50, 110]`).
- The intake chart tooltip is a custom component showing: date, daily intake, 7-day MA, TDEE, and surplus/deficit — providing full context on hover.
- Activity trend chart tooltips use custom `content` tooltips showing the formatted date and that day's data value prominently (e.g., "8,500 steps", "320 kcal", "45 min", "Avg HR: 72 bpm / Resting: 58 bpm").

**Data flow:** `use-daily-summary` hook fetches from `/api/daily-summaries` and `/api/summary-stats`, manages date range state, computes derived values. Falls back to TypeScript mock generator when backend is unavailable (detected via fetch failure).

**New additions:**
- Calibration phase badge in header (amber for cold start → green for DEXA-anchored)
- Confidence interval band on intake chart (per Section 4.8 uncertainty budget)
- Data quality warnings (missing weight, low Watch wear)
- Body composition chart (see below)

### Body Composition Chart (`body-composition-chart.tsx`)

A new dashboard section placed between Weight and Inferred Intake, showing body fat % and lean mass trends over time. This chart merges three data layers: raw InBody readings (noisy daily), DEXA-calibrated InBody values (corrected daily), and DEXA ground-truth anchors (quarterly dots).

**Chart layout — two sub-charts stacked vertically within one Section:**

**Sub-chart 1: Body Fat %**
- **Chart type:** ComposedChart
- **Raw InBody line:** Daily body fat % from InBody scale, plotted as a thin dashed line with low opacity (`rgba(163,230,53,0.2)`). This is the uncorrected signal — shown for transparency but not the primary reading.
- **Calibrated line:** DEXA-calibrated body fat %, plotted as a solid line with moderate opacity (green `#a3e635`). This is the primary trend the user should watch. Only appears after the first DEXA scan with a matched InBody reading.
- **DEXA anchor points:** DEXA body fat % values plotted as prominent dots (larger radius, full opacity, amber/gold `#fbbf24`) with a subtle connecting line between scans. These are the ground truth.
- **Calibration confidence band:** A subtle fill around the calibrated line, wider when `calibration_confidence` is low (far from nearest DEXA scan or high offset drift).
- **Y-axis:** Tight domain around data range
- **Tooltip:** Shows raw InBody, calibrated value, and DEXA value (when available). Includes calibration confidence.
- **Legend:** "InBody (raw)" + "Calibrated" + "DEXA (ground truth)"

**Sub-chart 2: Lean Body Mass (kg)**
- Same three-layer pattern: raw InBody lean mass (dashed, faint), calibrated lean mass (solid, purple `#c084fc`), DEXA FFM anchor dots (amber)
- This chart shows whether the user is gaining/losing muscle vs. fat during weight change
- Confidence band mirrors sub-chart 1

**Visual states based on data availability:**
- **No DEXA, no InBody:** Section hidden entirely
- **InBody only, no DEXA:** Only raw InBody lines shown (dashed, labeled "uncalibrated"). A note: "Add a DEXA scan to calibrate these readings."
- **DEXA only, no InBody:** Only DEXA anchor dots shown, connected by dashed interpolation lines
- **1 DEXA + InBody:** Raw and calibrated lines shown, but calibrated uses a single constant offset (no blend). Note: "Second DEXA scan needed for rolling calibration."
- **2+ DEXA + InBody:** Full three-layer view with rolling blend calibration and confidence bands

**Toggle:** A small "Show raw" toggle in the section header lets the user hide/show the raw InBody line to reduce visual clutter once they trust the calibration.

**Dashboard layout:**

Responsive — single column on narrow screens (< 1280px), 3-column grid on wide screens (≥ 1280px / Tailwind `xl:`).

Full-width header:
1. Summary stat cards + DEXA widget
2. Date range selector (2W / 1M / 2M / ALL)

Column 1 — Body | Column 2 — Energy | Column 3 — Activity
--- | --- | ---
3. Weight trajectory | 6. Inferred daily intake | 9. Weekly activity snapshot
4. Body composition | 7. Energy balance | 10. Activity trends (steps, active energy, exercise, HR)
5. Energy surplus/deficit | 8. Apple Watch energy |

On narrow screens all sections stack vertically in the numbered order above.

**Reference prototypes:**
- `docs/metabolic-dashboard-mobile.jsx` — single-column layout (max-width 880px)
- `docs/metabolic-dashboard-wide.jsx` — 3-column CSS grid layout (max-width 1800px)

### Recharts Note
Recharts components (`<LineChart>`, `<BarChart>`, etc.) require inline style objects for `contentStyle`, gradient `<defs>`, and some props. These stay as objects — Tailwind doesn't replace Recharts internals. Only the layout/container JSX gets Tailwind classes.

### Navigation
A minimal top nav bar with two links: **Dashboard** (`/`) and **DEXA** (`/dexa`). Same dark theme styling. The nav is defined in `components/nav.tsx` and rendered in `app/layout.tsx`.

### DEXA Management Page (`/dexa`)

A dedicated page for entering, viewing, and managing DEXA scan results. Three sections:

**Section 1: New Scan Entry Form (`dexa-form.tsx`)**

A clean form with the following fields, all within the existing dark theme. Each field includes a helper label explaining where to find the value on a DEXA report (referencing the field guide in `dexa.py` documentation).

| Field | Type | Validation | Report Reference |
|---|---|---|---|
| Scan Date | Date picker | Not future, must be after latest scan | Date printed on report header. Pre-filled with today. |
| Fat Mass | Number input (kg) | > 0, range 2–60 kg | "Composition" section → row "Fat" or "Total Fat" → "Mass (kg)" column |
| Fat-Free Mass | Number input (kg) | > 0, range 20–100 kg | "Composition" section → "Lean + BMC" row. If only "Lean" and "BMC" are separate, add them. |
| Bone Mineral Content | Number input (kg) | > 0, range 1–5 kg | "Composition" section → "BMC" row → "Mass (kg)" column |
| Body Fat % | Number input (%) | 3–60% | Usually prominently displayed as "% Fat" or "Total Body Fat %". Auto-cross-checked against FM/(FM+FFM). |
| Notes | Text input (optional) | — | Facility name, fasting state, time of day, any anomalies |

A collapsible "How to read your DEXA report" guide is shown above the form on first use (and togglable afterwards), with:
- A labelled diagram or description of where each field appears on a typical DEXA report
- Tips for scan consistency (same facility, fasted, morning, same clothing)

**Inline validation feedback:**
- If `fat_mass + ffm` differs from latest smoothed weight by > 2 kg, show an amber warning: "DEXA total (X kg) differs from your recent scale weight (Y kg) by Z kg. This may indicate different measurement timing or hydration state."
- If interval since last scan < 60 days: "Short interval — body composition changes may be within DEXA measurement error."
- If interval > 120 days: "Long interval — inter-scan interpolation may be less accurate."
- Body fat % cross-check: if the entered value differs from `FM/(FM+FFM)*100` by > 1 pp, show a note asking the user to double-check.
- On successful submit, display the recomputation summary: "Saved. Recomputed 87 days of data. Average inferred intake shifted from 2,150 → 2,020 kcal/d. Calibration phase: DEXA-Anchored."

**Section 2: Scan History (`dexa-history.tsx`)**

A table/timeline showing all past scans, ordered most recent first:

| Column | Content |
|---|---|
| Date | Scan date |
| Body Fat % | From report |
| Fat Mass | kg |
| Fat-Free Mass | kg |
| Interval | Days since previous scan |
| ε_effective | Derived energy density (kcal/kg), or "—" for first scan |
| BMR (empirical) | Derived BMR (kcal/d), or "—" for first scan |
| Partition Ratio | With interpretive label (e.g., "0.82 — mostly fat loss") |

Each row is expandable or clickable to show the scan detail view.

**Section 3: Scan Detail (`dexa-scan-detail.tsx`)**

Expanded view for a selected scan showing:
- All input fields (editable — save triggers revalidation + retroactive recompute)
- Derived metrics with explanations (what ε_effective and partition ratio mean in plain language)
- Comparison with previous scan: ΔFM, ΔFFM, Δbody fat %
- A delete button with confirmation dialog ("Deleting this scan will recompute all subsequent data. Continue?")

### Dashboard DEXA Widget (`dexa-dashboard-widget.tsx`)

A compact card on the main dashboard (placed after the summary stat cards), showing:
- **Last scan:** date + body fat %
- **Days since scan:** with colour coding (green < 90d, amber 90–120d, red > 120d)
- **Current phase:** Cold Start / Empirical / DEXA-Anchored
- **Next scan suggestion:** "Recommended by ~{date}" (last scan + 90 days)
- Links to `/dexa` page

---

## Synthetic Data Generator

Two parallel implementations — Python for backend tests, TypeScript for frontend dev mode — sharing the same generation logic and scenarios.

### Scenarios

| Scenario | Duration | Description | Use Case |
|---|---|---|---|
| `quick-check` | 14 days | Stable weight, moderate activity | 2W range selector testing |
| `steady-cut` | 60 days | -0.5 kg/week cut, consistent deficit | Default dev/demo scenario |
| `aggressive-cut` | 90 days | -1 kg/week, high activity, some rest days | Tests surplus/deficit coloring, wide weight swings |
| `lean-bulk` | 90 days | +0.25 kg/week, heavy training, high intake | Tests surplus-dominant bars, rising weight trend |
| `maintenance` | 30 days | Weight-stable, moderate activity variance | Tests flat trend lines, balanced intake |
| `inconsistent` | 60 days | Missing weight days, low Watch wear days, erratic pattern | Tests data quality warnings, missing data handling |

### Generation Parameters (shared between Python + TS)

```
GeneratorConfig:
  scenario: string               # preset name or "custom"
  days: int                      # total days to generate
  start_date: date               # anchor date
  start_weight: float            # kg
  weekly_weight_change: float    # kg/week (negative = loss)
  bmr_base: float                # kcal/d (default 1385 per reference)
  activity_pattern: "sedentary" | "moderate" | "active" | "athlete"
  missing_weight_pct: float      # fraction of days with no scale reading (0.0-0.5)
  missing_watch_pct: float       # fraction of days with low/no Watch data
  noise_amplitude: float         # weight noise in kg (default 0.6 = ±0.6 kg)
  seed: int | null               # for reproducible generation
```

### Python Generator (`backend/src/mce/generate.py`)

- Produces `list[DailySummaryRaw]` matching the DB schema
- Used in `conftest.py` as `@pytest.fixture` with parametrized scenarios
- Also callable as CLI: `uv run python -m mce.generate --scenario steady-cut --days 60 --seed 42 --output data/synthetic.db`
- Writes directly to SQLite so the full pipeline can run on it
- The generation logic matches the reference JSX's `generateData()` but generalized: configurable weight trend, day-of-week activity patterns (rest days on Sunday, hard days on Tue/Thu), realistic HR distributions, step count ranges by activity level

### TypeScript Generator (`frontend/lib/mock/generate-data.ts`)

- Produces `DailySummary[]` matching the TypeScript interfaces
- Port of the same generation logic as Python — same scenarios, same parameter struct
- `scenarios.ts` exports preset configs: `SCENARIOS.steadyCut`, `SCENARIOS.leanBulk`, etc.
- Used by `use-daily-summary.ts` hook as a fallback when the backend API is unreachable
- Also supports a dev-mode toggle (e.g., `?mock=true` query param or env var `NEXT_PUBLIC_USE_MOCK=true`) to force mock data even when backend is running — useful for frontend-only development
- Generates data with `intakeMA` (7-day moving average) and `ciBandUp`/`ciBandLo` (confidence interval) already computed, matching what the API would return

---

## Data Model

Three SQLite tables as specified in design doc Section 5.3:

- **daily_summary** — date PK, raw/smoothed weight, raw body composition from InBody (body_fat_pct, lean_body_mass — nullable), calibrated body composition (calibrated_bf_pct, calibrated_lean_mass, calibration_confidence — nullable, computed after first DEXA), Apple Watch metrics (basal, active, steps, exercise, stand, HR, distance), computed fields (BMR estimate, TDEE, inferred intake, 7d MA, calibration phase), `data_quality_score` FLOAT (0.0–1.0), `data_quality_flags` TEXT (comma-separated flags). All measurement fields are nullable — a row exists for every date in the range even if no data was recorded that day.
- **dexa_scans** — scan_date PK, fat_mass_kg, ffm_kg, bmc_kg, body_fat_pct, notes (nullable), interval_days (nullable, computed), epsilon_effective (nullable, computed), bmr_empirical (nullable, computed), partition_ratio (nullable, computed), InBody calibration fields (inbody_bf_pct_on_scan, inbody_lean_on_scan, bf_pct_offset, lean_mass_offset, inbody_match_date, inbody_match_gap_days — all nullable). First scan has all derived fields null.
- **user_profile** — sex, DOB, height, region_ns, region_ur

---

## Implementation Sprints

### Sprint 1: Foundation + Core Math + Generators (Week 1)
1. Init repo: `git init`, `.gitignore`
2. Init backend: `cd backend && uv init --name mce --python 3.11`, add dependencies (fastapi, uvicorn, numpy, pandas, lxml, pydantic, typer, rich; dev: pytest, httpx, ruff)
3. Init frontend: `npx create-next-app@latest frontend --typescript --tailwind --eslint --app`, add recharts
4. Write `schema.sql` with 3 tables (daily_summary includes body_fat_pct + lean_body_mass columns)
5. Implement `db.py` — connection (WAL mode), `init_db`, CRUD
6. Implement `bmr.py` — all 5 formulas + cold start + tests
7. Implement `smoothing.py` — EMA, MA, delta + tests
8. Implement core equation in `engine.py` — `compute_daily_summary()` + `run_pipeline()`
9. Implement `generate.py` — Python synthetic data generator with all 6 scenarios, CLI entry point. Include synthetic body_fat_pct and lean_body_mass with realistic smart-scale noise (±3–5% for BF%, ±1–2 kg for lean mass) plus optional synthetic DEXA anchor points.
10. Write `conftest.py` using `generate.py` as a parametrized fixture
11. Implement `frontend/lib/mock/generate-data.ts` + `scenarios.ts` — TypeScript port of same generation logic, including body composition data and mock DEXA scans

### Sprint 2: Privacy Preprocessor + XML Parser + CLI + API (Week 2)
1. Implement `strip.py` — privacy preprocessor:
   - Streaming XML filter that keeps only the 10 required record types + `<Me>` element
   - Strips clinical records, workouts, correlations, device serial numbers
   - Writes a valid stripped XML file with summary stats
   - Write `test_strip.py` — verify correct types kept/removed, output validity, summary counts
2. Implement `parser.py` — streaming XML parser with configurable date range and type filtering
3. Implement `RecordType` enum, `DataQualityFlag` enum, `DayDataQuality` dataclass, `ParseResult` summary
4. Implement date gap filling — generate contiguous date records with nulls for missing days
5. Implement data quality scoring (0.0–1.0) and flag assignment per day
6. Create `fixtures/sample_export.xml` — synthetic Apple Health XML covering all 10 record types + extra types that should be stripped (e.g., BloodPressure, OxygenSaturation), multiple days, edge cases
7. Write `test_parser.py` — test full parse, date-filtered parse, type-filtered parse, combined filters, empty results, malformed records, gap filling (verify contiguous dates), quality score computation
8. Implement `cli.py` — CLI entry point with typer:
   - `mce strip` — calls `strip.py`, prints rich summary
   - `mce import` — calls parser, stores to DB, prints import summary
   - `mce profile set/show` — user profile CRUD
   - `mce compute` — runs pipeline, prints results (summary + verbose per-day table)
   - `mce summary` — aggregated stats with rich panels
   - `mce generate` — calls `generate.py`
   - `mce serve` — starts FastAPI via uvicorn
   - Global `--verbose` flag for detailed output
9. Implement `models.py` — Pydantic schemas including `DexaScanCreate` with validation rules
10. Implement `api.py` — upload endpoint with optional filters; daily-summaries with `min_quality` filter; user-profile
11. Wire full pipeline via CLI: `mce strip` → `mce import` → `mce compute` — verify end-to-end
12. Validate with real Apple Health export: strip first, then import, then compute
13. Write `test_api.py` using `httpx.AsyncClient` with in-memory SQLite

### Sprint 3: Frontend Dashboard (Week 3)
1. Configure Tailwind with custom theme (semantic colours, DM Mono + Inter fonts)
2. Set up `next.config.ts` with API proxy rewrites to FastAPI
3. Build `app/layout.tsx` with dark theme globals + `components/nav.tsx` (Dashboard / DEXA links)
4. Decompose reference JSX into TypeScript components with Tailwind:
   - `stat-card.tsx`, `section.tsx`, `activity-rings.tsx`
   - 8 chart components in `components/charts/` (including `body-composition-chart.tsx`)
   - `components/ui/tooltip-style.ts` for shared Recharts tooltip config
5. Build `body-composition-chart.tsx` — dual sub-chart (body fat % + lean mass) with Apple Health daily line + DEXA anchor dots overlay. Handles three states: both sources, Apple Health only, DEXA only, or hidden if neither exists.
6. Create `lib/types/index.ts` (including body composition fields), `lib/theme/colors.ts`
7. Create `lib/api/client.ts` fetch functions (including DEXA scans endpoint for body comp chart)
8. Create `lib/hooks/use-daily-summary.ts` — fetches from API, falls back to TS mock generator
9. Wire `app/page.tsx` → `dashboard.tsx` with real API data + mock fallback
10. Build `dexa-dashboard-widget.tsx` — compact card showing last scan, days since, phase, next scan suggestion
11. Verify all 6 mock scenarios render correctly across all date range selections, including body composition chart

### Sprint 4: DEXA Page + InBody Calibration + Backend Integration (Week 4–5)
1. Implement `dexa.py` — ε_effective, partition ratio, empirical BMR solver, scan interval validation + tests
2. Implement InBody-to-DEXA calibration functions in `dexa.py`:
   - `match_inbody_to_dexa()` — find closest InBody reading within ±2 days of scan
   - `compute_calibration_offset()` — InBody - DEXA offset for BF% and lean mass
   - `blend_offsets()` — rolling blend interpolation between two scan offsets
   - `calibrate_daily_composition()` — apply blended correction to daily InBody values
   - `detect_calibration_drift()` — flag significant offset changes between scans
3. Add DEXA CLI commands (`mce dexa add/list/show/delete`):
   - `mce dexa add` — validates input, prints rich panel with derived metrics + InBody calibration offset + recomputation summary
   - `mce dexa add -v` — adds validation checks table, DEXA comparison, InBody matching details, before/after intake averages
   - `mce dexa list` — rich table of all scans
4. Add DEXA API routes with full validation:
   - `POST /api/dexa-scans` — date validation, weight consistency check, interval warnings. On save: auto-matches InBody reading, computes calibration offset, recalibrates daily composition, recomputes engine values. Returns summary including calibration offset and drift warnings.
   - `GET /api/dexa-scans`, `GET /api/dexa-scans/{scan_date}`, `DELETE /api/dexa-scans/{scan_date}`
4. Update `engine.py` for full InBody integration:
   - Use `calibrated_lean_mass(t)` for daily Katch-McArdle BMR (instead of linear DEXA interpolation)
   - Blend daily ε_effective from calibrated composition with DEXA inter-scan ε (70/30 trust split)
   - Implement `determine_calibration_phase()` — returns phase A/B/C
5. Build DEXA management page (`app/dexa/page.tsx`):
   - `dexa-form.tsx` — entry form with inline validation, collapsible "How to read your DEXA report" guide, recomputation + calibration summary on submit
   - `dexa-history.tsx` — scan history table with derived metrics + calibration offsets, expandable rows
   - `dexa-scan-detail.tsx` — editable detail view with calibration offset display, drift warnings, delete + confirmation
6. Update body composition chart for three-layer display:
   - Raw InBody (dashed, faint), calibrated InBody (solid), DEXA anchors (amber dots)
   - Confidence band around calibrated line
   - "Show raw" toggle
   - Handle all 5 visual states based on data availability
7. Create `lib/hooks/use-dexa-scans.ts` — fetch scans, submit new scan, delete scan, handle validation responses
8. Add calibration phase indicator to dashboard header
9. Add confidence interval band to intake chart (wider bands for low-quality days)

### Sprint 5: Validation + Polish (Week 6)
1. Full real-data workflow: `mce strip export.xml -o stripped.xml` → `mce import stripped.xml` → `mce compute` → `mce serve` — fix any edge cases
2. Validate computed values against plausibility ranges using `mce compute -v`
3. Add anomaly detection flags (intake < 800 or > 4500 kcal)
4. `mce export csv` command + `/api/export` endpoint
5. Production build: `next build` → `next export` (static), served by FastAPI via StaticFiles
6. Data quality warnings in dashboard (missing weight, low Watch wear)
7. Write `test_cli.py` — test all CLI commands with synthetic data, verify output formatting

---

## Testing Strategy

**Unit tests (no I/O):**
- `test_bmr.py`: Each formula against hand-calculated values (e.g., 30yo, 70kg, 172cm male → Mifflin-St Jeor = 1,630 kcal)
- `test_smoothing.py`: EMA with known sequences, carry-forward on None, MA edge behavior
- `test_dexa.py`: ε_effective, partition ratio, empirical BMR with synthetic scan pairs
- `test_engine.py`: Core intake equation — e.g., `[1400 + 300 + 0.5 * 7700] / 0.9 = expected`

**Privacy preprocessor tests:**
- `test_strip.py`: Verify only 10 required types + `<Me>` element are kept, all others stripped. Verify ClinicalRecord/Workout/Correlation elements removed. Verify device serial numbers stripped by default and retained with `--keep-metadata`. Verify output is valid Apple Health XML. Verify summary counts match.

**Parser tests (dedicated):**
- `test_parser.py`: Full parse, date-filtered parse (start only, end only, both), type-filtered parse (single type, multiple types, all types), combined date + type filters, empty result set, malformed/skipped records, `ParseResult` summary accuracy
- Date gap filling: verify contiguous date output for a range with known gaps, verify correct null placement, verify gap-fill range logic for all 4 start/end combinations
- Data quality scoring: verify score=1.0 for complete day, score=0.0 for empty day, verify correct flags for partial days (weight-only, Watch-only, etc.), verify `LOW_WATCH_WEAR` flag when active energy < 50 kcal

**DEXA + calibration tests:**
- `test_dexa.py`: ε_effective, partition ratio, empirical BMR with synthetic scan pairs, variable inter-scan intervals (80d, 90d, 105d)
- Validation: reject future dates, reject out-of-order scans, weight consistency warning threshold, interval warnings
- InBody matching: verify ±2 day matching logic, verify no match when gap > 2 days, verify warning when no InBody reading near scan
- Offset computation: known InBody/DEXA pair → verify offset values
- Rolling blend: two scans with known offsets → verify blend at midpoint (equal weights), at 25% (3:1 ratio), at T1 (full T1 offset), at T2 (full T2 offset)
- Edge cases: single scan (constant offset), extrapolation after latest scan (uses latest offset, no drift), missing InBody on a day (null calibrated value, engine falls back to DEXA interpolation)
- Drift detection: two scans with large offset change → verify drift warning generated
- Full calibration pipeline: synthetic 90-day InBody data + 2 DEXA scans → verify calibrated values shift toward DEXA truth, verify Katch-McArdle uses calibrated FFM, verify ε_blend is 70/30 weighted

**CLI tests:**
- `test_cli.py`: Use `typer.testing.CliRunner` to test all commands against synthetic data. Verify `mce strip` produces valid output. Verify `mce import` writes correct records. Verify `mce compute` outputs expected summary. Verify `mce dexa add` with valid/invalid inputs. Verify `--verbose` flag produces additional output tables.

**Integration tests:**
- `test_api.py`: Full flow with `httpx.AsyncClient` + in-memory SQLite. Test upload with and without filter params.

**Generator tests:**
- Verify each scenario produces expected day count, weight trend direction, and value ranges
- Verify Python and TypeScript generators produce statistically similar distributions for the same seed/scenario

**Validation with real data:**
- Compare formula-predicted BMR vs known population means
- Check daily intake distribution falls within 1,200-3,500 kcal range
- Verify weight EMA tracks visually reasonable trends

---

## Verification

1. **Backend:** `cd backend && uv run pytest` — all unit and integration tests pass
2. **Frontend:** `cd frontend && npm run build` — TypeScript compiles without errors, Next.js builds successfully
3. **Privacy strip:** `mce strip fixtures/sample_export.xml -o /tmp/stripped.xml` — verify only 10 types kept, sensitive data removed, output ~90% smaller, summary correct
4. **CLI full workflow:** `mce strip` → `mce import` → `mce compute` → `mce summary` — verify end-to-end with synthetic data, all commands produce rich formatted output
5. **CLI verbose:** `mce compute -v` — verify BMR formula comparison table, per-day summary table, calibration status table are printed
6. **Mock mode:** `cd frontend && NEXT_PUBLIC_USE_MOCK=true npm run dev` — dashboard renders all 6 scenarios correctly across all date ranges (2W/1M/2M/ALL)
7. **End-to-end:** `mce serve` + open dashboard — verify dashboard renders with real computed data from CLI-imported data
8. **Visual:** Dashboard matches the reference JSX design (dark theme, correct chart types, activity rings, surplus/deficit coloring) — now styled with Tailwind
9. **Math sanity:** `mce compute -v` for a 70kg, 172cm, 30yo male with 300 kcal active energy and stable weight → inferred intake ≈ (1423 + 300) / 0.9 ≈ 1,914 kcal/day (plausible)
10. **Parser flexibility:** `mce import stripped.xml --start 2025-02-01 --end 2025-02-28 --types BodyMass,ActiveEnergy` — verify only Feb data and only those 2 types stored
11. **Date gap filling:** Import XML with known gaps → verify `mce summary` and `/api/daily-summaries` return contiguous dates with `data_quality_score=0.0` for gap days
12. **DEXA flow:** `mce dexa add --date 2025-04-01 --fm 12.5 --ffm 58.2 --bmc 2.8 --bf 17.7` (two scans 87 days apart) → verify rich output shows interval_days=87, derived fields, recomputation summary, calibration phase
13. **InBody calibration:** After DEXA entry, verify `mce dexa add -v` shows InBody matching details, calibration offset. Dashboard body composition chart shows all three layers.
14. **Engine integration:** `mce compute -v` — verify Katch-McArdle BMR uses calibrated lean mass, ε_blend reflects 70/30 split
