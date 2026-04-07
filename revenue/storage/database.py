"""
database.py — SQLite connection management and schema initialisation.

On first call to init_db() the schema is created and existing ATC config JSON
files from the configuration/ folder are auto-registered in atc_config_registry.
"""

import glob
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from revenue.core.config import ATC_CONFIG_FILENAME_PATTERN, CONFIGURATION_PATH


@contextmanager
def get_connection(db_path: str):
    """
    Context manager that opens a WAL-mode SQLite connection and commits/rolls
    back automatically.

    Usage::

        with get_connection(DB_PATH) as conn:
            conn.execute("SELECT ...")
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str, configuration_path: str = CONFIGURATION_PATH) -> None:
    """
    Create all tables (if they don't exist) and auto-register existing ATC
    config JSON files from the configuration/ folder.

    Args:
        db_path:            Path to the SQLite database file.
        configuration_path: Root of the configuration/ directory.
    """
    schema_path = Path(__file__).parent / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    with get_connection(db_path) as conn:
        conn.executescript(schema_sql)

    _auto_register_atc_configs(db_path, configuration_path)


# ── Internal helpers ──────────────────────────────────────────────────────────

def _auto_register_atc_configs(db_path: str, configuration_path: str) -> None:
    """
    Scan configuration/{corridor}/*-atc-main-configuration-*.json and register
    each file in atc_config_registry using the trailing suffix as the type_name.

    e.g. "I285-atc-main-configuration-R2R20.json" → type_name="R2R20", corridor="I285"

    Existing entries are skipped (INSERT OR IGNORE).
    """
    pattern = os.path.join(configuration_path, "**", ATC_CONFIG_FILENAME_PATTERN)
    files = glob.glob(pattern, recursive=True)

    if not files:
        return

    with get_connection(db_path) as conn:
        for fpath in files:
            fname = os.path.basename(fpath)
            # Extract type_name: last segment before ".json" after final "-"
            match = re.search(r"-atc-main-configuration-(.+)\.json$", fname, re.IGNORECASE)
            if not match:
                continue
            type_name = match.group(1)

            # Infer corridor from parent folder name
            corridor = os.path.basename(os.path.dirname(fpath))

            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    config_json = json.dumps(json.load(f))
            except (json.JSONDecodeError, OSError):
                continue

            conn.execute(
                """
                INSERT OR IGNORE INTO atc_config_registry
                    (type_name, corridor, description, config_json)
                VALUES (?, ?, ?, ?)
                """,
                (type_name, corridor, f"Auto-registered from {fname}", config_json),
            )
