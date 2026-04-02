"""CLI entry point for the Metabolic Calibration Engine."""

from __future__ import annotations

import csv
import os
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from mce import db
from mce.engine import run_pipeline
from mce.generate import SCENARIOS, generate_to_db
from mce.parser import parse_health_export
from mce.strip import strip_health_export

app = typer.Typer(name="mce", help="Metabolic Calibration Engine CLI")
console = Console()

_DEFAULT_DB = "data/mce.db"


def _db_path(db_opt: str) -> str:
    os.makedirs(os.path.dirname(db_opt) or ".", exist_ok=True)
    return db_opt


# ── generate ──


@app.command()
def generate(
    scenario: str = typer.Option("steady_cut", help="Scenario name"),
    days: Optional[int] = typer.Option(None, help="Override day count"),
    seed: int = typer.Option(42, help="Random seed"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db", help="Database path"),
) -> None:
    """Generate synthetic data and write to database."""
    key = scenario.replace("-", "_")
    if key not in SCENARIOS:
        console.print(f"[red]Unknown scenario: {scenario}[/red]")
        console.print(f"Available: {', '.join(SCENARIOS.keys())}")
        raise typer.Exit(1)

    base = SCENARIOS[key]
    overrides: dict = {"seed": seed}
    if days is not None:
        overrides["days"] = days
        # Recompute start_date to end on today with new day count
        overrides["start_date"] = date.today() - timedelta(days=days - 1)
    config = replace(base, **overrides)

    path = _db_path(db_path)
    generate_to_db(config, path)
    console.print(
        Panel(
            f"Generated [bold]{config.days}[/bold] days of [cyan]{config.scenario}[/cyan] data\n"
            f"Database: {path}",
            title="Generate",
        )
    )


# ── profile ──

profile_app = typer.Typer(help="User profile management")
app.add_typer(profile_app, name="profile")


@profile_app.command("set")
def profile_set(
    sex: str = typer.Option(..., help="male or female"),
    dob: str = typer.Option(..., help="Date of birth (YYYY-MM-DD)"),
    height: float = typer.Option(..., help="Height in cm"),
    region_ns: int = typer.Option(0, "--region-ns", help="0=South, 1=North"),
    region_ur: int = typer.Option(0, "--region-ur", help="0=Rural, 1=Urban"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Set user profile."""
    # Validate inputs
    errors: list[str] = []
    if sex not in ("male", "female"):
        errors.append(f'sex must be "male" or "female", got "{sex}"')
    try:
        dob_date = date.fromisoformat(dob)
        if dob_date >= date.today():
            errors.append(f"date of birth must be in the past, got {dob}")
    except ValueError:
        errors.append(f"invalid date format: {dob} (expected YYYY-MM-DD)")
    if height <= 0 or height > 300:
        errors.append(f"height must be between 0 and 300 cm, got {height}")
    if region_ns not in (0, 1):
        errors.append(f"region-ns must be 0 (South) or 1 (North), got {region_ns}")
    if region_ur not in (0, 1):
        errors.append(f"region-ur must be 0 (Rural) or 1 (Urban), got {region_ur}")
    if errors:
        for e in errors:
            console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    path = _db_path(db_path)
    conn = db.init_db(path)
    db.upsert_user_profile(conn, sex, dob, height, region_ns, region_ur)
    conn.close()
    console.print(Panel(f"Profile set: {sex}, {dob}, {height}cm", title="Profile"))


@profile_app.command("show")
def profile_show(
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Show user profile."""
    path = _db_path(db_path)
    conn = db.init_db(path)
    profile = db.get_user_profile(conn)
    conn.close()
    if profile is None:
        console.print("[yellow]No profile set[/yellow]")
        raise typer.Exit(1)
    table = Table(title="User Profile")
    table.add_column("Field")
    table.add_column("Value")
    for k, v in profile.items():
        table.add_row(str(k), str(v))
    console.print(table)


# ── compute ──


@app.command()
def compute(
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Run the computation pipeline."""
    path = _db_path(db_path)
    conn = db.init_db(path)

    # Check prerequisites before running the pipeline
    profile = db.get_user_profile(conn)
    row_count = len(db.get_daily_summaries(conn))
    conn.close()

    if row_count == 0:
        console.print("[yellow]No data to compute. Run 'mce generate' or 'mce import' first.[/yellow]")
        return

    if profile is None:
        console.print(
            "[bold red]Error:[/bold red] No user profile set. "
            "BMR cannot be calculated without sex, age, and height.\n"
            "Run: [bold]mce profile set --sex male --dob YYYY-MM-DD --height CM[/bold]"
        )
        raise typer.Exit(1)

    run_pipeline(path)

    conn = db.get_connection(path)
    rows = db.get_daily_summaries(conn)
    conn.close()

    intakes = [r["intake_inferred"] for r in rows if r.get("intake_inferred")]
    tdees = [r["tdee"] for r in rows if r.get("tdee")]
    weights = [r["w_smooth"] for r in rows if r.get("w_smooth")]

    avg_intake = sum(intakes) / len(intakes) if intakes else 0
    avg_tdee = sum(tdees) / len(tdees) if tdees else 0.0
    current_w = weights[-1] if weights else 0.0

    console.print(
        Panel(
            f"Avg Intake: [bold]{avg_intake:.0f}[/bold] kcal/d\n"
            f"Avg TDEE: [bold]{avg_tdee:.0f}[/bold] kcal/d\n"
            f"Current Weight: [bold]{current_w:.1f}[/bold] kg\n"
            f"Days computed: {len(rows)}",
            title="Computation Summary",
        )
    )

    if verbose:
        table = Table(title="Per-Day Summary")
        table.add_column("Date")
        table.add_column("W_smooth", justify="right")
        table.add_column("ΔW", justify="right")
        table.add_column("BMR", justify="right")
        table.add_column("TDEE", justify="right")
        table.add_column("Intake", justify="right")
        table.add_column("Phase")
        for r in rows:
            table.add_row(
                r["date"],
                f"{r['w_smooth']:.2f}" if r.get("w_smooth") else "-",
                f"{r['delta_w']:.4f}" if r.get("delta_w") is not None else "-",
                f"{r['bmr_estimate']:.0f}" if r.get("bmr_estimate") else "-",
                f"{r['tdee']:.0f}" if r.get("tdee") else "-",
                f"{r['intake_inferred']:.0f}" if r.get("intake_inferred") else "-",
                r.get("calibration_phase", "-"),
            )
        console.print(table)


# ── summary ──


@app.command()
def summary(
    days: int = typer.Option(14, help="Rolling window in days"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Show rolling summary statistics."""
    path = _db_path(db_path)
    conn = db.get_connection(path)
    rows = db.get_daily_summaries(conn)
    conn.close()

    recent = rows[-days:] if len(rows) > days else rows
    if not recent:
        console.print("[yellow]No data[/yellow]")
        return

    def _avg(key: str) -> str:
        vals = [r[key] for r in recent if r.get(key) is not None]
        return f"{sum(vals) / len(vals):.0f}" if vals else "-"

    console.print(
        Panel(
            f"Rolling {days}-day averages:\n"
            f"  Avg Intake:  [bold]{_avg('intake_inferred')}[/bold] kcal/d\n"
            f"  Avg TDEE:    [bold]{_avg('tdee')}[/bold] kcal/d\n"
            f"  Avg Steps:   [bold]{_avg('steps')}[/bold]\n"
            f"  Avg HR:      [bold]{_avg('avg_hr')}[/bold] bpm",
            title=f"Summary ({days} days)",
        )
    )


# ── strip ──


@app.command()
def strip(
    input_path: str = typer.Argument(..., help="Input Apple Health XML"),
    output: str = typer.Option("stripped_export.xml", "-o", help="Output path"),
    start: Optional[str] = typer.Option(None, help="Keep records from this date (YYYY-MM-DD)"),
    end: Optional[str] = typer.Option(None, help="Keep records up to this date (YYYY-MM-DD)"),
    keep_metadata: bool = typer.Option(False, help="Keep device metadata"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Strip Apple Health XML to only needed record types, optionally filtered by date."""
    if not Path(input_path).exists():
        console.print(f"[red]Error:[/red] File not found: {input_path}")
        raise typer.Exit(1)
    for label, val in [("start", start), ("end", end)]:
        if val is not None:
            try:
                date.fromisoformat(val)
            except ValueError:
                console.print(f"[red]Error:[/red] Invalid {label} date: {val} (expected YYYY-MM-DD)")
                raise typer.Exit(1)
    try:
        result = strip_health_export(
            input_path, output,
            keep_metadata=keep_metadata,
            start_date=start,
            end_date=end,
        )
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to process XML: {e}")
        raise typer.Exit(1)

    lines = [
        f"Original records: {result.original_records}",
        f"Kept: {result.kept_records}",
        f"Stripped (wrong type): {result.stripped_records}",
    ]
    if result.date_filtered_records > 0:
        lines.append(f"Filtered (outside date range): {result.date_filtered_records}")
    lines.append(f"Size: {result.original_size_bytes:,} → {result.output_size_bytes:,} bytes")
    if start or end:
        range_str = f"{start or '...'} to {end or '...'}"
        lines.append(f"Date range: {range_str}")
    console.print(Panel("\n".join(lines), title="Strip Summary"))


# ── import ──


@app.command("import")
def import_xml(
    xml_path: str = typer.Argument(..., help="Path to Apple Health XML"),
    start: Optional[str] = typer.Option(None, help="Start date (YYYY-MM-DD)"),
    end: Optional[str] = typer.Option(None, help="End date (YYYY-MM-DD)"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Import Apple Health XML into the database."""
    if not Path(xml_path).exists():
        console.print(f"[red]Error:[/red] File not found: {xml_path}")
        raise typer.Exit(1)
    for label, val in [("start", start), ("end", end)]:
        if val is not None:
            try:
                date.fromisoformat(val)
            except ValueError:
                console.print(f"[red]Error:[/red] Invalid {label} date: {val} (expected YYYY-MM-DD)")
                raise typer.Exit(1)

    path = _db_path(db_path)
    conn = db.init_db(path)

    try:
        result = parse_health_export(xml_path, start_date=start, end_date=end)
    except Exception as e:
        conn.close()
        console.print(f"[red]Error:[/red] Failed to parse XML: {e}")
        raise typer.Exit(1)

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

    conn.close()

    console.print(
        Panel(
            f"Parsed: {result.total_parsed} records\n"
            f"Skipped: {result.total_skipped} records\n"
            f"Days: {len(result.records)}",
            title="Import Summary",
        )
    )


# ── export ──


@app.command("export")
def export_csv(
    output: str = typer.Option("export.csv", "-o", help="Output CSV path"),
    start: Optional[str] = typer.Option(None, help="Start date (YYYY-MM-DD)"),
    end: Optional[str] = typer.Option(None, help="End date (YYYY-MM-DD)"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Export daily summaries to CSV."""
    path = _db_path(db_path)
    conn = db.get_connection(path)
    rows = db.get_daily_summaries(conn, start_date=start, end_date=end)
    conn.close()

    if not rows:
        console.print("[yellow]No data to export[/yellow]")
        return

    with open(output, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    console.print(f"[green]Exported {len(rows)} rows to {output}[/green]")


# ── delete ──


@app.command("delete")
def delete_data(
    all_data: bool = typer.Option(False, "--all", help="Delete ALL data (summaries, scans, profile)"),
    start: Optional[str] = typer.Option(None, help="Delete summaries from this date"),
    end: Optional[str] = typer.Option(None, help="Delete summaries up to this date"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Delete daily summary data, or all data with --all."""
    path = _db_path(db_path)
    conn = db.init_db(path)

    if all_data:
        if not yes:
            typer.confirm(
                "This will delete ALL data (daily summaries, DEXA scans, user profile). Continue?",
                abort=True,
            )
        counts = db.delete_all_data(conn)
        conn.close()
        total = sum(counts.values())
        console.print(
            Panel(
                "\n".join(f"  {table}: {n} rows" for table, n in counts.items()),
                title=f"Deleted {total} rows total",
            )
        )
    else:
        if start is None and end is None:
            if not yes:
                typer.confirm(
                    "This will delete ALL daily summary rows (no date filter). Continue?",
                    abort=True,
                )
        desc = "all dates"
        if start and end:
            desc = f"{start} to {end}"
        elif start:
            desc = f"from {start}"
        elif end:
            desc = f"up to {end}"

        count = db.delete_daily_summaries(conn, start_date=start, end_date=end)
        conn.close()
        console.print(f"[green]Deleted {count} daily summary rows ({desc})[/green]")


# ── serve ──


@app.command()
def serve(
    port: int = typer.Option(8000, help="Port number"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Start the FastAPI server."""
    import uvicorn

    os.environ["MCE_DB_PATH"] = _db_path(db_path)
    # Ensure DB is initialized
    conn = db.init_db(os.environ["MCE_DB_PATH"])
    conn.close()
    uvicorn.run("mce.api:app", host="0.0.0.0", port=port, reload=False)


# ── dexa subcommands (placeholder for Sprint 4) ──

dexa_app = typer.Typer(help="DEXA scan management")
app.add_typer(dexa_app, name="dexa")


@dexa_app.command("add")
def dexa_add(
    scan_date: str = typer.Option(..., "--date", help="Scan date (YYYY-MM-DD)"),
    fm: float = typer.Option(..., "--fm", help="Fat mass (kg)"),
    ffm: float = typer.Option(..., "--ffm", help="Fat-free mass (kg)"),
    bmc: float = typer.Option(..., "--bmc", help="Bone mineral content (kg)"),
    bf: float = typer.Option(..., "--bf", help="Body fat percentage"),
    notes: Optional[str] = typer.Option(None, help="Notes"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Add a DEXA scan."""
    # Validate inputs
    errors: list[str] = []
    try:
        sd = date.fromisoformat(scan_date)
        if sd > date.today():
            errors.append(f"scan date cannot be in the future: {scan_date}")
    except ValueError:
        errors.append(f"invalid date format: {scan_date} (expected YYYY-MM-DD)")
    if fm <= 0:
        errors.append(f"fat mass must be positive, got {fm}")
    if ffm <= 0:
        errors.append(f"fat-free mass must be positive, got {ffm}")
    if bmc <= 0:
        errors.append(f"bone mineral content must be positive, got {bmc}")
    if bmc >= ffm:
        errors.append(f"BMC ({bmc}) must be less than FFM ({ffm})")
    if bf < 3 or bf > 60:
        errors.append(f"body fat % must be between 3 and 60, got {bf}")
    if errors:
        for e in errors:
            console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    path = _db_path(db_path)
    conn = db.init_db(path)

    # Check for duplicate or out-of-order dates
    existing = db.get_dexa_scans(conn)
    if existing:
        latest = existing[-1]["scan_date"]
        if scan_date <= latest:
            conn.close()
            console.print(
                f"[red]Error:[/red] scan date must be after the latest scan ({latest})"
            )
            raise typer.Exit(1)

    db.insert_dexa_scan(
        conn,
        scan_date=scan_date,
        fat_mass_kg=fm,
        ffm_kg=ffm,
        bmc_kg=bmc,
        body_fat_pct=bf,
        notes=notes,
    )
    conn.close()
    console.print(
        Panel(f"DEXA scan added: {scan_date}\nBF%: {bf}  FM: {fm}kg  FFM: {ffm}kg", title="DEXA Scan")
    )


@dexa_app.command("list")
def dexa_list(
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """List all DEXA scans."""
    path = _db_path(db_path)
    conn = db.init_db(path)
    scans = db.get_dexa_scans(conn)
    conn.close()

    if not scans:
        console.print("[yellow]No DEXA scans recorded[/yellow]")
        return

    table = Table(title="DEXA Scans")
    table.add_column("Date")
    table.add_column("BF%", justify="right")
    table.add_column("FM (kg)", justify="right")
    table.add_column("FFM (kg)", justify="right")
    table.add_column("BMC (kg)", justify="right")
    for s in scans:
        table.add_row(
            s["scan_date"],
            f"{s['body_fat_pct']:.1f}",
            f"{s['fat_mass_kg']:.1f}",
            f"{s['ffm_kg']:.1f}",
            f"{s['bmc_kg']:.1f}",
        )
    console.print(table)


@dexa_app.command("show")
def dexa_show(
    scan_date: str = typer.Argument(..., help="Scan date"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Show details of a single DEXA scan."""
    path = _db_path(db_path)
    conn = db.init_db(path)
    scan = db.get_dexa_scan(conn, scan_date)
    conn.close()

    if scan is None:
        console.print(f"[red]No scan found for {scan_date}[/red]")
        raise typer.Exit(1)

    table = Table(title=f"DEXA Scan: {scan_date}")
    table.add_column("Field")
    table.add_column("Value")
    for k, v in scan.items():
        table.add_row(str(k), str(v) if v is not None else "-")
    console.print(table)


@dexa_app.command("delete")
def dexa_delete(
    scan_date: str = typer.Argument(..., help="Scan date to delete"),
    db_path: str = typer.Option(_DEFAULT_DB, "--db"),
) -> None:
    """Delete a DEXA scan."""
    path = _db_path(db_path)
    conn = db.init_db(path)
    scan = db.get_dexa_scan(conn, scan_date)
    if scan is None:
        console.print(f"[red]No scan found for {scan_date}[/red]")
        conn.close()
        raise typer.Exit(1)
    db.delete_dexa_scan(conn, scan_date)
    conn.close()
    console.print(f"[green]Deleted scan: {scan_date}[/green]")
