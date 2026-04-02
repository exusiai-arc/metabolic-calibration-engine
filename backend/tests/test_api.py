"""Tests for FastAPI routes (S2.6) and Pydantic models (S2.5)."""

from __future__ import annotations

import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from mce import db
from mce.api import app, get_db
from mce.generate import QUICK_CHECK, generate_synthetic_data
from mce.models import DailySummaryResponse, DexaScanCreate


@pytest.fixture()
def client(tmp_path):
    """TestClient with in-memory-like temp DB."""
    db_path = str(tmp_path / "test.db")
    conn = db.init_db(db_path)
    conn.close()

    def _override_db():
        conn = db.get_connection(db_path)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = _override_db
    yield TestClient(app), db_path
    app.dependency_overrides.clear()


@pytest.fixture()
def populated_client(client):
    """Client with synthetic data pre-loaded."""
    test_client, db_path = client
    conn = db.init_db(db_path)
    data = generate_synthetic_data(QUICK_CHECK)
    for row in data:
        date_val = row.pop("date")
        db.upsert_daily_summary(conn, date_val, **row)
    db.upsert_user_profile(conn, "male", "1994-05-15", 172.0, 1, 1)
    conn.close()

    # Run pipeline
    from mce.engine import run_pipeline
    run_pipeline(db_path)

    return test_client, db_path


# ── Pydantic Model Tests (S2.5) ──


class TestPydanticModels:
    def test_valid_dexa_scan(self) -> None:
        scan = DexaScanCreate(
            scan_date=date(2025, 4, 1),
            fat_mass_kg=12.5,
            ffm_kg=58.2,
            bmc_kg=2.8,
            body_fat_pct=17.7,
        )
        assert scan.fat_mass_kg == 12.5

    def test_future_date_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DexaScanCreate(
                scan_date=date(2099, 1, 1),
                fat_mass_kg=12.5,
                ffm_kg=58.2,
                bmc_kg=2.8,
                body_fat_pct=17.7,
            )

    def test_high_body_fat_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DexaScanCreate(
                scan_date=date(2025, 4, 1),
                fat_mass_kg=12.5,
                ffm_kg=58.2,
                bmc_kg=2.8,
                body_fat_pct=65.0,
            )

    def test_negative_fat_mass_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DexaScanCreate(
                scan_date=date(2025, 4, 1),
                fat_mass_kg=-1.0,
                ffm_kg=58.2,
                bmc_kg=2.8,
                body_fat_pct=17.7,
            )

    def test_bmc_greater_than_ffm_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DexaScanCreate(
                scan_date=date(2025, 4, 1),
                fat_mass_kg=12.5,
                ffm_kg=58.2,
                bmc_kg=60.0,
                body_fat_pct=17.7,
            )

    def test_daily_summary_all_none(self) -> None:
        resp = DailySummaryResponse(date=date(2025, 1, 1))
        assert resp.w_raw is None
        assert resp.calibration_phase == "cold_start"


# ── API Route Tests (S2.6) ──


class TestDailySummariesAPI:
    def test_empty_db(self, client) -> None:
        c, _ = client
        resp = c.get("/api/daily-summaries")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_with_data(self, populated_client) -> None:
        c, _ = populated_client
        resp = c.get("/api/daily-summaries")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) > 0
        assert "date" in data[0]

    def test_date_filter(self, populated_client) -> None:
        c, _ = populated_client
        from datetime import timedelta
        # QUICK_CHECK generates 14 days ending today; pick a 6-day slice
        start = (date.today() - timedelta(days=9)).isoformat()
        end = (date.today() - timedelta(days=4)).isoformat()
        resp = c.get(f"/api/daily-summaries?start={start}&end={end}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 6


class TestSummaryStatsAPI:
    def test_with_data(self, populated_client) -> None:
        c, _ = populated_client
        resp = c.get("/api/summary-stats?days=7")
        assert resp.status_code == 200
        data = resp.json()
        assert "avgIntake" in data


class TestUserProfileAPI:
    def test_no_profile(self, client) -> None:
        c, _ = client
        resp = c.get("/api/user-profile")
        assert resp.status_code == 404

    def test_set_and_get(self, client) -> None:
        c, _ = client
        resp = c.put(
            "/api/user-profile",
            json={
                "sex": "male",
                "date_of_birth": "1994-05-15",
                "height_cm": 172.0,
                "region_ns": 1,
                "region_ur": 1,
            },
        )
        assert resp.status_code == 200
        resp = c.get("/api/user-profile")
        assert resp.status_code == 200
        data = resp.json()
        assert data["sex"] == "male"


class TestDexaScansAPI:
    def test_empty_list(self, client) -> None:
        c, _ = client
        resp = c.get("/api/dexa-scans")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_create_and_list(self, client) -> None:
        c, _ = client
        resp = c.post(
            "/api/dexa-scans",
            json={
                "scan_date": "2025-01-05",
                "fat_mass_kg": 15.0,
                "ffm_kg": 57.0,
                "bmc_kg": 2.8,
                "body_fat_pct": 20.8,
            },
        )
        assert resp.status_code == 201

        resp = c.get("/api/dexa-scans")
        data = resp.json()
        assert len(data) == 1

    def test_get_by_date(self, client) -> None:
        c, _ = client
        c.post(
            "/api/dexa-scans",
            json={
                "scan_date": "2025-01-05",
                "fat_mass_kg": 15.0,
                "ffm_kg": 57.0,
                "bmc_kg": 2.8,
                "body_fat_pct": 20.8,
            },
        )
        resp = c.get("/api/dexa-scans/2025-01-05")
        assert resp.status_code == 200
        assert resp.json()["fatMassKg"] == 15.0

    def test_get_missing(self, client) -> None:
        c, _ = client
        resp = c.get("/api/dexa-scans/1999-01-01")
        assert resp.status_code == 404

    def test_delete(self, client) -> None:
        c, _ = client
        c.post(
            "/api/dexa-scans",
            json={
                "scan_date": "2025-01-05",
                "fat_mass_kg": 15.0,
                "ffm_kg": 57.0,
                "bmc_kg": 2.8,
                "body_fat_pct": 20.8,
            },
        )
        resp = c.delete("/api/dexa-scans/2025-01-05")
        assert resp.status_code == 204
        resp = c.get("/api/dexa-scans")
        assert resp.json() == []


class TestDeleteDailySummariesAPI:
    def test_delete_all_summaries(self, populated_client) -> None:
        c, _ = populated_client
        resp = c.delete("/api/daily-summaries")
        assert resp.status_code == 200
        data = resp.json()
        assert data["deleted"] > 0
        # Verify empty
        resp = c.get("/api/daily-summaries")
        assert resp.json() == []

    def test_delete_with_date_range(self, populated_client) -> None:
        c, _ = populated_client
        # Get actual dates from the data
        all_rows = c.get("/api/daily-summaries").json()
        if len(all_rows) < 6:
            pytest.skip("Not enough data rows")
        start = all_rows[2]["date"]
        end = all_rows[5]["date"]
        resp = c.delete(f"/api/daily-summaries?start={start}&end={end}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["deleted"] == 4  # rows at index 2,3,4,5

    def test_delete_empty(self, client) -> None:
        c, _ = client
        resp = c.delete("/api/daily-summaries")
        assert resp.status_code == 200
        assert resp.json()["deleted"] == 0


class TestDeleteAllDataAPI:
    def test_delete_all(self, populated_client) -> None:
        c, _ = populated_client
        resp = c.delete("/api/all-data")
        assert resp.status_code == 200
        data = resp.json()
        assert data["deleted"]["daily_summary"] > 0
        # Verify everything is empty
        assert c.get("/api/daily-summaries").json() == []
        assert c.get("/api/dexa-scans").json() == []


class TestAPIInputValidation:
    def test_summary_stats_negative_days(self, client) -> None:
        c, _ = client
        resp = c.get("/api/summary-stats?days=-5")
        assert resp.status_code == 422  # FastAPI rejects via ge=1

    def test_summary_stats_zero_days(self, client) -> None:
        c, _ = client
        resp = c.get("/api/summary-stats?days=0")
        assert resp.status_code == 422
