"""Synthetic data generator for testing and development."""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from mce import db
from mce.smoothing import ema_smooth


@dataclass
class GeneratorConfig:
    scenario: str = "quick_check"
    days: int = 14
    start_date: date | None = None
    start_weight: float = 72.5
    weekly_weight_change: float = 0.0
    bmr_base: float = 1385.0
    activity_pattern: str = "moderate"  # sedentary, moderate, active, athlete
    missing_weight_pct: float = 0.0
    missing_watch_pct: float = 0.0
    noise_amplitude: float = 0.6
    seed: int = 42

    def __post_init__(self) -> None:
        if self.start_date is None:
            self.start_date = date.today() - timedelta(days=self.days - 1)


# ── 6 preset scenarios ──

QUICK_CHECK = GeneratorConfig(
    scenario="quick_check",
    days=14,
    start_weight=72.5,
    weekly_weight_change=0.0,
    bmr_base=1385,
    activity_pattern="moderate",
    missing_weight_pct=0.0,
    missing_watch_pct=0.0,
)

STEADY_CUT = GeneratorConfig(
    scenario="steady_cut",
    days=60,
    start_weight=72.5,
    weekly_weight_change=-0.5,
    bmr_base=1385,
    activity_pattern="moderate",
    missing_weight_pct=0.05,
    missing_watch_pct=0.0,
)

AGGRESSIVE_CUT = GeneratorConfig(
    scenario="aggressive_cut",
    days=90,
    start_weight=72.5,
    weekly_weight_change=-1.0,
    bmr_base=1385,
    activity_pattern="active",
    missing_weight_pct=0.10,
    missing_watch_pct=0.0,
)

LEAN_BULK = GeneratorConfig(
    scenario="lean_bulk",
    days=90,
    start_weight=72.5,
    weekly_weight_change=0.25,
    bmr_base=1385,
    activity_pattern="athlete",
    missing_weight_pct=0.05,
    missing_watch_pct=0.0,
)

MAINTENANCE = GeneratorConfig(
    scenario="maintenance",
    days=30,
    start_weight=72.5,
    weekly_weight_change=0.0,
    bmr_base=1385,
    activity_pattern="moderate",
    missing_weight_pct=0.0,
    missing_watch_pct=0.0,
)

INCONSISTENT = GeneratorConfig(
    scenario="inconsistent",
    days=60,
    start_weight=72.5,
    weekly_weight_change=-0.3,
    bmr_base=1385,
    activity_pattern="moderate",
    missing_weight_pct=0.30,
    missing_watch_pct=0.20,
)

SCENARIOS: dict[str, GeneratorConfig] = {
    "quick_check": QUICK_CHECK,
    "steady_cut": STEADY_CUT,
    "aggressive_cut": AGGRESSIVE_CUT,
    "lean_bulk": LEAN_BULK,
    "maintenance": MAINTENANCE,
    "inconsistent": INCONSISTENT,
}

# Activity energy ranges by pattern
_ACTIVE_RANGES: dict[str, dict[str, tuple[int, int]]] = {
    "sedentary": {"rest": (80, 180), "normal": (80, 180), "hard": (80, 180)},
    "moderate": {"rest": (120, 200), "normal": (200, 420), "hard": (350, 580)},
    "active": {"rest": (150, 250), "normal": (350, 580), "hard": (480, 680)},
    "athlete": {"rest": (200, 300), "normal": (400, 650), "hard": (500, 750)},
}


def generate_synthetic_data(config: GeneratorConfig) -> list[dict]:
    """Generate synthetic daily summary data based on config."""
    rng = random.Random(config.seed)
    data: list[dict] = []

    daily_change = config.weekly_weight_change / 7.0

    # Pre-select missing days
    all_days = list(range(config.days))
    missing_weight_days = set(
        rng.sample(all_days, int(config.days * config.missing_weight_pct))
    )
    missing_watch_days = set(
        rng.sample(all_days, int(config.days * config.missing_watch_pct))
    )

    for i in range(config.days):
        d = config.start_date + timedelta(days=i)
        dow = d.weekday()  # 0=Mon, 6=Sun
        is_rest = dow == 6  # Sunday
        is_hard = dow in (1, 3)  # Tuesday, Thursday

        # Weight
        trend = daily_change * i
        noise = rng.gauss(0, config.noise_amplitude)
        w_raw: float | None = config.start_weight + trend + noise
        if w_raw is not None and w_raw <= 0:
            w_raw = config.start_weight  # safety floor

        if i in missing_weight_days:
            w_raw = None

        # Activity
        day_type = "rest" if is_rest else ("hard" if is_hard else "normal")
        ranges = _ACTIVE_RANGES[config.activity_pattern]
        lo, hi = ranges[day_type]

        if i in missing_watch_days:
            aw_active: float | None = None
            aw_basal: float | None = None
            steps: int | None = None
            avg_hr: float | None = None
            resting_hr: float | None = None
            exercise_min: int | None = None
            stand_hours: int | None = None
            distance_km: float | None = None
        else:
            aw_active = float(rng.randint(lo, hi))
            aw_basal = config.bmr_base + rng.gauss(0, 20)
            steps = (
                rng.randint(2000, 5000)
                if is_rest
                else rng.randint(10000, 15000)
                if is_hard
                else rng.randint(6000, 10000)
            )
            avg_hr = float(
                rng.randint(82, 97) if is_hard else rng.randint(68, 78)
            )
            resting_hr = float(rng.randint(55, 65))
            exercise_min = (
                0
                if is_rest
                else rng.randint(40, 75)
                if is_hard
                else rng.randint(10, 30)
            )
            stand_hours = rng.randint(6, 14)
            distance_km = round(steps * 0.00075, 1)

        # InBody body composition (smart scale with noise)
        base_bf = 18.0 + (daily_change * i * 1.5)  # BF% tracks weight trend
        body_fat_pct: float | None = None
        lean_body_mass: float | None = None
        if w_raw is not None:
            body_fat_pct = round(base_bf + rng.gauss(0, 2.5), 1)
            body_fat_pct = max(5.0, min(40.0, body_fat_pct))
            fat_mass = w_raw * body_fat_pct / 100.0
            lean_body_mass = round(w_raw - fat_mass + rng.gauss(0, 0.8), 1)

        data.append({
            "date": d.isoformat(),
            "w_raw": round(w_raw, 2) if w_raw is not None else None,
            "body_fat_pct": body_fat_pct,
            "lean_body_mass": lean_body_mass,
            "aw_basal": round(aw_basal, 1) if aw_basal is not None else None,
            "aw_active": aw_active,
            "aw_total": round((aw_basal or 0.0) + (aw_active or 0.0), 1)
            if aw_basal is not None or aw_active is not None
            else None,
            "steps": steps,
            "exercise_min": exercise_min,
            "stand_hours": stand_hours,
            "avg_hr": avg_hr,
            "resting_hr": resting_hr,
            "distance_km": distance_km,
        })

    return data


def generate_dexa_scans(
    config: GeneratorConfig, scan_interval_days: int = 90
) -> list[dict]:
    """Generate synthetic DEXA scans at regular intervals."""
    rng = random.Random(config.seed + 1000)
    scans: list[dict] = []

    daily_data = generate_synthetic_data(config)
    if not daily_data:
        return scans

    for day_offset in range(0, config.days, scan_interval_days):
        idx = min(day_offset, len(daily_data) - 1)
        entry = daily_data[idx]
        d = config.start_date + timedelta(days=day_offset)

        w = entry["w_raw"] or config.start_weight
        bf_pct = 18.0 + rng.gauss(0, 0.5)
        fat_mass = w * bf_pct / 100.0
        ffm = w - fat_mass
        bmc = 2.5 + rng.gauss(0, 0.2)

        scans.append({
            "scan_date": d.isoformat(),
            "fat_mass_kg": round(fat_mass, 1),
            "ffm_kg": round(ffm, 1),
            "bmc_kg": round(bmc, 1),
            "body_fat_pct": round(bf_pct, 1),
            "notes": f"Synthetic scan for {config.scenario}",
        })

    return scans


def generate_to_db(config: GeneratorConfig, db_path: str) -> None:
    """Generate synthetic data and write to database."""
    conn = db.init_db(db_path)
    try:
        daily_data = generate_synthetic_data(config)
        for row in daily_data:
            date_val = row.pop("date")
            db.upsert_daily_summary(conn, date_val, **row)
    finally:
        conn.close()
