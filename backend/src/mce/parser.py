"""Apple Health XML parser — record types, data quality, and streaming parser."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from pathlib import Path
from typing import BinaryIO

from lxml import etree


# ── S2.2: Record Type Enum ──


class RecordType(str, Enum):
    BODY_MASS = "HKQuantityTypeIdentifierBodyMass"
    BODY_FAT_PCT = "HKQuantityTypeIdentifierBodyFatPercentage"
    LEAN_BODY_MASS = "HKQuantityTypeIdentifierLeanBodyMass"
    BASAL_ENERGY = "HKQuantityTypeIdentifierBasalEnergyBurned"
    ACTIVE_ENERGY = "HKQuantityTypeIdentifierActiveEnergyBurned"
    STEP_COUNT = "HKQuantityTypeIdentifierStepCount"
    HEART_RATE = "HKQuantityTypeIdentifierHeartRate"
    EXERCISE_TIME = "HKQuantityTypeIdentifierAppleExerciseTime"
    STAND_HOUR = "HKQuantityTypeIdentifierAppleStandHour"
    DISTANCE = "HKQuantityTypeIdentifierDistanceWalkingRunning"


ALL_RECORD_TYPES = set(RecordType)


class DataQualityFlag(str, Enum):
    MISSING_WEIGHT = "missing_weight"
    MISSING_WATCH = "missing_watch"
    LOW_WATCH_WEAR = "low_watch_wear"
    MISSING_ACTIVE_ENERGY = "missing_active"
    MISSING_BASAL_ENERGY = "missing_basal"
    MISSING_HR = "missing_hr"
    NO_DATA = "no_data"


@dataclass
class DayDataQuality:
    score: float
    flags: list[DataQualityFlag]


def compute_data_quality(
    w_raw: float | None,
    aw_active: float | None,
    aw_basal: float | None,
    avg_hr: float | None,
    steps: int | None,
    exercise_min: int | None,
) -> DayDataQuality:
    """Compute data quality score and flags for a day."""
    score = 0.0
    flags: list[DataQualityFlag] = []

    if w_raw is not None:
        score += 0.3
    else:
        flags.append(DataQualityFlag.MISSING_WEIGHT)

    if aw_active is not None:
        score += 0.25
        if aw_active < 50:
            flags.append(DataQualityFlag.LOW_WATCH_WEAR)
    else:
        flags.append(DataQualityFlag.MISSING_ACTIVE_ENERGY)

    if aw_basal is not None:
        score += 0.15
    else:
        flags.append(DataQualityFlag.MISSING_BASAL_ENERGY)

    if avg_hr is not None:
        score += 0.1
    else:
        flags.append(DataQualityFlag.MISSING_HR)

    if steps is not None:
        score += 0.1

    if exercise_min is not None:
        score += 0.1

    # Check for completely missing watch data
    all_watch_none = all(
        v is None for v in [aw_active, aw_basal, avg_hr, steps, exercise_min]
    )
    if all_watch_none and w_raw is not None:
        flags.append(DataQualityFlag.MISSING_WATCH)

    # Check for completely empty day
    all_none = w_raw is None and all_watch_none
    if all_none:
        flags.append(DataQualityFlag.NO_DATA)

    return DayDataQuality(score=round(score, 2), flags=flags)


# ── S2.2: Data types ──


@dataclass
class DailySummaryRaw:
    date: str
    w_raw: float | None = None
    body_fat_pct: float | None = None
    lean_body_mass: float | None = None
    aw_basal: float | None = None
    aw_active: float | None = None
    aw_total: float | None = None
    steps: int | None = None
    exercise_min: int | None = None
    stand_hours: int | None = None
    avg_hr: float | None = None
    resting_hr: float | None = None
    distance_km: float | None = None
    data_quality: DayDataQuality | None = None


@dataclass
class ParseResult:
    records: list[DailySummaryRaw]
    total_parsed: int = 0
    total_skipped: int = 0
    date_range: tuple[str, str] | None = None
    warnings: list[str] = field(default_factory=list)


# ── Aggregation helpers ──

# SUM: energy, steps, exercise, distance, stand hours
_SUM_TYPES = {
    RecordType.ACTIVE_ENERGY,
    RecordType.BASAL_ENERGY,
    RecordType.STEP_COUNT,
    RecordType.EXERCISE_TIME,
    RecordType.STAND_HOUR,
    RecordType.DISTANCE,
}

# MEAN: heart rate
_MEAN_TYPES = {RecordType.HEART_RATE}

# LAST-OF-DAY: weight, body fat %, lean body mass
_LAST_TYPES = {
    RecordType.BODY_MASS,
    RecordType.BODY_FAT_PCT,
    RecordType.LEAN_BODY_MASS,
}


def _parse_date_prefix(start_date_attr: str) -> str:
    """Extract YYYY-MM-DD from Apple Health startDate attribute."""
    return start_date_attr[:10]


def _parse_datetime_for_ordering(start_date_attr: str) -> str:
    """Extract datetime string for last-of-day ordering."""
    return start_date_attr[:19]


# ── S2.3: Streaming XML Parser ──


def parse_health_export(
    source: str | Path | BinaryIO,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    record_types: set[RecordType] | None = None,
) -> ParseResult:
    """Parse an Apple Health XML export into daily summaries.

    Uses streaming lxml.etree.iterparse for constant memory usage.
    """
    allowed_types = record_types if record_types is not None else ALL_RECORD_TYPES
    allowed_type_values = {rt.value for rt in allowed_types}

    # Day accumulator: date_str -> {type_key -> list of (datetime_str, value)}
    day_data: dict[str, dict[str, list[tuple[str, float]]]] = {}

    total_parsed = 0
    total_skipped = 0

    # Determine source
    if isinstance(source, (str, Path)):
        context = etree.iterparse(str(source), events=("end",), tag="Record")
    else:
        context = etree.iterparse(source, events=("end",), tag="Record")

    for _event, elem in context:
        rec_type = elem.get("type", "")
        if rec_type not in allowed_type_values:
            total_skipped += 1
            elem.clear()
            continue

        start_attr = elem.get("startDate", "")
        if not start_attr:
            total_skipped += 1
            elem.clear()
            continue

        day_str = _parse_date_prefix(start_attr)

        # Date range filtering
        if start_date and day_str < start_date:
            total_skipped += 1
            elem.clear()
            continue
        if end_date and day_str > end_date:
            total_skipped += 1
            elem.clear()
            continue

        total_parsed += 1

        value_str = elem.get("value", "")
        try:
            value = float(value_str)
        except (ValueError, TypeError):
            elem.clear()
            continue
        # Reject NaN/inf — they'd propagate through all computations
        if not math.isfinite(value):
            elem.clear()
            continue

        dt_str = _parse_datetime_for_ordering(start_attr)

        if day_str not in day_data:
            day_data[day_str] = {}
        if rec_type not in day_data[day_str]:
            day_data[day_str][rec_type] = []
        day_data[day_str][rec_type].append((dt_str, value))

        elem.clear()

    # Aggregate per day
    raw_records: dict[str, DailySummaryRaw] = {}
    for day_str, type_map in day_data.items():
        rec = DailySummaryRaw(date=day_str)

        for rec_type_val, entries in type_map.items():
            rt = RecordType(rec_type_val)

            if rt in _SUM_TYPES:
                total = sum(v for _, v in entries)
                _assign_field(rec, rt, total)
            elif rt in _MEAN_TYPES:
                avg = sum(v for _, v in entries) / len(entries)
                _assign_field(rec, rt, avg)
            elif rt in _LAST_TYPES:
                # Last of day by datetime
                entries.sort(key=lambda x: x[0])
                _assign_field(rec, rt, entries[-1][1])

        raw_records[day_str] = rec

    # Date gap filling
    all_dates = sorted(raw_records.keys())
    if all_dates:
        fill_start = start_date if start_date else all_dates[0]
        fill_end = end_date if end_date else all_dates[-1]
    elif start_date and end_date:
        fill_start = start_date
        fill_end = end_date
    else:
        return ParseResult(records=[], total_parsed=total_parsed, total_skipped=total_skipped)

    # Generate contiguous date range
    result_records: list[DailySummaryRaw] = []
    d = date.fromisoformat(fill_start)
    d_end = date.fromisoformat(fill_end)
    while d <= d_end:
        ds = d.isoformat()
        if ds in raw_records:
            rec = raw_records[ds]
        else:
            rec = DailySummaryRaw(date=ds)

        # Compute Apple Watch total energy (basal + active)
        if rec.aw_basal is not None or rec.aw_active is not None:
            rec.aw_total = (rec.aw_basal or 0.0) + (rec.aw_active or 0.0)

        # Compute data quality
        rec.data_quality = compute_data_quality(
            rec.w_raw, rec.aw_active, rec.aw_basal,
            rec.avg_hr, rec.steps, rec.exercise_min,
        )
        result_records.append(rec)
        d += timedelta(days=1)

    date_range = (fill_start, fill_end) if result_records else None

    return ParseResult(
        records=result_records,
        total_parsed=total_parsed,
        total_skipped=total_skipped,
        date_range=date_range,
    )


def _assign_field(rec: DailySummaryRaw, rt: RecordType, value: float) -> None:
    """Assign a parsed value to the correct field in DailySummaryRaw."""
    mapping: dict[RecordType, str] = {
        RecordType.BODY_MASS: "w_raw",
        RecordType.BODY_FAT_PCT: "body_fat_pct",
        RecordType.LEAN_BODY_MASS: "lean_body_mass",
        RecordType.BASAL_ENERGY: "aw_basal",
        RecordType.ACTIVE_ENERGY: "aw_active",
        RecordType.STEP_COUNT: "steps",
        RecordType.HEART_RATE: "avg_hr",
        RecordType.EXERCISE_TIME: "exercise_min",
        RecordType.STAND_HOUR: "stand_hours",
        RecordType.DISTANCE: "distance_km",
    }
    field_name = mapping.get(rt)
    if field_name:
        # Apple Health stores BodyFatPercentage as a decimal fraction (0.18 = 18%).
        # Convert to percentage form for consistency with DEXA data and display.
        if rt == RecordType.BODY_FAT_PCT and value <= 1.0:
            value = value * 100.0
        if field_name in ("steps", "exercise_min", "stand_hours"):
            setattr(rec, field_name, int(value))
        else:
            setattr(rec, field_name, value)
