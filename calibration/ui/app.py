"""
app.py — Calibration & ATC Pipeline Dashboard

Run from the project root with:
    streamlit run calibration/ui/app.py
"""

import os
import sys

import streamlit as st

_ui_dir       = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(_ui_dir))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from calibration.ui._sidebar import show_project_selector

st.set_page_config(
    page_title="CUBE Calibration & ATC",
    page_icon="📐",
    layout="wide",
    initial_sidebar_state="expanded",
)

show_project_selector()

project_label = st.session_state.get("project_label", "—")

st.title("📐 CUBE Calibration & ATC Pipeline")
st.caption(f"Active project: **{project_label}**")

st.markdown(
    """
    This dashboard provides an interactive interface for the on-demand
    calibration and ATC post-processing pipeline.

    **Use the sidebar to navigate:**

    | Page | Purpose |
    |------|---------|
    | **Run Pipeline** | Upload CSV files or point to a folder, configure the run, and execute |
    | **View Results** | Browse output CSVs with colour-coded GEH/PE metrics and formatted tables |

    ---

    **CLI / shell alternatives** (also supported — UI does not replace these):

    ```bash
    # Single file
    python run_calibration.py --project i285 --period AM1 --type atc \\
        --file "path/to/loaded_network.csv" \\
        --config "configuration/I285/I285-atc-main-configuration.json"\\
        --output "path/to/output_folder"
    ```
    """
)
