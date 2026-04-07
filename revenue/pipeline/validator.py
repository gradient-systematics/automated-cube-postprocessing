"""
validator.py — Validates a run folder before processing begins.

validate_run_folder() returns a ValidationResult dataclass that tells the
processor what to do next (process, wait for manifest, or error out).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Optional

from pydantic import ValidationError

from revenue.core.config import (
    LOADED_NETWORK_FILENAME,
    MANIFEST_FILENAME,
    TOLL_VOLUME_FILENAME,
)
from revenue.core.exceptions import ManifestMissingError, ManifestValidationError
from revenue.core.models import ManifestSchema


@dataclass
class ValidationResult:
    """Outcome of validating a run folder."""

    is_valid: bool = False
    status: str = "pending"          # pending | waiting_manifest | error | ok
    manifest: Optional[ManifestSchema] = None
    loaded_network_path: str = ""
    toll_volume_path: str = ""
    manifest_path: str = ""
    error_message: str = ""
    missing_files: list = field(default_factory=list)


def validate_run_folder(folder_path: str) -> ValidationResult:
    """
    Validate the contents of a run folder.

    Checks performed (in order):
    1. The folder itself exists.
    2. loaded_network.csv is present.
    3. toll_volume.csv is present.
    4. manifest.json is present → if not, returns status='waiting_manifest'.
    5. manifest.json is valid JSON.
    6. manifest.json passes ManifestSchema validation.

    Returns:
        ValidationResult with status one of:
            'ok'               — all files present and manifest valid
            'waiting_manifest' — CSVs present but manifest.json missing
            'error'            — file missing (other than manifest) or invalid
    """
    result = ValidationResult()

    # 1. Folder exists
    if not os.path.isdir(folder_path):
        result.status = "error"
        result.error_message = f"Folder does not exist: {folder_path}"
        return result

    loaded_network_path = os.path.join(folder_path, LOADED_NETWORK_FILENAME)
    toll_volume_path    = os.path.join(folder_path, TOLL_VOLUME_FILENAME)
    manifest_path       = os.path.join(folder_path, MANIFEST_FILENAME)

    result.loaded_network_path = loaded_network_path
    result.toll_volume_path    = toll_volume_path
    result.manifest_path       = manifest_path

    # 2 & 3. Required CSV files
    missing = []
    if not os.path.isfile(loaded_network_path):
        missing.append(LOADED_NETWORK_FILENAME)
    if not os.path.isfile(toll_volume_path):
        missing.append(TOLL_VOLUME_FILENAME)

    if missing:
        result.missing_files = missing
        result.status = "error"
        result.error_message = f"Required file(s) missing: {missing}"
        return result

    # 4. Manifest presence check
    if not os.path.isfile(manifest_path):
        result.status = "waiting_manifest"
        result.error_message = "manifest.json not found — waiting for toll rate input"
        return result

    # 5 & 6. Manifest validity
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        result.status = "error"
        result.error_message = f"manifest.json could not be read: {exc}"
        return result

    try:
        manifest = ManifestSchema(**raw)
    except ValidationError as exc:
        result.status = "error"
        result.error_message = f"manifest.json validation failed: {exc}"
        return result

    result.is_valid = True
    result.status = "ok"
    result.manifest = manifest
    return result


def parse_folder_path(folder_path: str) -> Optional[tuple[str, int, str]]:
    """
    Extract (scenario_id, year, time_period) from a folder path that follows the
    convention: .../ModelRuns/{scenario_id}/{year}/{time_period}/

    Returns None if the path doesn't match the expected depth.
    """
    # Normalise and split
    parts = os.path.normpath(folder_path).replace("\\", "/").split("/")
    # We need at least 3 trailing segments: scenario_id / year / time_period
    if len(parts) < 3:
        return None
    time_period = parts[-1]
    year_str    = parts[-2]
    scenario_id = parts[-3]

    try:
        year = int(year_str)
    except ValueError:
        return None

    return scenario_id, year, time_period
