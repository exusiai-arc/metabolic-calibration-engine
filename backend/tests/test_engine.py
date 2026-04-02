"""Tests for core engine (S1.6)."""

from __future__ import annotations

import pytest

from mce.engine import compute_daily_summary, determine_calibration_phase


class TestComputeDailySummary:
    def test_stable_weight(self) -> None:
        """Stable weight (delta_w=0), bmr=1423, aw_active=300."""
        result = compute_daily_summary(
            w_smooth=70.0, delta_w=0.0, aw_active=300.0, bmr=1423.0
        )
        assert result["tdee"] == pytest.approx(1723.0, abs=0.1)
        assert result["intake_inferred"] == pytest.approx(1914.44, abs=1.0)

    def test_losing_weight(self) -> None:
        result = compute_daily_summary(
            w_smooth=69.9, delta_w=-0.1, aw_active=300.0, bmr=1423.0
        )
        # intake = (1423 + 300 + (-0.1)*7700) / 0.9 = 953/0.9 = 1058.89
        assert result["intake_inferred"] == pytest.approx(1058.89, abs=1.0)

    def test_gaining_weight(self) -> None:
        result = compute_daily_summary(
            w_smooth=70.1, delta_w=0.1, aw_active=300.0, bmr=1423.0
        )
        # intake = (1423 + 300 + 0.1*7700) / 0.9 = 2493/0.9 = 2770.0
        assert result["intake_inferred"] == pytest.approx(2770.0, abs=1.0)

    def test_sanity_with_cold_start_bmr(self) -> None:
        """Using cold_start_bmr ~1331.87, stable weight."""
        from mce.bmr import cold_start_bmr

        bmr_val = cold_start_bmr(70, 172, 30, "male", 1)
        result = compute_daily_summary(
            w_smooth=70.0, delta_w=0.0, aw_active=300.0, bmr=bmr_val
        )
        expected_intake = (bmr_val + 300.0) / 0.9
        assert result["intake_inferred"] == pytest.approx(expected_intake, abs=1.0)

    def test_tdee_equals_bmr_plus_active(self) -> None:
        result = compute_daily_summary(
            w_smooth=70.0, delta_w=0.0, aw_active=400.0, bmr=1500.0
        )
        assert result["tdee"] == pytest.approx(1900.0, abs=0.1)


class TestDetermineCalibrationPhase:
    def test_cold_start(self) -> None:
        assert determine_calibration_phase(14, 0) == "cold_start"

    def test_empirical_no_dexa(self) -> None:
        assert determine_calibration_phase(30, 0) == "empirical"

    def test_empirical_one_dexa(self) -> None:
        assert determine_calibration_phase(30, 1) == "empirical"

    def test_dexa_anchored(self) -> None:
        assert determine_calibration_phase(90, 2) == "dexa_anchored"

    def test_cold_start_overrides_dexa(self) -> None:
        """Data span too short regardless of DEXA count."""
        assert determine_calibration_phase(27, 2) == "cold_start"

    def test_boundary_28_days(self) -> None:
        assert determine_calibration_phase(28, 0) == "empirical"
