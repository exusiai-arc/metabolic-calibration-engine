"""Tests for schema.sql (S1.2) and db.py (S1.3)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from mce.db import (
    delete_all_data,
    delete_daily_summaries,
    delete_dexa_scan,
    get_connection,
    get_daily_summaries,
    get_dexa_scan,
    get_dexa_scans,
    get_user_profile,
    init_db,
    insert_dexa_scan,
    upsert_daily_summary,
    upsert_user_profile,
)


@pytest.fixture()
def conn() -> sqlite3.Connection:
    """Provide an in-memory DB with schema applied."""
    return init_db(":memory:")


# ── S1.2: Schema tests ──


class TestSchema:
    def test_schema_loads_without_error(self, conn: sqlite3.Connection) -> None:
        conn.execute("SELECT 1 FROM daily_summary")
        conn.execute("SELECT 1 FROM dexa_scans")
        conn.execute("SELECT 1 FROM user_profile")

    def test_daily_summary_column_count(self, conn: sqlite3.Connection) -> None:
        count = conn.execute(
            "SELECT COUNT(*) FROM pragma_table_info('daily_summary')"
        ).fetchone()[0]
        assert count == 25  # includes aw_total column

    def test_dexa_scans_column_count(self, conn: sqlite3.Connection) -> None:
        count = conn.execute(
            "SELECT COUNT(*) FROM pragma_table_info('dexa_scans')"
        ).fetchone()[0]
        assert count == 16

    def test_user_profile_column_count(self, conn: sqlite3.Connection) -> None:
        count = conn.execute(
            "SELECT COUNT(*) FROM pragma_table_info('user_profile')"
        ).fetchone()[0]
        assert count == 5

    def test_daily_summary_nullable(self, conn: sqlite3.Connection) -> None:
        """All columns except 'date' should be nullable."""
        conn.execute(
            "INSERT INTO daily_summary (date) VALUES ('2025-01-01')"
        )
        row = conn.execute("SELECT * FROM daily_summary").fetchone()
        assert row["date"] == "2025-01-01"
        assert row["w_raw"] is None

    def test_dexa_scan_not_null_constraint(self, conn: sqlite3.Connection) -> None:
        """fat_mass_kg is NOT NULL — inserting without it should fail."""
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO dexa_scans (scan_date, ffm_kg, bmc_kg, body_fat_pct) "
                "VALUES ('2025-01-05', 58.2, 2.8, 17.7)"
            )


    def test_aw_total_column_exists(self, conn: sqlite3.Connection) -> None:
        """aw_total should be a nullable FLOAT column in daily_summary."""
        conn.execute("INSERT INTO daily_summary (date, aw_total) VALUES ('2025-01-01', 1720.0)")
        row = conn.execute("SELECT aw_total FROM daily_summary WHERE date='2025-01-01'").fetchone()
        assert row[0] == 1720.0


# ── S1.3: DB access layer tests ──


class TestInitDb:
    def test_init_creates_tables(self, conn: sqlite3.Connection) -> None:
        conn.execute("SELECT 1 FROM daily_summary")

    def test_wal_mode(self, tmp_path: Path) -> None:
        """WAL mode only works on file-based databases, not :memory:."""
        db_file = tmp_path / "test.db"
        file_conn = init_db(str(db_file))
        mode = file_conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert mode == "wal"
        file_conn.close()


class TestDailySummary:
    def test_upsert_and_get(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.5, aw_active=300.0)
        rows = get_daily_summaries(conn)
        assert len(rows) == 1
        assert rows[0]["w_raw"] == 72.5
        assert rows[0]["aw_active"] == 300.0
        assert rows[0]["w_smooth"] is None

    def test_upsert_preserves_existing_fields(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.5, aw_active=300.0)
        upsert_daily_summary(conn, "2025-01-01", w_smooth=72.3)
        rows = get_daily_summaries(conn)
        assert len(rows) == 1
        assert rows[0]["w_smooth"] == 72.3
        assert rows[0]["w_raw"] == 72.5  # preserved

    def test_date_filtering_start(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.5)
        rows = get_daily_summaries(conn, start_date="2025-01-02")
        assert len(rows) == 0

    def test_date_filtering_end(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.5)
        upsert_daily_summary(conn, "2025-01-05", w_raw=72.0)
        rows = get_daily_summaries(conn, end_date="2025-01-03")
        assert len(rows) == 1
        assert rows[0]["date"] == "2025-01-01"


class TestUserProfile:
    def test_upsert_and_get(self, conn: sqlite3.Connection) -> None:
        upsert_user_profile(conn, "male", "1994-05-15", 172.0, 1, 1)
        profile = get_user_profile(conn)
        assert profile is not None
        assert profile["sex"] == "male"
        assert profile["height_cm"] == 172.0
        assert profile["date_of_birth"] == "1994-05-15"

    def test_get_none_when_empty(self, conn: sqlite3.Connection) -> None:
        assert get_user_profile(conn) is None


class TestDexaScans:
    def test_insert_and_get(self, conn: sqlite3.Connection) -> None:
        insert_dexa_scan(
            conn,
            scan_date="2025-01-05",
            fat_mass_kg=12.5,
            ffm_kg=58.2,
            bmc_kg=2.8,
            body_fat_pct=17.7,
        )
        scan = get_dexa_scan(conn, "2025-01-05")
        assert scan is not None
        assert scan["fat_mass_kg"] == 12.5

    def test_delete(self, conn: sqlite3.Connection) -> None:
        insert_dexa_scan(
            conn,
            scan_date="2025-01-05",
            fat_mass_kg=12.5,
            ffm_kg=58.2,
            bmc_kg=2.8,
            body_fat_pct=17.7,
        )
        delete_dexa_scan(conn, "2025-01-05")
        assert get_dexa_scans(conn) == []

    def test_get_none_for_missing(self, conn: sqlite3.Connection) -> None:
        assert get_dexa_scan(conn, "2099-01-01") is None


class TestDeleteDailySummaries:
    def test_delete_all(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.0)
        upsert_daily_summary(conn, "2025-01-02", w_raw=71.5)
        upsert_daily_summary(conn, "2025-01-03", w_raw=71.0)
        count = delete_daily_summaries(conn)
        assert count == 3
        assert get_daily_summaries(conn) == []

    def test_delete_with_start(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.0)
        upsert_daily_summary(conn, "2025-01-02", w_raw=71.5)
        upsert_daily_summary(conn, "2025-01-03", w_raw=71.0)
        count = delete_daily_summaries(conn, start_date="2025-01-02")
        assert count == 2
        rows = get_daily_summaries(conn)
        assert len(rows) == 1
        assert rows[0]["date"] == "2025-01-01"

    def test_delete_with_end(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.0)
        upsert_daily_summary(conn, "2025-01-02", w_raw=71.5)
        upsert_daily_summary(conn, "2025-01-03", w_raw=71.0)
        count = delete_daily_summaries(conn, end_date="2025-01-02")
        assert count == 2
        rows = get_daily_summaries(conn)
        assert len(rows) == 1
        assert rows[0]["date"] == "2025-01-03"

    def test_delete_with_range(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.0)
        upsert_daily_summary(conn, "2025-01-02", w_raw=71.5)
        upsert_daily_summary(conn, "2025-01-03", w_raw=71.0)
        count = delete_daily_summaries(conn, start_date="2025-01-02", end_date="2025-01-02")
        assert count == 1
        rows = get_daily_summaries(conn)
        assert len(rows) == 2

    def test_delete_empty(self, conn: sqlite3.Connection) -> None:
        count = delete_daily_summaries(conn)
        assert count == 0


class TestDeleteAllData:
    def test_delete_all_tables(self, conn: sqlite3.Connection) -> None:
        upsert_daily_summary(conn, "2025-01-01", w_raw=72.0)
        upsert_daily_summary(conn, "2025-01-02", w_raw=71.5)
        upsert_user_profile(conn, "male", "1994-05-15", 172.0, 1, 1)
        insert_dexa_scan(
            conn, scan_date="2025-01-05",
            fat_mass_kg=12.5, ffm_kg=58.2, bmc_kg=2.8, body_fat_pct=17.7,
        )
        counts = delete_all_data(conn)
        assert counts["daily_summary"] == 2
        assert counts["user_profile"] == 1
        assert counts["dexa_scans"] == 1
        assert get_daily_summaries(conn) == []
        assert get_user_profile(conn) is None
        assert get_dexa_scans(conn) == []

    def test_delete_all_empty_db(self, conn: sqlite3.Connection) -> None:
        counts = delete_all_data(conn)
        assert counts["daily_summary"] == 0
        assert counts["user_profile"] == 0
        assert counts["dexa_scans"] == 0
