"""
3_Revenue_Dashboard.py — Revenue charts and exports.

Charts:
- Total revenue by year (bar) for a selected scenario
- Revenue by time period (bar) for a selected scenario × year
- Revenue breakdown by vehicle class (stacked bar)
- Multi-scenario comparison by year (line)
"""

import io
import os
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

_ui_pages     = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(_ui_pages)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from revenue.ui._sidebar import show_project_selector
from revenue.storage.database import get_connection
from revenue.storage import repository as repo

st.set_page_config(page_title="Revenue Dashboard", layout="wide")
show_project_selector()

db_path         = st.session_state["db_path"]
time_periods    = st.session_state["time_periods"]
vehicle_classes = st.session_state["vehicle_classes"]

st.title("💰 Revenue Dashboard")

# ── Load data ─────────────────────────────────────────────────────────────────
with get_connection(db_path) as conn:
    scenarios     = repo.get_distinct_scenarios(conn)
    year_summaries = repo.get_all_year_summaries(conn)

if not scenarios:
    st.info("No data yet. Start the watcher daemon and process some runs.")
    st.stop()

ys_df = pd.DataFrame(year_summaries) if year_summaries else pd.DataFrame()

# ── Sidebar controls ──────────────────────────────────────────────────────────
st.sidebar.header("Filters")
selected_scenarios = st.sidebar.multiselect(
    "Scenarios", options=scenarios, default=scenarios[:1]
)
compare_mode = st.sidebar.checkbox("Multi-scenario comparison mode", value=False)

# ── Section 1: Revenue by Year ────────────────────────────────────────────────
st.subheader("Annual Revenue by Scenario")

if not ys_df.empty and selected_scenarios:
    filtered_ys = ys_df[ys_df["scenario_id"].isin(selected_scenarios)].copy()
    filtered_ys["year"] = filtered_ys["year"].astype(str)

    if not filtered_ys.empty:
        fig = px.bar(
            filtered_ys,
            x="year", y="total_revenue", color="scenario_id",
            barmode="group",
            labels={"total_revenue": "Total Revenue ($)", "year": "Year"},
            title="Annual Revenue by Scenario",
        )
        fig.update_layout(legend_title="Scenario")
        st.plotly_chart(fig, use_container_width=True)

        incomplete = filtered_ys[filtered_ys["is_complete"] == 0]
        if not incomplete.empty:
            st.caption(
                f"⚠️ {len(incomplete)} scenario-year(s) are incomplete (partial period coverage). "
                "Shown revenue is a partial sum."
            )
    else:
        st.info("No year-level revenue data for selected scenarios.")
else:
    st.info("Select at least one scenario to display charts.")

st.markdown("---")

# ── Section 2: Revenue by Period (single scenario × year) ─────────────────────
st.subheader("Revenue by Time Period")

col1, col2 = st.columns(2)
with col1:
    sel_scenario = st.selectbox("Scenario", options=selected_scenarios or scenarios)
with col2:
    with get_connection(db_path) as conn:
        run_years = sorted(set(
            r["year"] for r in repo.get_all_active_runs(conn)
            if r["scenario_id"] == sel_scenario
        ))
    sel_year = st.selectbox("Year", options=run_years) if run_years else None

if sel_scenario and sel_year:
    with get_connection(db_path) as conn:
        period_rows = repo.get_period_summaries(conn, sel_scenario, sel_year)

    if period_rows:
        per_df = pd.DataFrame(period_rows)
        per_df["period_order"] = per_df["time_period"].map(
            {p: i for i, p in enumerate(time_periods)}
        )
        per_df = per_df.sort_values("period_order")

        class_cols           = [f"{c.lower()}_revenue" for c in vehicle_classes]
        available_class_cols = [c for c in class_cols if c in per_df.columns]

        if available_class_cols:
            melt_df = per_df[["time_period"] + available_class_cols].melt(
                id_vars="time_period",
                value_vars=available_class_cols,
                var_name="vehicle_class",
                value_name="revenue",
            )
            melt_df["vehicle_class"] = melt_df["vehicle_class"].str.replace("_revenue", "").str.upper()
            melt_df["period_order"]  = melt_df["time_period"].map(
                {p: i for i, p in enumerate(time_periods)}
            )
            melt_df = melt_df.sort_values("period_order")

            fig2 = px.bar(
                melt_df,
                x="time_period", y="revenue", color="vehicle_class",
                title=f"Revenue by Period — {sel_scenario} / {sel_year}",
                labels={"revenue": "Revenue ($)", "time_period": "Period"},
                category_orders={"time_period": time_periods},
            )
            st.plotly_chart(fig2, use_container_width=True)

        display_cols = ["time_period", "total_revenue", "total_trips"] + available_class_cols
        st.dataframe(
            per_df[display_cols].style.format(
                {c: "${:,.0f}" for c in ["total_revenue"] + available_class_cols}
                | {"total_trips": "{:,.0f}"}
            ),
            use_container_width=True,
        )

        csv_buffer = io.StringIO()
        per_df.to_csv(csv_buffer, index=False)
        st.download_button(
            "⬇️ Export Period Data (CSV)",
            data=csv_buffer.getvalue(),
            file_name=f"{sel_scenario}_{sel_year}_revenue_by_period.csv",
            mime="text/csv",
        )
    else:
        st.info("No period data for this scenario / year.")

st.markdown("---")

# ── Section 3: Multi-scenario year comparison ─────────────────────────────────
if compare_mode and not ys_df.empty:
    st.subheader("Multi-Scenario Year Comparison")

    comp_scenarios = st.multiselect(
        "Scenarios to Compare", options=scenarios, default=scenarios[:3]
    )
    if comp_scenarios:
        comp_df = ys_df[ys_df["scenario_id"].isin(comp_scenarios)].copy()
        comp_df["year"] = comp_df["year"].astype(int)
        comp_df = comp_df.sort_values(["scenario_id", "year"])

        fig3 = px.line(
            comp_df,
            x="year", y="total_revenue", color="scenario_id",
            markers=True,
            title="Annual Revenue Comparison Across Scenarios",
            labels={"total_revenue": "Total Revenue ($)", "year": "Year"},
        )
        st.plotly_chart(fig3, use_container_width=True)

        comp_pivot = comp_df.pivot(index="year", columns="scenario_id", values="total_revenue")
        csv2 = io.StringIO()
        comp_pivot.to_csv(csv2)
        st.download_button(
            "⬇️ Export Comparison Table (CSV)",
            data=csv2.getvalue(),
            file_name="revenue_scenario_comparison.csv",
            mime="text/csv",
        )
