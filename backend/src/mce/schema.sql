-- Metabolic Calibration Engine Schema
-- Apply PRAGMAs in db.py, not here:
--   PRAGMA foreign_keys = ON;
--   PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS daily_summary (
    date                  DATE PRIMARY KEY,
    w_raw                 FLOAT,
    w_smooth              FLOAT,
    delta_w               FLOAT,
    body_fat_pct          FLOAT,
    lean_body_mass        FLOAT,
    calibrated_bf_pct     FLOAT,
    calibrated_lean_mass  FLOAT,
    calibration_confidence FLOAT,
    aw_basal              FLOAT,
    aw_active             FLOAT,
    aw_total              FLOAT,
    steps                 INTEGER,
    exercise_min          INTEGER,
    stand_hours           INTEGER,
    avg_hr                FLOAT,
    resting_hr            FLOAT,
    distance_km           FLOAT,
    bmr_estimate          FLOAT,
    tdee                  FLOAT,
    intake_inferred       FLOAT,
    intake_ma_7d          FLOAT,
    calibration_phase     TEXT DEFAULT 'cold_start',
    data_quality_score    FLOAT,
    data_quality_flags    TEXT
);

CREATE TABLE IF NOT EXISTS dexa_scans (
    scan_date             DATE PRIMARY KEY,
    fat_mass_kg           FLOAT NOT NULL,
    ffm_kg                FLOAT NOT NULL,
    bmc_kg                FLOAT NOT NULL,
    body_fat_pct          FLOAT NOT NULL,
    notes                 TEXT,
    interval_days         INTEGER,
    epsilon_effective     FLOAT,
    bmr_empirical         FLOAT,
    partition_ratio       FLOAT,
    inbody_bf_pct_on_scan FLOAT,
    inbody_lean_on_scan   FLOAT,
    bf_pct_offset         FLOAT,
    lean_mass_offset      FLOAT,
    inbody_match_date     DATE,
    inbody_match_gap_days INTEGER
);

CREATE TABLE IF NOT EXISTS user_profile (
    sex          TEXT NOT NULL CHECK(sex IN ('male', 'female')),
    date_of_birth DATE NOT NULL,
    height_cm    FLOAT NOT NULL,
    region_ns    INTEGER NOT NULL DEFAULT 0,
    region_ur    INTEGER NOT NULL DEFAULT 0
);
