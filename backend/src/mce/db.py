"""Database access layer for the Metabolic Calibration Engine."""

from __future__ import annotations

import sqlite3
from pathlib import Path

_SCHEMA_PATH = Path(__file__).parent / "schema.sql"

# All nullable columns in daily_summary (everything except 'date')
_DAILY_SUMMARY_COLS = [
    "date", "w_raw", "w_smooth", "delta_w", "body_fat_pct", "lean_body_mass",
    "calibrated_bf_pct", "calibrated_lean_mass", "calibration_confidence",
    "aw_basal", "aw_active", "aw_total", "steps", "exercise_min", "stand_hours",
    "avg_hr", "resting_hr", "distance_km", "bmr_estimate", "tdee",
    "intake_inferred", "intake_ma_7d", "calibration_phase",
    "data_quality_score", "data_quality_flags",
]


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with WAL mode and foreign keys.

    check_same_thread=False is required because FastAPI runs sync
    dependencies and endpoint functions in a thread pool — the connection
    may be created in one worker thread and used/closed in another.
    """
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path) -> sqlite3.Connection:
    """Create tables from schema.sql and return the connection."""
    conn = get_connection(db_path)
    schema_sql = _SCHEMA_PATH.read_text()
    conn.executescript(schema_sql)
    return conn


# ── daily_summary CRUD ──


def upsert_daily_summary(
    conn: sqlite3.Connection, date: str, *, _commit: bool = True, **fields: object
) -> None:
    """Insert or replace a daily_summary row, merging with existing data.

    Pass _commit=False to skip autocommit (caller must commit).
    """
    existing = conn.execute(
        "SELECT * FROM daily_summary WHERE date = ?", (date,)
    ).fetchone()

    merged: dict[str, object] = {}
    if existing:
        merged = dict(existing)

    merged["date"] = date
    for k, v in fields.items():
        merged[k] = v

    cols = [c for c in _DAILY_SUMMARY_COLS if c in merged]
    placeholders = ", ".join("?" for _ in cols)
    col_names = ", ".join(cols)
    values = [merged[c] for c in cols]

    conn.execute(
        f"INSERT OR REPLACE INTO daily_summary ({col_names}) VALUES ({placeholders})",
        values,
    )
    if _commit:
        conn.commit()


def delete_daily_summaries(
    conn: sqlite3.Connection,
    start_date: str | None = None,
    end_date: str | None = None,
) -> int:
    """Delete daily_summary rows, optionally filtered by date range.

    Returns the number of rows deleted.
    """
    query = "DELETE FROM daily_summary"
    params: list[str] = []
    clauses: list[str] = []

    if start_date is not None:
        clauses.append("date >= ?")
        params.append(start_date)
    if end_date is not None:
        clauses.append("date <= ?")
        params.append(end_date)

    if clauses:
        query += " WHERE " + " AND ".join(clauses)

    cursor = conn.execute(query, params)
    conn.commit()
    return cursor.rowcount


def delete_all_data(conn: sqlite3.Connection) -> dict[str, int]:
    """Delete all rows from all tables. Returns counts per table."""
    counts: dict[str, int] = {}
    for table in ("daily_summary", "dexa_scans", "user_profile"):
        cursor = conn.execute(f"DELETE FROM {table}")
        counts[table] = cursor.rowcount
    conn.commit()
    return counts


def get_daily_summaries(
    conn: sqlite3.Connection,
    start_date: str | None = None,
    end_date: str | None = None,
) -> list[dict]:
    """Return daily_summary rows as dicts, optionally filtered by date range."""
    query = "SELECT * FROM daily_summary"
    params: list[str] = []
    clauses: list[str] = []

    if start_date is not None:
        clauses.append("date >= ?")
        params.append(start_date)
    if end_date is not None:
        clauses.append("date <= ?")
        params.append(end_date)

    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY date"

    rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


# ── user_profile CRUD ──


def upsert_user_profile(
    conn: sqlite3.Connection,
    sex: str,
    dob: str,
    height_cm: float,
    region_ns: int,
    region_ur: int,
) -> None:
    """Insert or replace the single user profile row."""
    conn.execute("DELETE FROM user_profile")
    conn.execute(
        "INSERT INTO user_profile (sex, date_of_birth, height_cm, region_ns, region_ur) "
        "VALUES (?, ?, ?, ?, ?)",
        (sex, dob, height_cm, region_ns, region_ur),
    )
    conn.commit()


def get_user_profile(conn: sqlite3.Connection) -> dict | None:
    """Return the user profile as a dict, or None if not set."""
    row = conn.execute("SELECT * FROM user_profile").fetchone()
    return dict(row) if row else None


# ── dexa_scans CRUD ──


def insert_dexa_scan(conn: sqlite3.Connection, **fields: object) -> None:
    """Insert a DEXA scan row."""
    cols = [k for k in fields]
    placeholders = ", ".join("?" for _ in cols)
    col_names = ", ".join(cols)
    values = [fields[c] for c in cols]
    conn.execute(
        f"INSERT INTO dexa_scans ({col_names}) VALUES ({placeholders})",
        values,
    )
    conn.commit()


def get_dexa_scans(conn: sqlite3.Connection) -> list[dict]:
    """Return all DEXA scans ordered by date."""
    rows = conn.execute("SELECT * FROM dexa_scans ORDER BY scan_date").fetchall()
    return [dict(r) for r in rows]


def get_dexa_scan(conn: sqlite3.Connection, scan_date: str) -> dict | None:
    """Return a single DEXA scan by date, or None."""
    row = conn.execute(
        "SELECT * FROM dexa_scans WHERE scan_date = ?", (scan_date,)
    ).fetchone()
    return dict(row) if row else None


def delete_dexa_scan(conn: sqlite3.Connection, scan_date: str) -> None:
    """Delete a DEXA scan by date."""
    conn.execute("DELETE FROM dexa_scans WHERE scan_date = ?", (scan_date,))
    conn.commit()
