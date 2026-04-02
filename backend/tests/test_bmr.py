"""Tests for BMR formula library (S1.4)."""

from __future__ import annotations

import pytest

from mce.bmr import (
    apple_watch_basal,
    cold_start_bmr,
    katch_mcardle,
    liu,
    mao,
    mifflin_st_jeor,
)


class TestMifflinStJeor:
    def test_male(self) -> None:
        result = mifflin_st_jeor(70, 172, 30, "male")
        assert result == pytest.approx(1630.0, abs=0.01)

    def test_female(self) -> None:
        result = mifflin_st_jeor(60, 165, 25, "female")
        assert result == pytest.approx(1345.25, abs=0.01)

    def test_returns_float(self) -> None:
        assert isinstance(mifflin_st_jeor(70, 172, 30, "male"), float)


class TestLiu:
    def test_male(self) -> None:
        result = liu(70, 172, 30, "male")
        assert result == pytest.approx(1638.56, abs=0.01)

    def test_female(self) -> None:
        result = liu(60, 165, 25, "female")
        assert result == pytest.approx(1375.39, abs=0.01)

    def test_returns_float(self) -> None:
        assert isinstance(liu(70, 172, 30, "male"), float)


class TestMao:
    def test_male_north(self) -> None:
        result = mao(70, 172, 1, 1, "male")
        expected = (2625.201 + 60.003 * 70 - 707.702 * 1) / 4.184
        assert result == pytest.approx(expected, abs=0.01)
        assert result == pytest.approx(1462.31, abs=0.5)

    def test_male_south(self) -> None:
        result = mao(70, 172, 0, 0, "male")
        expected = (2625.201 + 60.003 * 70) / 4.184
        assert result == pytest.approx(expected, abs=0.01)

    def test_returns_float(self) -> None:
        assert isinstance(mao(70, 172, 1, 1, "male"), float)


class TestKatchMcArdle:
    def test_normal(self) -> None:
        assert katch_mcardle(58.2) == pytest.approx(1627.12, abs=0.01)

    def test_50kg(self) -> None:
        assert katch_mcardle(50.0) == pytest.approx(1450.0, abs=0.01)

    def test_zero_ffm(self) -> None:
        assert katch_mcardle(0) == pytest.approx(370.0, abs=0.01)


class TestAppleWatchBasal:
    def test_passthrough(self) -> None:
        assert apple_watch_basal(1510.0) == 1510.0


class TestColdStartBmr:
    def test_reference_male(self) -> None:
        result = cold_start_bmr(70, 172, 30, "male", 1)
        # F1=1630.0, F2=1638.56, F3≈1462.31
        f1 = mifflin_st_jeor(70, 172, 30, "male")
        f2 = liu(70, 172, 30, "male")
        f3 = mao(70, 172, 1, 0, "male")
        expected = 0.873 * (f1 + f2 + f3) / 3.0
        assert result == pytest.approx(expected, abs=0.01)

    def test_returns_float(self) -> None:
        assert isinstance(cold_start_bmr(70, 172, 30, "male", 1), float)

    def test_plausible_range(self) -> None:
        """70kg, 172cm, 30yo male should produce BMR in 1000-2500 range."""
        result = cold_start_bmr(70, 172, 30, "male", 1)
        assert 1000 < result < 2500
