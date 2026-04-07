"""
run_revenue_watcher.py — Entry point for the revenue automation daemon.

Usage:
    python run_revenue_watcher.py --project i285
    python run_revenue_watcher.py --project i24

The project key must match an entry in projects.yaml. All paths are read from
projects.yaml but can be overridden with environment variables:
    MODEL_RUNS_PATH, DB_PATH, CONFIGURATION_PATH, POLLING_INTERVAL
"""

import argparse
import os
import sys

# ── Parse --project BEFORE importing revenue.core.config ─────────────────────
# config.py reads PROJECT from os.environ at import time, so this must come first.
_parser = argparse.ArgumentParser(description="Revenue automation watcher daemon")
_parser.add_argument(
    "--project",
    required=True,
    help="Project key from projects.yaml (e.g. i24, i285)",
)
_args = _parser.parse_args()
os.environ["PROJECT"] = _args.project

# ── Now safe to import everything that depends on config ──────────────────────
_project_root = os.path.dirname(os.path.abspath(__file__))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import logging

from revenue.core.config import CONFIGURATION_PATH, DB_PATH, MODEL_RUNS_PATH, POLLING_INTERVAL
from revenue.storage.database import init_db
from revenue.watcher import polling_loop

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("revenue_watcher")


def main() -> None:
    logger.info("=== Revenue Automation System ===")
    logger.info("Project         : %s", _args.project)
    logger.info("ModelRuns path  : %s", MODEL_RUNS_PATH)
    logger.info("Database path   : %s", DB_PATH)
    logger.info("Config path     : %s", CONFIGURATION_PATH)
    logger.info("Poll interval   : %ss", POLLING_INTERVAL)

    if not os.path.isdir(MODEL_RUNS_PATH):
        logger.warning(
            "ModelRuns folder does not exist yet: %s — will retry each cycle.",
            MODEL_RUNS_PATH,
        )

    logger.info("Initialising database...")
    init_db(DB_PATH, CONFIGURATION_PATH)
    logger.info("Database ready: %s", DB_PATH)

    polling_loop(
        model_runs_path=MODEL_RUNS_PATH,
        db_path=DB_PATH,
        polling_interval=POLLING_INTERVAL,
    )


if __name__ == "__main__":
    main()
