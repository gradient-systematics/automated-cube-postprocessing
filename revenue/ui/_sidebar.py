"""
_sidebar.py — Shared project selector rendered on every UI page.

Usage (top of every page file):
    from revenue.ui._sidebar import show_project_selector
    show_project_selector()

Renders a project dropdown in the sidebar. When the selection changes,
all project-specific values are written to st.session_state and the page
reruns so all widgets immediately reflect the new project.

Session state keys set by this module:
    project_key          — e.g. "i285"
    project_label        — e.g. "I-285 (Atlanta, GA)"
    db_path              — absolute path to the project's SQLite database
    time_periods         — list of time period strings
    valid_years          — list of valid forecast years (ints)
    vehicle_classes      — list of vehicle class strings
    configuration_path   — absolute path to the project's configuration folder
"""

import os
from typing import Optional

import streamlit as st
import yaml

_ui_dir       = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(_ui_dir))
_projects_file = os.path.join(_project_root, "projects.yaml")


def _resolve(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(_project_root, path)


@st.cache_data
def _load_projects() -> dict:
    with open(_projects_file, encoding="utf-8") as f:
        return yaml.safe_load(f).get("projects", {})


def show_project_selector() -> Optional[dict]:
    """
    Render the project selector in the sidebar and keep session state in sync.
    Returns the selected project's config dict.
    """
    projects = _load_projects()
    options  = list(projects.keys())
    labels   = {k: v.get("label", k) for k, v in projects.items()}

    current     = st.session_state.get("project_key")
    default_idx = options.index(current) if current in options else 0

    st.sidebar.markdown("---")
    st.sidebar.subheader("Project")
    selected_key = st.sidebar.selectbox(
        "Active project",
        options=options,
        index=default_idx,
        format_func=lambda k: labels[k],
        key="_project_selector",
    )

    if selected_key != st.session_state.get("project_key"):
        cfg = projects[selected_key]

        st.session_state["project_key"]        = selected_key
        st.session_state["project_label"]      = cfg.get("label", selected_key)
        st.session_state["db_path"]            = _resolve(cfg["db_path"])
        st.session_state["time_periods"]       = cfg["time_periods"]
        st.session_state["valid_years"]        = cfg["valid_years"]
        st.session_state["vehicle_classes"]    = cfg["vehicle_classes"]
        st.session_state["configuration_path"] = _resolve(cfg["configuration_path"])

        # Initialise (or migrate) the database for the newly selected project
        from revenue.storage.database import init_db
        init_db(
            st.session_state["db_path"],
            st.session_state["configuration_path"],
        )

        st.rerun()

    return projects[selected_key]
