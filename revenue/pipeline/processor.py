"""
processor.py — Orchestrates the full processing pipeline for one run folder.

process_run() is the main entry point called by the watcher daemon.

Steps:
    1. Validate folder (files + manifest)
    2. Register / update run in DB
    3. If not fully valid, update status and return
    4. Fetch configs from DB registry
    5. Compute capture rate
    6. Compute revenue
    7. Store all results
    8. Update yearly aggregation
    9. Mark run as 'complete'
"""

from __future__ import annotations

import logging
import os
import traceback
from typing import Optional

from revenue.core.config import DB_PATH
from revenue.core.exceptions import ConfigTypeNotFoundError, ProcessingError
from revenue.pipeline.capture_rate import compute_capture_rate
from revenue.pipeline.revenue import compute_revenue
from revenue.pipeline.validator import parse_folder_path, validate_run_folder
from revenue.storage.database import get_connection
from revenue.storage import repository as repo

logger = logging.getLogger(__name__)


def process_run(folder_path: str, db_path: str = DB_PATH) -> str:
    """
    Process one run folder end-to-end.

    Args:
        folder_path: Absolute path to .../ModelRuns/{scenario_id}/{year}/{time_period}/
        db_path:     Path to the SQLite database.

    Returns:
        Final status string: 'complete', 'waiting_manifest', or 'error'.
    """
    folder_path = os.path.normpath(folder_path)
    logger.info("Processing folder: %s", folder_path)

    # ── Parse folder path for scenario metadata ───────────────────────────────
    parsed = parse_folder_path(folder_path)
    if parsed is None:
        logger.error("Cannot parse scenario metadata from path: %s", folder_path)
        return "error"

    scenario_id, year, time_period = parsed

    # ── Step 1: Validate ──────────────────────────────────────────────────────
    validation = validate_run_folder(folder_path)

    if validation.status == "waiting_manifest":
        with get_connection(db_path) as conn:
            _ensure_run_registered(
                conn, scenario_id, year, time_period,
                "waiting_manifest", validation
            )
        logger.info(
            "%s/%s/%s — waiting for manifest.json", scenario_id, year, time_period
        )
        return "waiting_manifest"

    if validation.status == "error":
        with get_connection(db_path) as conn:
            _ensure_run_registered(
                conn, scenario_id, year, time_period,
                "error", validation, error_message=validation.error_message
            )
        logger.error(
            "%s/%s/%s — validation error: %s",
            scenario_id, year, time_period, validation.error_message
        )
        return "error"

    # status == "ok"
    manifest = validation.manifest

    # ── Step 2: Register run and fetch config JSONs from DB ───────────────────
    try:
        with get_connection(db_path) as conn:
            run_id = repo.upsert_run(
                conn,
                scenario_id=scenario_id,
                year=year,
                time_period=time_period,
                status="processing",
                loaded_network_path=validation.loaded_network_path,
                toll_volume_path=validation.toll_volume_path,
                manifest_path=validation.manifest_path,
                route_config_type=manifest.route_config_type,
                atc_config_type=manifest.atc_config_type,
            )

            atc_config_json   = repo.get_atc_config(conn, manifest.atc_config_type)
            route_config_json = repo.get_route_config(conn, manifest.route_config_type)

        if atc_config_json is None:
            raise ConfigTypeNotFoundError(
                f"atc_config_type '{manifest.atc_config_type}' not found in registry. "
                "Register it via the Config Registry page in the Streamlit UI."
            )
        if route_config_json is None:
            raise ConfigTypeNotFoundError(
                f"route_config_type '{manifest.route_config_type}' not found in registry. "
                "Register it via the Config Registry page in the Streamlit UI."
            )

    except Exception as exc:
        msg = f"Setup error: {exc}"
        logger.error("%s/%s/%s — %s", scenario_id, year, time_period, msg)
        with get_connection(db_path) as conn:
            existing_id = repo.get_run_id(conn, scenario_id, year, time_period)
            if existing_id:
                repo.update_run_status(conn, existing_id, "error", msg)
        return "error"

    # ── Steps 3–7: Compute and store ──────────────────────────────────────────
    try:
        # Capture rate
        logger.info("%s/%s/%s — computing capture rate", scenario_id, year, time_period)
        atc_output_csv = os.path.join(folder_path, f"{time_period}_atc_summary.csv")
        capture_rows = compute_capture_rate(
            loaded_network_path=validation.loaded_network_path,
            atc_config_json=atc_config_json,
            time_period=time_period,
            output_csv_path=atc_output_csv,
        )

        # Revenue
        logger.info("%s/%s/%s — computing revenue", scenario_id, year, time_period)
        path_df, period_totals = compute_revenue(
            toll_volume_path=validation.toll_volume_path,
            manifest=manifest,
            route_config_json=route_config_json,
        )

        # Store results
        with get_connection(db_path) as conn:
            repo.store_capture_rate_results(conn, run_id, capture_rows)
            repo.store_revenue_paths(conn, run_id, path_df)
            repo.upsert_period_summary(
                conn, run_id, scenario_id, year, time_period, period_totals
            )
            repo.upsert_year_summary(conn, scenario_id, year)
            repo.update_run_status(conn, run_id, "complete")

        logger.info(
            "%s/%s/%s — complete. Total revenue: $%.2f",
            scenario_id, year, time_period, period_totals.get("total_revenue", 0)
        )
        return "complete"

    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        logger.error(
            "%s/%s/%s — processing failed: %s\n%s",
            scenario_id, year, time_period, msg, traceback.format_exc()
        )
        with get_connection(db_path) as conn:
            repo.update_run_status(conn, run_id, "error", msg)
        return "error"


# ── Internal helpers ──────────────────────────────────────────────────────────

def _ensure_run_registered(
    conn,
    scenario_id: str,
    year: int,
    time_period: str,
    status: str,
    validation,
    error_message: str = "",
) -> Optional[int]:
    """Register a run if it doesn't already exist with the given status."""
    existing_id = repo.get_run_id(conn, scenario_id, year, time_period)
    if existing_id:
        repo.update_run_status(conn, existing_id, status, error_message)
        return existing_id

    return repo.upsert_run(
        conn,
        scenario_id=scenario_id,
        year=year,
        time_period=time_period,
        status=status,
        loaded_network_path=validation.loaded_network_path or "",
        toll_volume_path=validation.toll_volume_path or "",
        manifest_path=validation.manifest_path or "",
        error_message=error_message or validation.error_message,
    )
