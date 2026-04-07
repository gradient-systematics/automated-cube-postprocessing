"""
watcher.py — Polling daemon that watches ModelRuns/ for new run folders.

Scanning strategy:
    Every POLLING_INTERVAL seconds, walk the ModelRuns/ tree looking for leaf
    folders at depth 3 (scenario_id / year / time_period).  A folder is
    processed if it has not already been successfully completed, OR if its
    manifest.json has appeared since the last cycle (waiting_manifest → process).

Designed to match the existing summarizer.py polling pattern for consistency.
"""

from __future__ import annotations

import os
import time
import logging

from revenue.core.config import DB_PATH, MODEL_RUNS_PATH, POLLING_INTERVAL
from revenue.pipeline.processor import process_run
from revenue.storage.database import get_connection
from revenue.storage import repository as repo

logger = logging.getLogger(__name__)


def discover_run_folders(model_runs_path: str) -> list[str]:
    """
    Walk model_runs_path and return all folders at exactly depth 3:
        {model_runs_path}/{scenario_id}/{year}/{time_period}/

    Skips hidden folders (starting with ".").
    """
    folders = []
    if not os.path.isdir(model_runs_path):
        return folders

    for scenario_id in os.listdir(model_runs_path):
        if scenario_id.startswith("."):
            continue
        scenario_path = os.path.join(model_runs_path, scenario_id)
        if not os.path.isdir(scenario_path):
            continue

        for year_str in os.listdir(scenario_path):
            if year_str.startswith("."):
                continue
            year_path = os.path.join(scenario_path, year_str)
            if not os.path.isdir(year_path):
                continue

            for period in os.listdir(year_path):
                if period.startswith("."):
                    continue
                period_path = os.path.join(year_path, period)
                if os.path.isdir(period_path):
                    folders.append(period_path)

    return folders


def should_process(folder_path: str, db_path: str) -> bool:
    """
    Return True if a folder should be processed (or re-evaluated).

    Rules:
    - Never re-process a folder already marked 'complete'.
    - Always process folders not yet in the DB.
    - Re-process 'waiting_manifest' folders (manifest may have been added).
    - Re-process 'error' folders (files may have been fixed).
    """
    from revenue.pipeline.validator import parse_folder_path
    parsed = parse_folder_path(folder_path)
    if parsed is None:
        return False

    scenario_id, year, time_period = parsed

    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT status FROM scenario_runs
            WHERE scenario_id=? AND year=? AND time_period=? AND is_active=1
            """,
            (scenario_id, year, time_period),
        ).fetchone()

    if row is None:
        return True  # not yet registered
    return row["status"] in ("waiting_manifest", "error", "pending", "processing")


def polling_loop(
    model_runs_path: str = MODEL_RUNS_PATH,
    db_path: str = DB_PATH,
    polling_interval: int = POLLING_INTERVAL,
) -> None:
    """
    Main daemon loop — never returns under normal operation.

    On each cycle:
    1. Discover all run folders in ModelRuns/.
    2. For each folder that needs processing, call process_run().
    3. Sleep for polling_interval seconds.
    """
    logger.info("Revenue watcher started.")
    logger.info("Watching: %s", model_runs_path)
    logger.info("Database: %s", db_path)
    logger.info("Poll interval: %ss", polling_interval)

    while True:
        try:
            folders = discover_run_folders(model_runs_path)
            logger.debug("Discovered %d run folders", len(folders))

            for folder in folders:
                try:
                    if should_process(folder, db_path):
                        logger.info("Processing: %s", folder)
                        status = process_run(folder, db_path)
                        logger.info("→ %s: %s", os.path.basename(folder), status)
                except Exception as exc:
                    logger.exception("Unexpected error for %s: %s", folder, exc)

        except Exception as exc:
            logger.exception("Error in watcher main loop: %s", exc)

        time.sleep(polling_interval)
