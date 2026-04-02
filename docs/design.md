# Metabolic Calibration Engine — Product Design & Implementation Plan

**Version:** 1.0  
**Date:** April 2026  
**Status:** Design Complete / Pre-Implementation  
**Authors:** [Team]

---

## 1. Executive Summary

The Metabolic Calibration Engine (MCE) is a personal health analytics system that reconstructs a user's daily caloric intake without requiring a food diary. It combines Apple Health data (weight measurements, Apple Watch energy and activity metrics) with periodic DEXA body composition scans to derive an empirically grounded estimate of resting metabolic rate and, by extension, daily food consumption.

The core insight is that food logging is unreliable — studies consistently show individuals under-report intake by 20–40%. Rather than attempting to fix logging, the MCE eliminates the need for it entirely by inverting the energy balance equation: given what the body burned (measured) and how weight changed (measured), the only unknown is what went in.

The system is designed for a single-user deployment, targeting a Chinese male subject. This demographic context is material to the design because standard Western BMR formulas (Harris-Benedict, Mifflin-St Jeor) systematically overestimate resting metabolism for Chinese populations by 8–16%, a finding confirmed by Mao et al. (2020) and corroborated by earlier work from Liu (1995) and Yang et al. (2010). The MCE addresses this through an empirical-first architecture that treats all formula-based estimates as provisional priors, progressively replacing them with individually calibrated values derived from the user's own physiological data.

---

## 2. Problem Statement

### 2.1 The Intake Estimation Problem

Accurate knowledge of daily caloric intake is foundational to weight management, athletic performance, and metabolic health monitoring. The prevailing approach — manual food logging via apps such as MyFitnessPal — suffers from three structural weaknesses:

- **Systematic under-reporting.** Users omit snacks, beverages, cooking oils, and condiments. Research suggests the average deficit is 20–40% of true intake.
- **Estimation error.** Portion sizes are difficult to judge visually. A "tablespoon" of peanut butter can range from 80 to 200 kcal depending on the person's interpretation.
- **Compliance decay.** Logging adherence drops sharply after the first 2–4 weeks for most users.

### 2.2 The BMR Estimation Problem

Basal metabolic rate (BMR) is the largest component of daily energy expenditure, typically accounting for 60–70% of total calories burned. Standard predictive equations were derived from Western (predominantly Caucasian) populations and are known to overestimate BMR in East Asian individuals.

Mao De Qian et al. (2020) measured BEE in 470 Chinese healthy adults using indirect calorimetry and found:

- Mean measured BEE for males: 5,954 kJ/d (~1,423 kcal/d)
- Mean measured BEE for females: 5,089 kJ/d (~1,216 kcal/d)
- All widely used predictive equations (Henry, Schofield, Harris-Benedict, Liu) overestimated BEE for this population
- Even the best-fit equation derived from the study data produced an RMSE of ~1,328 kJ/d (~317 kcal/d)

This overestimation is not a minor calibration issue. A 150 kcal/d BMR error, sustained over a 90-day period, produces a cumulative misestimate of 13,500 kcal — equivalent to approximately 1.7 kg of phantom fat loss that the model predicts but the scale never confirms.

### 2.3 The Solution

The MCE resolves both problems simultaneously by anchoring all calculations to directly measured physical quantities (scale weight, DEXA composition, accelerometer-based activity) rather than self-reported intake or population-averaged metabolic estimates.

---

## 3. Data Sources and Acquisition

### 3.1 Apple Health Export (Primary Continuous Data)

Apple Health data is extracted via the manual XML export pathway (Settings → Health → Export All Health Data). The export produces a `export.xml` file containing all historical records. The following HealthKit quantity types are consumed by the MCE:

| HealthKit Identifier | Description | Frequency | Source |
|---|---|---|---|
| `HKQuantityTypeIdentifierBodyMass` | Scale weight (kg) | Daily or ad-hoc | InBody scale or manual entry |
| `HKQuantityTypeIdentifierBodyFatPercentage` | Body fat percentage (%) | Daily or ad-hoc | InBody scale (bioimpedance) |
| `HKQuantityTypeIdentifierLeanBodyMass` | Lean body mass (kg) | Daily or ad-hoc | InBody scale (bioimpedance) |
| `HKQuantityTypeIdentifierBasalEnergyBurned` | Apple Watch resting energy (kcal) — stored as `aw_basal` | Daily aggregate | Apple Watch algorithm |
| `HKQuantityTypeIdentifierActiveEnergyBurned` | Apple Watch active energy (kcal) — stored as `aw_active` | Daily aggregate | Apple Watch accelerometer + HR |
| `HKQuantityTypeIdentifierStepCount` | Daily step count | Daily aggregate | Apple Watch / iPhone |
| `HKQuantityTypeIdentifierHeartRate` | Heart rate samples (bpm) | Continuous | Apple Watch optical HR sensor |
| `HKQuantityTypeIdentifierAppleExerciseTime` | Exercise minutes | Daily aggregate | Apple Watch activity detection |
| `HKQuantityTypeIdentifierAppleStandHour` | Stand hours | Daily aggregate | Apple Watch |
| `HKQuantityTypeIdentifierDistanceWalkingRunning` | Distance (km) | Daily aggregate | Apple Watch GPS + accelerometer |

**XML parsing strategy:** The export file can reach 1–5 GB for long-term users. Streaming parsing via `lxml.etree.iterparse` is required. Records are filtered by date range and type during the parse pass, aggregated to daily summaries, and stored in the local database. The raw XML is not retained after parsing.

**Privacy preprocessing:** Before parsing, the export is run through a privacy preprocessor (`mce strip`) that removes all record types not in the 10 required set, as well as clinical records, workouts, and activity summaries. Optional `--start`/`--end` date parameters filter records to a specific time window, reducing the output further for users who only need a subset of their health history. The stripped file is typically 90–95% smaller and can be safely inspected before import.

**Automation consideration:** For the initial implementation, manual export is acceptable. A future enhancement would be a lightweight iOS Shortcut or companion app that periodically queries `HKHealthStore` and pushes JSON to the backend. The Terra API is a third-party alternative that bridges HealthKit to a REST endpoint.

### 3.2 DEXA Scans (Quarterly Calibration Data)

Dual-energy X-ray absorptiometry (DEXA) scans are performed approximately every 90 days at a clinical facility. Each scan provides:

| Measurement | Unit | Typical Precision |
|---|---|---|
| Total body fat mass (FM) | kg | ±1–2% |
| Fat-free mass (FFM) | kg | ±1–2% |
| Bone mineral content (BMC) | kg | ±1% |
| Body fat percentage | % | ±1–1.5 pp |
| Regional composition (limbs, trunk) | kg | ±2–3% |

DEXA data is entered manually into the system after each scan. The system requires a minimum of two scans to produce a calibrated model (baseline + first follow-up).

**Required fields from the DEXA report:**

| Report Field | Where to Find It | What to Enter |
|---|---|---|
| Total Body Fat Mass | "Composition" or "Total Body" section, row labeled "Fat" or "Total Fat" | Total-body fat mass (kg) |
| Fat-Free Mass | Same section, row labeled "Lean" or "Lean + BMC". If the report separates lean tissue and BMC, add them. | Total lean mass including bone mineral (kg) |
| Bone Mineral Content | Same section, row labeled "BMC" | Total body BMC (kg) |
| Body Fat Percentage | Usually prominently displayed as "% Fat" or "Total Body Fat %" | Whole-body percentage (%) |

**Consistency check:** Fat Mass + Fat-Free Mass should equal the total body weight shown on the report. The system also cross-checks this sum against the user's latest smoothed scale weight and warns if the discrepancy exceeds 2 kg.

**Scan consistency recommendations:** Use the same facility and machine each time (different machines have systematic offsets). Scan in the morning, fasted, after voiding — this minimises gut contents and hydration variance. Wear consistent clothing. Note hydration state — heavy exercise or alcohol the day before can shift lean mass readings by 1–2 kg due to water.

### 3.3 InBody Scale (Daily Body Composition Data)

The system integrates body composition data from an InBody bioimpedance scale, which syncs to Apple Health via Bluetooth. This provides daily body fat percentage and lean body mass readings — far more frequent than DEXA but with substantially lower accuracy.

| Measurement | Unit | InBody Precision | DEXA Precision |
|---|---|---|---|
| Body fat percentage | % | ±3–5 pp | ±1–1.5 pp |
| Lean body mass | kg | ±1–2 kg | ±1–2% (~0.5–1.2 kg) |

**Known limitations of bioimpedance:**

- **Hydration sensitivity.** InBody measures body impedance, which is heavily influenced by total body water. Dehydration (morning, post-exercise, post-alcohol) artificially increases body fat % readings. Overhydration (post-meal, post-heavy water intake) decreases them.
- **Systematic bias.** InBody scales tend to overestimate lean mass and underestimate body fat relative to DEXA. The magnitude of this bias varies by individual and can drift over time.
- **Measurement conditions.** Results vary with time of day, meal timing, exercise recency, and even ambient temperature. Day-to-day variance of 1–3% body fat is normal even when true composition hasn't changed.

**Despite these limitations**, daily InBody readings are valuable because they provide directional signal between quarterly DEXA scans. When calibrated against DEXA ground truth (see Section 4.9), the corrected values can track body composition trends with useful accuracy and feed into daily metabolic calculations.

**Data handling:** InBody body fat % and lean mass are extracted from the Apple Health export as `HKQuantityTypeIdentifierBodyFatPercentage` and `HKQuantityTypeIdentifierLeanBodyMass`. Aggregation is last-of-day (same as weight). Both fields are nullable in the daily summary.

**Unit conversion:** Apple Health stores `BodyFatPercentage` as a decimal fraction (0.18 = 18%). The parser converts values ≤ 1.0 to percentage form by multiplying by 100, ensuring consistency with DEXA-entered body fat percentages and all downstream calibration calculations. Values already in percentage form (> 1.0) are stored as-is.

### 3.4 User Profile (Static Configuration)

The following are configured once at system initialisation and updated only if the underlying facts change:

- Sex (male)
- Date of birth (used for age calculation)
- Height (cm)
- Geographic/lifestyle region (for Mao formula: North/South China, Urban/Rural)

---

## 4. Mathematical Model

### 4.1 Weight Smoothing

Raw daily weight measurements are subject to significant noise from water retention, gut contents, glycogen fluctuations, and measurement timing. An exponential moving average (EMA) is applied to extract the underlying trend.

**Definition:**

```
W_smooth(t) = β × W_raw(t) + (1 − β) × W_smooth(t − 1)
```

where β = 0.1 (corresponding to an effective smoothing window of approximately 10 days).

**Missing data handling:** On days without a scale measurement, the smoothed weight carries forward unchanged: `W_smooth(t) = W_smooth(t − 1)`.

**Daily weight change:**

```
ΔW(t) = W_smooth(t) − W_smooth(t − 1)    [kg/day]
```

### 4.2 BMR Estimation — Formula Catalogue

The system evaluates five distinct BMR estimators. All outputs are in kcal/day. W = weight (kg), H = height (cm), A = age (years).

#### F₁ — Mifflin-St Jeor (1990)

The most widely recommended general-purpose equation per the American Dietetic Association.

```
F₁_male   = 10 × W + 6.25 × H − 5 × A + 5
F₁_female = 10 × W + 6.25 × H − 5 × A − 161
```

**Known limitation:** Derived from Western populations. Overestimates BMR in Chinese adults by approximately 10–15%.

#### F₂ — Liu (1995)

Derived from a cross-validation study of 223 Chinese adults in Taipei.

```
F₂ = 13.88 × W + 4.16 × H − 3.43 × A − 112.40 × Sex + 54.34
     (Sex: Male = 0, Female = 1)
```

**Known limitation:** Small sample size, limited to a single region (Taipei). Overestimates by approximately 5–9% for mainland Chinese populations.

#### F₃ — Mao De Qian et al. (2020)

Derived from 470 Chinese healthy adults across five provinces (Heilongjiang, Hebei, Beijing, Sichuan, Guangdong) using Cosmed K4b2 indirect calorimetry. Published in *Biomedical and Environmental Sciences*, 33(8):566–572.

```
F₃_male   = (2625.201 + 60.003 × W − 707.702 × Region_NS) / 4.184
F₃_female = (−7141.710 + 82.444 × H − 1437.918 × Region_UR) / 4.184
```

where Region_NS = 1 for Northern China, 0 for Southern China; Region_UR = 1 for Urban, 0 for Rural.

**Known limitations:**
- Low R² (0.117 for males, 0.203 for females), indicating substantial unexplained variance.
- Male equation omits height and age; female equation omits weight and age.
- The paper itself concludes that the derived equations are not sufficiently accurate for clinical use.
- Measured population mean for males was ~1,423 kcal/d, while even this best-fit equation still produces an RMSE of ~317 kcal/d.

#### F₄ — Katch-McArdle

Requires fat-free mass. Sex- and age-agnostic because lean mass subsumes both variables.

```
F₄ = 370 + 21.6 × FFM
```

where FFM is fat-free mass in kg. The source of FFM depends on data availability, in order of preference:

1. **Calibrated InBody FFM** (best): When daily InBody readings are available and have been calibrated against DEXA (see Section 4.9), the calibrated lean mass provides a daily FFM estimate that tracks actual body composition changes in real time. This is the preferred source because it captures intra-scan variation (e.g., glycogen depletion after hard training temporarily reduces lean mass → slightly lower BMR that day).

2. **Linear DEXA-to-DEXA interpolation** (fallback): On days without an InBody reading, or before calibration is available, FFM is interpolated linearly between DEXA scans:

```
FFM(t) = FFM(T₁) + [FFM(T₂) − FFM(T₁)] × (t − T₁) / (T₂ − T₁)
```

3. **Single DEXA value** (initial): After only one DEXA scan, FFM is held constant at the scan value, adjusted only by the weight change sensitivity (approximately 0.7 × ΔW for lean mass fraction during typical weight change).

**Available only after the first DEXA scan.** This estimator is expected to produce the lowest bias because it uses the single strongest predictor of resting metabolism (lean tissue mass) measured directly rather than inferred from demographics.

#### F₅ — Apple Watch Basal Energy

```
F₅ = AW_basal(t)
```

Apple's proprietary algorithm, likely a variant of a demographic regression augmented with resting heart rate data. The internal formula is not published. Included as a data point but treated with low trust because it is probably trained on Western-skewed population data and is not independent of the formula-based biases.

### 4.3 The Overestimation Problem and Population Deflation

For the target demographic (Chinese male), all five estimators carry a systematic upward bias. The measured BEE from Mao et al. (2020) for Chinese males was approximately 1,423 kcal/d, while formula predictions for a typical subject (30 years, 70 kg, 172 cm) range from 1,558 (Katch-McArdle) to 1,684 (Liu). This represents an overestimation of 2–18% depending on the formula.

The MCE addresses this by adopting an **empirical-first, formula-last** architecture:

- Formulas are used only during cold start (Weeks 1–4), and even then only with a population-level deflation prior applied.
- After sufficient weight data accumulates (Weeks 4+), an empirically derived BMR progressively replaces the formula estimates.
- After the first DEXA cycle (Week 12+), the BMR is anchored to thermodynamic first principles with no formula dependency.

**Deflation prior during cold start:**

```
δ_pop = measured_population_mean / predicted_population_mean
       ≈ 1423 / 1630
       ≈ 0.873
```

Applied as:

```
BMR_coldstart(t) = δ_pop × mean(F₁(t), F₂(t), F₃(t))
```

F₅ (Apple Watch basal) is excluded from this average because it is not independent — it likely shares the same population-level bias.

### 4.4 TDEE Composition

Total daily energy expenditure is the sum of three components:

```
TDEE(t) = BMR(t) + AW_active(t) + TEF(t)
```

where:

- **BMR(t)** is the resting metabolic rate from the current best estimator (formula during cold start, Katch-McArdle thereafter). This is distinct from the Apple Watch's own resting energy estimate (`aw_basal`), which is stored separately for comparison.
- **AW_active(t)** is the Apple Watch measured active energy — accelerometer and heart-rate derived, empirically grounded, and treated as high-trust data.
- **TEF(t)** is the thermic effect of food, approximately 10% of total intake. Since intake is the unknown being solved for, TEF creates a circular dependency that is resolved algebraically (see Section 4.6).

**Note:** The database also stores `aw_total` = `aw_basal` + `aw_active`, which is Apple Watch's own total energy estimate. This is a reference value — the engine uses its own computed BMR (not Apple's) combined with Apple's active energy for the TDEE calculation. The dashboard displays two separate energy charts: "Energy Balance" (engine BMR + TDEE + intake) and "Apple Watch Energy" (measured resting + active + total), so the user can compare the engine's model against Apple's measurements.

### 4.5 Energy Density of Weight Change (ε_effective)

The energy content of a kilogram of body mass change depends on its composition.

| Tissue | Energy Density |
|---|---|
| Adipose tissue (fat) | ~8,200 kcal/kg (pure lipid at 9,400 × 0.87 hydration factor) |
| Lean tissue (muscle, organ) | ~1,800 kcal/kg (protein content + associated water) |
| Bone mineral | ~0 kcal/kg (metabolically inert for energy balance) |

**Default (pre-DEXA):** ε_default = 7,700 kcal/kg (standard literature approximation assuming predominantly fat change).

**DEXA-calibrated:** After two scans at times T₁ and T₂:

```
ΔFM  = FM(T₂) − FM(T₁)
ΔFFM = FFM(T₂) − FFM(T₁)

E_stored = ΔFM × 8,200 + ΔFFM × 1,800    [kcal over the interval]

ε_effective = E_stored / (ΔFM + ΔFFM)      [kcal/kg]
```

The partition ratio, representing the fraction of weight change attributable to fat, is a derived diagnostic metric:

```
p = ΔFM / (ΔFM + ΔFFM)
```

Interpretive guidelines:
- p ≈ 1.0 during weight loss → nearly all fat loss (optimal for a cut)
- p ≈ 0.75 → typical moderate deficit with adequate protein
- p < 0.5 during weight loss → excessive muscle wasting (red flag)
- p < 0.5 during weight gain → gaining more muscle than fat (optimal for a bulk)

### 4.6 Inverse Intake Derivation (Core Equation)

Since food logging is assumed incomplete, intake is treated as the unknown and solved for rather than measured.

**Energy balance, first law of thermodynamics:**

```
Intake(t) = BMR(t) + AW_active(t) + TEF(t) + ΔW_smooth(t) × ε_effective
```

Substituting TEF(t) ≈ 0.10 × Intake(t):

```
Intake(t) = BMR(t) + AW_active(t) + 0.10 × Intake(t) + ΔW_smooth(t) × ε_effective
```

Solving for Intake(t):

```
Intake(t) = [BMR(t) + AW_active(t) + ΔW_smooth(t) × ε_effective] / 0.9
```

The division by 0.9 accounts for the thermic effect of food — the body must consume approximately 11% more gross calories than the net energy balance implies because digestion itself has an energy cost.

**This is the central equation of the MCE.** Every daily intake estimate flows from this formula. Its accuracy depends entirely on the quality of the three inputs: BMR, active energy, and the energy-weighted weight change.

### 4.7 DEXA-Anchored BMR — Implementation Note

> **Algebraic degeneracy:** The original design proposed deriving an empirical BMR from the energy balance equation summed over a DEXA interval. However, when the inverse intake equation `Intake = (BMR + AW_active + ΔW × ε) / 0.9` is substituted into `E_stored = Σ(Intake − TDEE)` and simplified, BMR cancels out on both sides. The resulting formula is algebraically degenerate and does not yield a usable BMR estimate. This was discovered during implementation and verified by test: a stable-weight scenario with known BMR=1423 produces the result −300 (see audit log, issue #18).

**Actual implementation:** In Phase C (DEXA-anchored), BMR is computed daily using the Katch-McArdle formula (F₄) with the best available FFM source:

1. **Calibrated InBody FFM** (preferred): When daily InBody readings have been calibrated against DEXA (Section 4.9), `calibrated_lean_mass(t)` is used. This provides daily granularity.
2. **Interpolated DEXA FFM** (fallback): On days without InBody data, FFM is linearly interpolated between the two most recent DEXA scans.

The DEXA scans still provide critical derived quantities:
- **ε_effective**: Composition-weighted energy density, used in the intake equation.
- **Partition ratio**: ΔFM / ΔTotal, a diagnostic metric for body composition change quality.
- **Calibration offsets**: For InBody-to-DEXA rolling blend (Section 4.9).

The `bmr_empirical` column remains in the `dexa_scans` schema for potential future use with external constraints (e.g., indirect calorimetry measurements), but is not populated by the current pipeline.

### 4.8 Confidence and Uncertainty Budget

The inferred daily intake carries compounded uncertainty from multiple sources:

| Source | Estimated Single-Day Error (1σ) |
|---|---|
| BMR formula uncertainty (cold start) | ±150 kcal |
| BMR empirical uncertainty (post-DEXA) | ±40 kcal |
| Apple Watch active energy | ±50–80 kcal |
| Weight smoothing residual (→ ΔW noise) | ±100–200 kcal |
| ε_effective uncertainty (pre-DEXA) | ±50 kcal |
| ε_effective uncertainty (post-DEXA) | ±20 kcal |

**Propagated 95% confidence intervals on the 14-day rolling average of inferred intake:**

| Phase | 95% CI | As % of Mean Intake |
|---|---|---|
| Cold Start (Weeks 1–4) | ±480 kcal | ±24% |
| Empirical (Weeks 5–12) | ±320 kcal | ±16% |
| DEXA-Anchored (Week 12+) | ±140 kcal | ±7% |

The narrowing confidence reflects the progressive elimination of modeled quantities in favour of measured ones.

### 4.9 InBody-to-DEXA Calibration (Rolling Blend)

InBody bioimpedance scales provide daily body fat percentage and lean mass readings, but these are systematically biased relative to DEXA. The bias is not constant — it varies with hydration state, measurement timing, glycogen levels, and body composition itself. A fixed correction factor would drift out of calibration within weeks. The MCE addresses this with a rolling blend model that adapts to InBody drift by interpolating correction offsets between consecutive DEXA ground-truth anchors.

#### 4.9.1 Offset Computation at Each DEXA Scan

On each DEXA scan date, the system matches the nearest InBody reading (within ±2 days of the scan date). If a match is found:

```
offset_bf(Tₖ)   = InBody_bf%(Tₖ) − DEXA_bf%(Tₖ)     [pp, positive = InBody overestimates]
offset_lean(Tₖ) = InBody_lean(Tₖ) − DEXA_ffm(Tₖ)    [kg, positive = InBody overestimates]
```

If no InBody reading exists within ±2 days of a DEXA scan, that scan cannot produce a calibration offset. The system warns the user to weigh on their InBody scale on or near DEXA scan day.

#### 4.9.2 Rolling Blend Between Scans

For a date t between two consecutive DEXA scans at T₁ and T₂, each with a computed offset:

```
w₂ = (t − T₁) / (T₂ − T₁)        [proximity weight toward T₂, range 0–1]
w₁ = 1 − w₂                        [proximity weight toward T₁]

blended_offset_bf(t)   = w₁ × offset_bf(T₁)   + w₂ × offset_bf(T₂)
blended_offset_lean(t) = w₁ × offset_lean(T₁) + w₂ × offset_lean(T₂)
```

This linear interpolation of the correction factor handles gradual InBody drift between calibration points. The offset smoothly transitions from the T₁ calibration to the T₂ calibration as t moves through the interval.

**Edge cases:**

- **Before first DEXA scan (no offsets):** InBody values are used uncalibrated. The system labels them as "uncalibrated" in the dashboard and does not feed them into engine calculations.
- **After first DEXA, before second (1 offset):** The single offset is applied as a constant correction. Accuracy degrades with time since scan as InBody drift is untracked.
- **After latest scan (extrapolation):** The most recent scan's offset is applied as a constant. The system does not extrapolate the inter-scan drift trend — that would assume drift is linear and unbounded, which is unreliable.
- **Missing InBody data on a given day:** No calibrated value for that day. The engine falls back to linear DEXA-to-DEXA interpolation for that day's FFM.

#### 4.9.3 Calibrated Daily Values

```
calibrated_bf%(t)       = InBody_bf%(t)   − blended_offset_bf(t)
calibrated_lean_mass(t) = InBody_lean(t)  − blended_offset_lean(t)
calibrated_fat_mass(t)  = W_smooth(t)     − calibrated_lean_mass(t)
```

#### 4.9.4 Integration into Daily Metabolic Calculations

The calibrated InBody values feed into three engine calculations, improving the accuracy of daily metabolic estimates between DEXA scans:

**1. Katch-McArdle BMR (F₄):** Uses `calibrated_lean_mass(t)` as daily FFM instead of linear DEXA-to-DEXA interpolation (see Section 4.2, F₄). This makes the BMR estimate responsive to actual daily body composition changes. For example, glycogen depletion after a hard training day temporarily reduces measured lean mass by 0.5–1 kg, which translates to a ~10–20 kcal/d BMR reduction — a small but physiologically real effect that linear interpolation would miss.

**2. Daily ε_effective refinement:** Instead of using a single inter-scan ε_effective for the entire DEXA interval, the engine can estimate a daily composition-weighted energy density from the calibrated fat/lean partition:

```
daily_ε(t) = [calibrated_fat_mass(t) × 8,200 + calibrated_lean_mass(t) × 1,800] / W_smooth(t)
```

Because InBody composition is less accurate than DEXA even after calibration, the daily estimate is blended with the DEXA inter-scan value using a trust weight:

```
ε_blend(t) = 0.7 × ε_dexa + 0.3 × daily_ε(t)
```

The 0.7/0.3 split reflects that DEXA composition is far more accurate than calibrated InBody, but the daily signal captures real intra-scan variation (e.g., during a period where the user transitions from cutting to bulking within a single DEXA cycle).

**3. Intake inference improvement:** Through the improved daily BMR and ε_effective estimates, the central intake equation inherits more granular inputs:

```
Intake(t) = [F₄(calibrated_lean(t)) + AW_active(t) + ΔW_smooth(t) × ε_blend(t)] / 0.9
```

This is the same equation as Section 4.6, but with daily-varying BMR and ε rather than interval-constant values.

#### 4.9.5 Calibration Confidence

Each calibrated daily value carries a confidence score (0.0–1.0) based on:

- **Proximity to nearest DEXA scan:** Confidence is highest on/near a scan date and decays linearly with distance. At the midpoint between two 90-day scans, confidence is approximately 0.5.
- **Offset stability:** If consecutive DEXA scans produce similar offsets (|Δoffset| < 1 pp for body fat, < 0.5 kg for lean mass), confidence is higher. Large offset changes indicate InBody drift and reduce confidence.
- **InBody measurement consistency:** If the InBody reading on a given day is an outlier relative to the surrounding ±3 day window (e.g., > 2 standard deviations), the calibrated value is flagged as low-confidence.

The engine uses this confidence to modulate the trust weight on calibrated values: on low-confidence days, the system shifts toward DEXA-interpolated values rather than relying on potentially noisy calibrated InBody data.

#### 4.9.6 Drift Monitoring

The system tracks calibration offsets across scans. If the offset changes significantly between consecutive scans (|Δoffset_bf| > 2 pp or |Δoffset_lean| > 1.5 kg), this is flagged as "InBody calibration drift" in the DEXA management interface. Common causes include:

- Change in measurement conditions (different time of day, different hydration routine)
- InBody scale hardware degradation or firmware update
- Significant body composition change that shifts InBody's bias curve (e.g., moving from 20% to 15% body fat may change InBody's systematic error)

The drift flag is informational — it does not block calculations but alerts the user that their InBody readings may be less reliable than usual and that maintaining consistent measurement conditions is important.

---

## 5. System Architecture

### 5.1 Calibration Phases

The system operates in three sequential phases, each representing an improvement in data quality and model confidence.

#### Phase A — Cold Start (Weeks 1–4)

**Available data:** Apple Watch metrics, weight measurements, user profile.  
**BMR source:** Deflated formula average (F₁, F₂, F₃ with δ_pop applied).  
**ε_effective:** Default 7,700 kcal/kg.  
**Intake confidence:** Low (±480 kcal on 14-day average).

The primary goal of this phase is data accumulation. The system requires approximately 14 days of consistent weight data before the EMA produces a reliable trend. During this phase, the dashboard displays intake estimates with wide confidence bands and a visual indicator that the model is still calibrating.

#### Phase B — Empirical Estimation (Weeks 5–12)

**Available data:** All Phase A data plus 4+ weeks of weight trajectory.  
**BMR source:** Average of available formula estimates (F₁, F₂, F₃) without the cold-start deflation factor. If Apple Watch basal energy (F₅) is available, it is included in the average.  
**ε_effective:** Default 7,700 kcal/kg.  
**Intake confidence:** Moderate (±320 kcal on 14-day average).

The transition from Phase A removes the population-level deflation prior (δ_pop), relying on the formula average as sufficient data has accumulated to validate against the weight trajectory.

#### Phase C — DEXA-Anchored (Week 12+)

**Available data:** All Phase B data plus at least two DEXA scans.  
**BMR source:** Katch-McArdle (F₄) using calibrated InBody FFM when available, falling back to linearly interpolated DEXA FFM (see Section 4.7).  
**ε_effective:** Composition-weighted DEXA-derived value, blended 70/30 with daily calibrated-composition estimate when available (see Section 4.9.4).  
**Intake confidence:** High (±140 kcal on 14-day average).

This is the steady-state operating mode. Each subsequent DEXA scan (quarterly) triggers a recalibration cycle that updates ε_effective, the partition ratio, and InBody calibration offsets. Between scans, daily BMR tracks body composition changes via the calibrated InBody readings.

### 5.2 Data Flow

```
Apple Health XML  ──→  Parser  ──→  Daily Summary Table
(weight, InBody                     (raw weight, raw InBody BF%/lean,
 BF%, lean mass,                     activity, energy metrics)
 activity, energy)                        │
                                          │
DEXA Scan Entry  ──→  Manual Input  ──→  DEXA Table
                                          │
User Profile     ──→  Config File   ──→  Profile Table
                                          │
                                     ┌────┴─────┐
                                     │ Compute  │
                                     │ Engine   │
                                     └────┬─────┘
                                          │
                    ┌─────────┬───────────┼───────────┬──────────┐
                    │         │           │           │          │
               Weight EMA  InBody-DEXA  BMR       Intake    Daily ε
                            Calibration Estimation Inference  Blend
                    │         │           │           │          │
                    └─────────┴───────────┼───────────┴──────────┘
                                          │
                                     Dashboard DB
                                          │
                                     Web Frontend
```

### 5.3 Data Model

**daily_summary** (primary computation table)

| Column | Type | Description |
|---|---|---|
| date | DATE PK | Calendar date |
| w_raw | FLOAT | Raw scale weight (kg), nullable for missing days |
| w_smooth | FLOAT | EMA smoothed weight |
| delta_w | FLOAT | Daily smoothed weight change (kg) |
| body_fat_pct | FLOAT | Raw InBody body fat percentage (%), nullable |
| lean_body_mass | FLOAT | Raw InBody lean body mass (kg), nullable |
| calibrated_bf_pct | FLOAT | DEXA-calibrated body fat % (Section 4.9), nullable |
| calibrated_lean_mass | FLOAT | DEXA-calibrated lean mass (kg), nullable |
| calibration_confidence | FLOAT | Calibration confidence score (0.0–1.0), nullable |
| aw_basal | FLOAT | Apple Watch resting (basal) energy (kcal) — Apple's proprietary BMR estimate |
| aw_active | FLOAT | Apple Watch active energy (kcal) — movement-derived, accelerometer + HR |
| aw_total | FLOAT | Apple Watch total energy (kcal) — computed as aw_basal + aw_active |
| steps | INT | Daily step count |
| exercise_min | INT | Apple Watch exercise minutes |
| stand_hours | INT | Apple Watch stand hours |
| avg_hr | FLOAT | Average heart rate (bpm) |
| resting_hr | FLOAT | Resting heart rate (bpm) |
| distance_km | FLOAT | Walking/running distance |
| bmr_estimate | FLOAT | Current best BMR estimate (kcal) |
| tdee | FLOAT | Total daily energy expenditure (kcal) |
| intake_inferred | FLOAT | Inverse-derived daily intake (kcal) |
| intake_ma_7d | FLOAT | 7-day moving average of intake |
| calibration_phase | ENUM | 'cold_start', 'empirical', 'dexa_anchored' |
| data_quality_score | FLOAT | Data completeness score (0.0–1.0) |
| data_quality_flags | TEXT | Comma-separated quality flags |

**dexa_scans**

| Column | Type | Description |
|---|---|---|
| scan_date | DATE PK | Date of scan |
| fat_mass_kg | FLOAT | Total body fat mass |
| ffm_kg | FLOAT | Fat-free mass (lean + BMC) |
| bmc_kg | FLOAT | Bone mineral content |
| body_fat_pct | FLOAT | Body fat percentage |
| notes | TEXT | Optional: facility, fasting state, time of day |
| interval_days | INT | Days since previous scan, null for first scan |
| epsilon_effective | FLOAT | Derived energy density (kcal/kg), null for first scan |
| bmr_empirical | FLOAT | DEXA-derived BMR (kcal/d), null for first scan |
| partition_ratio | FLOAT | ΔFM / ΔTotal, null for first scan |
| inbody_bf_pct_on_scan | FLOAT | Matched InBody body fat % near scan date, nullable |
| inbody_lean_on_scan | FLOAT | Matched InBody lean mass near scan date, nullable |
| bf_pct_offset | FLOAT | InBody − DEXA offset for body fat %, nullable |
| lean_mass_offset | FLOAT | InBody − DEXA offset for lean mass (kg), nullable |
| inbody_match_date | DATE | Date of matched InBody reading, nullable |
| inbody_match_gap_days | INT | Days between DEXA and InBody match, nullable |

**user_profile**

| Column | Type | Description |
|---|---|---|
| sex | ENUM | 'male' or 'female' |
| date_of_birth | DATE | For age calculation |
| height_cm | FLOAT | Static height |
| region_ns | INT | 0 = South, 1 = North (for Mao formula) |
| region_ur | INT | 0 = Rural, 1 = Urban (for Mao formula) |

### 5.4 Technology Stack

| Component | Choice | Rationale |
|---|---|---|
| Database | SQLite | Single-user, local-first, zero deployment overhead |
| Backend / compute | Python 3.11+ (uv) | NumPy/Pandas for data processing, lxml for XML parsing |
| Web framework | FastAPI (backend) + Next.js App Router (frontend) | FastAPI for API + computation; Next.js for the polished dashboard |
| Styling | Tailwind CSS | Utility-first, dark theme support, maps cleanly to the design system |
| Charting | Recharts | Interactive, responsive, dark-theme compatible, React-native |
| Hosting | Local or single-instance cloud VM | No multi-tenancy requirements |

**API serialization convention:** All FastAPI response models serialize JSON field names in **camelCase** (e.g., `wRaw`, `intakeInferred`, `scanDate`, `avgIntake`) to match the frontend TypeScript interfaces. Request bodies accept both camelCase and snake_case. Pydantic v2 `alias_generator` handles the conversion; Python code uses snake_case internally.

**Data robustness:** The XML parser rejects `NaN` and `inf` values (`math.isfinite()` guard). The EMA smoothing function treats NaN/inf as missing data (carry-forward) to prevent poison-value propagation through all downstream calculations.

**Data management:** The system supports deletion at three levels: individual daily summaries by date range (`DELETE /api/daily-summaries?start=&end=`), all daily summaries, or a complete database wipe of all tables (`DELETE /api/all-data`). The CLI provides `mce delete` with `--start`/`--end` date filtering and `--all` for full reset, with confirmation prompts for destructive operations.

### 5.5 Input Validation & Error Handling

All user-facing entry points (CLI, API, frontend forms) validate inputs before processing. The philosophy is: reject bad data early with a clear message, rather than silently producing wrong results downstream.

**CLI validation:**
- `mce profile set`: Validates sex ∈ {male, female}, date of birth is valid ISO format and in the past, height is 0–300 cm, region codes are 0 or 1.
- `mce dexa add`: Validates scan date is valid ISO and not in the future, all masses are positive, BMC < FFM, body fat % is 3–60%, scan date is after the latest existing scan.
- `mce compute`: Requires a user profile to be set; exits with the exact command needed to fix it.
- `mce strip` / `mce import`: Validates input file exists; catches XML parse errors with user-friendly messages. `mce import` also validates `--start`/`--end` date format.

**API validation:**
- Pydantic models enforce field-level constraints (positive masses, body fat range 3–60%, scan date not in future, BMC < FFM).
- `GET /api/summary-stats?days=N`: Enforces `days ≥ 1`.
- `POST /api/upload-health-export`: Validates date parameter format; returns 400 for invalid XML.
- `POST /api/dexa-scans`: Enforces chronological scan order (422 if date precedes latest scan).

**Frontend validation:**
- DEXA form validates all numeric fields before submission (`isNaN` check).
- Pydantic 422 validation errors are parsed and displayed as readable messages (extracts `msg` from each error object).
- Backend unavailability triggers a fallback to mock data with a visible warning banner.

---

## 6. Dashboard Design

### 6.1 Design Principles

The dashboard follows an empirical-first visual language: every panel prioritises measured data over modeled estimates, and wherever a model is used, the confidence level is visually communicated.

- **Dark theme.** Reduces eye strain for daily check-ins; provides high contrast for data visualisation.
- **Monospace numerics.** All quantitative displays use a monospace typeface (DM Mono) for alignment and a technical-instrument aesthetic.
- **Semantic colour mapping.** Green (#a3e635) for calibrated / favourable values. Blue (#60a5fa) for sensor-measured data. Purple (#c084fc) for derived or computed quantities. Red (#f85050 / #f87171) for alerts, surplus, or exercise intensity. Amber for provisional estimates (cold-start phase only).
- **Progressive disclosure.** The default view shows outcomes (intake, weight, activity). Underlying mechanics (formula comparisons, DEXA derivations, calibration coefficients) are accessible through dedicated administration views but not displayed on the primary dashboard.

### 6.1.1 Display Formatting Rules

All numeric values shown to the user follow these rules:

- **Decimal precision:** At most 2 decimal places. Integer values (steps, calories, exercise minutes) display without decimals. Weights show 1–2 decimals. Percentages show 1 decimal.
- **Energy unit:** Always "kcal" — never "cal" or bare numbers. Applies to stat cards, chart tooltips, subtitles, and labels. All energy-related Y-axes (intake, energy expenditure, active energy) include a "kcal" label at the top-left via `<YAxis label={{ value: "kcal", position: "insideTopLeft" }}>`.
- **Y-axis floor at zero:** All energy and activity charts (intake, energy balance, Apple Watch energy, active energy, exercise, steps) use `domain={[0, "auto"]}` to prevent the Y-axis from showing negative values. Energy expenditure and step counts are physically non-negative; allowing negative axis values is misleading. Exceptions: weight chart uses a tight data-relative domain, and heart rate chart uses a fixed `[50, 110]` domain.
- **Tooltip date formatting:** All chart tooltips format the date label as a readable string (e.g., "Wed, Mar 15") via `labelFormatter`, rather than displaying the raw ISO date "2026-03-15".
- **Intake chart tooltip:** Custom content showing date, daily intake (kcal), 7-day moving average (kcal), TDEE (kcal), and surplus/deficit with colour coding.
- **Activity trend tooltips:** Custom `content` tooltips showing the formatted date and that day's data value prominently (e.g., "8,500 steps", "320 kcal", "45 min", "Avg HR: 72 bpm / Resting: 58 bpm").

### 6.2 Layout — Responsive Single-Page Scroll

The dashboard is a single continuous scroll with no tabs. It has two layout modes:

**Narrow (< 1280px — mobile, tablet):** All sections stacked vertically in a single column, max-width 880px. This is the default layout for phones and smaller screens.

**Wide (≥ 1280px — desktop, large tablet):** Three-column CSS grid layout, max-width 1800px. The summary stat cards and date range selector span the full width above the columns. The three columns are:
- **Column 1 — Body:** Weight trajectory + body composition + energy surplus/deficit
- **Column 2 — Energy:** Inferred intake + energy balance + Apple Watch energy
- **Column 3 — Activity:** Weekly activity snapshot + activity trends (steps, active energy, exercise, heart rate)

The breakpoint uses Tailwind's `xl:` prefix (detected via `useIsWide()` hook with `matchMedia`). Below 1280px, the grid classes are inactive and the layout falls back to the single-column stack. All chart components accept an optional `height` prop — the dashboard passes reduced heights on wide screens so the tallest column (~700px) plus header (~212px) fits within a 1080px viewport without scrolling. The `min-w-0` utility on each column prevents Recharts SVG overflow. The weekly activity snapshot switches from a horizontal scroll row to a 4×2 grid on wide screens.

#### Section 1: Summary Statistics

Four stat cards spanning the full width:

- **Avg Daily Intake** (14-day rolling, kcal/d) — green accent
- **Avg TDEE** (14-day rolling, kcal/d) — blue accent, with BMR component noted
- **Current Weight** (smoothed, kg) — colour indicates direction of trend
- **Avg Steps** (14-day rolling, steps/day) — purple accent

#### Section 2: Date Range Selector

Horizontal button group: 2W / 1M / 2M / ALL. Controls the date window for all charts below simultaneously. Default: 1M (30 days).

#### Section 3: Weight Trajectory

- **Chart type:** ComposedChart (Recharts)
- **Elements:** Raw weight as scatter dots (low opacity), EMA-smoothed weight as a solid green line.
- **Y-axis:** Tight domain (dataMin − 0.4 to dataMax + 0.4 kg) to make trends visible.
- **Purpose:** Lets the user see that daily fluctuations are noise and the smoothed line is signal.

#### Section 4: Body Composition

Two stacked sub-charts showing body fat % and lean mass trends over time. This section merges three data layers:

**Sub-chart 1: Body Fat %**
- **Chart type:** ComposedChart
- **Raw InBody line:** Daily body fat % from InBody scale, plotted as a thin dashed line with low opacity. This is the uncorrected bioimpedance signal.
- **Calibrated line:** DEXA-calibrated body fat % (Section 4.9), plotted as a solid green line. This is the primary trend. Only appears after the first DEXA scan with a matched InBody reading.
- **DEXA anchor points:** DEXA body fat % values plotted as prominent amber dots (`#f59e0b`) connected by a dashed amber line (`strokeDasharray="6 4"`). These are the ground-truth reference. The dashed line visually distinguishes DEXA measurements from the continuous InBody/calibrated lines, and the dots mark exact scan dates.
- **Confidence band:** Subtle fill around the calibrated line, wider when calibration confidence is low (far from DEXA scan or high offset drift).

**Sub-chart 2: Lean Body Mass (kg)**
- Same three-layer pattern: raw InBody (dashed, faint), calibrated lean mass (solid, purple `#c084fc`), DEXA FFM as dashed amber line with dots.
- Shows whether the user is gaining/losing muscle vs. fat during weight change.

**Legend:** When DEXA scans exist, a legend below both sub-charts shows "DEXA (ground truth)" in amber and "InBody" in green.

**Data availability states:** If no InBody data exists, only DEXA dots are shown (connected by dashed interpolation lines). If no DEXA exists, only uncalibrated InBody lines are shown with a note: "Add a DEXA scan to calibrate." If neither exists, the section is hidden.

#### Section 4b: Energy Surplus / Deficit

- **Chart type:** BarChart centred on a zero reference line
- **Bar:** Each day's energy surplus or deficit (`intakeInferred − TDEE`). Bars extend upward (surplus / red) or downward (deficit / green) from the zero line.
- **Colour coding:** Green bars = caloric deficit (burned more than eaten, favourable for a cut). Red bars = caloric surplus (ate more than burned).
- **Reference line:** Horizontal line at y=0, separating surplus from deficit.
- **Y-axis:** Symmetric around 0 (auto-scaled). Unlike other energy charts, this axis intentionally crosses zero.
- **Tooltip:** Shows the date and the surplus/deficit value with sign and colour coding.
- **Visibility:** Hidden when no intake/TDEE data exists (all null).
- **Purpose:** Gives an instant visual read of daily energy balance — how many days were deficit vs. surplus, and by how much. Complements the intake chart (which shows absolute values) with the relative difference.
- **Layout:** Placed after Body Composition in Column 1 (wide) or after Body Composition in the vertical stack (mobile).

#### Section 5: Inferred Daily Intake

- **Chart type:** ComposedChart with Bar + Line overlay
- **Bar:** Each day's inferred intake as a vertical bar. Bar colour is semantic: green for deficit days (intake < TDEE), muted red for surplus days (intake > TDEE).
- **Line:** 7-day trailing moving average of intake, plotted as a solid green line over the bars. This smooths out daily noise and reveals the true consumption trend.
- **Reference line:** 14-day overall average as a faint dashed horizontal line.
- **Legend:** Deficit day, surplus day, and 7-day MA are labelled below the chart.
- **Bar width:** Adaptive to selected date range (wider bars for 2W, narrower for ALL).
- **Y-axis:** Floor at 0 (`domain={[0, "auto"]}`). Inferred intake is physically non-negative.
- **Purpose:** The bars show individual daily estimates; the MA line shows the trend. The colour coding gives instant visual feedback on energy balance without requiring the user to cross-reference with the TDEE chart.

The 7-day moving average is computed as:

```
Intake_MA(t) = (1/min(7, t)) × Σ Intake_inferred(t−k)  for k = 0 to min(6, t−1)
```

#### Section 6: Energy Balance

- **Chart type:** ComposedChart
- **Elements:** BMR as a filled area (purple gradient), TDEE as a dashed line (red), inferred intake as a solid line (green).
- **Y-axis:** Floor at 0 (`domain={[0, "auto"]}`).
- **Purpose:** Visualises the engine's computed energy model — how BMR, TDEE, and intake relate. On deficit days intake falls below TDEE; on surplus days it rises above.
- **Legend:** BMR, TDEE (BMR + active), Inferred Intake.

#### Section 6b: Apple Watch Measured Energy

- **Chart type:** Stacked AreaChart
- **Layers:** Resting energy (light purple gradient fill) stacked with active energy (blue gradient fill). Total energy shown as a dashed overlay line (grey).
- **Purpose:** Shows what the Apple Watch actually measured, independent of the engine's model. Lets the user compare Apple's resting energy estimate against the engine's BMR to understand calibration value. On rest days the active layer is thin; on training days it expands visibly.
- **Y-axis:** Floor at 0 (`domain={[0, "auto"]}`).
- **Visibility:** Hidden if no Apple Watch data exists (all `awBasal`/`awActive` are null).
- **Legend:** Resting (basal), Active, Total.

#### Section 7: Weekly Activity Snapshot

A horizontal row of 7 cards (one per day, most recent week), each containing:

- **Activity rings** (SVG): Three concentric rings mimicking the Apple Watch design. Outer ring (red) = exercise minutes vs. 60-minute goal. Middle ring (green) = steps vs. 12,000-step goal. Inner ring (blue) = stand hours vs. 12-hour goal. Fill is proportional to goal completion.
- **Numeric labels** below each ring: exercise minutes, step count (in thousands), stand hours.
- The current day is visually highlighted with a subtle border.

**Purpose:** Provides an at-a-glance view of recent activity patterns, bridging the gap between the numerical trend charts and the qualitative "was I active this week?" question.

#### Section 8: Activity Trends

Four sub-charts, each covering the full selected date range:

**Steps** — Bar chart with colour intensity mapped to achievement thresholds (≥10k = full green, ≥6k = mid green, <6k = faint green). Dashed reference line at 10,000 steps. Y-axis floor at 0. Rolling average displayed in the header.

**Active Energy** — Bar chart with colour intensity mapped to thresholds (≥500 kcal = full blue, ≥300 = mid, <300 = faint). Y-axis floor at 0. Rolling average in header.

**Exercise Minutes** — Bar chart with colour intensity (≥45 min = full red, ≥20 = mid, <20 = faint). Dashed reference line at 30 minutes. Y-axis floor at 0. Rolling average in header.

**Heart Rate** — ComposedChart. Average daily HR as a solid red line with subtle area fill. Resting HR as a dashed red line. Y-axis domain 50–110 bpm (fixed). Rolling resting HR average in header.

---

## 7. Implementation Plan

### 7.1 Phase 1 — Data Pipeline & Core Engine (Weeks 1–3)

**Objective:** Parse Apple Health XML, build the daily summary table, and implement the core computation engine.

**Deliverables:**

1. **XML parser module** — Streaming parser that extracts the required HealthKit record types, aggregates to daily summaries, and writes to SQLite. Handles multi-year exports efficiently.
2. **Weight smoothing module** — EMA implementation with configurable β, missing-data carry-forward, and delta computation.
3. **BMR formula library** — All five estimators (F₁–F₅) implemented as pure functions. Unit tests against known reference values (e.g., 30-year-old, 70 kg, 172 cm male → expected output for each formula).
4. **Cold-start BMR computation** — Population-deflated formula average with configurable δ_pop.
5. **Inverse intake computation** — The core equation: `Intake = [BMR + AW_active + ΔW × ε] / 0.9`.
6. **Moving average module** — 7-day trailing average for intake and configurable-window averages for other metrics.

**Testing:** Synthetic data generation (90 days of plausible weight, activity, and energy data) to validate the pipeline end-to-end before real data is available.

### 7.2 Phase 2 — DEXA Integration & Calibration (Weeks 4–5)

**Objective:** Implement the DEXA-anchored calibration loop.

**Deliverables:**

1. **DEXA data entry interface** — Simple form for entering scan results (FM, FFM, BMC, date).
2. **ε_effective derivation** — Composition-weighted energy density computation from two consecutive scans.
3. **Empirical BMR solver** — Algebraic derivation of BMR from DEXA energy balance, cumulative active energy, and weight trajectory. Includes inter-scan BMR interpolation (10 kcal/kg weight sensitivity).
4. **Retroactive recomputation** — After each DEXA scan, recompute all daily intake values for the preceding interval with the newly calibrated parameters. Store both original and corrected values for audit.
5. **Partition ratio computation and diagnostics.**

### 7.3 Phase 3 — Dashboard (Weeks 6–8)

**Objective:** Build the interactive web dashboard.

**Deliverables:**

1. **React application scaffold** — Dark theme, responsive layout, DM Mono typography.
2. **Summary stat cards** with real-time data binding.
3. **Weight trajectory chart** (scatter + EMA line).
4. **Inferred intake chart** (daily bars + 7-day MA line + surplus/deficit colouring).
5. **Energy expenditure stacked area chart.**
6. **Weekly activity ring summary.**
7. **Activity trend sub-charts** (steps, active energy, exercise minutes, heart rate).
8. **Date range selector** controlling all charts.

### 7.4 Phase 4 — Validation & Refinement (Weeks 9–10)

**Objective:** Validate the system against real data from the target user's first 90-day cycle.

**Deliverables:**

1. **Comparison report:** Formula-predicted BMR vs. DEXA-derived empirical BMR. Quantified bias for each formula.
2. **Intake plausibility audit:** Distribution of daily inferred intakes checked against known lifestyle patterns (e.g., higher intake on social occasions, lower on fasting days if applicable).
3. **Sensitivity analysis:** How much do the outputs change with ±1 kg DEXA measurement error? With ±20% Apple Watch active energy error?
4. **Parameter tuning:** Adjust EMA β, moving average window, and ε_default if validation suggests improvements.

### 7.5 Phase 5 — Automation & Polish (Weeks 11–12)

**Objective:** Reduce manual steps and improve the user experience.

**Deliverables:**

1. **Automated Apple Health import** — iOS Shortcut or lightweight companion app that exports and uploads health data on a weekly schedule.
2. **Anomaly detection** — Flag days where inferred intake is physiologically implausible (<800 or >4,500 kcal) and trace the issue to its source (missing weight data, Watch not worn, unusual activity spike).
3. **DEXA reminder** — Notification at ~85 days post-last-scan prompting the user to schedule the next scan.
4. **Export functionality** — CSV export of the full daily summary table for external analysis.

---

## 8. Risks and Mitigations

| Risk | Severity | Mitigation |
|---|---|---|
| Apple Watch not worn consistently → missing active energy data | High | Detect low-wear days (active energy < 50 kcal) and flag them. Exclude from rolling averages. Prompt user to wear the watch. |
| Scale measurements too infrequent (< 3x/week) | Medium | System requires minimum 3 measurements per week for reliable EMA. Display a data quality warning if threshold not met. |
| DEXA measurement error on small body composition changes | Medium | If total weight change over a DEXA cycle is < 1 kg, the signal-to-noise ratio for ε_effective is poor. In this case, apply a Bayesian blend: ε_effective = weighted average of DEXA-derived value and prior (7,700), with weight proportional to the magnitude of change. |
| Apple changes HealthKit export format | Low | The XML schema has been stable for years. Parser should be version-aware and fail gracefully with clear error messages on unexpected structures. |
| User discontinues DEXA scans | Medium | The system remains functional on Phase B (empirical) parameters indefinitely. Accuracy degrades gradually as body composition changes unmeasured. Dashboard notes days since last DEXA and recommends rescanning. |

---

## 9. Future Enhancements

The following features are out of scope for the initial implementation but are architecturally accommodated.

- **Partial food log integration.** If the user logs some meals (even sporadically), the logged intake can be compared against the inferred intake to compute a "tracking ratio" that quantifies logging completeness over time.
- **Macronutrient inference.** Combining the thermic effect of food (which varies by macronutrient: protein ~25%, carbohydrate ~8%, fat ~3%) with the observed TEF residual from the model could provide a rough estimate of dietary macro composition.
- **Heart rate–BMR correlation.** Resting heart rate trends may predict BMR changes before DEXA confirms them. A future model could use RHR as an early indicator of metabolic adaptation (e.g., from prolonged dieting).
- **Multi-user support.** The data model and computation engine are user-agnostic. Multi-user support requires authentication, per-user database partitioning, and profile management.
- **Sleep data integration.** Apple Watch sleep tracking data could refine the basal energy estimate on a per-night basis, since sleep quality and duration affect next-day resting metabolism.

---

## 10. References

1. Mao DQ, Wu JH, Huang CY, et al. Basal Energy Expenditure of Chinese Healthy Adults: Comparison of Measured and Predicted Values. *Biomedical and Environmental Sciences*. 2020;33(8):566-572. doi:10.3967/bes2020.075

2. Wang X, Mao D, Xu Z, et al. Predictive Equation for Basal Metabolic Rate in Normal-Weight Chinese Adults. *Nutrients*. 2023;15(19):4185. doi:10.3390/nu15194185

3. Yang X, Li M, Mao D, et al. Basal energy expenditure in southern Chinese healthy adults: measurement and development of a new equation. *British Journal of Nutrition*. 2010;104(12):1817-1823. doi:10.1017/S0007114510002795

4. Liu HY, Lu YF, Chen WJ. Predictive equations for basal metabolic rate in Chinese adults: a cross-validation study. *Journal of the American Dietetic Association*. 1995;95(12):1403-1408.

5. Mifflin MD, St Jeor ST, Hill LA, et al. A new predictive equation for resting energy expenditure in healthy individuals. *American Journal of Clinical Nutrition*. 1990;51(2):241-247.

6. Katch F, McArdle WD. *Nutrition, Weight Control, and Exercise*. Houghton Mifflin; 1977.

7. Frankenfield D, Roth-Yousey L, Compher C. Comparison of predictive equations for resting metabolic rate in healthy nonobese and obese adults: a systematic review. *Journal of the American Dietetic Association*. 2005;105(5):775-789.

8. Camps SG, Wang NX, Tan WSK, Henry CJ. Estimation of basal metabolic rate in Chinese: are the current prediction equations applicable? *Nutrition Journal*. 2016;15:79.

---

*This document constitutes the complete design specification for the Metabolic Calibration Engine v1.0. All formulas, architectural decisions, and implementation timelines are subject to revision based on findings from the Phase 4 validation cycle.*
