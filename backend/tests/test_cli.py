"""Tests for CLI commands (S5.6)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mce.cli import app

runner = CliRunner()


@pytest.fixture()
def db_path(tmp_path: Path) -> str:
    return str(tmp_path / "test.db")


class TestGenerate:
    def test_generate_steady_cut(self, db_path: str) -> None:
        result = runner.invoke(
            app, ["generate", "--scenario", "steady-cut", "--days", "60", "--seed", "42", "--db", db_path]
        )
        assert result.exit_code == 0
        assert "60" in result.stdout

    def test_generate_unknown_scenario(self, db_path: str) -> None:
        result = runner.invoke(
            app, ["generate", "--scenario", "nonexistent", "--db", db_path]
        )
        assert result.exit_code != 0


class TestGenerateNoMutation:
    def test_generate_does_not_mutate_preset(self, db_path: str) -> None:
        """--days override should not mutate the shared SCENARIOS dict."""
        from mce.generate import SCENARIOS

        original_days = SCENARIOS["steady_cut"].days
        runner.invoke(
            app, ["generate", "--scenario", "steady-cut", "--days", "10", "--db", db_path]
        )
        assert SCENARIOS["steady_cut"].days == original_days


class TestProfile:
    def test_set_and_show(self, db_path: str) -> None:
        # First generate to create DB
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])

        result = runner.invoke(
            app, [
                "profile", "set",
                "--sex", "male",
                "--dob", "1994-05-15",
                "--height", "172",
                "--region-ns", "1",
                "--region-ur", "1",
                "--db", db_path,
            ]
        )
        assert result.exit_code == 0

        result = runner.invoke(app, ["profile", "show", "--db", db_path])
        assert result.exit_code == 0
        assert "male" in result.stdout
        assert "172" in result.stdout


class TestCompute:
    def test_compute(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "steady-cut", "--days", "60", "--db", db_path])
        runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "1994-05-15",
            "--height", "172", "--region-ns", "1", "--db", db_path,
        ])
        result = runner.invoke(app, ["compute", "--db", db_path])
        assert result.exit_code == 0
        assert "Avg Intake" in result.stdout

    def test_compute_verbose(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "1994-05-15",
            "--height", "172", "--region-ns", "1", "--db", db_path,
        ])
        result = runner.invoke(app, ["compute", "--verbose", "--db", db_path])
        assert result.exit_code == 0
        assert "Date" in result.stdout  # Table header


class TestComputeWithoutProfile:
    def test_compute_without_profile_fails(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(app, ["compute", "--db", db_path])
        assert result.exit_code != 0
        assert "No user profile" in result.stdout or "profile" in result.stdout.lower()


class TestSummary:
    def test_summary(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "1994-05-15",
            "--height", "172", "--region-ns", "1", "--db", db_path,
        ])
        runner.invoke(app, ["compute", "--db", db_path])
        result = runner.invoke(app, ["summary", "--days", "7", "--db", db_path])
        assert result.exit_code == 0


class TestDexa:
    def test_dexa_add_and_list(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(app, [
            "dexa", "add",
            "--date", "2025-01-05",
            "--fm", "15.0",
            "--ffm", "57.0",
            "--bmc", "2.8",
            "--bf", "20.8",
            "--db", db_path,
        ])
        assert result.exit_code == 0

        result = runner.invoke(app, ["dexa", "list", "--db", db_path])
        assert result.exit_code == 0
        assert "2025-01-05" in result.stdout


class TestDelete:
    def test_delete_all_summaries(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(app, ["delete", "--yes", "--db", db_path])
        assert result.exit_code == 0
        assert "Deleted" in result.stdout
        assert "14" in result.stdout

    def test_delete_with_date_range(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(
            app, ["delete", "--start", "2025-01-05", "--end", "2025-01-10", "--db", db_path]
        )
        assert result.exit_code == 0
        assert "Deleted" in result.stdout

    def test_delete_all_data(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "1994-05-15",
            "--height", "172", "--db", db_path,
        ])
        result = runner.invoke(app, ["delete", "--all", "--yes", "--db", db_path])
        assert result.exit_code == 0
        assert "daily_summary" in result.stdout

    def test_delete_requires_confirmation(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        # Without --yes, typer prompts for confirmation; CliRunner sends "n"
        result = runner.invoke(app, ["delete", "--db", db_path], input="n\n")
        assert result.exit_code != 0  # aborted


class TestProfileValidation:
    def test_invalid_sex(self, db_path: str) -> None:
        result = runner.invoke(app, [
            "profile", "set", "--sex", "xyz", "--dob", "1994-05-15",
            "--height", "172", "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "male" in result.stdout and "female" in result.stdout

    def test_future_dob(self, db_path: str) -> None:
        result = runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "2099-01-01",
            "--height", "172", "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "past" in result.stdout.lower()

    def test_invalid_dob_format(self, db_path: str) -> None:
        result = runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "not-a-date",
            "--height", "172", "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "YYYY-MM-DD" in result.stdout

    def test_zero_height(self, db_path: str) -> None:
        result = runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "1994-05-15",
            "--height", "0", "--db", db_path,
        ])
        assert result.exit_code != 0

    def test_invalid_region(self, db_path: str) -> None:
        result = runner.invoke(app, [
            "profile", "set", "--sex", "male", "--dob", "1994-05-15",
            "--height", "172", "--region-ns", "5", "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "0" in result.stdout and "1" in result.stdout


class TestStripImportErrors:
    def test_strip_file_not_found(self, db_path: str) -> None:
        result = runner.invoke(app, ["strip", "/nonexistent/file.xml", "--db", db_path])
        assert result.exit_code != 0
        assert "not found" in result.stdout.lower()

    def test_import_file_not_found(self, db_path: str) -> None:
        result = runner.invoke(app, ["import", "/nonexistent/file.xml", "--db", db_path])
        assert result.exit_code != 0
        assert "not found" in result.stdout.lower()

    def test_import_invalid_date(self, db_path: str, tmp_path: Path) -> None:
        xml = tmp_path / "test.xml"
        xml.write_text('<?xml version="1.0"?><HealthData></HealthData>')
        result = runner.invoke(app, [
            "import", str(xml), "--start", "not-a-date", "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "YYYY-MM-DD" in result.stdout


class TestStripDateFilter:
    def test_strip_with_date_range(self, db_path: str, tmp_path: Path) -> None:
        fixture = Path(__file__).parent / "fixtures" / "sample_export.xml"
        output = tmp_path / "stripped.xml"
        result = runner.invoke(app, [
            "strip", str(fixture), "-o", str(output),
            "--start", "2025-01-05", "--end", "2025-01-10",
            "--db", db_path,
        ])
        assert result.exit_code == 0
        assert "Filtered" in result.stdout  # date_filtered_records > 0
        assert "Date range" in result.stdout

    def test_strip_invalid_start_date(self, db_path: str) -> None:
        fixture = Path(__file__).parent / "fixtures" / "sample_export.xml"
        result = runner.invoke(app, [
            "strip", str(fixture), "--start", "bad-date", "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "YYYY-MM-DD" in result.stdout


class TestDexaAddValidation:
    def test_future_date_rejected(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(app, [
            "dexa", "add", "--date", "2099-01-01",
            "--fm", "12.5", "--ffm", "58.2", "--bmc", "2.8", "--bf", "17.7",
            "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "future" in result.stdout.lower()

    def test_invalid_body_fat_range(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(app, [
            "dexa", "add", "--date", "2025-01-05",
            "--fm", "12.5", "--ffm", "58.2", "--bmc", "2.8", "--bf", "65.0",
            "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "body fat" in result.stdout.lower()

    def test_bmc_greater_than_ffm(self, db_path: str) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        result = runner.invoke(app, [
            "dexa", "add", "--date", "2025-01-05",
            "--fm", "12.5", "--ffm", "58.2", "--bmc", "60.0", "--bf", "17.7",
            "--db", db_path,
        ])
        assert result.exit_code != 0
        assert "BMC" in result.stdout


class TestExport:
    def test_export_csv(self, db_path: str, tmp_path: Path) -> None:
        runner.invoke(app, ["generate", "--scenario", "quick-check", "--db", db_path])
        csv_path = str(tmp_path / "out.csv")
        result = runner.invoke(app, ["export", "-o", csv_path, "--db", db_path])
        assert result.exit_code == 0
        assert Path(csv_path).exists()
        lines = Path(csv_path).read_text().strip().split("\n")
        assert len(lines) == 15  # 1 header + 14 data rows
