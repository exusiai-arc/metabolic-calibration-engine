"""Tests for DEXA computations (S4.1) and InBody calibration (S4.2)."""

from __future__ import annotations

from datetime import date

import pytest

from mce.dexa import (
    CalibrationOffset,
    blend_offsets,
    calibrate_daily_composition,
    compute_calibration_offset,
    compute_epsilon_effective,
    compute_partition_ratio,
    detect_calibration_drift,
    interpolate_ffm,
    match_inbody_to_dexa,
    validate_scan_interval,
)


# ── S4.1: Core computations ──


class TestComputeEpsilonEffective:
    def test_mostly_fat_loss(self) -> None:
        eps = compute_epsilon_effective(15.0, 12.5, 57.0, 58.2)
        # delta_fm=-2.5, delta_ffm=+1.2, total=-1.3
        # e_stored = -2.5*8200 + 1.2*1800 = -20500+2160 = -18340
        # eps = -18340 / -1.3 = 14107.69
        assert eps == pytest.approx(14107.69, abs=1.0)

    def test_pure_fat_loss(self) -> None:
        eps = compute_epsilon_effective(15.0, 13.0, 57.0, 57.0)
        assert eps == pytest.approx(8200.0, abs=0.1)

    def test_no_change(self) -> None:
        eps = compute_epsilon_effective(15.0, 15.0, 57.0, 57.0)
        assert eps == 7700.0


class TestComputePartitionRatio:
    def test_mostly_fat_loss(self) -> None:
        p = compute_partition_ratio(15.0, 13.0, 57.0, 56.5)
        # delta_fm=-2, delta_ffm=-0.5, total=-2.5
        # p = -2 / -2.5 = 0.8
        assert p == pytest.approx(0.8, abs=0.01)

    def test_no_change(self) -> None:
        assert compute_partition_ratio(15.0, 15.0, 57.0, 57.0) == 0.5


class TestInterpolateFFM:
    def test_midpoint(self) -> None:
        result = interpolate_ffm(57.0, 58.2, 0, 87, 43)
        assert result == pytest.approx(57.593, abs=0.01)

    def test_start_endpoint(self) -> None:
        assert interpolate_ffm(57.0, 58.2, 0, 87, 0) == 57.0

    def test_end_endpoint(self) -> None:
        assert interpolate_ffm(57.0, 58.2, 0, 87, 87) == pytest.approx(58.2, abs=0.01)


class TestValidateScanInterval:
    def test_short_interval(self) -> None:
        warnings = validate_scan_interval(date(2025, 1, 5), date(2025, 2, 15))
        assert len(warnings) == 1
        assert "Short" in warnings[0]

    def test_long_interval(self) -> None:
        warnings = validate_scan_interval(date(2025, 1, 5), date(2025, 5, 20))
        assert len(warnings) == 1
        assert "Long" in warnings[0]

    def test_good_interval(self) -> None:
        warnings = validate_scan_interval(date(2025, 1, 5), date(2025, 4, 5))
        assert len(warnings) == 0


# ── S4.2: InBody calibration ──


class TestMatchInbodyToDexa:
    def test_exact_match(self) -> None:
        summaries = [
            {"date": "2025-04-01", "body_fat_pct": 20.0, "lean_body_mass": 59.3},
        ]
        rec, gap = match_inbody_to_dexa(date(2025, 4, 1), summaries)
        assert rec is not None
        assert gap == 0

    def test_nearby_match(self) -> None:
        summaries = [
            {"date": "2025-04-01", "body_fat_pct": None, "lean_body_mass": None},
            {"date": "2025-04-02", "body_fat_pct": 19.8, "lean_body_mass": 59.1},
        ]
        rec, gap = match_inbody_to_dexa(date(2025, 4, 1), summaries)
        assert rec is not None
        assert gap == 1

    def test_no_match(self) -> None:
        summaries = [
            {"date": "2025-04-05", "body_fat_pct": 20.0, "lean_body_mass": 59.3},
        ]
        rec, gap = match_inbody_to_dexa(date(2025, 4, 1), summaries)
        assert rec is None
        assert gap == -1


class TestComputeCalibrationOffset:
    def test_basic(self) -> None:
        bf_off, lean_off = compute_calibration_offset(17.7, 58.2, 20.0, 59.3)
        assert bf_off == pytest.approx(2.3, abs=0.01)
        assert lean_off == pytest.approx(1.1, abs=0.01)


class TestBlendOffsets:
    def test_at_t1(self) -> None:
        bf, lean = blend_offsets(2.1, 0.9, 2.3, 1.1, date(2025, 1, 5), date(2025, 4, 1), date(2025, 1, 5))
        assert bf == pytest.approx(2.1, abs=0.01)
        assert lean == pytest.approx(0.9, abs=0.01)

    def test_at_t2(self) -> None:
        bf, lean = blend_offsets(2.1, 0.9, 2.3, 1.1, date(2025, 1, 5), date(2025, 4, 1), date(2025, 4, 1))
        assert bf == pytest.approx(2.3, abs=0.01)
        assert lean == pytest.approx(1.1, abs=0.01)

    def test_midpoint(self) -> None:
        t1 = date(2025, 1, 5)
        t2 = date(2025, 4, 1)
        mid = t1 + (t2 - t1) / 2
        bf, lean = blend_offsets(2.1, 0.9, 2.3, 1.1, t1, t2, mid)
        assert bf == pytest.approx(2.2, abs=0.02)
        assert lean == pytest.approx(1.0, abs=0.02)


class TestCalibrateDailyComposition:
    def test_basic(self) -> None:
        bf, lean, fat = calibrate_daily_composition(20.0, 59.3, 71.0, 2.3, 1.1)
        assert bf == pytest.approx(17.7, abs=0.01)
        assert lean == pytest.approx(58.2, abs=0.01)
        assert fat == pytest.approx(12.8, abs=0.01)


class TestDetectCalibrationDrift:
    def test_no_drift(self) -> None:
        offsets = [
            CalibrationOffset(date(2025, 1, 5), 2.1, 0.9, date(2025, 1, 5), 0),
            CalibrationOffset(date(2025, 4, 1), 2.3, 1.1, date(2025, 4, 1), 0),
        ]
        assert detect_calibration_drift(offsets) == []

    def test_bf_drift(self) -> None:
        offsets = [
            CalibrationOffset(date(2025, 1, 5), 2.0, 0.9, date(2025, 1, 5), 0),
            CalibrationOffset(date(2025, 4, 1), 4.5, 1.1, date(2025, 4, 1), 0),
        ]
        warnings = detect_calibration_drift(offsets)
        assert len(warnings) == 1
        assert "BF%" in warnings[0]

    def test_lean_drift(self) -> None:
        offsets = [
            CalibrationOffset(date(2025, 1, 5), 2.0, 0.9, date(2025, 1, 5), 0),
            CalibrationOffset(date(2025, 4, 1), 2.2, 2.8, date(2025, 4, 1), 0),
        ]
        warnings = detect_calibration_drift(offsets)
        assert len(warnings) == 1
        assert "lean mass" in warnings[0]
