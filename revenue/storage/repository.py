"""
repository.py — All database read/write operations for the revenue system.

All functions accept an open sqlite3.Connection obtained via get_connection().
No function opens its own connection; the caller controls the transaction scope.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from revenue.core.config import TIME_PERIODS


# ─── Config registry ──────────────────────────────────────────────────────────

def register_route_config(
    conn: sqlite3.Connection,
    type_name: str,
    config_json: str,
    corridor: str = "",
    description: str = "",
) -> None:
    """Insert or replace a route config entry in route_config_registry."""
    conn.execute(
        """
        INSERT INTO route_config_registry (type_name, corridor, description, config_json)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(type_name) DO UPDATE SET
            corridor    = excluded.corridor,
            description = excluded.description,
            config_json = excluded.config_json
        """,
        (type_name, corridor, description, config_json),
    )


def register_atc_config(
    conn: sqlite3.Connection,
    type_name: str,
    config_json: str,
    corridor: str = "",
    description: str = "",
) -> None:
    """Insert or replace an ATC config entry in atc_config_registry."""
    conn.execute(
        """
        INSERT INTO atc_config_registry (type_name, corridor, description, config_json)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(type_name) DO UPDATE SET
            corridor    = excluded.corridor,
            description = excluded.description,
            config_json = excluded.config_json
        """,
        (type_name, corridor, description, config_json),
    )


def get_route_config(conn: sqlite3.Connection, type_name: str) -> Optional[str]:
    """Return config_json for the given route config type, or None if not found."""
    row = conn.execute(
        "SELECT config_json FROM route_config_registry WHERE type_name = ?", (type_name,)
    ).fetchone()
    return row["config_json"] if row else None


def get_atc_config(conn: sqlite3.Connection, type_name: str) -> Optional[str]:
    """Return config_json for the given ATC config type, or None if not found."""
    row = conn.execute(
        "SELECT config_json FROM atc_config_registry WHERE type_name = ?", (type_name,)
    ).fetchone()
    return row["config_json"] if row else None


def get_all_route_config_types(conn: sqlite3.Connection) -> List[Dict]:
    """Return list of {type_name, corridor, description} for all route configs."""
    rows = conn.execute(
        "SELECT type_name, corridor, description, created_at FROM route_config_registry ORDER BY type_name"
    ).fetchall()
    return [dict(r) for r in rows]


def get_all_atc_config_types(conn: sqlite3.Connection) -> List[Dict]:
    """Return list of {type_name, corridor, description} for all ATC configs."""
    rows = conn.execute(
        "SELECT type_name, corridor, description, created_at FROM atc_config_registry ORDER BY type_name"
    ).fetchall()
    return [dict(r) for r in rows]


# ─── Scenario runs ────────────────────────────────────────────────────────────

def get_next_version(conn: sqlite3.Connection, scenario_id: str, year: int, time_period: str) -> int:
    """Return version number to use for a new run (max existing + 1, or 1)."""
    row = conn.execute(
        "SELECT MAX(version) AS mv FROM scenario_runs WHERE scenario_id=? AND year=? AND time_period=?",
        (scenario_id, year, time_period),
    ).fetchone()
    return (row["mv"] or 0) + 1


def deactivate_prior_versions(
    conn: sqlite3.Connection, scenario_id: str, year: int, time_period: str
) -> None:
    """Mark all prior versions of a run as inactive."""
    conn.execute(
        "UPDATE scenario_runs SET is_active=0, updated_at=? WHERE scenario_id=? AND year=? AND time_period=?",
        (datetime.now().isoformat(), scenario_id, year, time_period),
    )


def upsert_run(
    conn: sqlite3.Connection,
    scenario_id: str,
    year: int,
    time_period: str,
    status: str,
    loaded_network_path: str = "",
    toll_volume_path: str = "",
    manifest_path: str = "",
    route_config_type: str = "",
    atc_config_type: str = "",
    error_message: str = "",
) -> int:
    """
    Insert a new scenario run row and return its id.

    If a run for (scenario_id, year, time_period) already exists it is
    superseded: prior versions are deactivated and a new version is inserted.
    """
    deactivate_prior_versions(conn, scenario_id, year, time_period)
    version = get_next_version(conn, scenario_id, year, time_period)
    now = datetime.now().isoformat()
    cursor = conn.execute(
        """
        INSERT INTO scenario_runs
            (scenario_id, year, time_period, version, is_active, status,
             loaded_network_path, toll_volume_path, manifest_path,
             route_config_type, atc_config_type, error_message,
             created_at, updated_at)
        VALUES (?,?,?,?,1,?,?,?,?,?,?,?,?,?)
        """,
        (
            scenario_id, year, time_period, version, status,
            loaded_network_path, toll_volume_path, manifest_path,
            route_config_type, atc_config_type, error_message,
            now, now,
        ),
    )
    return cursor.lastrowid


def update_run_status(
    conn: sqlite3.Connection,
    run_id: int,
    status: str,
    error_message: str = "",
) -> None:
    """Update the status (and optional error) of an existing run."""
    now = datetime.now().isoformat()
    processed_at = now if status == "complete" else None
    conn.execute(
        "UPDATE scenario_runs SET status=?, error_message=?, updated_at=?, processed_at=? WHERE id=?",
        (status, error_message, now, processed_at, run_id),
    )


def get_run_id(
    conn: sqlite3.Connection, scenario_id: str, year: int, time_period: str
) -> Optional[int]:
    """Return the active run id for a given (scenario_id, year, time_period), or None."""
    row = conn.execute(
        "SELECT id FROM scenario_runs WHERE scenario_id=? AND year=? AND time_period=? AND is_active=1",
        (scenario_id, year, time_period),
    ).fetchone()
    return row["id"] if row else None


def get_runs_by_status(conn: sqlite3.Connection, status: str) -> List[Dict]:
    """Return all active runs matching the given status."""
    rows = conn.execute(
        """
        SELECT id, scenario_id, year, time_period, version, status,
               manifest_path, route_config_type, atc_config_type, error_message,
               created_at, updated_at, processed_at
        FROM scenario_runs
        WHERE status=? AND is_active=1
        ORDER BY scenario_id, year, time_period
        """,
        (status,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_all_active_runs(conn: sqlite3.Connection) -> List[Dict]:
    """Return all active scenario runs."""
    rows = conn.execute(
        """
        SELECT id, scenario_id, year, time_period, version, status,
               route_config_type, atc_config_type, error_message,
               created_at, updated_at, processed_at
        FROM scenario_runs WHERE is_active=1
        ORDER BY scenario_id, year, time_period
        """
    ).fetchall()
    return [dict(r) for r in rows]


def run_already_processed(
    conn: sqlite3.Connection, scenario_id: str, year: int, time_period: str, folder_path: str
) -> bool:
    """
    Return True if an active complete run already exists for this folder path.
    Used by the watcher to skip already-finished folders.
    """
    row = conn.execute(
        """
        SELECT id FROM scenario_runs
        WHERE scenario_id=? AND year=? AND time_period=? AND is_active=1
              AND status='complete' AND loaded_network_path LIKE ?
        """,
        (scenario_id, year, time_period, f"{folder_path}%"),
    ).fetchone()
    return row is not None


# ─── Capture rate results ─────────────────────────────────────────────────────

def store_capture_rate_results(conn: sqlite3.Connection, run_id: int, rows: List[Dict]) -> None:
    """
    Bulk-insert capture rate rows.

    Each dict must have keys: gantry_location, section_number, direction,
    corridor, gp_volume, hov_volume, cd_volume, el_volume, total_volume, capture_rate.
    """
    conn.execute("DELETE FROM capture_rate_results WHERE run_id=?", (run_id,))
    conn.executemany(
        """
        INSERT INTO capture_rate_results
            (run_id, gantry_location, section_number, direction, corridor,
             gp_volume, hov_volume, cd_volume, el_volume, total_volume, capture_rate)
        VALUES (:run_id,:gantry_location,:section_number,:direction,:corridor,
                :gp_volume,:hov_volume,:cd_volume,:el_volume,:total_volume,:capture_rate)
        """,
        [{**r, "run_id": run_id} for r in rows],
    )


def get_capture_rate_results(conn: sqlite3.Connection, run_id: int) -> List[Dict]:
    rows = conn.execute(
        "SELECT * FROM capture_rate_results WHERE run_id=? ORDER BY section_number, direction",
        (run_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ─── Revenue path results ─────────────────────────────────────────────────────

def store_revenue_paths(conn: sqlite3.Connection, run_id: int, df: pd.DataFrame) -> None:
    """
    Bulk-insert per-path per-class revenue rows from a DataFrame.

    Expected columns: entry_ramp_id, exit_ramp_id, vehicle_class, volume, toll_rate, revenue
    """
    conn.execute("DELETE FROM revenue_path_results WHERE run_id=?", (run_id,))
    records = df.assign(run_id=run_id)[
        ["run_id", "entry_ramp_id", "exit_ramp_id", "vehicle_class", "volume", "toll_rate", "revenue"]
    ].to_dict("records")
    conn.executemany(
        """
        INSERT INTO revenue_path_results
            (run_id, entry_ramp_id, exit_ramp_id, vehicle_class, volume, toll_rate, revenue)
        VALUES (:run_id,:entry_ramp_id,:exit_ramp_id,:vehicle_class,:volume,:toll_rate,:revenue)
        """,
        records,
    )


# ─── Period summary ───────────────────────────────────────────────────────────

def upsert_period_summary(
    conn: sqlite3.Connection,
    run_id: int,
    scenario_id: str,
    year: int,
    time_period: str,
    totals: Dict[str, float],
) -> None:
    """
    Insert or replace the period-level revenue summary.

    totals keys: total_revenue, total_trips, sov_revenue, hov_revenue,
                 lgv_revenue, mt_revenue, ht_revenue
    """
    conn.execute(
        """
        INSERT INTO revenue_period_summary
            (run_id, scenario_id, year, time_period,
             total_revenue, total_trips,
             sov_revenue, hov_revenue, lgv_revenue, mt_revenue, ht_revenue)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(run_id) DO UPDATE SET
            total_revenue = excluded.total_revenue,
            total_trips   = excluded.total_trips,
            sov_revenue   = excluded.sov_revenue,
            hov_revenue   = excluded.hov_revenue,
            lgv_revenue   = excluded.lgv_revenue,
            mt_revenue    = excluded.mt_revenue,
            ht_revenue    = excluded.ht_revenue
        """,
        (
            run_id, scenario_id, year, time_period,
            totals.get("total_revenue", 0.0),
            totals.get("total_trips", 0.0),
            totals.get("sov_revenue", 0.0),
            totals.get("hov_revenue", 0.0),
            totals.get("lgv_revenue", 0.0),
            totals.get("mt_revenue", 0.0),
            totals.get("ht_revenue", 0.0),
        ),
    )


def get_period_summaries(conn: sqlite3.Connection, scenario_id: str, year: int) -> List[Dict]:
    """Return all period summaries for a (scenario_id, year), active runs only."""
    rows = conn.execute(
        """
        SELECT rps.*
        FROM revenue_period_summary rps
        JOIN scenario_runs sr ON sr.id = rps.run_id
        WHERE rps.scenario_id=? AND rps.year=? AND sr.is_active=1
        ORDER BY rps.time_period
        """,
        (scenario_id, year),
    ).fetchall()
    return [dict(r) for r in rows]


# ─── Year summary ─────────────────────────────────────────────────────────────

def upsert_year_summary(conn: sqlite3.Connection, scenario_id: str, year: int) -> None:
    """
    Recompute and upsert the yearly revenue summary from all active complete
    period summaries for (scenario_id, year).

    Called after every successful period processing.
    """
    rows = conn.execute(
        """
        SELECT rps.time_period,
               rps.total_revenue, rps.total_trips,
               rps.sov_revenue, rps.hov_revenue, rps.lgv_revenue,
               rps.mt_revenue, rps.ht_revenue
        FROM revenue_period_summary rps
        JOIN scenario_runs sr ON sr.id = rps.run_id
        WHERE rps.scenario_id=? AND rps.year=? AND sr.is_active=1 AND sr.status='complete'
        """,
        (scenario_id, year),
    ).fetchall()

    if not rows:
        return

    completed_periods = {r["time_period"] for r in rows}
    missing_periods = [p for p in TIME_PERIODS if p not in completed_periods]

    totals: Dict[str, float] = {
        "total_revenue": 0.0, "total_trips": 0.0,
        "sov_revenue": 0.0, "hov_revenue": 0.0, "lgv_revenue": 0.0,
        "mt_revenue": 0.0, "ht_revenue": 0.0,
    }
    for r in rows:
        for key in totals:
            totals[key] += r[key] or 0.0

    now = datetime.now().isoformat()
    conn.execute(
        """
        INSERT INTO revenue_year_summary
            (scenario_id, year, total_revenue, sov_revenue, hov_revenue,
             lgv_revenue, mt_revenue, ht_revenue, total_trips,
             processed_period_count, is_complete, missing_periods, last_updated)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(scenario_id, year) DO UPDATE SET
            total_revenue          = excluded.total_revenue,
            sov_revenue            = excluded.sov_revenue,
            hov_revenue            = excluded.hov_revenue,
            lgv_revenue            = excluded.lgv_revenue,
            mt_revenue             = excluded.mt_revenue,
            ht_revenue             = excluded.ht_revenue,
            total_trips            = excluded.total_trips,
            processed_period_count = excluded.processed_period_count,
            is_complete            = excluded.is_complete,
            missing_periods        = excluded.missing_periods,
            last_updated           = excluded.last_updated
        """,
        (
            scenario_id, year,
            totals["total_revenue"], totals["sov_revenue"], totals["hov_revenue"],
            totals["lgv_revenue"], totals["mt_revenue"], totals["ht_revenue"],
            totals["total_trips"],
            len(completed_periods),
            1 if not missing_periods else 0,
            json.dumps(missing_periods),
            now,
        ),
    )


def get_year_summary(conn: sqlite3.Connection, scenario_id: str, year: int) -> Optional[Dict]:
    row = conn.execute(
        "SELECT * FROM revenue_year_summary WHERE scenario_id=? AND year=?",
        (scenario_id, year),
    ).fetchone()
    return dict(row) if row else None


def get_all_year_summaries(conn: sqlite3.Connection) -> List[Dict]:
    rows = conn.execute(
        "SELECT * FROM revenue_year_summary ORDER BY scenario_id, year"
    ).fetchall()
    return [dict(r) for r in rows]


def get_distinct_scenarios(conn: sqlite3.Connection) -> List[str]:
    rows = conn.execute(
        "SELECT DISTINCT scenario_id FROM scenario_runs WHERE is_active=1 ORDER BY scenario_id"
    ).fetchall()
    return [r["scenario_id"] for r in rows]
