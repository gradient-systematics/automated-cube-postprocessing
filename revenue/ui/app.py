"""
app.py — Streamlit entry point for the Revenue Automation Dashboard.

Run with:
    streamlit run revenue/ui/app.py

No environment variables required. Select the active project from the
sidebar dropdown; all pages update automatically.

Pages (in revenue/ui/pages/):
    1_Overview.py          — scenario × year status matrix
    2_Scenario_Detail.py   — period-level detail for one scenario
    3_Revenue_Dashboard.py — charts and exports
    4_Manifest_Editor.py   — enter toll rates for waiting_manifest runs
    5_Config_Registry.py   — register route/ATC configs
"""

import os
import sqlite3
import sys

import streamlit as st

_ui_dir       = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(_ui_dir))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from revenue.ui._sidebar import show_project_selector

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CUBE Revenue Dashboard",
    page_icon="🛣️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Project selector (sets session state, inits DB on change) ─────────────────
show_project_selector()

db_path       = st.session_state["db_path"]
project_label = st.session_state["project_label"]

# ── Home page content ─────────────────────────────────────────────────────────
st.title("🛣️ CUBE Revenue Automation System")
st.caption(f"Active project: **{project_label}**")

st.markdown(
    """
    This dashboard monitors and reports on automated post-processing of CUBE
    express-lane model runs.

    **Use the sidebar** to navigate between pages:

    | Page | Purpose |
    |------|---------|
    | **Overview** | Scenario × year status matrix — see what's complete, pending, or waiting |
    | **Scenario Detail** | Per-period capture rate and revenue for a selected scenario |
    | **Revenue Dashboard** | Charts and tables by year, period, and vehicle class |
    | **Manifest Editor** | Enter toll rates for runs waiting for manifest input |
    | **Config Registry** | Register and manage route configs and ATC configs |

    ---
    **Watcher daemon:** run `python run_revenue_watcher.py --project <key>` to start
    the background folder monitor that processes new model runs automatically.
    """
)

# ── Quick DB stats ────────────────────────────────────────────────────────────
try:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    total    = conn.execute("SELECT COUNT(*) AS c FROM scenario_runs WHERE is_active=1").fetchone()["c"]
    complete = conn.execute("SELECT COUNT(*) AS c FROM scenario_runs WHERE is_active=1 AND status='complete'").fetchone()["c"]
    waiting  = conn.execute("SELECT COUNT(*) AS c FROM scenario_runs WHERE is_active=1 AND status='waiting_manifest'").fetchone()["c"]
    errors   = conn.execute("SELECT COUNT(*) AS c FROM scenario_runs WHERE is_active=1 AND status='error'").fetchone()["c"]
    conn.close()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Runs",       total)
    col2.metric("Complete",         complete)
    col3.metric("Waiting Manifest", waiting)
    col4.metric("Errors",           errors)

except Exception:
    st.info("Database not yet initialised — start the watcher daemon to create it.")
