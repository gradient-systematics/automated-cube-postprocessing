# Automated CUBE Model Postprocessing

Automates the postprocessing of CUBE traffic model outputs for express-lane corridor projects. The system covers two distinct workflows — **model calibration** and **revenue/capture rate analysis** — sharing a common data processing core and a single project registry.

Currently configured for:
- **I-24** — Nashville, TN
- **I-285** — Atlanta, GA

Adding a new project requires only a new entry in `projects.yaml` — no code changes.

---

## Architecture

The codebase is organized into three independent modules that share a common library:

```
core/               ← shared processing library
calibration/        ← model calibration and ATC summarization (on-demand CLI)
revenue/            ← automated revenue and capture rate pipeline (watcher + UI)
```

### `core/` — Shared Library

Contains the fundamental CUBE data processing logic used by both pipelines:

| File | Responsibility |
|---|---|
| `aggregation.py` | Converts raw CUBE CSV to a standardized AB/BA wide table with vehicle class volumes (AUTO, HOV, MT, HT, COMMERCIAL, PASSENGER) |
| `formatting.py` | Normalizes CUBE link ID column names (`ID1`, `A_B` → `ID`) and converts string IDs to integers |
| `atc_summary.py` | Builds the gantry-level ATC volume table (section × direction × corridor × lane type × vehicle type) |

### `calibration/` — Calibration Pipeline

On-demand CLI tool for processing a single `loaded_network.csv`. Supports two run types:

| Run type | Output |
|---|---|
| `calibration` | Four CSVs (Total / Auto / MT / HT) comparing model volumes to observed counts with GEH, PE, RMSE, and %RMSE metrics |
| `atc` | ATC gantry volume summary CSV + corridor-level post-processed volume and speed CSV |

### `revenue/` — Revenue Automation Pipeline

Automated watcher daemon + Streamlit dashboard. Continuously monitors `ModelRuns/` for new scenario run folders and executes the full pipeline: validation → capture rate → revenue calculation → SQLite storage.

---

## Project Registry (`projects.yaml`)

All project-specific configuration lives in a single file at the project root. Both the revenue watcher and the calibration CLI read from it.

```yaml
projects:

  i24:
    label: "I-24 (Nashville, TN)"
    time_periods: [AM1, AM2, AM3, AM4, AM5, MD, PM1, PM2, PM3, PM4, OP]
    valid_years: [2025, 2035, 2045, 2055]
    vehicle_classes: [SOV, HOV, LGV, EXT, MT, HT]
    toll_volume_cols:
      SOV: V_SOV
      HOV: V_HOV
      # ...
    db_path:            "ModelRuns/I24/i24_revenue.db"
    model_runs_path:    "ModelRuns/I24"
    configuration_path: "configuration/I24"
    count_folder:       "datasets/I24/Counts-with-PE"

  i285:
    # ...
```

**To add a new project:** add one new block to `projects.yaml`. No code changes are needed anywhere.

### Key fields

| Field | Used by | Description |
|---|---|---|
| `label` | UI | Human-readable project name shown in the dashboard |
| `time_periods` | Revenue, Calibration | Valid time period codes for this project |
| `valid_years` | Revenue | Valid forecast years for scenario validation |
| `vehicle_classes` | Revenue | Vehicle classes present in `toll_volume.csv` |
| `toll_volume_cols` | Revenue | Maps class name → CSV column name |
| `db_path` | Revenue | Path to this project's SQLite database |
| `model_runs_path` | Revenue | Root folder the watcher monitors |
| `configuration_path` | Revenue | Folder containing ATC config JSON files |
| `count_folder` | Calibration | Folder with `Total.csv`, `Auto.csv`, `MT.csv`, `HT.csv` count files |

Paths can be absolute or relative to the project root.

---

## Installation

```sh
# Core + calibration dependencies
pip install -r requirements.txt

# Revenue module additional dependencies (Streamlit, Plotly, Pydantic, PyYAML)
pip install -r requirements_revenue.txt
```

---

## Configuration JSON Files

The `configuration/` folder contains JSON files that define the report structure for both workflows. They are organized by project:

```
configuration/
  I24/
    I24-atc-main-configuration.json
    I24-atc-main-configuration-ATC.json
    I24-atc-main-configuration-PE.json
    I24-screenline-main-configuration.json
    ...
  I285/
    I285-atc-main-configuration.json
    I285-atc-main-configuration-R2R20.json
    I285-screenline-main-configuration.json
    ...
```

### Screenline Configuration (for calibration)

Defines the screenline structure used to compare model volumes against observed counts.

```json
[
  {
    "screenline_name": "I-24 EB",
    "line_name_numbers": {
      "0": {
        "line_name": "I-24",
        "links": {
          "0": { "link_id": "12345", "link_direction": "EB", "replica_id": [] },
          "1": { "link_id": "12346", "link_direction": "EB/WB", "replica_id": [] }
        }
      }
    }
  }
]
```

`link_direction` values: `"EB"`, `"WB"`, `"NB"`, `"SB"` (unidirectional) or `"EB/WB"`, `"NB/SB"` (bidirectional).

### ATC Configuration (for ATC summarization and revenue capture rate)

Defines the gantry sections and their link ID assignments by lane type.

```json
[
  {
    "location": "Gantry 1",
    "section": 1,
    "direction": {
      "EB": {
        "corridor": {
          "I-24": {
            "dir": "AB",
            "GP":  [141682, 141683],
            "HOV": [],
            "CD":  [],
            "EL":  [207782]
          }
        }
      }
    }
  }
]
```

`dir` is `"AB"` or `"BA"` — determines which directional columns are read from the aggregated data.

---

## Calibration Pipeline

### When to use

Run after any CUBE model execution when you need to:
- Compare model volumes to observed traffic counts (calibration validation)
- Produce ATC gantry volume summaries and post-processed corridor outputs

### Usage

```sh
# ATC summarization + post-processed corridor output
python run_calibration.py \
  --project i285 \
  --period  AM1 \
  --type    atc \
  --file    "C:/ModelRuns/scenario/2030/AM1/loaded_network.csv" \
  --config  "configuration/I285/I285-atc-main-configuration-R2R20.json"

# Screenline calibration (model vs observed counts)
python run_calibration.py \
  --project i24 \
  --period  AM \
  --type    calibration \
  --file    "C:/ModelRuns/calibration/loaded_network.csv" \
  --config  "configuration/I24/I24-screenline-main-configuration.json"

# Write outputs to a specific folder
python run_calibration.py ... --output-dir "C:/Outputs/AM1"
```

### Arguments

| Argument | Required | Description |
|---|---|---|
| `--project` | Yes | Project key from `projects.yaml` (e.g. `i24`, `i285`) |
| `--file` | Yes | Path to the CUBE `loaded_network.csv` |
| `--period` | Yes | Time period code matching the file (e.g. `AM1`, `PM2`) |
| `--type` | Yes | `calibration` or `atc` |
| `--config` | Yes | Path to the screenline or ATC configuration JSON |
| `--output-dir` | No | Output directory (default: same folder as `--file`) |

### Output files

**`--type atc`**
- `atc_summary_{period}_{timestamp}.csv` — gantry × direction × corridor × lane type × vehicle type volumes
- `post_processed_{period}_{timestamp}.csv` — corridor-level AUTO / HOV / MT / HT volumes and average speed

**`--type calibration`**
- `calibration_Total_{period}_{timestamp}.csv`
- `calibration_Auto_{period}_{timestamp}.csv`
- `calibration_MT_{period}_{timestamp}.csv`
- `calibration_HT_{period}_{timestamp}.csv`

Each file contains link-level rows plus Line Total and Screen Line Total rows with GEH, PE, RMSE, and %RMSE metrics.

### Calibration metrics

| Metric | Formula | Threshold |
|---|---|---|
| **GEH** | `√( 2(M/h − C/h)² / (M/h + C/h) )` | < 5 is good |
| **PE** | `(M / C) − 1` | — |
| **RMSE** | `√( mean((Mᵢ − Cᵢ)²) )` | — |
| **%RMSE** | `RMSE / mean(Cᵢ)` | < 0.30 acceptable |

`M` = model volume, `C` = observed count, `h` = period length in hours.

---

## Revenue & Capture Rate Pipeline

### When to use

Run continuously in the background. Automatically detects new scenario run folders, computes express-lane capture rates and toll revenue, and stores results to a per-project SQLite database accessible through the Streamlit dashboard.

### Input folder structure

Each model run is a folder at depth 3 inside `model_runs_path`:

```
ModelRuns/
  I285/
    {scenario_id}/
      {year}/
        {time_period}/
          loaded_network.csv   ← CUBE network output (capture rate input)
          toll_volume.csv      ← per-class gantry volumes (revenue input)
          manifest.json        ← toll rates + config references (see below)
```

### `manifest.json` schema

```json
{
  "scenario_id":       "DesignA",
  "year":              2030,
  "time_period":       "AM1",
  "route_config_type": "Design003",
  "atc_config_type":   "R2R20",
  "segments": [
    {
      "segment_id": "SEG01",
      "toll_rates": { "SOV": 0.50, "HOV": 0.00, "LGV": 0.75, "MT": 1.00, "HT": 1.50 }
    }
  ],
  "vot":                15.0,
  "trip_table_version": "v3",
  "cap_factor":         0.95
}
```

If `manifest.json` is absent the run is held in `waiting_manifest` status. Use the **Manifest Editor** page in the dashboard to supply toll rates; the watcher picks up the manifest on the next poll cycle.

### `toll_volume.csv` required columns

`ENTRY`, `EXIT`, `V_SOV`, `V_HOV`, `V_LGV`, `V_MT`, `V_HT`, `V_TOT` (column names are configurable per project in `projects.yaml`).

### Starting the watcher

Run one watcher process per project:

```sh
# Terminal 1 — I-24
python run_revenue_watcher.py --project i24

# Terminal 2 — I-285
python run_revenue_watcher.py --project i285
```

All paths (model_runs_path, db_path, configuration_path) are read from `projects.yaml`. Individual paths can be overridden with environment variables (`MODEL_RUNS_PATH`, `DB_PATH`, `CONFIGURATION_PATH`, `POLLING_INTERVAL`).

On startup the watcher:
1. Reads the project config from `projects.yaml`
2. Initialises (or migrates) the SQLite database
3. Auto-registers any ATC config JSON files found in `configuration_path`
4. Begins polling `model_runs_path` every `POLLING_INTERVAL` seconds (default: 10)

### Pipeline steps per run folder

```
new folder detected
  → validate files (loaded_network.csv, toll_volume.csv, manifest.json)
  → fetch atc_config + route_config from DB registry
  → aggregate loaded_network.csv → AB/BA format
  → compute capture rate (EL / (GP + HOV + CD + EL) per gantry)
  → compute revenue (Σ volume × toll_rate per class per segment)
  → store all results to SQLite
  → update year-level summary
  → mark run 'complete'
```

### Run statuses

| Status | Meaning |
|---|---|
| `pending` | Folder detected, not yet processed |
| `processing` | Currently being processed |
| `waiting_manifest` | CSVs present but `manifest.json` missing — use Manifest Editor |
| `complete` | All results computed and stored |
| `error` | Processing failed — check logs; folder will be retried on next cycle |

### Launching the dashboard

```sh
streamlit run revenue/ui/app.py
```

No environment variables needed. Select the active project from the sidebar dropdown — all pages update immediately. Switch between projects at any time without restarting.

### Dashboard pages

| Page | Purpose |
|---|---|
| **Overview** | Scenario × year status matrix showing completion across all periods |
| **Scenario Detail** | Per-period capture rate table and revenue summary for a selected scenario |
| **Revenue Dashboard** | Charts: annual revenue by scenario, revenue by period, vehicle class breakdown, multi-scenario comparison |
| **Manifest Editor** | Enter toll rates for runs in `waiting_manifest` status |
| **Config Registry** | Register route configs (JSON upload) and ATC configs (auto-registered or manual upload) |

### SQLite database schema

One database per project (`db_path` in `projects.yaml`).

| Table | Contents |
|---|---|
| `scenario_runs` | One row per `scenario_id / year / time_period`; tracks status and file paths |
| `capture_rate_results` | Per-gantry EL capture rate with GP/HOV/CD/EL volumes |
| `revenue_path_results` | Per O-D path revenue broken down by vehicle class |
| `revenue_period_summary` | Revenue totals aggregated by period |
| `revenue_year_summary` | Revenue totals aggregated by year; tracks period completeness |
| `route_configs` | Registered route configuration JSON blobs |
| `atc_configs` | Registered ATC configuration JSON blobs (auto-populated on watcher start) |

---

## Full Folder Structure

```
automated-cube-postprocessing/
│
├── projects.yaml                    ← single project registry (all projects, all paths)
├── requirements.txt                 ← core dependencies (pandas, tqdm)
├── requirements_revenue.txt         ← revenue dependencies (streamlit, pydantic, pyyaml, …)
├── run_revenue_watcher.py           ← revenue watcher entry point
├── run_calibration.py               ← calibration pipeline entry point
│
├── core/                            ← shared CUBE processing library
│   ├── aggregation.py               ← raw CUBE CSV → AB/BA standardized format
│   ├── atc_summary.py               ← ATC gantry volume table builder
│   └── formatting.py                ← link ID column normalization
│
├── calibration/                     ← calibration and ATC summarization pipeline
│   └── pipeline/
│       ├── calibration.py           ← GEH/PE/RMSE screenline comparison logic
│       ├── post_processing.py       ← corridor-level volume + speed aggregation
│       └── processor.py             ← pipeline orchestrator (loads CSV → writes CSVs)
│
├── revenue/                         ← automated revenue pipeline
│   ├── watcher.py                   ← polling daemon
│   ├── core/
│   │   ├── config.py                ← loads project config from projects.yaml (watcher use)
│   │   ├── exceptions.py
│   │   └── models.py                ← Pydantic schemas for manifest.json and route config
│   ├── pipeline/
│   │   ├── capture_rate.py          ← EL / total capture rate per gantry
│   │   ├── processor.py             ← end-to-end run folder orchestrator
│   │   ├── revenue.py               ← Σ(volume × toll_rate) per class per segment
│   │   └── validator.py             ← file presence and manifest schema validation
│   ├── storage/
│   │   ├── database.py              ← SQLite init, migration, ATC auto-registration
│   │   ├── repository.py            ← all read/write queries
│   │   └── schema.sql               ← table definitions
│   └── ui/
│       ├── _sidebar.py              ← shared project selector (reads projects.yaml)
│       ├── app.py                   ← Streamlit entry point (home page + DB init)
│       └── pages/
│           ├── 1_Overview.py
│           ├── 2_Scenario_Detail.py
│           ├── 3_Revenue_Dashboard.py
│           ├── 4_Manifest_Editor.py
│           └── 5_Config_Registry.py
│
├── configuration/                   ← ATC and screenline JSON config files
│   ├── I24/
│   │   ├── I24-atc-main-configuration.json
│   │   ├── I24-atc-main-configuration-ATC.json
│   │   ├── I24-atc-main-configuration-PE.json
│   │   ├── I24-screenline-main-configuration.json
│   │   └── ...
│   └── I285/
│       ├── I285-atc-main-configuration.json
│       ├── I285-atc-main-configuration-R2R20.json
│       ├── I285-screenline-main-configuration.json
│       └── ...
│
├── datasets/                        ← observed traffic count data (calibration input)
│   ├── I24/
│   │   └── Counts-with-PE/
│   │       ├── Total.csv
│   │       ├── Auto.csv
│   │       ├── MT.csv
│   │       └── HT.csv
│   └── I285/
│       ├── Total.csv
│       ├── Auto.csv
│       ├── MT.csv
│       └── HT.csv
│
└── ModelRuns/                       ← revenue pipeline input (gitignored)
    ├── I24/
    │   └── {scenario_id}/{year}/{time_period}/
    │       ├── loaded_network.csv
    │       ├── toll_volume.csv
    │       └── manifest.json
    └── I285/
        └── {scenario_id}/{year}/{time_period}/
            ├── loaded_network.csv
            ├── toll_volume.csv
            └── manifest.json
```

---

## Network Type Detection

The system auto-detects the network type from the raw CUBE CSV:

| Network | Detection | Handling |
|---|---|---|
| **I-24** (bidirectional) | `DIR` column present; values `+1` (AB) and `-1` (BA) | Splits into AB and BA rows, joins on link ID |
| **I-285** (unidirectional) | No `DIR` column | Treats every row as AB direction; BA columns set to `None` |

This detection is automatic — no configuration required.

---

## Notes

- Each project has its own SQLite database. There is no central database shared across projects.
- The revenue watcher and Streamlit UI are independent processes; one watcher per project, one UI instance for all projects.
- ATC config JSON files in `configuration/{project}/` are auto-registered into the project database when the watcher starts. They can also be registered manually via the Config Registry page.
- For calibration runs, the `count_folder` in `projects.yaml` must contain `Total.csv`, `Auto.csv`, `MT.csv`, and `HT.csv` with an `ID` column and one column per time period.
