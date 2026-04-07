"""
revenue.py — Per-vehicle-class revenue calculation from toll_volume.csv.

Revenue formula:
    For each (ENTRY, EXIT) OD pair in toll_volume.csv:
        route_segments = route_config_map[(ENTRY, EXIT)]
        for C in [SOV, HOV, LGV, MT, HT]:
            toll_C = sum(manifest.toll_rates[seg][C] for seg in route_segments)
            revenue_C = volume_C × toll_C

Returns a DataFrame with one row per (entry_ramp_id, exit_ramp_id, vehicle_class)
ready for storage/repository.store_revenue_paths().
"""

from __future__ import annotations

import json
import logging
from typing import Dict, List, Tuple

import pandas as pd

from revenue.core.config import TOLL_VOLUME_COLS, TOLL_VOLUME_ENTRY_COL, TOLL_VOLUME_EXIT_COL, VEHICLE_CLASSES
from revenue.core.exceptions import TollVolumeError
from revenue.core.models import ManifestSchema, RouteConfigSchema

logger = logging.getLogger(__name__)


def compute_revenue(
    toll_volume_path: str,
    manifest: ManifestSchema,
    route_config_json: str,
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """
    Compute per-path per-class revenue and aggregate period totals.

    Args:
        toll_volume_path: Absolute path to toll_volume.csv.
        manifest:         Parsed ManifestSchema for this run.
        route_config_json: JSON string of the route config (list of RampRoute).

    Returns:
        (path_df, period_totals)

        path_df — DataFrame with columns:
            entry_ramp_id, exit_ramp_id, vehicle_class,
            volume, toll_rate, revenue

        period_totals — dict with keys:
            total_revenue, total_trips,
            sov_revenue, hov_revenue, lgv_revenue, mt_revenue, ht_revenue
    """
    # ── 1. Load and validate toll_volume.csv ─────────────────────────────────
    tv_df = _load_toll_volume(toll_volume_path)

    # ── 2. Build lookup structures ────────────────────────────────────────────
    route_lookup = _build_route_lookup(route_config_json)
    toll_map     = manifest.get_toll_map()   # {segment_id: {class: rate}}

    # ── 3. Compute revenue per OD pair × vehicle class ────────────────────────
    records: List[Dict] = []
    unmatched_pairs: set = set()

    for _, row in tv_df.iterrows():
        entry = str(row[TOLL_VOLUME_ENTRY_COL])
        exit_ = str(row[TOLL_VOLUME_EXIT_COL])
        key   = (entry, exit_)

        if key not in route_lookup:
            unmatched_pairs.add(key)
            continue

        segments = route_lookup[key]

        for vclass in VEHICLE_CLASSES:
            vol_col = TOLL_VOLUME_COLS[vclass]
            volume  = float(row.get(vol_col, 0) or 0)

            # Sum toll rates across all segments on the route for this class
            toll_rate = sum(
                toll_map.get(seg, {}).get(vclass, 0.0) for seg in segments
            )
            revenue = volume * toll_rate

            records.append({
                "entry_ramp_id": entry,
                "exit_ramp_id":  exit_,
                "vehicle_class": vclass,
                "volume":        volume,
                "toll_rate":     toll_rate,
                "revenue":       revenue,
            })

    if unmatched_pairs:
        logger.warning(
            "%d OD pairs in toll_volume.csv had no matching route in the route config: "
            "%s (showing first 5)",
            len(unmatched_pairs),
            list(unmatched_pairs)[:5],
        )

    if not records:
        path_df = pd.DataFrame(
            columns=["entry_ramp_id", "exit_ramp_id", "vehicle_class", "volume", "toll_rate", "revenue"]
        )
        return path_df, _zero_totals()

    path_df = pd.DataFrame(records)

    # ── 4. Aggregate period totals ─────────────────────────────────────────────
    period_totals = _aggregate_totals(path_df, tv_df)

    return path_df, period_totals


# ── Internal helpers ──────────────────────────────────────────────────────────

def _load_toll_volume(path: str) -> pd.DataFrame:
    """Load toll_volume.csv and verify required columns are present."""
    df = pd.read_csv(path)

    required = [TOLL_VOLUME_ENTRY_COL, TOLL_VOLUME_EXIT_COL] + list(TOLL_VOLUME_COLS.values())
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise TollVolumeError(
            f"toll_volume.csv is missing required columns: {missing}. "
            f"Found columns: {list(df.columns)}"
        )
    return df


def _build_route_lookup(route_config_json: str) -> Dict[Tuple[str, str], List[str]]:
    """Parse route config JSON and return {(entry, exit): [segment_ids]} dict."""
    raw = json.loads(route_config_json)
    schema = RouteConfigSchema(routes=raw)
    return schema.build_lookup()


def _aggregate_totals(path_df: pd.DataFrame, tv_df: pd.DataFrame) -> Dict[str, float]:
    """Compute per-class and total revenue sums from the path detail DataFrame."""
    totals: Dict[str, float] = {}
    for vclass in VEHICLE_CLASSES:
        key = f"{vclass.lower()}_revenue"
        class_rows = path_df[path_df["vehicle_class"] == vclass]
        totals[key] = float(class_rows["revenue"].sum())

    totals["total_revenue"] = sum(totals[f"{c.lower()}_revenue"] for c in VEHICLE_CLASSES)

    # total_trips = sum of V_TOT for all rows (all OD pairs, regardless of match)
    tot_col = TOLL_VOLUME_COLS["TOT"]
    totals["total_trips"] = float(tv_df[tot_col].sum()) if tot_col in tv_df.columns else 0.0

    return totals


def _zero_totals() -> Dict[str, float]:
    d = {f"{c.lower()}_revenue": 0.0 for c in VEHICLE_CLASSES}
    d["total_revenue"] = 0.0
    d["total_trips"]   = 0.0
    return d
