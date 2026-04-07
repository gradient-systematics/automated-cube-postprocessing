"""
2_Scenario_Detail.py — Per-period detail for a selected scenario.

Shows:
- Period completion grid (rows = years, columns = time periods)
- Per-period capture rate table
- Per-period revenue summary table
"""

import json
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

st.set_page_config(page_title="Scenario Detail", layout="wide")
show_project_selector()

db_path      = st.session_state["db_path"]
time_periods = st.session_state["time_periods"]

st.title("🔍 Scenario Detail")

# ── Scenario selector ─────────────────────────────────────────────────────────
with get_connection(db_path) as conn:
    scenarios = repo.get_distinct_scenarios(conn)

if not scenarios:
    st.info("No scenarios found. Start the watcher daemon.")
    st.stop()

selected_scenario = st.selectbox("Select Scenario", options=scenarios)
if not selected_scenario:
    st.stop()

# ── Load runs for this scenario ───────────────────────────────────────────────
with get_connection(db_path) as conn:
    all_runs = pd.DataFrame(repo.get_all_active_runs(conn))

scenario_runs = all_runs[all_runs["scenario_id"] == selected_scenario].copy()
years = sorted(scenario_runs["year"].unique())

st.markdown(f"**Scenario:** `{selected_scenario}` | **Years found:** {years}")
st.markdown("---")

# ── Period completion grid ────────────────────────────────────────────────────
st.subheader("Period Completion Grid")
st.caption("✅ complete  ⏳ waiting_manifest  ❌ error  ⬜ pending  — missing")

STATUS_EMOJI = {
    "complete":         "✅",
    "waiting_manifest": "⏳",
    "processing":       "🔄",
    "error":            "❌",
    "pending":          "⬜",
}

grid_rows = []
for year in years:
    row = {"Year": year}
    for period in time_periods:
        match = scenario_runs[
            (scenario_runs["year"] == year) & (scenario_runs["time_period"] == period)
        ]
        row[period] = "—" if match.empty else STATUS_EMOJI.get(match.iloc[0]["status"], "?")
    grid_rows.append(row)

grid_df = pd.DataFrame(grid_rows).set_index("Year")
st.dataframe(grid_df, use_container_width=True)

st.markdown("---")

# ── Year selector for detail tables ──────────────────────────────────────────
selected_year = st.selectbox("Select Year for Detail", options=years)

# ── Year summary ──────────────────────────────────────────────────────────────
with get_connection(db_path) as conn:
    ys = repo.get_year_summary(conn, selected_scenario, selected_year)

if ys:
    missing      = json.loads(ys.get("missing_periods") or "[]")
    complete_flag = bool(ys.get("is_complete"))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Revenue",   f"${ys['total_revenue']:,.0f}")
    c2.metric("Periods Done",    f"{ys['processed_period_count']}/{len(time_periods)}")
    c3.metric("Complete",        "Yes ✅" if complete_flag else "No 🔄")
    c4.metric("Missing Periods", ", ".join(missing) if missing else "None")

# ── Revenue period summary table ──────────────────────────────────────────────
st.subheader(f"Revenue by Period — {selected_scenario} / {selected_year}")

with get_connection(db_path) as conn:
    period_rows = repo.get_period_summaries(conn, selected_scenario, selected_year)

if period_rows:
    psum_df = pd.DataFrame(period_rows)
    psum_df["period_order"] = psum_df["time_period"].map(
        {p: i for i, p in enumerate(time_periods)}
    )
    psum_df = psum_df.sort_values("period_order").drop(columns=["period_order", "id", "run_id"])
    currency_cols = [c for c in psum_df.columns if "revenue" in c or "trips" in c]
    st.dataframe(
        psum_df.style.format({c: "{:,.1f}" for c in currency_cols}),
        use_container_width=True,
    )
else:
    st.info("No period summaries yet for this scenario/year.")

st.markdown("---")

# ── Per-period capture rate table ─────────────────────────────────────────────
st.subheader(f"Capture Rate by Period — {selected_scenario} / {selected_year}")
selected_period = st.selectbox("Select Time Period", options=time_periods)

run_match = scenario_runs[
    (scenario_runs["year"] == selected_year) &
    (scenario_runs["time_period"] == selected_period) &
    (scenario_runs["status"] == "complete")
]
if run_match.empty:
    st.info(f"No complete run found for {selected_period}.")
else:
    run_id = int(run_match.iloc[0]["id"])
    with get_connection(db_path) as conn:
        cr_rows = repo.get_capture_rate_results(conn, run_id)

    if cr_rows:
        cr_df = pd.DataFrame(cr_rows).drop(columns=["id", "run_id", "created_at"])
        cr_df["capture_rate_pct"] = (cr_df["capture_rate"] * 100).round(1)
        st.dataframe(
            cr_df.style.format({"capture_rate_pct": "{:.1f}%", "el_volume": "{:,.0f}",
                                "gp_volume": "{:,.0f}", "total_volume": "{:,.0f}"}),
            use_container_width=True,
        )
    else:
        st.info("No capture rate data for this run.")
