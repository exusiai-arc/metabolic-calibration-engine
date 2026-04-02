"""Tests for synthetic data generator (S1.7)."""

from __future__ import annotations

import pytest

from mce.generate import (
    AGGRESSIVE_CUT,
    INCONSISTENT,
    LEAN_BULK,
    MAINTENANCE,
    QUICK_CHECK,
    STEADY_CUT,
    generate_synthetic_data,
)


class TestGenerateSyntheticData:
    def test_quick_check_length(self) -> None:
        data = generate_synthetic_data(QUICK_CHECK)
        assert len(data) == 14

    def test_steady_cut_length_and_trend(self) -> None:
        data = generate_synthetic_data(STEADY_CUT)
        assert len(data) == 60
        # Filter out None weights and check trend
        weights = [d["w_raw"] for d in data if d["w_raw"] is not None]
        assert weights[-1] < weights[0]

    def test_lean_bulk_trend(self) -> None:
        data = generate_synthetic_data(LEAN_BULK)
        assert len(data) == 90
        weights = [d["w_raw"] for d in data if d["w_raw"] is not None]
        assert weights[-1] > weights[0]

    def test_inconsistent_missing_data(self) -> None:
        data = generate_synthetic_data(INCONSISTENT)
        assert len(data) == 60
        missing_weight = sum(1 for d in data if d["w_raw"] is None)
        missing_watch = sum(1 for d in data if d["aw_active"] is None)
        assert missing_weight >= 15  # ~30% of 60
        assert missing_watch >= 10   # ~20% of 60

    def test_deterministic_with_seed(self) -> None:
        data1 = generate_synthetic_data(MAINTENANCE)
        data2 = generate_synthetic_data(MAINTENANCE)
        for d1, d2 in zip(data1, data2):
            assert d1["w_raw"] == d2["w_raw"]
            assert d1["aw_active"] == d2["aw_active"]

    def test_all_active_energy_non_negative(self) -> None:
        data = generate_synthetic_data(AGGRESSIVE_CUT)
        for d in data:
            if d["aw_active"] is not None:
                assert d["aw_active"] >= 0

    def test_all_weights_positive(self) -> None:
        data = generate_synthetic_data(STEADY_CUT)
        for d in data:
            if d["w_raw"] is not None:
                assert d["w_raw"] > 0

    def test_all_steps_non_negative(self) -> None:
        data = generate_synthetic_data(QUICK_CHECK)
        for d in data:
            if d["steps"] is not None:
                assert d["steps"] >= 0
                assert isinstance(d["steps"], int)

    def test_body_fat_in_range(self) -> None:
        data = generate_synthetic_data(QUICK_CHECK)
        for d in data:
            if d["body_fat_pct"] is not None:
                assert 5.0 <= d["body_fat_pct"] <= 40.0

    def test_aw_total_equals_basal_plus_active(self) -> None:
        data = generate_synthetic_data(QUICK_CHECK)
        for d in data:
            if d["aw_total"] is not None:
                expected = (d["aw_basal"] or 0) + (d["aw_active"] or 0)
                assert d["aw_total"] == pytest.approx(expected, abs=0.2)

    def test_aw_total_none_when_watch_missing(self) -> None:
        data = generate_synthetic_data(INCONSISTENT)
        missing = [d for d in data if d["aw_active"] is None]
        assert len(missing) > 0
        for d in missing:
            assert d["aw_total"] is None
