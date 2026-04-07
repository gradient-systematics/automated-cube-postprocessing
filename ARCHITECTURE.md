# System Architecture

```mermaid
flowchart TD

    %% ── Entry Points ──
    subgraph EP["Entry Points"]
        CLI["run_calibration.py\n(on-demand CLI)"]
        WCH["run_revenue_watcher.py\n(polling daemon)"]
        SUI["streamlit run revenue/ui/app.py\n(web dashboard)"]
    end

    %% ── Configuration ──
    subgraph CFG["Configuration"]
        PY["projects.yaml\nProject registry"]
        SCFG["configuration/{corridor}/\nscreenline-*.json"]
        ACFG["configuration/{corridor}/\natc-*.json"]
    end

    %% ── Core Shared Library ──
    subgraph CORE["core/  (shared library)"]
        FMT["formatting.py\nNormalize link ID columns"]
        AGG["aggregation.py\nRaw CUBE CSV → AB/BA volumes\nper vehicle class"]
        ATCS["atc_summary.py\nGantry-level volume table\n(section × direction × lane type)"]
    end

    %% ── Calibration Pipeline ──
    subgraph CAL["calibration/  (on-demand)"]
        CP["pipeline/processor.py\nOrchestrator"]
        BRANCH{"--type flag"}
        CC["pipeline/calibration.py\nScreenline comparison\nGEH · PE · RMSE"]
        CPP["pipeline/post_processing.py\nCorridor-level aggregation\n(volumes + speeds)"]
    end

    %% ── Revenue Pipeline ──
    subgraph REV["revenue/  (automated)"]

        subgraph RCORE["core/"]
            RCFG["config.py\nConstants · paths · column maps"]
            RMOD["models.py\nPydantic schemas\n(ManifestSchema, RouteConfigSchema)"]
            REXC["exceptions.py\nCustom error types"]
        end

        subgraph RPIPE["pipeline/"]
            RWAT["watcher.py\nPolling daemon\n(depth-3 folder scan)"]
            RPROC["processor.py\nOrchestrator\n(8-step run lifecycle)"]
            RVAL["validator.py\nFolder + manifest\nvalidation"]
            RCAP["capture_rate.py\nEL / (GP+HOV+CD+EL)\nper gantry"]
            RREV["revenue.py\nOD-pair toll revenue\n(volume × toll rates)"]
        end

        subgraph RSTORE["storage/"]
            RDB["database.py\nSQLite init · WAL mode\nAuto-register ATC configs"]
            RREP["repository.py\nAll DB read/write\n(configs, runs, results, summaries)"]
        end

        subgraph RUI["ui/"]
            UAPP["app.py\nHome · quick stats"]
            USID["_sidebar.py\nProject selector"]
            UOV["1_Overview.py\nScenario × year status matrix"]
            UDET["2_Scenario_Detail.py\nPeriod-level detail"]
            UDASH["3_Revenue_Dashboard.py\nCharts · exports"]
            UMAN["4_Manifest_Editor.py\nEnter toll rates →\nwrite manifest.json"]
            UREG["5_Config_Registry.py\nManage route / ATC\nconfig registry"]
        end

    end

    %% ── Data / Storage ──
    subgraph DATA["Data / Storage"]
        LN["loaded_network.csv\n(CUBE model output)"]
        TV["toll_volume.csv\n(OD-pair volumes)"]
        MF["manifest.json\n(toll rates per segment)"]
        CNT["datasets/{corridor}/Counts/\nObserved counts (Total, Auto, MT, HT)"]
        DB[("SQLite .db\nscenario_runs\ncapture_rate_results\nrevenue_path_results\nrevenue_period_summary\nrevenue_year_summary\nroute_config_registry\natc_config_registry")]
    end

    CALOUT["CSV outputs\n(calibration_* / atc_summary_* / post_processed_*)"]

    %% ════════════════════════════════
    %% Calibration flow
    %% ════════════════════════════════
    CLI -->|reads| PY
    CLI -->|invokes| CP
    LN -->|input| CP
    CP -->|"① always: normalize IDs"| FMT
    CP -->|"② always: aggregate to AB/BA"| AGG
    AGG -->|"③ branch on --type"| BRANCH
    BRANCH -->|calibration mode| CC
    BRANCH -->|atc mode| ATCS
    BRANCH -->|atc mode| CPP
    CC -->|reads observed counts| CNT
    CC -->|reads screenline JSON| SCFG
    ATCS -->|reads ATC JSON| ACFG
    CPP -->|reads ATC JSON| ACFG
    CP -->|writes| CALOUT

    %% ════════════════════════════════
    %% Revenue watcher flow
    %% ════════════════════════════════
    WCH -->|reads| PY
    WCH -->|starts| RWAT
    RWAT -->|validates each folder| RVAL
    RWAT -->|processes each run| RPROC
    RVAL -->|uses schemas| RMOD
    RVAL -->|raises| REXC
    MF -->|validated by| RVAL
    RPROC -->|reads constants| RCFG
    RPROC -->|fetches ATC + route configs| RREP
    RPROC -->|calls| RCAP
    RPROC -->|calls| RREV
    RPROC -->|stores all results| RREP
    LN -->|input| RCAP
    TV -->|input| RREV
    RCAP --> AGG
    RCAP --> ATCS
    RCAP --> FMT
    RREV -->|validates manifest| RMOD
    RREV -->|reads constants| RCFG
    RDB -->|manages schema| DB
    RREP -->|reads/writes| DB
    RCFG -->|reads| PY

    %% ════════════════════════════════
    %% UI flow
    %% ════════════════════════════════
    SUI -->|loads| UAPP
    UAPP --> USID
    USID -->|reads projects| PY
    USID -->|inits DB on project change| RDB
    UAPP --> UOV
    UAPP --> UDET
    UAPP --> UDASH
    UAPP --> UMAN
    UAPP --> UREG
    UOV -->|queries| RREP
    UDET -->|queries| RREP
    UDASH -->|queries| RREP
    UMAN -->|queries + updates status| RREP
    UMAN -->|writes| MF
    UREG -->|registers configs| RREP

    %% ════════════════════════════════
    %% Styles
    %% ════════════════════════════════
    style EP   fill:#e3f2fd,stroke:#1565C0,color:#000
    style CFG  fill:#fff8e1,stroke:#F57F17,color:#000
    style CORE fill:#e8f5e9,stroke:#2E7D32,color:#000
    style CAL  fill:#fce4ec,stroke:#880E4F,color:#000
    style REV  fill:#f3e5f5,stroke:#4A148C,color:#000
    style RCORE fill:#ede7f6,stroke:#6A1B9A,color:#000
    style RPIPE fill:#ede7f6,stroke:#6A1B9A,color:#000
    style RSTORE fill:#ede7f6,stroke:#6A1B9A,color:#000
    style RUI  fill:#ede7f6,stroke:#6A1B9A,color:#000
    style DATA fill:#efebe9,stroke:#4E342E,color:#000
```

<!-- ## Module Inventory

| Module | File(s) | Role |
|--------|---------|------|
| **core/formatting** | `core/formatting.py` | Normalize CUBE link ID columns (ID1, A_B → ID); string → int |
| **core/aggregation** | `core/aggregation.py` | Raw CUBE CSV → standardized AB/BA per-class volume table |
| **core/atc_summary** | `core/atc_summary.py` | ATC config + aggregated data → gantry-level volume table |
| **calibration/processor** | `calibration/pipeline/processor.py` | CLI orchestrator; routes to calibration or ATC mode |
| **calibration/calibration** | `calibration/pipeline/calibration.py` | Model vs observed screenline comparison; GEH / PE / RMSE |
| **calibration/post_processing** | `calibration/pipeline/post_processing.py` | Corridor-level speed + volume aggregation |
| **revenue/config** | `revenue/core/config.py` | Project-scoped constants, paths, vehicle class maps |
| **revenue/models** | `revenue/core/models.py` | Pydantic v2 schemas for manifest and route config |
| **revenue/exceptions** | `revenue/core/exceptions.py` | Domain error types |
| **revenue/watcher** | `revenue/watcher.py` | Polling daemon; discovers depth-3 run folders |
| **revenue/processor** | `revenue/pipeline/processor.py` | 8-step run lifecycle orchestrator |
| **revenue/validator** | `revenue/pipeline/validator.py` | File presence + manifest schema validation |
| **revenue/capture_rate** | `revenue/pipeline/capture_rate.py` | EL / (GP+HOV+CD+EL) capture rate per gantry |
| **revenue/revenue** | `revenue/pipeline/revenue.py` | OD-pair toll revenue = volume × sum(segment toll rates) |
| **revenue/database** | `revenue/storage/database.py` | SQLite init, WAL mode, auto-register ATC configs |
| **revenue/repository** | `revenue/storage/repository.py` | All DB read/write (configs, runs, results, summaries) |
| **ui/app** | `revenue/ui/app.py` | Streamlit home page + quick stats |
| **ui/_sidebar** | `revenue/ui/_sidebar.py` | Project selector; DB init on project switch |
| **ui/Overview** | `revenue/ui/pages/1_Overview.py` | Scenario × year status matrix |
| **ui/Scenario_Detail** | `revenue/ui/pages/2_Scenario_Detail.py` | Per-period capture rate + revenue |
| **ui/Revenue_Dashboard** | `revenue/ui/pages/3_Revenue_Dashboard.py` | Charts + exports (Plotly) |
| **ui/Manifest_Editor** | `revenue/ui/pages/4_Manifest_Editor.py` | Enter toll rates → write manifest.json to run folder |
| **ui/Config_Registry** | `revenue/ui/pages/5_Config_Registry.py` | Manage route + ATC config registry via DB | -->
