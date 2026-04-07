-- schema.sql — SQLite DDL for the revenue automation system
-- Run via database.init_db() on first startup.

-- ─── Config registries ────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS route_config_registry (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type_name   TEXT    NOT NULL UNIQUE,
    corridor    TEXT,
    description TEXT,
    config_json TEXT    NOT NULL,
    created_at  TEXT    DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS atc_config_registry (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type_name   TEXT    NOT NULL UNIQUE,
    corridor    TEXT,
    description TEXT,
    config_json TEXT    NOT NULL,
    created_at  TEXT    DEFAULT (datetime('now'))
);

-- ─── Run tracking ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS scenario_runs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id         TEXT    NOT NULL,
    year                INTEGER NOT NULL,
    time_period         TEXT    NOT NULL,
    version             INTEGER NOT NULL DEFAULT 1,
    is_active           INTEGER NOT NULL DEFAULT 1,   -- 1 = active, 0 = superseded
    status              TEXT    NOT NULL DEFAULT 'pending',
    -- status values:
    --   pending           folder detected but not yet evaluated
    --   waiting_manifest  CSVs present but manifest.json missing
    --   processing        currently being processed
    --   complete          all steps succeeded
    --   error             unrecoverable error (see error_message)
    loaded_network_path TEXT,
    toll_volume_path    TEXT,
    manifest_path       TEXT,
    route_config_type   TEXT,
    atc_config_type     TEXT,
    error_message       TEXT,
    created_at          TEXT    DEFAULT (datetime('now')),
    updated_at          TEXT    DEFAULT (datetime('now')),
    processed_at        TEXT,
    UNIQUE(scenario_id, year, time_period, version)
);

-- ─── Per-gantry capture rate results ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS capture_rate_results (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES scenario_runs(id) ON DELETE CASCADE,
    gantry_location TEXT    NOT NULL,
    section_number  INTEGER,
    direction       TEXT    NOT NULL,
    corridor        TEXT,
    gp_volume       REAL,
    hov_volume      REAL,
    cd_volume       REAL,
    el_volume       REAL,
    total_volume    REAL,
    capture_rate    REAL,   -- EL / (GP + HOV + CD + EL); NULL if denominator = 0
    created_at      TEXT    DEFAULT (datetime('now'))
);

-- ─── Per ramp-pair per vehicle-class revenue detail ───────────────────────────

CREATE TABLE IF NOT EXISTS revenue_path_results (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL REFERENCES scenario_runs(id) ON DELETE CASCADE,
    entry_ramp_id   TEXT    NOT NULL,
    exit_ramp_id    TEXT    NOT NULL,
    vehicle_class   TEXT    NOT NULL,   -- SOV | HOV | LGV | MT | HT
    volume          REAL,
    toll_rate       REAL,               -- sum of segment toll rates along the route for this class
    revenue         REAL,
    created_at      TEXT    DEFAULT (datetime('now'))
);

-- ─── One-row-per-period revenue summary ──────────────────────────────────────

CREATE TABLE IF NOT EXISTS revenue_period_summary (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL UNIQUE REFERENCES scenario_runs(id) ON DELETE CASCADE,
    scenario_id     TEXT    NOT NULL,
    year            INTEGER NOT NULL,
    time_period     TEXT    NOT NULL,
    total_revenue   REAL,
    total_trips     REAL,
    sov_revenue     REAL,
    hov_revenue     REAL,
    lgv_revenue     REAL,
    mt_revenue      REAL,
    ht_revenue      REAL,
    created_at      TEXT    DEFAULT (datetime('now'))
);

-- ─── Dynamic yearly aggregation ──────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS revenue_year_summary (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id            TEXT    NOT NULL,
    year                   INTEGER NOT NULL,
    total_revenue          REAL,
    sov_revenue            REAL,
    hov_revenue            REAL,
    lgv_revenue            REAL,
    mt_revenue             REAL,
    ht_revenue             REAL,
    total_trips            REAL,
    processed_period_count INTEGER DEFAULT 0,
    is_complete            INTEGER DEFAULT 0,   -- 1 when all 11 periods done
    missing_periods        TEXT,                -- JSON array e.g. '["PM3","PM4"]'
    last_updated           TEXT    DEFAULT (datetime('now')),
    UNIQUE(scenario_id, year)
);
