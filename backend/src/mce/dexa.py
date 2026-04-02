"""DEXA integration — composition analysis, empirical BMR, InBody calibration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


# ── S4.1: Core DEXA computations ──


def compute_epsilon_effective(
    fm1: float, fm2: float, ffm1: float, ffm2: float
) -> float:
    """Composition-weighted energy density (kcal/kg of net weight change).

    fm = fat mass, ffm = fat-free mass. Subscripts 1/2 = scan 1/scan 2.
    """
    delta_fm = fm2 - fm1
    delta_ffm = ffm2 - ffm1
    total_delta = delta_fm + delta_ffm

    if abs(total_delta) < 1e-9:
        return 7700.0  # default when no weight change

    e_stored = delta_fm * 8200.0 + delta_ffm * 1800.0
    return e_stored / total_delta


def compute_partition_ratio(
    fm1: float, fm2: float, ffm1: float, ffm2: float
) -> float:
    """Fraction of weight change that is fat mass: ΔFM / ΔTotal."""
    delta_fm = fm2 - fm1
    delta_ffm = ffm2 - ffm1
    denom = delta_fm + delta_ffm

    if abs(denom) < 1e-9:
        return 0.5

    return delta_fm / denom


def derive_empirical_bmr(
    e_stored: float,
    sum_aw_active: float,
    sum_delta_w: float,
    epsilon_eff: float,
    n_days: int,
) -> float:
    """Attempt to derive empirical BMR from energy balance (design Section 4.7).

    WARNING: This formula is algebraically degenerate. When the intake equation
    Intake = (BMR + AW_active + ΔW × ε) / 0.9 is substituted into the energy
    balance and summed over N days, BMR cancels out on both sides. The result
    depends entirely on rounding and the discrepancy between ε_effective and the
    actual per-day ε. It should NOT be used for daily BMR selection.

    The pipeline uses Katch-McArdle with interpolated/calibrated FFM for
    DEXA-anchored BMR instead (design Section 4.2, F₄).

    Kept as a diagnostic function only.
    """
    if n_days == 0:
        return 0.0
    return (9.0 * e_stored - sum_aw_active - 10.0 * epsilon_eff * sum_delta_w) / n_days


def interpolate_ffm(
    ffm1: float, ffm2: float, t1: int, t2: int, t: int
) -> float:
    """Linear interpolation of FFM between two time points."""
    if t2 == t1:
        return ffm1
    frac = (t - t1) / (t2 - t1)
    return ffm1 + (ffm2 - ffm1) * frac


def validate_scan_interval(
    prev_date: date, new_date: date
) -> list[str]:
    """Return warnings for scan interval issues."""
    warnings: list[str] = []
    interval = (new_date - prev_date).days

    if interval < 60:
        warnings.append(
            f"Short interval ({interval} days). Signal-to-noise ratio for "
            f"ε_effective may be poor. Recommended minimum: 60 days."
        )
    elif interval > 120:
        warnings.append(
            f"Long interval ({interval} days). Inter-scan interpolation of "
            f"FFM may be less reliable. Consider scanning more frequently."
        )

    return warnings


# ── S4.2: InBody-to-DEXA Calibration ──


@dataclass
class CalibrationOffset:
    scan_date: date
    bf_pct_offset: float     # InBody_bf% - DEXA_bf%
    lean_mass_offset: float  # InBody_lean - DEXA_ffm
    inbody_date: date
    days_gap: int


def match_inbody_to_dexa(
    scan_date: date,
    daily_summaries: list[dict],
    max_gap: int = 2,
) -> tuple[dict | None, int]:
    """Find the closest InBody reading within ±max_gap days of a DEXA scan.

    Returns (matched_record, gap_in_days) or (None, -1) if no match.
    """
    scan_str = scan_date.isoformat()
    best_record: dict | None = None
    best_gap = max_gap + 1

    for summary in daily_summaries:
        day_date = date.fromisoformat(summary["date"])
        gap = abs((day_date - scan_date).days)

        if gap <= max_gap and gap < best_gap:
            bf = summary.get("body_fat_pct")
            lean = summary.get("lean_body_mass")
            if bf is not None and lean is not None:
                best_record = summary
                best_gap = gap

    if best_record is not None:
        return best_record, best_gap
    return None, -1


def compute_calibration_offset(
    dexa_bf: float,
    dexa_ffm: float,
    inbody_bf: float,
    inbody_lean: float,
) -> tuple[float, float]:
    """Compute InBody-to-DEXA offset.

    Returns (bf_pct_offset, lean_mass_offset).
    Positive offset means InBody overestimates.
    """
    bf_pct_offset = inbody_bf - dexa_bf
    lean_mass_offset = inbody_lean - dexa_ffm
    return bf_pct_offset, lean_mass_offset


def blend_offsets(
    offset1_bf: float,
    offset1_lean: float,
    offset2_bf: float,
    offset2_lean: float,
    t1: date,
    t2: date,
    t: date,
) -> tuple[float, float]:
    """Rolling blend of calibration offsets between two DEXA scans.

    Returns (blended_bf_offset, blended_lean_offset).
    """
    total_days = (t2 - t1).days
    if total_days == 0:
        return offset1_bf, offset1_lean

    days_from_t1 = (t - t1).days
    w2 = days_from_t1 / total_days
    w1 = 1.0 - w2

    blended_bf = w1 * offset1_bf + w2 * offset2_bf
    blended_lean = w1 * offset1_lean + w2 * offset2_lean
    return blended_bf, blended_lean


def calibrate_daily_composition(
    inbody_bf: float,
    inbody_lean: float,
    w_smooth: float,
    blended_bf_offset: float,
    blended_lean_offset: float,
) -> tuple[float, float, float]:
    """Apply calibration correction to InBody readings.

    Returns (calibrated_bf_pct, calibrated_lean_mass, calibrated_fat_mass).
    """
    calibrated_bf = inbody_bf - blended_bf_offset
    calibrated_lean = inbody_lean - blended_lean_offset
    calibrated_fat = w_smooth - calibrated_lean
    return calibrated_bf, calibrated_lean, calibrated_fat


def detect_calibration_drift(
    offsets: list[CalibrationOffset],
) -> list[str]:
    """Detect significant drift between consecutive calibration offsets."""
    warnings: list[str] = []

    for i in range(1, len(offsets)):
        prev = offsets[i - 1]
        curr = offsets[i]

        delta_bf = abs(curr.bf_pct_offset - prev.bf_pct_offset)
        delta_lean = abs(curr.lean_mass_offset - prev.lean_mass_offset)

        if delta_bf > 2.0:
            warnings.append(
                f"InBody BF% calibration drift detected between "
                f"{prev.scan_date} and {curr.scan_date}: "
                f"offset changed by {delta_bf:.1f} pp"
            )
        if delta_lean > 1.5:
            warnings.append(
                f"InBody lean mass calibration drift detected between "
                f"{prev.scan_date} and {curr.scan_date}: "
                f"offset changed by {delta_lean:.1f} kg"
            )

    return warnings
