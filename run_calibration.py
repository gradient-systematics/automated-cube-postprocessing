"""
run_calibration.py — Entry point for the calibration pipeline.

Processes a single CUBE loaded_network.csv through either the screenline calibration
workflow or the ATC summarization + post-processing workflow.

Usage:
    # ATC summarization + post-processing
    python run_calibration.py --project i285 --period AM1 --type atc \\
        --file "C:/ModelRuns/scenario/2030/AM1/loaded_network.csv" \\
        --config "configuration/I285/I285-atc-main-configuration-R2R20.json"

    # Screenline calibration (model vs observed counts)
    python run_calibration.py --project i24 --period AM --type calibration \\
        --file "C:/ModelRuns/calibration/loaded_network.csv" \\
        --config "configuration/I24/I24-screenline-main-configuration.json"

    # Specify a custom output directory (default: same folder as --file)
    python run_calibration.py ... --output-dir "C:/Outputs/calibration"

Outputs are written as CSV files to the output directory:
    atc        → atc_summary_{period}_{timestamp}.csv
               → post_processed_{period}_{timestamp}.csv
    calibration → calibration_Total_{period}_{timestamp}.csv
               → calibration_Auto_{period}_{timestamp}.csv
               → calibration_MT_{period}_{timestamp}.csv
               → calibration_HT_{period}_{timestamp}.csv
"""

import argparse
import logging
import os
import sys

import yaml

_project_root = os.path.dirname(os.path.abspath(__file__))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from calibration.pipeline.processor import process

# ── Logging setup ─────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("run_calibration")


def _load_projects() -> dict:
    projects_file = os.path.join(_project_root, "projects.yaml")
    if not os.path.isfile(projects_file):
        raise FileNotFoundError(f"projects.yaml not found at: {projects_file}")
    with open(projects_file, encoding="utf-8") as f:
        return yaml.safe_load(f).get("projects", {})


def _resolve(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_project_root, path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="CUBE calibration and ATC summarization pipeline"
    )
    parser.add_argument("--project",    required=True,
                        help="Project key from projects.yaml (e.g. i24, i285)")
    parser.add_argument("--file",       required=True,
                        help="Path to loaded_network.csv")
    parser.add_argument("--period",     required=True,
                        help="Time period code matching the CSV (e.g. AM1, PM2, AM)")
    parser.add_argument("--type",       required=True, dest="run_type",
                        choices=["calibration", "atc"],
                        help="Pipeline type: 'calibration' or 'atc'")
    parser.add_argument("--config",     required=True,
                        help="Path to the configuration JSON file "
                             "(screenline config for calibration, ATC config for atc)")
    parser.add_argument("--output-dir", default="",
                        help="Output directory (default: same folder as --file)")
    args = parser.parse_args()

    # ── Resolve project config ────────────────────────────────────────────────
    projects = _load_projects()
    if args.project not in projects:
        logger.error("Project '%s' not found in projects.yaml. Available: %s",
                     args.project, list(projects.keys()))
        sys.exit(1)

    project_cfg  = projects[args.project]
    count_folder = _resolve(project_cfg.get("count_folder", ""))

    # ── Resolve paths ─────────────────────────────────────────────────────────
    file_path   = os.path.abspath(args.file)
    config_path = _resolve(args.config) if not os.path.isabs(args.config) else args.config
    output_dir  = (os.path.abspath(args.output_dir)
                   if args.output_dir else os.path.dirname(file_path))

    logger.info("=== Calibration Pipeline ===")
    logger.info("Project    : %s (%s)", args.project, project_cfg.get("label", ""))
    logger.info("Run type   : %s", args.run_type)
    logger.info("Period     : %s", args.period)
    logger.info("Input file : %s", file_path)
    logger.info("Config     : %s", config_path)
    logger.info("Output dir : %s", output_dir)

    output_files = process(
        loaded_network_path=file_path,
        project_key=args.project,
        period=args.period,
        run_type=args.run_type,
        config_path=config_path,
        output_dir=output_dir,
        count_folder=count_folder,
    )

    logger.info("=== Done ===")
    for label, path in output_files.items():
        logger.info("  %-30s %s", label, path)


if __name__ == "__main__":
    main()
