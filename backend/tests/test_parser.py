"""Tests for XML parser (S2.2 + S2.3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from mce.parser import (
    DataQualityFlag,
    RecordType,
    compute_data_quality,
    parse_health_export,
)

FIXTURE = Path(__file__).parent / "fixtures" / "sample_export.xml"


class TestRecordType:
    def test_count(self) -> None:
        assert len(RecordType) == 10

    def test_body_mass_value(self) -> None:
        assert RecordType.BODY_MASS.value == "HKQuantityTypeIdentifierBodyMass"


class TestDataQuality:
    def test_full_data(self) -> None:
        dq = compute_data_quality(72.5, 300, 1400, 72, 8000, 30)
        assert dq.score == pytest.approx(1.0, abs=0.01)
        assert dq.flags == []

    def test_no_data(self) -> None:
        dq = compute_data_quality(None, None, None, None, None, None)
        assert dq.score == 0.0
        assert DataQualityFlag.NO_DATA in dq.flags

    def test_weight_only(self) -> None:
        dq = compute_data_quality(72.5, None, None, None, None, None)
        assert dq.score == pytest.approx(0.3, abs=0.01)
        assert DataQualityFlag.MISSING_WEIGHT not in dq.flags
        assert DataQualityFlag.MISSING_WATCH in dq.flags

    def test_watch_only(self) -> None:
        dq = compute_data_quality(None, 300, 1400, 72, 8000, 30)
        assert dq.score == pytest.approx(0.7, abs=0.01)
        assert DataQualityFlag.MISSING_WEIGHT in dq.flags

    def test_low_watch_wear(self) -> None:
        dq = compute_data_quality(72.5, 40, 1400, 72, 8000, 0)
        assert dq.score == pytest.approx(1.0, abs=0.01)
        assert DataQualityFlag.LOW_WATCH_WEAR in dq.flags


class TestParser:
    def test_full_parse(self) -> None:
        result = parse_health_export(FIXTURE)
        assert len(result.records) == 15  # Jan 1-15 contiguous
        assert result.total_parsed > 0
        assert result.total_skipped > 0

    def test_jan1_has_data(self) -> None:
        result = parse_health_export(FIXTURE)
        jan1 = result.records[0]
        assert jan1.date == "2025-01-01"
        assert jan1.w_raw == pytest.approx(72.5, abs=0.01)
        assert jan1.aw_active is not None
        assert jan1.steps is not None

    def test_aw_total_computed(self) -> None:
        """aw_total should equal aw_basal + aw_active when both are present."""
        result = parse_health_export(FIXTURE)
        jan1 = result.records[0]
        assert jan1.aw_basal is not None
        assert jan1.aw_active is not None
        assert jan1.aw_total is not None
        assert jan1.aw_total == pytest.approx(
            jan1.aw_basal + jan1.aw_active, abs=0.1
        )

    def test_aw_total_none_when_no_watch(self) -> None:
        """Days with no watch data should have aw_total = None."""
        result = parse_health_export(FIXTURE)
        # Jan 3 has no records at all
        jan3 = [r for r in result.records if r.date == "2025-01-03"][0]
        assert jan3.aw_total is None

    def test_date_filtered(self) -> None:
        result = parse_health_export(
            FIXTURE, start_date="2025-01-05", end_date="2025-01-10"
        )
        assert len(result.records) == 6
        assert result.records[0].date == "2025-01-05"
        assert result.records[-1].date == "2025-01-10"

    def test_type_filtered(self) -> None:
        result = parse_health_export(
            FIXTURE,
            record_types={RecordType.BODY_MASS, RecordType.ACTIVE_ENERGY},
        )
        assert len(result.records) == 15
        # Only w_raw and aw_active should be populated
        for rec in result.records:
            assert rec.steps is None
            assert rec.avg_hr is None

    def test_gap_fill_jan3(self) -> None:
        result = parse_health_export(FIXTURE)
        jan3 = [r for r in result.records if r.date == "2025-01-03"][0]
        assert jan3.w_raw is None
        assert jan3.aw_active is None
        assert jan3.data_quality is not None
        assert jan3.data_quality.score == 0.0
        assert DataQualityFlag.NO_DATA in jan3.data_quality.flags

    def test_partial_day_jan5(self) -> None:
        result = parse_health_export(FIXTURE)
        jan5 = [r for r in result.records if r.date == "2025-01-05"][0]
        assert jan5.w_raw is not None
        assert jan5.aw_active is None
        assert jan5.data_quality is not None
        assert jan5.data_quality.score == pytest.approx(0.3, abs=0.01)

    def test_last_of_day_jan10(self) -> None:
        result = parse_health_export(FIXTURE)
        jan10 = [r for r in result.records if r.date == "2025-01-10"][0]
        assert jan10.w_raw == pytest.approx(72.1, abs=0.01)  # last reading

    def test_sum_aggregation_jan1(self) -> None:
        result = parse_health_export(FIXTURE)
        jan1 = result.records[0]
        assert jan1.steps == 8000  # 3000 + 5000
        assert jan1.aw_active == pytest.approx(300.0, abs=0.1)  # 180 + 120

    def test_mean_aggregation_jan1(self) -> None:
        result = parse_health_export(FIXTURE)
        jan1 = result.records[0]
        assert jan1.avg_hr == pytest.approx(70.0, abs=0.1)  # mean(68,72,70)

    def test_future_date_returns_empty_days(self) -> None:
        """With explicit date range, gap-fill produces empty records."""
        result = parse_health_export(
            FIXTURE, start_date="2026-01-01", end_date="2026-01-15"
        )
        assert len(result.records) == 15
        assert result.total_parsed == 0
        # All days should have no data
        for rec in result.records:
            assert rec.w_raw is None
            assert rec.data_quality is not None
            assert rec.data_quality.score == 0.0
