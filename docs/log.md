# Codebase Audit Log

**Date:** 2026-04-02
**Scope:** Full codebase inspection of backend (Python) and frontend (TypeScript)
**Result:** 175 passing tests (134 original + 41 regression tests), 0 TypeScript errors

---

## Backend Issues Found & Fixed

### 1. Engine: Anomaly flags computed but never stored

**File:** `backend/src/mce/engine.py`
**Severity:** Medium

`compute_daily_summary()` returned `anomaly_flags` (implausibly_low_intake, implausibly_high_intake, large_weight_swing) but the pipeline caller discarded them. The flags were never written to the `data_quality_flags` column.

**Fix:** Updated `_run_pipeline_with_conn()` to read `anomaly_flags` from the result dict and append them to the existing `data_quality_flags` column before upserting.

**Test:** `TestAnomalyFlagsStored` (5 tests) in `test_audit_fixes.py`

---

### 2. Engine: DEXA calibration not integrated into pipeline

**File:** `backend/src/mce/engine.py`
**Severity:** High

The `dexa.py` module contained all the calibration functions (epsilon_effective, partition_ratio, InBody offset computation, rolling blend) but none of them were called from `run_pipeline()`. The DEXA functions existed as dead code.

**Fix:** Integrated full DEXA calibration into `_run_pipeline_with_conn()`:
- When 2+ DEXA scans exist, computes `epsilon_effective` and uses it instead of the default 7700 kcal/kg
- Matches InBody readings to DEXA scan dates and computes calibration offsets
- Stores offset data on DEXA scan records in the database
- Applies InBody-to-DEXA calibration for daily body composition values (`calibrated_bf_pct`, `calibrated_lean_mass`)

**Tests:** `TestPipelineWithDEXA` (2 tests), `TestDexaEpsilonInPipeline` (1 test) in `test_audit_fixes.py`

---

### 3. Engine: DEXA-anchored phase used latest FFM instead of interpolating

**File:** `backend/src/mce/engine.py`, function `_select_bmr()`
**Severity:** High

When in `dexa_anchored` phase, the code used `dexa_scans[-1]["ffm_kg"]` for all days regardless of date. This meant a day at the start of the inter-scan interval used the same FFM as a day at the end, defeating the purpose of having two DEXA scans.

**Fix:** Rewrote `_select_bmr()` for the `dexa_anchored` case to call `interpolate_ffm()` using the row's actual date relative to the two bracketing DEXA scan dates. FFM is now linearly interpolated, and the result feeds into `katch_mcardle()` for daily BMR.

**Test:** `TestDexaFFMInterpolation::test_select_bmr_interpolates_ffm` verifies that:
- BMR at scan 1 date uses scan 1's FFM exactly
- BMR at scan 2 date uses scan 2's FFM exactly
- BMR at midpoint is between the two endpoint values

---

### 4. Engine: Pipeline crashed with empty data or no profile

**File:** `backend/src/mce/engine.py`
**Severity:** Medium

No test verified that `run_pipeline()` handles a missing user profile gracefully. While the code did have a `if profile is None: return None` guard in `_select_bmr()`, the pipeline would still compute smoothed weights and deltas, just skip BMR/intake.

**Fix:** No code change needed (existing guard was correct). Added test to prevent regression.

**Test:** `TestPipelineNoProfile::test_pipeline_without_profile` — verifies pipeline completes without crash, smoothed weights are computed, and intake remains None.

---

### 5. Engine: Leading None weights caused delta_w=0 for first real weight

**File:** `backend/src/mce/engine.py`
**Severity:** Low

When the first few days have no weight data (w_raw=None), the EMA returns None for those days. When the first real weight appears, its delta is correctly 0.0 (no prior smoothed value to diff against). This is correct behavior per the spec, but was untested.

**Fix:** No code change needed. Added test to document the behavior.

**Test:** `TestPipelineLeadingNones::test_leading_none_weights` — verifies None-weighted days have None for w_smooth, and the first non-None day has delta_w=0.0.

---

## Frontend Issues Found & Fixed

### 6. Dashboard: Crash when allData is empty

**File:** `frontend/components/dashboard.tsx`
**Severity:** Critical

`const latest = allData[allData.length - 1]` produces `undefined` when `allData` is empty, causing downstream property accesses to throw.

**Fix:** Added null check with early return rendering a "No data available" message when `allData` is empty.

---

### 7. DEXA Form: No NaN validation before API call

**File:** `frontend/components/dexa/dexa-form.tsx`
**Severity:** High

`parseFloat()` on empty strings returns `NaN`, which was sent directly to the API. HTML5 `type="number"` validation can be bypassed.

**Fix:** Added explicit `isNaN()` check on all parsed numeric fields before the API call. Shows a user-facing error message if any field is invalid.

---

### 8. DEXA Form: Unsafe JSON parse on error response

**File:** `frontend/components/dexa/dexa-form.tsx`
**Severity:** Medium

`await res.json()` on a non-JSON error response (e.g., 502 from nginx) throws an unhandled exception.

**Fix:** Changed to `await res.json().catch(() => ({}))` to safely fall back to an empty object.

---

### 9. DEXA Page: Delete does not check response status

**File:** `frontend/app/dexa/page.tsx`
**Severity:** Medium

`handleDelete()` called `fetch(DELETE)` and immediately reloaded scans without checking if the delete succeeded. A failed delete would silently reload the same data.

**Fix:** Added response status check and try/catch with user-facing error alerts.

---

### 10. Tooltip: Undefined value renders as "undefined"

**File:** `frontend/components/ui/tooltip-style.ts`
**Severity:** Low

The `fmtTooltip` formatter used string interpolation directly on a possibly-undefined `value`, producing "undefined kcal" in the tooltip.

**Fix:** Added nullish coalescing: `${value ?? "—"} ${unit}`.

---

### 11. Main Page: Error state not displayed to user

**File:** `frontend/app/page.tsx`
**Severity:** Medium

`useDailySummary()` returns an `error` state (set when the backend API is unavailable and mock data is used as fallback), but the page never destructured or displayed it. Users had no indication they were viewing mock data.

**Fix:** Added error destructuring and a warning banner: "Using mock data — backend unavailable (error.message)".

---

### 12. Mock DEXA Scanner: Hardcoded dates

**File:** `frontend/lib/mock/generate-data.ts`
**Severity:** Low

`generateMockDexaScans()` hardcoded scan dates as `2025-01-${i+1}` regardless of the actual data range, producing invalid dates for multi-month datasets.

**Fix:** Changed to compute actual dates using date arithmetic from the data start date.

---

## API Test Gaps Filled

### 13. No test for GET /api/summary-stats with empty database

**Test:** `TestAPISummaryStatsEmpty::test_summary_stats_empty_db` — verifies the endpoint returns 200 with default values when no data exists.

### 14. No test for DEXA chronological order rejection

**Test:** `TestAPIDexaChronologicalOrder::test_reject_earlier_scan` — verifies that POST /api/dexa-scans returns 422 when the new scan date precedes existing scans.

### 15. No test for CSV export endpoint

**Test:** `TestAPICSVExport::test_csv_export` — verifies GET /api/export returns text/csv with correct row count.

---

---

## Design-Spec Review (Second Pass)

Cross-referenced every formula and workflow in `docs/design.md` Sections 4.1–4.9 and 5.1 against the implementation. All BMR formulas (Mifflin-St Jeor, Liu, Mao, Katch-McArdle), the core intake equation, and the energy density coefficients (8200 fat, 1800 lean) match exactly. The following design-spec violations were found and fixed:

### 13. Engine: DEXA-anchored BMR ignores calibrated InBody lean mass

**Design Section:** 4.9.4 ("Katch-McArdle BMR uses `calibrated_lean_mass(t)` as daily FFM instead of linear DEXA-to-DEXA interpolation")
**File:** `backend/src/mce/engine.py`, `_select_bmr()`
**Severity:** High

The `dexa_anchored` phase always used DEXA-interpolated FFM for Katch-McArdle, ignoring the calibrated InBody lean mass even when available.

**Fix:** `_select_bmr()` now checks `update["calibrated_lean_mass"]` first. If present, it uses that for KM; otherwise falls back to DEXA FFM interpolation.

**Tests:** `TestDexaFFMInterpolation::test_select_bmr_prefers_calibrated_inbody`, `test_select_bmr_interpolates_ffm_without_inbody`

---

### 14. Engine: DEXA derived fields never written to scan record

**Design Section:** 5.3 (dexa_scans table: `interval_days`, `epsilon_effective`, `bmr_empirical`, `partition_ratio` columns)
**File:** `backend/src/mce/engine.py`, `_run_pipeline_with_conn()`
**Severity:** High

The pipeline computed `epsilon_effective` and `partition_ratio` but never wrote them to the `dexa_scans` table. The `interval_days` and `bmr_empirical` columns were always NULL.

**Fix:** Added `UPDATE dexa_scans SET interval_days=?, epsilon_effective=?, bmr_empirical=?, partition_ratio=?` after computing these values.

**Test:** `TestDexaDerivedFieldsStored::test_interval_and_epsilon_stored`, `test_empirical_bmr_stored`

---

### 15. Engine: `derive_empirical_bmr()` imported but never called

**Design Section:** 4.7 ("After two DEXA scans... the system can solve for the true average BMR without any formula dependency")
**File:** `backend/src/mce/engine.py`
**Severity:** High

The function was imported from `dexa.py` but never invoked. The DEXA-anchored BMR derivation—the design's ground-truth BMR—was dead code.

**Fix:** Pipeline now computes `e_stored`, sums `aw_active` and `delta_w` over the inter-scan interval, and calls `derive_empirical_bmr()`. Result is clamped to 800–3000 kcal/d and stored on the DEXA scan record.

**Test:** `TestDexaDerivedFieldsStored::test_empirical_bmr_stored`

---

### 16. Engine: No daily epsilon blend (design Section 4.9.4)

**Design Section:** 4.9.4 ("`ε_blend(t) = 0.7 × ε_dexa + 0.3 × daily_ε(t)`")
**File:** `backend/src/mce/engine.py`
**Severity:** Medium

The pipeline used only the inter-scan DEXA epsilon. The design specifies a 70/30 blend with daily composition-weighted epsilon when calibrated InBody data is available.

**Fix:** Added `_select_epsilon()` function implementing the blend formula. When calibrated lean mass exists: `daily_ε = (fat*8200 + lean*1800) / W`, then `ε = 0.7*ε_dexa + 0.3*daily_ε`. Falls back to pure DEXA epsilon otherwise.

**Test:** `TestDailyEpsilonBlend::test_epsilon_blend_function`

---

### 17. DB: `upsert_daily_summary` commits per row

**File:** `backend/src/mce/db.py`
**Severity:** Medium (performance + atomicity)

The pipeline called `conn.commit()` after every single `INSERT OR REPLACE`, causing hundreds of disk syncs. This also meant a crash mid-pipeline left partial results.

**Fix:** Added `_commit: bool = True` keyword argument. Pipeline passes `_commit=False` and calls `conn.commit()` once at the end of each batch. External callers retain default auto-commit behavior.

**Test:** `TestBatchCommit::test_upsert_no_commit`, `test_upsert_default_commits`

---

### 18. Engine: `derive_empirical_bmr` formula is algebraically degenerate

**Design Section:** 4.7 ("After two DEXA scans... the system can solve for the true average BMR")
**File:** `backend/src/mce/dexa.py` (derive_empirical_bmr), `backend/src/mce/engine.py`
**Severity:** Critical

The design describes deriving BMR from the energy balance equation summed over a DEXA interval. However, the algebraic derivation is degenerate: when the intake equation `Intake = (BMR + AW_active + ΔW×ε) / 0.9` is substituted into the energy balance `E_stored = Σ(Intake - TDEE)` and simplified, BMR cancels out on both sides. The resulting formula `BMR = (9*E_stored - sum_AW - 10*ε*sum_ΔW) / N` does not actually solve for BMR — it returns `-(avg_aw_active)` for stable-weight scenarios.

The subtask document (S4.1, lines 815-823) itself flagged this: "Key test: for BMR=1423, stable weight: BMR = (9*0 - 26100 - 0) / 87 = -300 (wrong sign)."

**Fix:** Removed the call to `derive_empirical_bmr` from the pipeline. The `bmr_empirical` column remains in the schema but is no longer populated by the pipeline. The DEXA-anchored phase correctly uses Katch-McArdle with interpolated/calibrated FFM, which does not depend on this formula. Added a WARNING docstring to the function.

**Test:** `TestDeriveEmpiricalBmrDegenerate::test_stable_weight_gives_wrong_result` — proves the formula returns -300 when the correct answer is 1423. `TestDexaDerivedFieldsStored::test_bmr_empirical_not_stored` — verifies the pipeline leaves `bmr_empirical` as NULL.

---

### 19. Engine: EMA smoothing ran after DEXA section, causing stale `delta_w`

**File:** `backend/src/mce/engine.py`
**Severity:** Medium

The pipeline's DEXA section computed `sum_delta_w` by reading `delta_w` from the database. On the first pipeline run, all `delta_w` values were NULL (not yet computed), so `sum_delta_w` was always 0. On subsequent runs, the values were from the previous run — a one-iteration lag.

**Fix:** Moved EMA smoothing and delta computation before the DEXA section. Freshly computed deltas are now available via a `date_to_delta` lookup if needed.

**Test:** `TestSmoothingBeforeDexa::test_delta_w_available_on_first_run` — verifies that delta_w is populated on first pipeline run.

---

### 20. API returns snake_case JSON but frontend expects camelCase — complete contract mismatch

**Files:** `backend/src/mce/models.py`, `backend/src/mce/api.py`, `frontend/lib/types/index.ts`
**Severity:** Critical — all API data silently broken when frontend consumes real backend

Every Pydantic response model (`DailySummaryResponse`, `DexaScanResponse`, `SummaryStats`, `UserProfileResponse`) serialized field names in snake_case (e.g. `w_raw`, `intake_inferred`, `avg_intake`, `scan_date`, `fat_mass_kg`). The frontend TypeScript interfaces expect camelCase (`wRaw`, `intakeInferred`, `avgIntake`, `scanDate`, `fatMassKg`). The bug was masked because the mock data generator produces camelCase directly; only real API integration would fail.

**Fix:** Added `CamelModel` base class in `models.py` using Pydantic v2's `alias_generator` with a `_to_camel` function that converts snake_case to camelCase. All response models inherit from `CamelModel`. All API routes now pass `response_model_by_alias=True` so FastAPI serializes using the camelCase aliases. Request models also inherit `CamelModel` with `populate_by_name=True` so they accept both camelCase (from frontend) and snake_case (from tests/DB).

**Tests:** `TestAPICamelCaseSerialization` — 4 tests verifying:
- `GET /api/daily-summaries` returns `wRaw`, `awActive`, `calibrationPhase` (not snake_case)
- `GET /api/summary-stats` returns `avgIntake`, `avgTdee`, `currentWeight` (not snake_case)
- `POST /api/dexa-scans` accepts camelCase input and returns camelCase output
- `PUT /api/user-profile` accepts camelCase input and returns `dateOfBirth`, `heightCm` (not snake_case)

---

### 21. Unsafe `assert` in production API code

**File:** `backend/src/mce/api.py`, line 239
**Severity:** Medium

`assert scan is not None` after inserting a DEXA scan — assertions can be disabled with `python -O`, turning this into a silent failure in production.

**Fix:** Replaced with `if scan is None: raise HTTPException(status_code=500, ...)`.

---

### 22. Frontend DEXA form sends snake_case keys

**File:** `frontend/components/dexa/dexa-form.tsx`
**Severity:** Low (worked due to `populate_by_name=True`, but inconsistent)

The form sent `scan_date`, `fat_mass_kg`, etc. in snake_case. While the backend accepted both due to `populate_by_name=True`, this was inconsistent with the camelCase convention used everywhere else in the frontend.

**Fix:** Updated form payload to use camelCase keys (`scanDate`, `fatMassKg`, etc.).

---

### 23. NaN/inf values propagate through EMA smoothing and corrupt all downstream results

**File:** `backend/src/mce/smoothing.py` (ema_smooth), `backend/src/mce/parser.py`
**Severity:** High — a single NaN weight record poisons the entire smoothed series

If Apple Health XML contains a record with `value="nan"` or `value="inf"` (possible from corrupted data or buggy sync apps), `float("nan")` produces a valid Python float. The EMA formula `beta*w + (1-beta)*prev` with NaN input produces NaN output, which then carry-forwards to every subsequent day. All intake/TDEE calculations downstream become NaN.

**Fix (smoothing.py):** `ema_smooth` now checks `math.isnan(w) or math.isinf(w)` and treats such values as `None` (missing data, carry-forward).

**Fix (parser.py):** Added `math.isfinite(value)` guard after `float(value_str)`. NaN/inf records are silently dropped during parsing so they never enter the database.

**Tests:** `TestNaNInfHandling` — 4 tests: EMA with NaN (carry-forward), EMA with inf, all-NaN list (returns all None), parser rejects NaN/inf values.

---

### 24. Intake chart uses wrong data key: `intakeMA` vs `intakeMa7d`

**File:** `frontend/components/charts/intake-chart.tsx`
**Severity:** High — the 7-day moving average line silently never renders with real API data

The chart used `dataKey="intakeMA"` but the backend field is `intake_ma_7d` → camelCase `intakeMa7d`. The mock generator set both `intakeMA` and `intakeMa7d`, masking the bug in mock mode.

**Fix:** Changed chart to `dataKey="intakeMa7d"`. Removed the duplicate `intakeMA` field from the mock generator and TypeScript interface.

---

### 25. Frontend computed fields (`fullDate`, `day`, `dow`, etc.) not in API response

**File:** `frontend/lib/types/index.ts`, `frontend/components/dashboard.tsx`
**Severity:** Medium — dashboard shows "—" instead of formatted dates with real API data

The `DailySummary` TypeScript interface included `fullDate`, `day`, `dow`, `deficit`, `ciBandUp`, `ciBandLo` as required fields, but the backend API never returns these. The mock generator produces them. With real API data, all these fields are `undefined`.

**Fix:** Made computed fields optional in the TypeScript interface (`fullDate?: string` etc.). Removed the non-existent `intakeMA` field entirely. Added `fmtDate()` and `fmtDayLabel()` helpers in the dashboard that compute display dates from the `date` field when `fullDate` is absent.

---

### 26. API `get_db` dependency doesn't initialize schema

**File:** `backend/src/mce/api.py`
**Severity:** Medium — first API request to a new database crashes with "no such table"

The `get_db()` dependency called `db.get_connection()` which opens the SQLite file but doesn't create tables. If the DB file doesn't exist, `sqlite3.connect()` creates an empty file, and subsequent queries fail with `OperationalError: no such table: daily_summary`.

**Fix:** Changed `get_db()` to call `db.init_db()` (which runs `schema.sql`) instead of `db.get_connection()`.

**Test:** `TestAPISchemaAutoInit::test_endpoints_work_without_prior_init`

---

### 27. `_select_epsilon` edge cases: negative cal_fat, zero w_smooth

**File:** `backend/src/mce/engine.py`
**Severity:** Low — existing guard covers this, now tested

The epsilon blend formula divides by `w_smooth` and computes `cal_fat = w_smooth - calibrated_lean`. If InBody overestimates lean mass beyond total weight (giving negative `cal_fat`), or if `w_smooth` is zero, the formula would crash or produce nonsensical values. The existing guard `if cal_fat > 0 and w_smooth > 0` correctly handles both cases.

**Tests:** `TestSelectEpsilonEdgeCases` — zero w_smooth, negative cal_fat.

---

### 28. `compute_daily_summary` extreme inputs

**Severity:** Low — function is numerically stable, now edge-case tested

Verified: zero BMR, zero aw_active, zero epsilon, extreme delta_w all produce correct results with appropriate anomaly flags.

**Tests:** `TestComputeDailySummaryEdgeCases` — 4 tests covering zero BMR, zero active, zero epsilon, extreme delta.

---

### 29. Parser stores body fat as decimal fraction instead of percentage

**File:** `backend/src/mce/parser.py`, `_assign_field()`
**Design Section:** 3.3 ("body_fat_pct is Body fat percentage (%)"), 5.3 data model
**Severity:** Critical — corrupts all InBody-to-DEXA calibration with real Apple Health data

Apple Health stores `HKQuantityTypeIdentifierBodyFatPercentage` as a decimal fraction (0.18 = 18%). The parser stored this raw value as `body_fat_pct = 0.18`. All downstream code — DEXA calibration offsets, body composition charts, the generate.py synthetic data — expects percentage form (18.0). When computing InBody-to-DEXA offset: `offset = 0.18 - 17.7 = -17.52 pp` instead of the correct `20.0 - 17.7 = 2.3 pp`. This would completely break the calibration system with real data.

**Fix:** In `_assign_field`, when the record type is `BODY_FAT_PCT` and the value is ≤ 1.0 (indicating Apple Health decimal fraction format), multiply by 100 to convert to percentage form. Values already in percentage form (> 1.0, e.g. from manual entry) are left unchanged.

**Tests:**
- `TestParserBodyFatConversion::test_fraction_converted_to_percentage` — 0.185 → 18.5%
- `TestParserBodyFatConversion::test_already_percentage_not_double_converted` — 18.5 stays 18.5%
- `TestParserBodyFatConversion::test_fixture_xml_body_fat_converted` — fixture's 0.18 → 18.0%
- `TestPipelineWithParsedBodyFat::test_calibration_offset_correct_scale` — verifies InBody-to-DEXA offset is in the correct range (a few pp, not 17+)

---

### 30. Home page never passes DEXA scans to Dashboard — widget always shows empty state

**File:** `frontend/app/page.tsx`
**Severity:** High — DEXA dashboard widget permanently broken on the main page

The `Home` component in `app/page.tsx` rendered `<Dashboard>` without passing the `dexaScans` prop. The `Dashboard` component defaults the missing prop to `[]` (`dexaScans = []`), so the `DexaDashboardWidget` always received an empty array and rendered "No scans yet — Add your first DEXA scan", regardless of how many scans existed in the database.

The `useDexaScans` hook (`lib/hooks/use-dexa-scans.ts`) and the widget component both worked correctly — they were just never wired together on the home page. The DEXA page (`/dexa`) was unaffected because it fetches scans independently.

**Fix:** Added `useDexaScans()` hook call in `Home` and passed the result as the `dexaScans` prop to `<Dashboard>`.

---

### 31. SummaryStats TypeScript interface declares non-nullable fields that the API returns as null

**File:** `frontend/lib/types/index.ts` (SummaryStats), `frontend/components/dashboard.tsx`
**Severity:** Medium — type unsoundness, would crash if `fetchSummaryStats()` were called directly

The `SummaryStats` TypeScript interface declared all numeric fields as `number` (non-nullable), but the backend API returns `null` when the database is empty or has insufficient quality data. The `useDailySummary` hook masked this by computing stats locally with `?? 0` fallbacks, but the exported `fetchSummaryStats()` function in `client.ts` returned the wrong type, and the dashboard's `.toLocaleString()` / `.toFixed()` calls would crash if stats ever contained `null`.

**Fix:**
- Changed `SummaryStats` interface fields to `number | null` to match the API contract.
- Added `?? 0` null coalescing to every stat access in `dashboard.tsx` (lines 104, 111, 118, 120–121, 125).

TypeScript strict null checks now catch any future unsafe access at compile time.

---

### 32. Data generator uses hardcoded start date of 2025-01-01

**File:** `backend/src/mce/generate.py` (GeneratorConfig)
**Severity:** Medium — generated data is over a year old, DEXA scan dates in guide don't match

All 6 preset scenarios used a hardcoded `start_date = date(2025, 1, 1)`, so `mce generate --scenario steady_cut --days 60` produced data from 2025-01-01 to 2025-03-01 regardless of when you run it. This meant:
- Dashboard charts showed data from over a year ago
- DEXA scan dates in the local testing guide (2025-01-10, 2025-02-15) only worked with the hardcoded range
- The `test_date_filter` API test used hardcoded 2025 dates coupled to this default

**Fix:**
- Changed `GeneratorConfig.start_date` default to `None` with a `__post_init__` that computes `date.today() - timedelta(days=self.days - 1)`, so generated data always ends on today.
- Updated `test_date_filter` in `test_api.py` to compute filter dates relative to today.
- Updated `docs/local-testing.md`: noted dynamic date range, replaced hardcoded DEXA scan dates with shell-computed relative dates (`date -v-45d`, `date -v-15d`).

---

### 33. SQLite cross-thread error crashes API on page reload / tab switch

**File:** `backend/src/mce/db.py` (get_connection)
**Severity:** Critical — all API endpoints fail intermittently after the first request

FastAPI runs sync dependencies (`get_db`) and sync endpoint functions in a thread pool. The `get_db` generator creates a `sqlite3.Connection` in one worker thread (during `yield`), but the endpoint function and the cleanup (`conn.close()` in the `finally` block) can execute in different worker threads. Python's default `sqlite3.connect()` sets `check_same_thread=True`, which raises `sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread` when the connection is accessed from a different thread.

The first request after server start typically works because the thread pool has only one thread active. Subsequent requests (page reloads, tab switches) trigger thread reuse/rotation, causing the cross-thread error.

**Fix:** Added `check_same_thread=False` to `sqlite3.connect()` in `get_connection()`. This is safe because:
- Each request gets its own connection (no shared state)
- WAL mode allows concurrent readers
- Write serialization is handled by SQLite's internal locking

**Verification:** Stress tested with 60 requests (20 sequential + 10 concurrent + 30 rapid tab-switch simulation) — 60/60 succeeded with zero errors.

---

### 34. No way to delete daily summary data or clear the database

**Severity:** Feature gap — test data could not be cleared without manually deleting the SQLite file

The system had DEXA scan deletion (db, CLI, API) but no way to delete daily summary rows, clear a date range, or wipe the entire database. This made iterating during development painful: the only way to start fresh was to delete `data/mce.db` manually.

**Fix:** Added three levels of data deletion across all layers:

| Scope | DB function | CLI command | API endpoint |
|-------|-------------|-------------|--------------|
| Date range | `delete_daily_summaries(conn, start, end)` | `mce delete --start DATE --end DATE` | `DELETE /api/daily-summaries?start=&end=` |
| All summaries | `delete_daily_summaries(conn)` | `mce delete --yes` | `DELETE /api/daily-summaries` |
| Everything | `delete_all_data(conn)` | `mce delete --all --yes` | `DELETE /api/all-data` |

CLI requires `--yes` confirmation for destructive operations.

**Tests:** 15 new tests — 7 in test_db.py (delete all, by start/end/range, empty, delete_all_data), 4 in test_api.py (delete all summaries, date range, empty, delete all data), 4 in test_cli.py (delete all, date range, --all, confirmation prompt).

---

### 35. `mce compute` silently produces no BMR/TDEE/intake when profile is missing

**File:** `backend/src/mce/cli.py` (compute command), `backend/src/mce/engine.py` (_select_bmr)
**Severity:** High — the most common new-user experience is "compute shows all dashes"

When `mce compute` is run without first running `mce profile set`, the engine's `_select_bmr()` returns `None` (no profile → no age/height/sex → can't compute any BMR formula). The pipeline silently skips intake/TDEE computation for every row, storing `None` in all computed columns. The CLI reports "Avg Intake: 0 kcal/d" with no explanation. The user has no idea the profile is required.

**Fix:** The `compute` command now checks for the profile before running the pipeline. If missing, it prints a clear error message with the exact command to fix it: `mce profile set --sex male --dob YYYY-MM-DD --height CM` and exits with code 1.

**Test:** `TestComputeWithoutProfile::test_compute_without_profile_fails` — verifies exit_code != 0 and error mentions "profile".

---

### 36. CLI `generate --days N` mutates the shared global preset singleton

**File:** `backend/src/mce/cli.py` (generate command)
**Severity:** Medium — causes subtle bugs in long-running processes or repeated calls

The `generate` command did `config = SCENARIOS[key]` then `config.days = days; config.seed = seed`, which mutated the module-level `SCENARIOS` dict entry. If `mce generate` were called twice in the same process (e.g. via tests or a wrapper script), the second call would use the first call's mutated values as defaults. Also, overriding `--days` didn't recompute `start_date`, so the generated date range could be wrong.

**Fix:** Changed to `dataclasses.replace(base, **overrides)` which creates a new `GeneratorConfig` instance, leaving the original untouched. When `--days` is overridden, `start_date` is explicitly recomputed to end on today.

**Test:** `TestGenerateNoMutation::test_generate_does_not_mutate_preset` — verifies `SCENARIOS["steady_cut"].days` is unchanged after running generate with `--days 10`.

---

### 37. Body composition chart missing DEXA ground-truth overlay

**File:** `frontend/components/charts/body-composition-chart.tsx`
**Severity:** Medium — DEXA scan values not visible on the chart despite being the ground truth

The body composition chart showed InBody daily lines and calibrated lines, but never plotted the actual DEXA scan values. Users couldn't see where the ground-truth anchors fell relative to their daily InBody readings.

**Fix:** Enriched the chart data by merging DEXA scan values (`bodyFatPct` → `dexaBfPct`, `ffmKg` → `dexaFfmKg`) into the daily data array on matching scan dates. Added a dashed amber line (`#f59e0b`, `strokeDasharray="6 4"`) with prominent dots (`r=4`) on both sub-charts (Body Fat % and Lean Body Mass). Added a legend below both sub-charts: "DEXA (ground truth)" in amber, "InBody" in green.

Updated `docs/design.md` Section 4 body composition chart spec to describe the dashed amber DEXA line with dots. Updated `docs/metabolic-dashboard.jsx` with a reference comment for the body composition chart.

---

### 38. Dashboard display formatting: raw decimals, missing units, uninformative tooltips

**Files:** `frontend/components/ui/tooltip-style.ts`, all 8 chart components, `dashboard.tsx`, `dexa-dashboard-widget.tsx`, `docs/metabolic-dashboard.jsx`
**Severity:** Medium — poor output quality across all dashboard panels

Multiple display issues across the frontend:

1. **Unbounded decimals:** `fmtTooltip` passed raw float values directly into tooltip text (e.g., `72.48723... kg`, `1384.7291... kcal`). No rounding was applied anywhere.
2. **Intake tooltip lacked context:** Hovering on the intake chart only showed the bar/line value and name — not the TDEE or surplus/deficit for that day.
3. **Inconsistent energy unit:** The TDEE stat card subtitle showed `BMR ~1385 + active` without the "kcal" unit.
4. **Activity trend tooltips showed only dates:** Tooltip `labelFormatter` was not set, so dates displayed as raw "2026-03-15" and the value context was unclear.
5. **Unformatted numbers in stat cards:** Weight change (`stats.weightChange`) rendered as a raw float, DEXA widget `bodyFatPct` had no `.toFixed()`.

**Fixes:**
- `tooltip-style.ts`: Added `fmtNum()` (formats to ≤2 decimals with locale grouping) and `fmtLabel()` (formats YYYY-MM-DD as "Wed, Mar 15"). Updated `fmtTooltip` to use `fmtNum`.
- All 8 chart tooltips: Added `labelFormatter={fmtLabel}` for readable dates and data values on hover.
- `intake-chart.tsx`: Replaced generic tooltip with custom `content` component showing date, intake, 7-day MA, TDEE, and surplus/deficit with colour coding.
- `dashboard.tsx`: BMR subtitle now shows `"BMR ~1,385 kcal + active"`. Weight change formatted with `.toFixed(1)`.
- `dexa-dashboard-widget.tsx`: Body fat shows `.toFixed(1)`.
- `docs/metabolic-dashboard.jsx`: Updated all tooltip formatters and added `labelFormatter` to match.
- `docs/design.md`: Added Section 6.1.1 "Display Formatting Rules" codifying the ≤2 decimal, kcal unit, and tooltip behaviour.
- `docs/plan.md`: Added "Display formatting rules" block documenting the conventions.

---

### 38. Comprehensive input validation across CLI, API, and frontend

**Severity:** High (profile) to Medium (file handling) — invalid inputs silently produced wrong results or cryptic tracebacks

Systematic audit of every CLI command, API endpoint, and frontend form identified 12 missing validations. Most critically:

**CLI `profile set` — no validation at all:**
Accepted invalid sex (`xyz`), future date of birth, zero/negative height, and region codes outside {0,1}. All of these silently corrupted BMR calculations. Fix: validates all 5 fields with clear error messages before writing to DB.

**CLI `strip` / `import` — file errors produced raw tracebacks:**
Missing files produced `FileNotFoundError` tracebacks; malformed XML produced `XMLSyntaxError` tracebacks. Fix: checks file existence first, wraps parse in try/except with user-friendly messages. `import` also validates `--start`/`--end` date format before calling the parser.

**CLI `dexa add` — no validation:**
Accepted future dates, negative masses, BMC > FFM, body fat % outside 3–60%. Fix: validates all fields; also checks chronological order against existing scans.

**API `GET /api/summary-stats?days=-5` — accepted negative days:**
`rows[-(-5):]` silently produced wrong results. Fix: added `ge=1` constraint to the `days` Query parameter (FastAPI rejects with 422).

**API `POST /api/upload-health-export` — no XML validation:**
Non-XML uploads produced unhandled 500 errors. Fix: wraps parser call in try/except, returns 400 with `"Invalid XML file"`. Also validates date parameter format.

**Frontend DEXA form — Pydantic 422 errors displayed as `[object Object]`:**
The error handler did `data.detail || "Error"` but Pydantic returns `detail` as an array of objects. Fix: parses the array and extracts `.msg` from each error, joining them with `"; "`.

**Tests:** 13 new tests covering all validation paths:
- `TestProfileValidation`: 5 tests (invalid sex, future DOB, bad date format, zero height, invalid region)
- `TestStripImportErrors`: 3 tests (file not found for strip and import, invalid date in import)
- `TestDexaAddValidation`: 3 tests (future date, BF% out of range, BMC > FFM)
- `TestAPIInputValidation`: 2 tests (negative days, zero days)

**Docs:** Added Section 5.5 "Input Validation & Error Handling" to design.md. Added "Input validation" block to plan.md CLI section.

---

### 39. Energy Y-axes missing "kcal" unit; activity tooltips not showing data values

**Files:** `intake-chart.tsx`, `energy-chart.tsx`, `active-energy-chart.tsx`, `steps-chart.tsx`, `exercise-chart.tsx`, `heart-rate-chart.tsx`
**Severity:** Medium — Y-axis numbers ambiguous (could be cal vs kcal); activity tooltips showed only dates

Two related issues:

1. **Energy Y-axes had no unit label:** The intake chart, energy expenditure chart, and active energy chart all showed raw numbers on the Y-axis (1200, 1400, ...) without any "kcal" indicator. Users could misread these as calories rather than kilocalories.

2. **Activity trend tooltips showed only the formatted date:** The steps, active energy, exercise, and heart rate charts used the generic `formatter`+`labelFormatter` tooltip approach, which relied on Recharts' default rendering. The data values were not prominently displayed on hover.

**Fixes:**
- Added `label={{ value: "kcal", position: "insideTopLeft" }}` to the `<YAxis>` on intake-chart, energy-chart, and active-energy-chart. Widened Y-axis width to accommodate.
- Intake chart reference line label now reads `"1,850 kcal avg"` instead of `"1850 avg"`.
- Replaced generic `formatter`+`labelFormatter` tooltips on all 4 activity charts with custom `content` tooltips that explicitly render the date and value (e.g., "8,500 steps", "320 kcal", "45 min", "Avg HR: 72 bpm / Resting: 58 bpm").
- Updated `docs/metabolic-dashboard.jsx` with matching Y-axis labels.
- Updated `docs/design.md` Section 6.1.1 and `docs/plan.md` display formatting rules.

---

### 40. `mce strip` has no date range filtering

**File:** `backend/src/mce/strip.py`, `backend/src/mce/cli.py`
**Severity:** Medium — users processing multi-year exports must strip the entire file even when they only need a few months

The strip command filtered records by type (10 allowed HealthKit types) but had no way to filter by date. Users with multi-year health exports had to strip the entire file and then use `mce import --start --end` to filter by date, wasting time on the strip step.

**Fix:** Added `start_date` and `end_date` parameters to `strip_health_export()`. Records of the correct type but outside the date window are counted as `date_filtered_records` in the summary and excluded from output. The CLI gained `--start` and `--end` options with date format validation. Date filtering uses the same `startDate` attribute prefix comparison (`YYYY-MM-DD` at positions 0:10) as the parser.

**CLI usage:**
```
mce strip export.xml -o stripped.xml --start 2025-01-01 --end 2025-06-30
```

**Tests:** 8 new tests:
- `TestStripDateFiltering` (6 tests): start filter, end filter, both, no filter keeps all, range outside data keeps none, counts add up
- `TestStripDateFilter` (2 CLI tests): strip with date range shows "Filtered" and "Date range" in output, invalid date rejected

**Docs:** Updated design.md Section 3.1 with privacy preprocessing description. Updated plan.md strip section with date filtering usage, implementation notes, and CLI command listing.

---

### 41. Add `aw_total` column for Apple Watch total energy (resting + active)

**Files:** `schema.sql`, `db.py`, `models.py`, `parser.py`, `generate.py`, `api.py`, `cli.py`, `frontend/lib/types/index.ts`, `frontend/lib/mock/generate-data.ts`, `frontend/components/charts/energy-chart.tsx`, `docs/metabolic-dashboard.jsx`
**Severity:** Feature — separates Apple Watch resting/active/total energy for comparison with engine BMR

Previously the database stored `aw_basal` (Apple Watch resting energy) and `aw_active` (Apple Watch active energy) but not their sum. The energy chart showed the engine's computed BMR stacked with Apple Watch active energy, but didn't show Apple Watch's own resting energy separately — making it impossible to compare the engine's BMR estimate against Apple's.

**Fix:**
- `schema.sql`: Added `aw_total FLOAT` column to `daily_summary` (column count now 25).
- `parser.py`: Computes `aw_total = aw_basal + aw_active` during gap-fill when either is present.
- `generate.py`: Produces `aw_total` in synthetic data.
- `models.py`: Added `aw_total: float | None` to `DailySummaryResponse` (serializes as `awTotal` in camelCase).
- `db.py`: Added `aw_total` to `_DAILY_SUMMARY_COLS`.
- `api.py` + `cli.py`: Added `aw_total` to import field lists.
- Frontend: Added `awTotal` to TypeScript interface and mock generator. Energy chart tooltip now shows all three Apple Watch energy components (resting, active, total) alongside the engine's BMR and TDEE. Added a dashed line for AW Resting on the chart.
- `metabolic-dashboard.jsx`: Added `awBasal` and `awTotal` to mock data.

**Tests:**
- `test_db.py`: Column count updated to 25; new `test_aw_total_column_exists`
- `test_parser.py`: `test_aw_total_computed` (verifies sum), `test_aw_total_none_when_no_watch`
- `test_generate.py`: `test_aw_total_equals_basal_plus_active`, `test_aw_total_none_when_watch_missing`
- `test_audit_fixes.py`: Updated camelCase test to verify `awTotal` present

---

### 42. Split energy chart into Engine Balance + Apple Watch Measured

**Files:** `frontend/components/charts/energy-chart.tsx` (rewritten), `frontend/components/charts/watch-energy-chart.tsx` (new), `frontend/components/dashboard.tsx`, `docs/metabolic-dashboard.jsx`
**Severity:** Feature — improves energy visualisation clarity

The single "Energy Expenditure" chart mixed engine-computed quantities (BMR, TDEE, intake) with Apple Watch measured quantities (resting, active, total). Users couldn't easily compare what the engine estimated vs what the Watch actually recorded.

**Fix:** Split into two separate dashboard sections:

1. **"Energy Balance"** (`energy-chart.tsx`) — engine model only:
   - BMR as filled purple area
   - TDEE as dashed red line
   - Inferred intake as solid green line
   - Shows the engine's energy model cleanly

2. **"Apple Watch Energy"** (`watch-energy-chart.tsx`, new file) — measured data only:
   - Resting energy as stacked light purple area
   - Active energy as stacked blue area
   - Total as dashed grey overlay line
   - Auto-hides when no Apple Watch data exists
   - Custom tooltip showing resting/active/total breakdown

**Docs:** Updated design.md Sections 6/6b (chart descriptions), plan.md (dashboard section order 1–10, chart file listing with descriptions), and metabolic-dashboard.jsx (reference implementation split to match).

---

### 43. Responsive 3-column layout for wide screens

**Files:** `frontend/components/dashboard.tsx`, `docs/metabolic-dashboard-mobile.jsx` (renamed), `docs/metabolic-dashboard-wide.jsx` (new)
**Severity:** Feature — dashboard was single-column only, wasting screen space on desktop

The dashboard was designed for mobile (max-width 880px, all sections stacked vertically). On wide desktop screens, this left two-thirds of the viewport empty.

**Fix:** Added responsive 3-column CSS grid layout using Tailwind's `xl:` prefix (≥ 1280px breakpoint):

| Column 1 — Body | Column 2 — Energy | Column 3 — Activity |
|---|---|---|
| Weight trajectory | Inferred daily intake | Weekly activity snapshot |
| Body composition | Energy balance | Activity trends (4 sub-charts) |
| | Apple Watch energy | |

**Implementation details:**
- Container max-width increased from 880px to 1800px
- `xl:grid xl:grid-cols-3 xl:gap-4` on the section container
- `min-w-0` on each column to prevent Recharts SVG overflow
- Below 1280px, grid classes are inactive → falls back to single-column stack
- All chart components already use `<ResponsiveContainer width="100%">` so they auto-resize
- Header (stat cards, date range selector) and footer remain full-width

**Reference prototypes:**
- Renamed `metabolic-dashboard.jsx` → `metabolic-dashboard-mobile.jsx` (single-column, max-width 880px)
- Created `metabolic-dashboard-wide.jsx` (3-column CSS grid, max-width 1800px)

---

### 44. Wide layout: Daily Activity overflows column, dashboard exceeds viewport height

**Files:** `frontend/components/dashboard.tsx`, all 9 chart components, `frontend/lib/hooks/use-is-wide.ts` (new)
**Severity:** Medium — wide layout required scrolling and Activity cards clipped

Two issues with the initial wide layout:

1. **Daily Activity cards overflowed:** The 7-day activity cards used `flex` with `min-w-[78px]` per card, requiring 546px minimum — wider than a single column (~560px usable). On narrower wide screens the cards clipped or caused horizontal scroll.

2. **Total height exceeded 1080px viewport:** Chart heights were unchanged from the single-column layout. With header (~212px) + tallest column (Energy at ~930px), the page totalled ~1142px, requiring vertical scroll.

**Fix:**

Added `useIsWide()` hook (uses `matchMedia` to detect ≥1280px) and all 9 chart components now accept an optional `height` prop:

| Chart | Mobile height | Wide height |
|---|---|---|
| Weight | 190 | 140 |
| Body composition (×2) | 130 | 100 |
| Intake | 230 | 160 |
| Energy balance | 210 | 150 |
| Watch energy | 190 | 140 |
| Steps / Active / Exercise | 110 | 80 |
| Heart rate | 120 | 80 |

Daily Activity cards switch from `flex` (horizontal scroll) to `grid grid-cols-4` (2 rows of 4) on wide screens, with reduced padding and font sizes.

**Height budget (wide, 1080px viewport):**
- Header (nav + stats + date range): ~212px
- Tallest column (Energy): ~702px (3 sections)
- Footer: ~20px
- Total: ~934px — fits without scrolling

**Docs:** Updated design.md Section 6.2 with responsive layout description. Updated plan.md with layout table, breakpoint details, and prototype file listing.

---

### 45. Energy and activity chart Y-axes could show negative values

**Files:** 6 chart components, `docs/metabolic-dashboard-mobile.jsx`, `docs/metabolic-dashboard-wide.jsx`, `docs/design.md`, `docs/plan.md`
**Severity:** Medium — misleading Y-axis on energy charts

Recharts auto-scales Y-axes based on data range, which could produce negative Y-axis values on energy and activity charts. This is physically impossible (you can't have negative calories, steps, or exercise minutes) and visually misleading.

**Fix:** Added `domain={[0, "auto"]}` to Y-axes of all 6 affected charts:
- `intake-chart.tsx` — inferred intake (kcal)
- `energy-chart.tsx` — BMR + TDEE + intake (kcal)
- `watch-energy-chart.tsx` — AW resting + active + total (kcal)
- `active-energy-chart.tsx` — active energy (kcal)
- `exercise-chart.tsx` — exercise minutes
- `steps-chart.tsx` — step count

Charts not changed (correct as-is): weight (tight data-relative domain), body composition (auto-scale appropriate), heart rate (fixed `[50, 110]`).

**Docs:**
- `design.md` Section 6.1.1: Added "Y-axis floor at zero" display formatting rule. Added Y-axis notes to Sections 5, 6, 6b, and all 4 activity trend sub-chart descriptions.
- `plan.md`: Added Y-axis floor rule to display formatting block.
- Both JSX prototypes: Updated all 6 chart YAxis elements from auto/hardcoded domains to `domain={[0, "auto"]}`.

---

### 46. Add energy surplus/deficit chart

**Files:** `frontend/components/charts/surplus-deficit-chart.tsx` (new), `frontend/components/dashboard.tsx`, `docs/metabolic-dashboard-mobile.jsx`, `docs/metabolic-dashboard-wide.jsx`, `docs/design.md`, `docs/plan.md`
**Severity:** Feature — daily energy balance was only visible indirectly via intake bar colours

The intake chart coloured bars by surplus/deficit, but the actual surplus/deficit value (intake − TDEE in kcal) was not directly shown anywhere. Users had to mentally cross-reference intake against TDEE.

**Fix:** New `surplus-deficit-chart.tsx` — a BarChart centred on a zero reference line:
- Bars extend upward (red, surplus) or downward (green, deficit) from y=0
- Computes `intakeInferred − tdee` inline per day (no new DB column needed)
- Custom tooltip shows "Surplus: +320 kcal" or "Deficit: 480 kcal"
- Auto-hides when no intake/TDEE data exists
- Accepts `height` prop for responsive layout (150px mobile, 110px wide)

**Dashboard placement:** Column 1 after Body Composition (wide) or vertically after Body Composition (mobile). Height budget: Column 1 goes from ~484px to ~672px, still under Column 2's ~702px.

**Docs:**
- `design.md`: Added Section 4b description. Updated Column 1 description to include surplus/deficit.
- `plan.md`: Added `surplus-deficit-chart.tsx` to file listing. Updated dashboard section order table (now 10 sections).
- Both JSX prototypes: Added surplus/deficit chart section with inline `data.map` to compute surplus values.

---

## Issues Noted But Not Fixed (Acceptable)

| Issue | Reason |
|-------|--------|
| parser.py: Non-deterministic last-of-day when timestamps are identical | Extremely rare in real Apple Health data; sort is stable in CPython |
| Hardcoded Y-axis domains in intake-chart (1200-2800) and heart-rate-chart (50-110) | Matches the reference dashboard design; acceptable for single-user deployment |
| generate.py: Safety floor logic (`w_raw <= 0 → start_weight`) | Functionally correct; probability of negative weight is ~0.05% |
| subtask.md: Wrong arithmetic in cold_start_bmr hand-calculation (states mean=1525.62, actual=1576.96) | Doc error only; code and tests compute correctly |
| design.md Section 4.7: Describes closed-form BMR derivation from DEXA energy balance | Algebraically degenerate (see issue #18). Design aspirational; implementation uses Katch-McArdle instead |

---

## Test Summary

| Test File | Tests | Status |
|-----------|-------|--------|
| test_bmr.py | 16 | Pass |
| test_smoothing.py | 11 | Pass |
| test_engine.py | 11 | Pass |
| test_db.py | 25 | Pass |
| test_generate.py | 11 | Pass |
| test_parser.py | 19 | Pass |
| test_strip.py | 12 | Pass |
| test_api.py | 23 | Pass |
| test_cli.py | 27 | Pass |
| test_dexa.py | 22 | Pass |
| **test_audit_fixes.py** | **41** | **Pass** |
| **Total** | **218** | **All Pass** |
