"""Tests for weight smoothing library (S1.5)."""

from __future__ import annotations

import pytest

from mce.smoothing import compute_delta, ema_smooth, moving_average


class TestEmaSmooth:
    def test_basic_sequence(self) -> None:
        result = ema_smooth([70.0, 71.0, 70.5, 69.8, 70.2], 0.1)
        assert result[0] == pytest.approx(70.0, abs=1e-4)
        assert result[1] == pytest.approx(70.1, abs=1e-4)
        assert result[2] == pytest.approx(70.14, abs=1e-4)
        assert result[3] == pytest.approx(70.106, abs=1e-4)
        assert result[4] == pytest.approx(70.1154, abs=1e-4)

    def test_carry_forward_on_none(self) -> None:
        result = ema_smooth([70.0, None, 70.5], 0.1)
        assert result[0] == pytest.approx(70.0, abs=1e-4)
        assert result[1] == pytest.approx(70.0, abs=1e-4)  # carry forward
        assert result[2] == pytest.approx(70.05, abs=1e-4)

    def test_leading_nones(self) -> None:
        result = ema_smooth([None, None, 70.0, 71.0], 0.1)
        assert result[0] is None
        assert result[1] is None
        assert result[2] == pytest.approx(70.0, abs=1e-4)
        assert result[3] == pytest.approx(70.1, abs=1e-4)

    def test_length_preserved(self) -> None:
        data = [70.0, 71.0, 72.0]
        assert len(ema_smooth(data, 0.1)) == 3

    def test_empty(self) -> None:
        assert ema_smooth([], 0.1) == []


class TestMovingAverage:
    def test_basic(self) -> None:
        result = moving_average([100, 200, 300, 400, 500], 3)
        assert result[0] == pytest.approx(100.0, abs=0.01)
        assert result[1] == pytest.approx(150.0, abs=0.01)
        assert result[2] == pytest.approx(200.0, abs=0.01)
        assert result[3] == pytest.approx(300.0, abs=0.01)
        assert result[4] == pytest.approx(400.0, abs=0.01)

    def test_none_aware(self) -> None:
        result = moving_average([100, None, 300, 400, 500], 3)
        # Index 2: window [100, None, 300] -> mean(100, 300) = 200
        assert result[2] == pytest.approx(200.0, abs=0.01)
        # Index 3: window [None, 300, 400] -> mean(300, 400) = 350
        assert result[3] == pytest.approx(350.0, abs=0.01)

    def test_all_none_returns_none(self) -> None:
        result = moving_average([None, None, None], 3)
        assert result == [None, None, None]


class TestComputeDelta:
    def test_basic(self) -> None:
        result = compute_delta([70.0, 70.1, 70.14, 70.106])
        assert result[0] == pytest.approx(0.0, abs=1e-4)
        assert result[1] == pytest.approx(0.1, abs=1e-4)
        assert result[2] == pytest.approx(0.04, abs=1e-4)
        assert result[3] == pytest.approx(-0.034, abs=1e-4)

    def test_empty(self) -> None:
        assert compute_delta([]) == []

    def test_single(self) -> None:
        assert compute_delta([70.0]) == [0.0]
