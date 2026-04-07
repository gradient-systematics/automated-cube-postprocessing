"""
_sidebar.py — Shared project selector for the Calibration & ATC UI.

Usage (top of every page file):
    from calibration.ui._sidebar import show_project_selector
    show_project_selector()

Session state keys set by this module:
    project_key          — e.g. "i285"
    project_label        — e.g. "I-285 (Atlanta, GA)"
    time_periods         — list of time period strings
    configuration_path   — absolute path to the project's configuration folder
    count_folder         — absolute path to observed count CSVs (calibration only)
"""

import os
import pathlib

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


def list_config_files(configuration_path: str, run_type: str) -> dict[str, str]:
    """
    Return {filename: abs_path} for JSON configs matching the run type.

    calibration → files containing "screenline" in the name
    atc         → files containing "atc" in the name
    """
    if not configuration_path:
        return {}
    folder = pathlib.Path(configuration_path)
    if not folder.is_dir():
        return {}
    keyword = "screenline" if run_type == "calibration" else "atc"
    files = sorted(
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() == ".json" and keyword in f.name.lower()
    )
    return {f.name: str(f) for f in files}


def show_project_selector():
    """Render project selector in sidebar and sync session state."""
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
        raw_cf = cfg.get("count_folder", "")

        st.session_state["project_key"]        = selected_key
        st.session_state["project_label"]      = cfg.get("label", selected_key)
        st.session_state["time_periods"]       = cfg.get("time_periods", [])
        st.session_state["configuration_path"] = _resolve(cfg["configuration_path"])
        st.session_state["count_folder"]       = _resolve(raw_cf) if raw_cf else ""
        st.rerun()

    return projects[selected_key]
