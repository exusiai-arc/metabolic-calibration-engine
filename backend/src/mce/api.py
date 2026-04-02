"""FastAPI routes for the MCE API."""

from __future__ import annotations

import csv
import io
import os
import sqlite3
import tempfile
from datetime import date
from typing import Generator

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from mce import db
from mce.engine import _run_pipeline_with_conn
from mce.models import (
    DailySummaryResponse,
    DexaScanCreate,
    DexaScanCreateResponse,
    DexaScanResponse,
    HealthExportUploadResponse,
    SummaryStats,
    UserProfileCreate,
    UserProfileResponse,
)
from mce.parser import parse_health_export

app = FastAPI(title="Metabolic Calibration Engine", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_DB_PATH = os.environ.get("MCE_DB_PATH", "data/mce.db")

# All GET/POST endpoints that return Pydantic models use
# response_model_by_alias=True so JSON keys are camelCase
# (matching the frontend TypeScript interfaces).
_BY_ALIAS = {"response_model_by_alias": True}


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """Dependency that yields a DB connection, initializing schema if needed."""
    os.makedirs(os.path.dirname(_DB_PATH) or ".", exist_ok=True)
    conn = db.init_db(_DB_PATH)
    try:
        yield conn
    finally:
        conn.close()


# ── Daily Summaries ──


@app.get(
    "/api/daily-summaries",
    response_model=list[DailySummaryResponse],
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def list_daily_summaries(
    start: str | None = None,
    end: str | None = None,
    min_quality: float | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> list[dict]:
    rows = db.get_daily_summaries(conn, start_date=start, end_date=end)
    if min_quality is not None:
        rows = [r for r in rows if (r.get("data_quality_score") or 0) >= min_quality]
    return rows


@app.delete("/api/daily-summaries", status_code=200)
def delete_daily_summaries(
    start: str | None = None,
    end: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Delete daily summary rows, optionally filtered by date range."""
    count = db.delete_daily_summaries(conn, start_date=start, end_date=end)
    return {"deleted": count}


@app.delete("/api/all-data", status_code=200)
def delete_all_data(
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """Delete ALL data from all tables (daily_summary, dexa_scans, user_profile)."""
    counts = db.delete_all_data(conn)
    return {"deleted": counts}


# ── Summary Stats ──


@app.get(
    "/api/summary-stats",
    response_model=SummaryStats,
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def get_summary_stats(
    days: int = Query(default=14, ge=1),
    conn: sqlite3.Connection = Depends(get_db),
) -> SummaryStats:
    rows = db.get_daily_summaries(conn)
    recent = rows[-days:] if len(rows) > days else rows
    quality_rows = [
        r for r in recent if (r.get("data_quality_score") or 0) >= 0.3
    ]

    def _avg(key: str) -> float | None:
        vals = [r[key] for r in quality_rows if r.get(key) is not None]
        return sum(vals) / len(vals) if vals else None

    weight_vals = [r["w_smooth"] for r in quality_rows if r.get("w_smooth") is not None]
    current_weight = weight_vals[-1] if weight_vals else None
    first_weight = weight_vals[0] if weight_vals else None
    weight_change = (
        round(current_weight - first_weight, 2)
        if current_weight is not None and first_weight is not None
        else None
    )

    phase = quality_rows[-1].get("calibration_phase", "cold_start") if quality_rows else "cold_start"

    return SummaryStats(
        avg_intake=_avg("intake_inferred"),
        avg_tdee=_avg("tdee"),
        current_weight=current_weight,
        weight_change=weight_change,
        avg_steps=_avg("steps"),
        avg_exercise_min=_avg("exercise_min"),
        avg_resting_hr=_avg("resting_hr"),
        calibration_phase=phase,
    )


# ── User Profile ──


@app.get(
    "/api/user-profile",
    response_model=UserProfileResponse,
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def get_profile(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    profile = db.get_user_profile(conn)
    if profile is None:
        raise HTTPException(status_code=404, detail="No user profile set")
    return profile


@app.put(
    "/api/user-profile",
    response_model=UserProfileResponse,
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def set_profile(
    body: UserProfileCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    db.upsert_user_profile(
        conn,
        sex=body.sex,
        dob=body.date_of_birth.isoformat(),
        height_cm=body.height_cm,
        region_ns=body.region_ns,
        region_ur=body.region_ur,
    )
    return db.get_user_profile(conn)  # type: ignore[return-value]


# ── Health Export Upload ──


@app.post(
    "/api/upload-health-export",
    response_model=HealthExportUploadResponse,
    **_BY_ALIAS,  # type: ignore[arg-type]
)
async def upload_health_export(
    file: UploadFile = File(...),
    start_date: str | None = None,
    end_date: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> HealthExportUploadResponse:
    # Validate optional date parameters
    for label, val in [("start_date", start_date), ("end_date", end_date)]:
        if val is not None:
            try:
                date.fromisoformat(val)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"Invalid {label}: expected YYYY-MM-DD")

    with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    try:
        try:
            result = parse_health_export(
                tmp_path, start_date=start_date, end_date=end_date
            )
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid XML file: {e}")

        for rec in result.records:
            fields: dict[str, object] = {}
            for attr in (
                "w_raw", "body_fat_pct", "lean_body_mass", "aw_basal",
                "aw_active", "aw_total", "steps", "exercise_min",
                "stand_hours", "avg_hr", "resting_hr", "distance_km",
            ):
                val = getattr(rec, attr, None)
                if val is not None:
                    fields[attr] = val
            if rec.data_quality:
                fields["data_quality_score"] = rec.data_quality.score
                fields["data_quality_flags"] = ",".join(
                    f.value for f in rec.data_quality.flags
                )
            db.upsert_daily_summary(conn, rec.date, **fields)

        _run_pipeline_with_conn(conn)

        no_data_count = sum(
            1 for r in result.records
            if r.data_quality and r.data_quality.score == 0.0
        )
        quality_scores = [
            r.data_quality.score for r in result.records if r.data_quality
        ]
        avg_quality = (
            sum(quality_scores) / len(quality_scores) if quality_scores else 0.0
        )

        return HealthExportUploadResponse(
            records_parsed=result.total_parsed,
            records_skipped=result.total_skipped,
            date_range_start=result.date_range[0] if result.date_range else None,
            date_range_end=result.date_range[1] if result.date_range else None,
            days_total=len(result.records),
            days_with_no_data=no_data_count,
            avg_quality_score=round(avg_quality, 2),
            warnings=result.warnings,
        )
    finally:
        os.unlink(tmp_path)


# ── DEXA Scans ──


@app.post(
    "/api/dexa-scans",
    response_model=DexaScanCreateResponse,
    status_code=201,
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def create_dexa_scan(
    body: DexaScanCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> DexaScanCreateResponse:
    warnings: list[str] = []

    existing = db.get_dexa_scans(conn)
    if existing:
        latest = existing[-1]["scan_date"]
        if body.scan_date.isoformat() <= latest:
            raise HTTPException(
                status_code=422,
                detail=f"scan_date must be after the latest scan ({latest})",
            )

    db.insert_dexa_scan(
        conn,
        scan_date=body.scan_date.isoformat(),
        fat_mass_kg=body.fat_mass_kg,
        ffm_kg=body.ffm_kg,
        bmc_kg=body.bmc_kg,
        body_fat_pct=body.body_fat_pct,
        notes=body.notes,
    )

    scan = db.get_dexa_scan(conn, body.scan_date.isoformat())
    if scan is None:
        raise HTTPException(status_code=500, detail="Failed to retrieve inserted scan")

    return DexaScanCreateResponse(
        scan=DexaScanResponse(**scan),
        warnings=warnings,
    )


@app.get(
    "/api/dexa-scans",
    response_model=list[DexaScanResponse],
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def list_dexa_scans(conn: sqlite3.Connection = Depends(get_db)) -> list[dict]:
    return db.get_dexa_scans(conn)


@app.get(
    "/api/dexa-scans/{scan_date}",
    response_model=DexaScanResponse,
    **_BY_ALIAS,  # type: ignore[arg-type]
)
def get_single_dexa_scan(
    scan_date: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    scan = db.get_dexa_scan(conn, scan_date)
    if scan is None:
        raise HTTPException(status_code=404, detail="DEXA scan not found")
    return scan


@app.delete("/api/dexa-scans/{scan_date}", status_code=204)
def delete_single_dexa_scan(
    scan_date: str,
    conn: sqlite3.Connection = Depends(get_db),
) -> None:
    scan = db.get_dexa_scan(conn, scan_date)
    if scan is None:
        raise HTTPException(status_code=404, detail="DEXA scan not found")
    db.delete_dexa_scan(conn, scan_date)


# ── CSV Export ──


@app.get("/api/export")
def export_csv(
    start: str | None = None,
    end: str | None = None,
    conn: sqlite3.Connection = Depends(get_db),
) -> StreamingResponse:
    """Export daily summaries as CSV."""
    rows = db.get_daily_summaries(conn, start_date=start, end_date=end)

    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=mce_export.csv"},
    )
