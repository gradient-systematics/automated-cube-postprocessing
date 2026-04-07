"""
config.py — Project-wide constants for the revenue automation watcher.

Project-specific values (time periods, years, vehicle classes, paths) are loaded
from projects.yaml at the project root based on the PROJECT environment variable.

Set PROJECT via the --project argument when starting the watcher:
    python run_revenue_watcher.py --project i285

Paths in projects.yaml can be overridden with environment variables:
    MODEL_RUNS_PATH, DB_PATH, CONFIGURATION_PATH, POLLING_INTERVAL
"""

import os

import yaml

# ── Project selection ─────────────────────────────────────────────────────────
_project = os.environ.get("PROJECT", "").strip().lower()

if not _project:
    raise EnvironmentError(
        "PROJECT environment variable is not set. "
        "Start the watcher with: python run_revenue_watcher.py --project <key>"
    )

# ── Load projects.yaml ────────────────────────────────────────────────────────
_project_root  = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_projects_file = os.path.join(_project_root, "projects.yaml")

if not os.path.isfile(_projects_file):
    raise FileNotFoundError(f"projects.yaml not found at: {_projects_file}")

with open(_projects_file, encoding="utf-8") as _f:
    _all = yaml.safe_load(_f).get("projects", {})

if _project not in _all:
    raise KeyError(
        f"Project '{_project}' not found in projects.yaml. "
        f"Available: {list(_all.keys())}"
    )

_cfg = _all[_project]


def _resolve(path: str) -> str:
    """Return path as-is if absolute, otherwise join with project root."""
    return path if os.path.isabs(path) else os.path.join(_project_root, path)


# ── Project-specific constants (from projects.yaml) ───────────────────────────
TIME_PERIODS     = _cfg["time_periods"]
VALID_YEARS      = _cfg["valid_years"]
VEHICLE_CLASSES  = _cfg["vehicle_classes"]
TOLL_VOLUME_COLS = _cfg["toll_volume_cols"]

# ── Paths (projects.yaml values, overridable via env vars) ────────────────────
MODEL_RUNS_PATH    = os.environ.get("MODEL_RUNS_PATH",    _resolve(_cfg["model_runs_path"]))
DB_PATH            = os.environ.get("DB_PATH",            _resolve(_cfg["db_path"]))
CONFIGURATION_PATH = os.environ.get("CONFIGURATION_PATH", _resolve(_cfg["configuration_path"]))

# ── Static constants ──────────────────────────────────────────────────────────
TOLL_VOLUME_ENTRY_COL   = "ENTRY"
TOLL_VOLUME_EXIT_COL    = "EXIT"

LOADED_NETWORK_FILENAME = "loaded_network.csv"
TOLL_VOLUME_FILENAME    = "toll_volume.csv"
MANIFEST_FILENAME       = "manifest.json"

POLLING_INTERVAL = int(os.environ.get("POLLING_INTERVAL", "10"))

ATC_CONFIG_FILENAME_PATTERN = "*-atc-main-configuration-*.json"
# The type_name is extracted as the last segment after the final "-" before ".json"
# e.g. "I285-atc-main-configuration-R2R20.json" → type_name = "R2R20"
