"""
processor.py — Orchestrates the full calibration pipeline for one loaded_network.csv.

Two run types are supported:

    "calibration"
        Compares modelled volumes against observed counts at screenline locations.
        Produces four CSV files (Total / Auto / MT / HT) with GEH, PE, RMSE metrics.
        Requires count_folder to be set in projects.yaml.

    "atc"
        Produces the gantry-level ATC volume summary (all lane types × vehicle types)
        and a corridor-level post-processed volume+speed summary for the given period.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime

import pandas as pd

from core.aggregation import aggregate_cube_data
from core.atc_summary import summarize_atc_result
from core.formatting import standardize_id_columns
from calibration.pipeline.calibration import summarize_calibration_result
from calibration.pipeline.post_processing import get_post_processed_data

logger = logging.getLogger(__name__)


def process(
    loaded_network_path: str,
    project_key: str,
    period: str,
    run_type: str,
    config_path: str,
    output_dir: str,
    count_folder: str = "",
) -> dict[str, str]:
    """
    Run the full calibration pipeline for a single loaded_network.csv.

    Args:
        loaded_network_path: Absolute path to the CUBE loaded_network.csv.
        project_key:         Project key from projects.yaml (e.g. "i24", "i285").
                             Used to detect network type (I24 = bidirectional).
        period:              Time period code matching the CSV (e.g. "AM1", "PM2").
        run_type:            "calibration" or "atc".
        config_path:         Path to the JSON configuration file.
                             For "calibration": screenline config JSON.
                             For "atc":         ATC config JSON.
        output_dir:          Directory where output CSV files are written.
        count_folder:        (calibration only) Folder with Total/Auto/MT/HT count CSVs.

    Returns:
        dict mapping output label → absolute file path for every file written.

    Raises:
        ValueError: If run_type is not "calibration" or "atc".
        FileNotFoundError: If loaded_network_path or config_path do not exist.
    """
    if run_type not in ("calibration", "atc"):
        raise ValueError(f"run_type must be 'calibration' or 'atc', got '{run_type}'")
    if not os.path.isfile(loaded_network_path):
        raise FileNotFoundError(f"loaded_network.csv not found: {loaded_network_path}")
    if not os.path.isfile(config_path):
        raise FileNotFoundError(f"Config file not found: {config_path}")

    os.makedirs(output_dir, exist_ok=True)
    timestamp  = datetime.now().strftime("%Y%m%d_%H%M%S")
    input_stem = os.path.splitext(os.path.basename(loaded_network_path))[0]

    # ── Step 1: Load and standardise raw CUBE CSV ─────────────────────────────
    logger.info("Loading: %s", loaded_network_path)
    raw_df = pd.read_csv(loaded_network_path)
    raw_df = standardize_id_columns(raw_df)

    # ── Step 2: Detect network type from project key ──────────────────────────
    project = "I24" if project_key.lower() == "i24" else "I285"
    logger.info("Network type: %s", project)

    # ── Step 3: Aggregate raw CUBE → AB/BA standardised format ───────────────
    logger.info("Aggregating for period: %s", period)
    agg_df = aggregate_cube_data({period: raw_df}, project, year="")

    # ── Step 4: Load configuration JSON ──────────────────────────────────────
    with open(config_path, encoding="utf-8") as f:
        configuration = json.load(f)

    output_files: dict[str, str] = {}

    # ── Step 5: Run the appropriate pipeline ─────────────────────────────────
    if run_type == "calibration":
        if not count_folder:
            raise ValueError(
                "count_folder is required for run_type='calibration'. "
                "Set it in projects.yaml under the project's count_folder key."
            )
        logger.info("Running calibration summarization...")
        results = summarize_calibration_result(
            json_screenline_configuration=configuration,
            count_path=count_folder,
            aggregated_data=agg_df,
            period_list=[period],
            period_length=[1],   # default 1-hour; override via period_length arg if needed
        )
        for classification, df in results.items():
            fname = f"{input_stem}_calibration_{classification}_{period}_{timestamp}.csv"
            fpath = os.path.join(output_dir, fname)
            df.to_csv(fpath, index=False)
            output_files[f"calibration_{classification}"] = fpath
            logger.info("Written: %s", fpath)

    elif run_type == "atc":
        logger.info("Running ATC summarization...")
        atc_df = summarize_atc_result(
            json_section_configuration=configuration,
            aggregated_data=agg_df,
            period_list=[period],
        )
        atc_fname = f"{input_stem}_atc_summary_{period}_{timestamp}.csv"
        atc_fpath = os.path.join(output_dir, atc_fname)
        atc_df.to_csv(atc_fpath, index=False)
        output_files["atc_summary"] = atc_fpath
        logger.info("Written: %s", atc_fpath)

        logger.info("Running post-processing...")
        pp_df = get_post_processed_data(agg_df, period, configuration)
        pp_fname = f"{input_stem}_post_processed_{period}_{timestamp}.csv"
        pp_fpath = os.path.join(output_dir, pp_fname)
        pp_df.to_csv(pp_fpath, index=False)
        output_files["post_processed"] = pp_fpath
        logger.info("Written: %s", pp_fpath)

    logger.info("Pipeline complete. %d file(s) written.", len(output_files))
    return output_files
