"""
capture_rate.py — Compute gantry-level capture rate from a loaded_network.csv.

Capture rate is defined as:
    EL / (GP + HOV + CD + EL)   per gantry × direction

Returns a list of dicts suitable for storage/repository.store_capture_rate_results().
"""

from __future__ import annotations

import json
from typing import Dict, List

import pandas as pd

from core.aggregation import aggregate_cube_data
from core.atc_summary import summarize_atc_result
from core.formatting import standardize_id_columns


def compute_capture_rate(
    loaded_network_path: str,
    atc_config_json: str,
    time_period: str,
    output_csv_path: str = "",
) -> List[Dict]:
    """
    Read loaded_network.csv, aggregate it, run ATC summarization, and compute
    EL / (GP + HOV + CD + EL) per gantry / direction row.

    Args:
        loaded_network_path: Absolute path to loaded_network.csv.
        atc_config_json:     JSON string of the ATC configuration.
        time_period:         Period code, e.g. "AM1".
        output_csv_path:     If non-empty, write the ATC summary CSV to this path.

    Returns:
        List of dicts with keys:
            gantry_location, section_number, direction, corridor,
            gp_volume, hov_volume, cd_volume, el_volume,
            total_volume, capture_rate
    """
    # ── 1. Load and standardise raw CUBE CSV ──────────────────────────────────
    raw_df = pd.read_csv(loaded_network_path)
    raw_df = standardize_id_columns(raw_df)

    # ── 2. Auto-detect project (I24 has DIR column, I285 does not) ────────────
    project = "I24" if "DIR" in raw_df.columns else "I285"

    # ── 3. Aggregate: raw CUBE → AB/BA per vehicle class ─────────────────────
    agg_df = aggregate_cube_data({time_period: raw_df}, project, year="")

    # ── 4. ATC summarisation → gantry-level volumes per lane type ─────────────
    atc_config = json.loads(atc_config_json)
    atc_df: pd.DataFrame = summarize_atc_result(
        json_section_configuration=atc_config,
        aggregated_data=agg_df,
        period_list=[time_period],
    )

    if output_csv_path:
        atc_df.to_csv(output_csv_path, index=False)

    # ── 5. Compute capture rate from the ATC summary rows ────────────────────
    return _capture_rate_from_atc(atc_df)


def _capture_rate_from_atc(atc_df: pd.DataFrame) -> List[Dict]:
    """
    Extract per-gantry capture rates from the ATC summarization DataFrame.

    Aggregates volumes across all vehicle types per (Location, Segment,
    Direction, Corridor, Link Type) combination, then computes:
        capture_rate = EL / (GP + HOV + CD + EL)
    """
    meta_cols = {"Location", "Segment", "Direction", "Corridor",
                 "Link Type", "Vehicle Type", "Link ID", "DY"}
    period_cols = [c for c in atc_df.columns if c not in meta_cols]

    atc_df = atc_df.copy()
    atc_df["_vol"] = atc_df[period_cols].sum(axis=1)

    detail = atc_df[~atc_df["Link Type"].isin(["Total", "Direction Total"])].copy()

    group_cols = ["Location", "Segment", "Direction", "Corridor", "Link Type"]
    grouped = detail.groupby(group_cols, as_index=False)["_vol"].sum()

    pivot = grouped.pivot_table(
        index=["Location", "Segment", "Direction", "Corridor"],
        columns="Link Type",
        values="_vol",
        aggfunc="sum",
        fill_value=0,
    ).reset_index()
    pivot.columns.name = None

    results = []
    for _, row in pivot.iterrows():
        gp    = float(row.get("GP",  0) or 0)
        hov   = float(row.get("HOV", 0) or 0)
        cd    = float(row.get("CD",  0) or 0)
        el    = float(row.get("EL",  0) or 0)
        total = gp + hov + cd + el
        capture = (el / total) if total > 0 else None

        results.append({
            "gantry_location": row["Location"],
            "section_number":  int(row["Segment"]) if str(row["Segment"]).isdigit() else None,
            "direction":       row["Direction"],
            "corridor":        row["Corridor"],
            "gp_volume":       gp,
            "hov_volume":      hov,
            "cd_volume":       cd,
            "el_volume":       el,
            "total_volume":    total,
            "capture_rate":    capture,
        })

    return results
