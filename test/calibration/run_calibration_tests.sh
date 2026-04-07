#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# run_tests.sh — Batch calibration test runner
#
# Loops over every loaded_network CSV in I24/input and I285/input,
# infers the time period from the filename, and writes outputs to
# I24/output and I285/output.
#
# Expected filename format (period must appear in the filename):
#   loaded_network_AM1.csv   or   AM1_loaded_network.csv   or   AM1.csv
#
# Usage (from the project root):
#   bash test/calibration/run_tests.sh
#
# To change run type or config, edit the CONFIG sections below.
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# ── Resolve project root (two levels up from this script) ────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RUNNER="$PROJECT_ROOT/run_calibration.py"

# ── Known period codes (used to extract period from filename) ────────────────
PERIODS="AM1|AM2|AM3|AM4|AM5|MD1|MD|PM1|PM2|PM3|PM4|PM5|OP1|OP|AM|PM"

# ─────────────────────────────────────────────────────────────────────────────
# I24 configuration
# Change RUN_TYPE to "calibration" to run screenline calibration instead of ATC.
# Change CONFIG_I24 to any JSON under configuration/I24/ as needed.
# ─────────────────────────────────────────────────────────────────────────────
PROJECT_I24="i24"
RUN_TYPE_I24="calibration"
CONFIG_I24="$PROJECT_ROOT/configuration/I24/I24-screenline-main-configuration-enhancement.json"
INPUT_I24="$SCRIPT_DIR/I24/input"
OUTPUT_I24="$SCRIPT_DIR/I24/output"

# ─────────────────────────────────────────────────────────────────────────────
# I285 configuration
# ─────────────────────────────────────────────────────────────────────────────
PROJECT_I285="i285"
RUN_TYPE_I285="calibration"
CONFIG_I285="$PROJECT_ROOT/configuration/I285/I285-screenline-main-configuration.json"
INPUT_I285="$SCRIPT_DIR/I285/input"
OUTPUT_I285="$SCRIPT_DIR/I285/output"

# ─────────────────────────────────────────────────────────────────────────────
# Helper: run one CSV file
#   $1 = csv path
#   $2 = project key (i24 / i285)
#   $3 = run type   (atc / calibration)
#   $4 = config JSON path
#   $5 = output dir
# ─────────────────────────────────────────────────────────────────────────────
run_one() {
    local csv_path="$1"
    local project="$2"
    local run_type="$3"
    local config="$4"
    local output_dir="$5"

    local filename
    filename="$(basename "$csv_path")"

    # Extract period from filename (case-insensitive)
    local period
    period="$(echo "$filename" | grep -oiE "$PERIODS" | head -1 | tr '[:lower:]' '[:upper:]')"

    if [[ -z "$period" ]]; then
        echo "[SKIP] Cannot detect period in filename: $filename"
        echo "       Rename the file to include a period code, e.g. loaded_network_AM1.csv"
        return
    fi

    echo ""
    echo "──────────────────────────────────────────────────────"
    echo "  File    : $filename"
    echo "  Project : $project"
    echo "  Period  : $period"
    echo "  Type    : $run_type"
    echo "  Output  : $output_dir"
    echo "──────────────────────────────────────────────────────"

    python "$RUNNER" \
        --project    "$project"    \
        --file       "$csv_path"   \
        --period     "$period"     \
        --type       "$run_type"   \
        --config     "$config"     \
        --output-dir "$output_dir"
}

# ─────────────────────────────────────────────────────────────────────────────
# Main loop
# ─────────────────────────────────────────────────────────────────────────────
echo "========================================================"
echo "  Calibration batch test"
echo "  Project root : $PROJECT_ROOT"
echo "========================================================"

# ── I24 ──────────────────────────────────────────────────────────────────────
echo ""
echo ">>> I24 ($RUN_TYPE_I24)"
i24_count=0
shopt -s nullglob nocaseglob
for csv in "$INPUT_I24"/*.csv; do
    run_one "$csv" "$PROJECT_I24" "$RUN_TYPE_I24" "$CONFIG_I24" "$OUTPUT_I24"
    i24_count=$((i24_count + 1))
done
shopt -u nullglob nocaseglob
[[ $i24_count -eq 0 ]] && echo "[INFO] No CSV files found in $INPUT_I24"
echo ">>> I24 done — $i24_count file(s) processed"

# ── I285 ─────────────────────────────────────────────────────────────────────
echo ""
echo ">>> I285 ($RUN_TYPE_I285)"
i285_count=0
shopt -s nullglob nocaseglob
for csv in "$INPUT_I285"/*.csv; do
    run_one "$csv" "$PROJECT_I285" "$RUN_TYPE_I285" "$CONFIG_I285" "$OUTPUT_I285"
    i285_count=$((i285_count + 1))
done
shopt -u nullglob nocaseglob
[[ $i285_count -eq 0 ]] && echo "[INFO] No CSV files found in $INPUT_I285"
echo ">>> I285 done — $i285_count file(s) processed"

echo ""
echo "========================================================"
echo "  All tests complete."
echo "========================================================"
