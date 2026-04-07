"""
1_Overview.py — Scenario × year status matrix.

Shows all known scenarios across all years with colour-coded status badges.
"""

import os
import sys

import pandas as pd
import streamlit as st

_ui_pages     = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(_ui_pages)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from revenue.ui._sidebar import show_project_selector
from revenue.storage.database import get_connection
from revenue.storage import repository as repo

st.set_page_config(page_title="Overview", layout="wide")
show_project_selector()

db_path      = st.session_state["db_path"]
time_periods = st.session_state["time_periods"]

st.title("📊 Scenario Overview")

# ── Status colour map ─────────────────────────────────────────────────────────
STATUS_EMOJI = {
    "complete":          "✅",
    "waiting_manifest":  "⏳",
    "processing":        "🔄",
    "error":             "❌",
    "pending":           "⬜",
    None:                "—",
}

# ── Load all active runs ───────────────────────────────────────────────────────
with get_connection(db_path) as conn:
    runs = repo.get_all_active_runs(conn)

if not runs:
    st.info("No runs found. Start the watcher daemon and drop model run folders into ModelRuns/.")
    st.stop()

df = pd.DataFrame(runs)

# ── Summary counts ────────────────────────────────────────────────────────────
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Runs",        len(df))
col2.metric("Complete",          (df["status"] == "complete").sum())
col3.metric("Waiting Manifest",  (df["status"] == "waiting_manifest").sum())
col4.metric("Error",             (df["status"] == "error").sum())
col5.metric("Scenarios",         df["scenario_id"].nunique())

st.markdown("---")

# ── Status matrix: scenario × year ───────────────────────────────────────────
st.subheader("Status by Scenario × Year")
st.caption("Each cell shows completion status for that scenario-year (across all periods).")

with get_connection(db_path) as conn:
    year_summaries = repo.get_all_year_summaries(conn)

ys_df = pd.DataFrame(year_summaries) if year_summaries else pd.DataFrame()

scenarios = sorted(df["scenario_id"].unique())
years     = sorted(df["year"].unique())

matrix_rows = []
for scenario in scenarios:
    row = {"Scenario": scenario}
    for year in years:
        if not ys_df.empty:
            match = ys_df[
                (ys_df["scenario_id"] == scenario) & (ys_df["year"] == year)
            ]
            if not match.empty:
                m  = match.iloc[0]
                pct         = int(m["processed_period_count"])
                is_complete = bool(m["is_complete"])
                cell = f"{'✅' if is_complete else '🔄'} {pct}/{len(time_periods)}"
            else:
                year_runs = df[(df["scenario_id"] == scenario) & (df["year"] == year)]
                if year_runs.empty:
                    cell = "—"
                else:
                    statuses = year_runs["status"].unique()
                    if "waiting_manifest" in statuses:
                        cell = f"⏳ {len(year_runs)}"
                    elif "error" in statuses:
                        cell = f"❌ {len(year_runs)}"
                    else:
                        cell = f"⬜ {len(year_runs)}"
        else:
            cell = "—"
        row[str(year)] = cell
    matrix_rows.append(row)

if matrix_rows:
    matrix_df = pd.DataFrame(matrix_rows).set_index("Scenario")
    st.dataframe(matrix_df, use_container_width=True)

st.markdown("---")

# ── Detailed runs table ───────────────────────────────────────────────────────
st.subheader("All Active Runs")

display_df = df[["scenario_id", "year", "time_period", "status",
                 "route_config_type", "atc_config_type",
                 "processed_at", "error_message"]].copy()
display_df["status"] = display_df["status"].map(
    lambda s: f"{STATUS_EMOJI.get(s, '?')} {s}"
)

with st.expander("Filters", expanded=False):
    filter_scenario = st.multiselect("Scenario", options=sorted(df["scenario_id"].unique()))
    filter_status   = st.multiselect("Status",   options=sorted(df["status"].unique()))
    filter_year     = st.multiselect("Year",     options=sorted(df["year"].unique()))

filtered = display_df.copy()
if filter_scenario:
    filtered = filtered[filtered["scenario_id"].isin(filter_scenario)]
if filter_status:
    filtered = filtered[filtered["status"].str.contains("|".join(filter_status), na=False)]
if filter_year:
    filtered = filtered[filtered["year"].isin(filter_year)]

st.dataframe(filtered, use_container_width=True, height=400)
