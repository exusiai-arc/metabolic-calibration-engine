"""Pydantic request/response schemas for the MCE API.

All response models serialize to camelCase JSON (matching the frontend
TypeScript interfaces) while accepting snake_case input from the database.
Request models (Create) accept camelCase from the frontend.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, field_validator


def _to_camel(s: str) -> str:
    """Convert snake_case to camelCase."""
    parts = s.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


class CamelModel(BaseModel):
    """Base model that serializes to camelCase JSON."""

    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
    )


class DailySummaryResponse(CamelModel):
    date: date
    w_raw: float | None = None
    w_smooth: float | None = None
    delta_w: float | None = None
    body_fat_pct: float | None = None
    lean_body_mass: float | None = None
    calibrated_bf_pct: float | None = None
    calibrated_lean_mass: float | None = None
    calibration_confidence: float | None = None
    aw_basal: float | None = None
    aw_active: float | None = None
    aw_total: float | None = None
    steps: int | None = None
    exercise_min: int | None = None
    stand_hours: int | None = None
    avg_hr: float | None = None
    resting_hr: float | None = None
    distance_km: float | None = None
    bmr_estimate: float | None = None
    tdee: float | None = None
    intake_inferred: float | None = None
    intake_ma_7d: float | None = None
    calibration_phase: str = "cold_start"
    data_quality_score: float | None = None
    data_quality_flags: str | None = None


class DexaScanCreate(CamelModel):
    scan_date: date
    fat_mass_kg: float
    ffm_kg: float
    bmc_kg: float
    body_fat_pct: float
    notes: str | None = None

    @field_validator("scan_date")
    @classmethod
    def scan_date_not_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("scan_date cannot be in the future")
        return v

    @field_validator("fat_mass_kg")
    @classmethod
    def fat_mass_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("fat_mass_kg must be positive")
        return v

    @field_validator("ffm_kg")
    @classmethod
    def ffm_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("ffm_kg must be positive")
        return v

    @field_validator("bmc_kg")
    @classmethod
    def bmc_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("bmc_kg must be positive")
        return v

    @field_validator("body_fat_pct")
    @classmethod
    def body_fat_in_range(cls, v: float) -> float:
        if v < 3.0 or v > 60.0:
            raise ValueError("body_fat_pct must be between 3.0 and 60.0")
        return v

    @field_validator("bmc_kg")
    @classmethod
    def bmc_less_than_ffm(cls, v: float, info: object) -> float:
        data = getattr(info, "data", {})
        ffm = data.get("ffm_kg")
        if ffm is not None and v >= ffm:
            raise ValueError("bmc_kg must be less than ffm_kg")
        return v


class DexaScanResponse(CamelModel):
    scan_date: date
    fat_mass_kg: float
    ffm_kg: float
    bmc_kg: float
    body_fat_pct: float
    notes: str | None = None
    interval_days: int | None = None
    epsilon_effective: float | None = None
    bmr_empirical: float | None = None
    partition_ratio: float | None = None
    inbody_bf_pct_on_scan: float | None = None
    inbody_lean_on_scan: float | None = None
    bf_pct_offset: float | None = None
    lean_mass_offset: float | None = None
    inbody_match_date: date | None = None
    inbody_match_gap_days: int | None = None


class DexaScanCreateResponse(CamelModel):
    scan: DexaScanResponse
    days_recomputed: int = 0
    avg_intake_before: float | None = None
    avg_intake_after: float | None = None
    warnings: list[str] = []


class UserProfileCreate(CamelModel):
    sex: str
    date_of_birth: date
    height_cm: float
    region_ns: int = 0
    region_ur: int = 0

    @field_validator("sex")
    @classmethod
    def sex_valid(cls, v: str) -> str:
        if v not in ("male", "female"):
            raise ValueError("sex must be 'male' or 'female'")
        return v


class UserProfileResponse(CamelModel):
    sex: str
    date_of_birth: date
    height_cm: float
    region_ns: int
    region_ur: int


class HealthExportUploadResponse(CamelModel):
    records_parsed: int
    records_skipped: int
    date_range_start: str | None = None
    date_range_end: str | None = None
    days_total: int
    days_with_no_data: int
    avg_quality_score: float
    warnings: list[str] = []


class SummaryStats(CamelModel):
    avg_intake: float | None = None
    avg_tdee: float | None = None
    current_weight: float | None = None
    weight_change: float | None = None
    avg_steps: float | None = None
    avg_exercise_min: float | None = None
    avg_resting_hr: float | None = None
    calibration_phase: str = "cold_start"


class DashboardDataResponse(CamelModel):
    daily_summaries: list[DailySummaryResponse]
    summary_stats: SummaryStats
