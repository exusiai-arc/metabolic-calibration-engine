"""Tests for privacy preprocessor (S2.1)."""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree

from mce.strip import strip_health_export

FIXTURE = Path(__file__).parent / "fixtures" / "sample_export.xml"


class TestStripHealthExport:
    def test_strip_removes_unwanted_types(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(FIXTURE, output)
        assert summary.kept_records > 0
        assert summary.stripped_records > 0

        # Verify output is valid XML
        tree = etree.parse(str(output))
        records = tree.findall(".//Record")
        kept_types = {r.get("type") for r in records}
        assert "HKQuantityTypeIdentifierBloodPressureSystolic" not in kept_types
        assert "HKQuantityTypeIdentifierOxygenSaturation" not in kept_types

    def test_strip_counts(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(FIXTURE, output)
        assert summary.kept_records + summary.stripped_records == summary.original_records
        assert summary.stripped_records == 10  # 5 BP + 5 O2

    def test_types_stripped_dict(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(FIXTURE, output)
        assert "HKQuantityTypeIdentifierBloodPressureSystolic" in summary.types_stripped
        assert summary.types_stripped["HKQuantityTypeIdentifierBloodPressureSystolic"] == 5

    def test_me_element_preserved(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        strip_health_export(FIXTURE, output)
        tree = etree.parse(str(output))
        me = tree.find(".//Me")
        assert me is not None

    def test_output_is_valid_xml(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        strip_health_export(FIXTURE, output)
        # Should not raise
        etree.parse(str(output))

    def test_output_smaller_than_input(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(FIXTURE, output)
        assert summary.output_size_bytes < summary.original_size_bytes


class TestStripDateFiltering:
    """Date range filtering on strip — keeps only records within the window."""

    def test_start_date_filter(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        # Fixture has records Jan 1–15. Start from Jan 10 → drops Jan 1–9.
        summary = strip_health_export(FIXTURE, output, start_date="2025-01-10")
        assert summary.kept_records > 0
        assert summary.date_filtered_records > 0
        # Verify output only has records on or after Jan 10
        tree = etree.parse(str(output))
        for rec in tree.findall(".//Record"):
            sd = rec.get("startDate", "")[:10]
            assert sd >= "2025-01-10", f"Record before start_date: {sd}"

    def test_end_date_filter(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        # End at Jan 5 → drops Jan 6–15.
        summary = strip_health_export(FIXTURE, output, end_date="2025-01-05")
        assert summary.kept_records > 0
        assert summary.date_filtered_records > 0
        tree = etree.parse(str(output))
        for rec in tree.findall(".//Record"):
            sd = rec.get("startDate", "")[:10]
            assert sd <= "2025-01-05", f"Record after end_date: {sd}"

    def test_start_and_end_date_filter(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(
            FIXTURE, output, start_date="2025-01-05", end_date="2025-01-10"
        )
        assert summary.kept_records > 0
        assert summary.date_filtered_records > 0
        tree = etree.parse(str(output))
        for rec in tree.findall(".//Record"):
            sd = rec.get("startDate", "")[:10]
            assert "2025-01-05" <= sd <= "2025-01-10"

    def test_no_date_filter_keeps_all(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(FIXTURE, output)
        assert summary.date_filtered_records == 0

    def test_date_filter_outside_range_keeps_none(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        # Range entirely outside fixture data (which is Jan 1–15)
        summary = strip_health_export(
            FIXTURE, output, start_date="2026-01-01", end_date="2026-12-31"
        )
        assert summary.kept_records == 0
        assert summary.date_filtered_records > 0

    def test_counts_add_up(self, tmp_path: Path) -> None:
        output = tmp_path / "stripped.xml"
        summary = strip_health_export(
            FIXTURE, output, start_date="2025-01-05", end_date="2025-01-10"
        )
        total = summary.kept_records + summary.stripped_records + summary.date_filtered_records
        assert total == summary.original_records
