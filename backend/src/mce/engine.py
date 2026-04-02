"""Core computation engine — TDEE, inverse intake, calibration orchestration."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from mce import bmr as bmr_mod
from mce import db
from mce.dexa import (
    blend_offsets,
    calibrate_daily_composition,
    compute_calibration_offset,
    compute_epsilon_effective,
    compute_partition_ratio,
    interpolate_ffm,
    match_inbody_to_dexa,
)
from mce.smoothing import compute_delta, ema_smooth, moving_average


def compute_daily_summary(
    w_smooth: float,
    delta_w: float,
    aw_active: float,
    bmr: float,
    epsilon: float = 7700.0,
) -> dict[str, object]:
    """Compute TDEE and inferred intake for a single day.

    Core equation (design Section 4.6):
        Intake(t) = [BMR(t) + AW_active(t) + ΔW(t) × ε] / 0.9
    """
    tdee = bmr + aw_active
    intake_inferred = (bmr + aw_active + delta_w * epsilon) / 0.9

    anomaly_flags: list[str] = []
    if intake_inferred < 800:
        anomaly_flags.append("implausibly_low_intake")
    if intake_inferred > 4500:
        anomaly_flags.append("implausibly_high_intake")
    if abs(delta_w) > 2.0:
        anomaly_flags.append("large_weight_swing")

    return {
        "tdee": tdee,
        "intake_inferred": intake_inferred,
        "anomaly_flags": anomaly_flags,
    }


def determine_calibration_phase(data_span_days: int, dexa_count: int) -> str:
    """Determine calibration phase (design Section 5.1).

    Phase A: cold_start  — data_span < 28 days
    Phase B: empirical   — data_span >= 28, dexa_count < 2
    Phase C: dexa_anchored — data_span >= 28, dexa_count >= 2
    """
    if data_span_days < 28:
        return "cold_start"
    if dexa_count < 2:
        return "empirical"
    return "dexa_anchored"


def run_pipeline(db_path: str) -> None:
    """Full computation pipeline: smooth → BMR → TDEE → intake → write back."""
    conn = db.get_connection(db_path)
    try:
        _run_pipeline_with_conn(conn)
    finally:
        conn.close()


def _run_pipeline_with_conn(conn: sqlite3.Connection) -> None:
    """Pipeline implementation using an existing connection."""
    rows = db.get_daily_summaries(conn)
    if not rows:
        return

    profile = db.get_user_profile(conn)
    dexa_scans = db.get_dexa_scans(conn)

    # Determine calibration phase
    dates = [r["date"] for r in rows]
    if len(dates) >= 2:
        d0 = datetime.strptime(dates[0], "%Y-%m-%d").date()
        d1 = datetime.strptime(dates[-1], "%Y-%m-%d").date()
        data_span = (d1 - d0).days
    else:
        data_span = 0
    phase = determine_calibration_phase(data_span, len(dexa_scans))

    # ── Apply EMA smoothing first (design Section 4.1) ──
    # Must happen before DEXA section so delta_w is available.
    raw_weights: list[float | None] = [r["w_raw"] for r in rows]
    smoothed = ema_smooth(raw_weights, beta=0.1)
    smoothed_map: list[float | None] = list(smoothed)

    smoothed_floats = [s for s in smoothed if s is not None]
    deltas_full = compute_delta(smoothed_floats)

    delta_idx = 0
    deltas: list[float | None] = []
    for s in smoothed_map:
        if s is not None:
            deltas.append(deltas_full[delta_idx])
            delta_idx += 1
        else:
            deltas.append(None)

    # Build a date→delta lookup for DEXA section
    date_to_delta: dict[str, float] = {}
    for i, row in enumerate(rows):
        if deltas[i] is not None:
            date_to_delta[row["date"]] = deltas[i]  # type: ignore[assignment]

    # ── Compute DEXA-derived quantities if 2+ scans (design Sections 4.5, 4.7) ──
    dexa_epsilon: float | None = None
    if len(dexa_scans) >= 2:
        s1 = dexa_scans[-2]
        s2 = dexa_scans[-1]
        dexa_epsilon = compute_epsilon_effective(
            s1["fat_mass_kg"], s2["fat_mass_kg"],
            s1["ffm_kg"], s2["ffm_kg"],
        )
        t1_date = datetime.strptime(s1["scan_date"], "%Y-%m-%d").date()
        t2_date = datetime.strptime(s2["scan_date"], "%Y-%m-%d").date()
        interval_days = (t2_date - t1_date).days
        partition = compute_partition_ratio(
            s1["fat_mass_kg"], s2["fat_mass_kg"],
            s1["ffm_kg"], s2["ffm_kg"],
        )

        # Write derived fields to the latest DEXA scan record (design Section 5.3)
        # Note: bmr_empirical is not computed here because the energy balance
        # equation (design Section 4.7) does not yield a closed-form solution for
        # BMR — it cancels out algebraically. The DEXA-anchored phase uses
        # Katch-McArdle with interpolated/calibrated FFM instead.
        conn.execute(
            "UPDATE dexa_scans SET interval_days=?, epsilon_effective=?, "
            "partition_ratio=? WHERE scan_date=?",
            (interval_days, dexa_epsilon, partition, s2["scan_date"]),
        )

        # Compute InBody calibration offsets (design Section 4.9.1)
        summaries_for_match = db.get_daily_summaries(conn)
        for scan in dexa_scans:
            scan_date_obj = datetime.strptime(scan["scan_date"], "%Y-%m-%d").date()
            matched, gap = match_inbody_to_dexa(scan_date_obj, summaries_for_match)
            if matched is not None:
                bf_off, lean_off = compute_calibration_offset(
                    scan["body_fat_pct"], scan["ffm_kg"],
                    matched["body_fat_pct"], matched["lean_body_mass"],
                )
                conn.execute(
                    "UPDATE dexa_scans SET inbody_bf_pct_on_scan=?, inbody_lean_on_scan=?, "
                    "bf_pct_offset=?, lean_mass_offset=?, inbody_match_date=?, "
                    "inbody_match_gap_days=? WHERE scan_date=?",
                    (
                        matched["body_fat_pct"], matched["lean_body_mass"],
                        bf_off, lean_off, matched["date"], gap,
                        scan["scan_date"],
                    ),
                )
        conn.commit()
        dexa_scans = db.get_dexa_scans(conn)  # refresh with stored offsets

    # ── Per-day computation ──
    for i, row in enumerate(rows):
        w_s = smoothed_map[i]
        d_w = deltas[i]
        aw_active = row.get("aw_active")

        update: dict[str, object] = {
            "w_smooth": w_s,
            "delta_w": d_w,
            "calibration_phase": phase,
        }

        # Apply InBody calibration if offsets are available (design Section 4.9.3)
        if (
            phase == "dexa_anchored"
            and len(dexa_scans) >= 2
            and row.get("body_fat_pct") is not None
            and row.get("lean_body_mass") is not None
            and w_s is not None
        ):
            _apply_inbody_calibration(row, update, dexa_scans, w_s)

        if w_s is not None and d_w is not None and aw_active is not None:
            row_date = datetime.strptime(row["date"], "%Y-%m-%d").date()
            bmr_val = _select_bmr(
                phase, profile, w_s, row, update, dexa_scans, row_date
            )

            # Select epsilon: blend daily ε with DEXA ε (design Section 4.9.4)
            eps = _select_epsilon(
                dexa_epsilon, update.get("calibrated_lean_mass"), w_s
            )

            if bmr_val is not None:
                result = compute_daily_summary(
                    w_smooth=w_s,
                    delta_w=d_w,
                    aw_active=aw_active,
                    bmr=bmr_val,
                    epsilon=eps,
                )
                update["bmr_estimate"] = bmr_val
                update["tdee"] = result["tdee"]
                update["intake_inferred"] = result["intake_inferred"]

                flags = result.get("anomaly_flags", [])
                if flags:
                    existing_flags = row.get("data_quality_flags") or ""
                    all_flags = ([existing_flags] if existing_flags else []) + flags
                    update["data_quality_flags"] = ",".join(all_flags)

        db.upsert_daily_summary(conn, row["date"], _commit=False, **update)

    conn.commit()

    # ── Compute 7-day moving average of intake ──
    rows_updated = db.get_daily_summaries(conn)
    intakes: list[float | None] = [r["intake_inferred"] for r in rows_updated]
    intake_ma = moving_average(intakes, 7)
    for i, row_u in enumerate(rows_updated):
        if intake_ma[i] is not None:
            db.upsert_daily_summary(
                conn, row_u["date"], _commit=False, intake_ma_7d=intake_ma[i]
            )
    conn.commit()


def _apply_inbody_calibration(
    row: dict,
    update: dict[str, object],
    dexa_scans: list[dict],
    w_smooth: float,
) -> None:
    """Apply InBody-to-DEXA calibration offsets (design Section 4.9.2-4.9.3)."""
    row_date = datetime.strptime(row["date"], "%Y-%m-%d").date()

    s1 = dexa_scans[-2]
    s2 = dexa_scans[-1]
    t1 = datetime.strptime(s1["scan_date"], "%Y-%m-%d").date()
    t2 = datetime.strptime(s2["scan_date"], "%Y-%m-%d").date()

    off1_bf = s1.get("bf_pct_offset")
    off1_lean = s1.get("lean_mass_offset")
    off2_bf = s2.get("bf_pct_offset")
    off2_lean = s2.get("lean_mass_offset")

    if any(v is None for v in [off1_bf, off1_lean, off2_bf, off2_lean]):
        return

    # Clamp date to scan interval for blend; use constant offset outside
    clamped = max(t1, min(t2, row_date))
    blended_bf, blended_lean = blend_offsets(
        off1_bf, off1_lean, off2_bf, off2_lean, t1, t2, clamped
    )

    cal_bf, cal_lean, cal_fat = calibrate_daily_composition(
        row["body_fat_pct"], row["lean_body_mass"],
        w_smooth, blended_bf, blended_lean,
    )
    update["calibrated_bf_pct"] = round(cal_bf, 2)
    update["calibrated_lean_mass"] = round(cal_lean, 2)


def _select_epsilon(
    dexa_epsilon: float | None,
    calibrated_lean: object | None,
    w_smooth: float,
) -> float:
    """Select epsilon, blending DEXA and daily estimates (design Section 4.9.4).

    ε_blend(t) = 0.7 × ε_dexa + 0.3 × daily_ε(t)
    where daily_ε = (fat*8200 + lean*1800) / W
    """
    if dexa_epsilon is None:
        return 7700.0

    if calibrated_lean is not None and isinstance(calibrated_lean, (int, float)):
        cal_fat = w_smooth - float(calibrated_lean)
        if cal_fat > 0 and w_smooth > 0:
            daily_eps = (cal_fat * 8200.0 + float(calibrated_lean) * 1800.0) / w_smooth
            return 0.7 * dexa_epsilon + 0.3 * daily_eps

    return dexa_epsilon


def _select_bmr(
    phase: str,
    profile: dict | None,
    w_smooth: float,
    row: dict,
    update: dict[str, object],
    dexa_scans: list[dict],
    row_date: date,
) -> float | None:
    """Select the BMR value based on calibration phase (design Section 5.1)."""
    if profile is None:
        return None

    dob = datetime.strptime(profile["date_of_birth"], "%Y-%m-%d").date()
    age = (row_date - dob).days / 365.25
    h = profile["height_cm"]
    sex = profile["sex"]
    region_ns = profile["region_ns"]
    region_ur = profile["region_ur"]

    if phase == "cold_start":
        # Design Section 4.3: δ_pop × mean(F1, F2, F3)
        return bmr_mod.cold_start_bmr(w_smooth, h, age, sex, region_ns, region_ur)

    elif phase == "empirical":
        # Design Section 4.8 Phase B: formula average (no deflation)
        f1 = bmr_mod.mifflin_st_jeor(w_smooth, h, age, sex)
        f2 = bmr_mod.liu(w_smooth, h, age, sex)
        f3 = bmr_mod.mao(w_smooth, h, region_ns, region_ur, sex)
        formulas = [f1, f2, f3]
        if row.get("aw_basal") is not None:
            formulas.append(bmr_mod.apple_watch_basal(row["aw_basal"]))
        return sum(formulas) / len(formulas)

    elif phase == "dexa_anchored":
        if len(dexa_scans) < 2:
            return None

        # Design Section 4.9.4 priority 1: prefer calibrated InBody lean mass
        cal_lean = update.get("calibrated_lean_mass")
        if cal_lean is not None and isinstance(cal_lean, (int, float)):
            return bmr_mod.katch_mcardle(float(cal_lean))

        # Design Section 4.2 priority 2: interpolate FFM between DEXA scans
        s1 = dexa_scans[-2]
        s2 = dexa_scans[-1]
        t1 = datetime.strptime(s1["scan_date"], "%Y-%m-%d").date()
        t2 = datetime.strptime(s2["scan_date"], "%Y-%m-%d").date()
        t1_int = 0
        t2_int = (t2 - t1).days
        t_int = max(0, min(t2_int, (row_date - t1).days))
        ffm = interpolate_ffm(s1["ffm_kg"], s2["ffm_kg"], t1_int, t2_int, t_int)
        return bmr_mod.katch_mcardle(ffm)

    return None
