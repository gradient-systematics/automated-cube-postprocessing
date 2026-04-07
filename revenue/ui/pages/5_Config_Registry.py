"""
5_Config_Registry.py — Register and manage route configs and ATC configs.

Route configs:
    Uploaded as JSON files (list of {entry_ramp_id, exit_ramp_id, segments}).
    Assigned a type_name and corridor, then stored in the DB.

ATC configs:
    Auto-registered from configuration/ on watcher startup.
    Can also be uploaded manually here.
    Same format as existing *-atc-main-configuration-*.json files.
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

st.set_page_config(page_title="Config Registry", layout="wide")
show_project_selector()

db_path            = st.session_state["db_path"]
configuration_path = st.session_state["configuration_path"]

st.title("⚙️ Config Registry")
st.caption(
    "Register route configs and ATC configs. "
    "ATC configs are auto-registered from configuration/ on watcher startup."
)

# ── Current registry contents ─────────────────────────────────────────────────
tab_route, tab_atc = st.tabs(["Route Configs", "ATC Configs"])

with tab_route:
    st.subheader("Registered Route Configs")
    with get_connection(db_path) as conn:
        route_entries = repo.get_all_route_config_types(conn)

    if route_entries:
        rd = pd.DataFrame(route_entries)
        st.dataframe(rd[["type_name", "corridor", "description", "created_at"]],
                     use_container_width=True)
    else:
        st.info("No route configs registered yet.")

    st.markdown("---")
    st.subheader("Register a New Route Config")
    st.caption(
        "Upload a JSON file in the format: "
        "`[{\"entry_ramp_id\": \"R01\", \"exit_ramp_id\": \"R05\", \"segments\": [\"SEG01\",\"SEG02\"]}]`"
    )

    with st.form("register_route_config"):
        rc_type_name   = st.text_input("Type Name",             placeholder="e.g. Design003")
        rc_corridor    = st.text_input("Corridor",              placeholder="e.g. I285")
        rc_description = st.text_input("Description (optional)", placeholder="e.g. I-285 Design 003 ramp routing")
        rc_file        = st.file_uploader("Route Config JSON", type=["json"])
        rc_submitted   = st.form_submit_button("Register")

    if rc_submitted:
        if not rc_type_name.strip():
            st.error("Type name is required.")
        elif rc_file is None:
            st.error("Please upload a JSON file.")
        else:
            try:
                raw = json.load(rc_file)
                if not isinstance(raw, list):
                    raise ValueError("Route config must be a JSON array.")
                required_keys = {"entry_ramp_id", "exit_ramp_id", "segments"}
                for i, entry in enumerate(raw[:3]):
                    missing = required_keys - set(entry.keys())
                    if missing:
                        raise ValueError(f"Entry {i} missing keys: {missing}")
                config_json = json.dumps(raw)
                with get_connection(db_path) as conn:
                    repo.register_route_config(
                        conn,
                        type_name=rc_type_name.strip(),
                        config_json=config_json,
                        corridor=rc_corridor.strip(),
                        description=rc_description.strip(),
                    )
                st.success(f"✅ Route config '{rc_type_name}' registered ({len(raw)} routes).")
                st.rerun()
            except (json.JSONDecodeError, ValueError) as exc:
                st.error(f"Invalid JSON: {exc}")

with tab_atc:
    st.subheader("Registered ATC Configs")
    with get_connection(db_path) as conn:
        atc_entries = repo.get_all_atc_config_types(conn)

    if atc_entries:
        ad = pd.DataFrame(atc_entries)
        st.dataframe(ad[["type_name", "corridor", "description", "created_at"]],
                     use_container_width=True)
    else:
        st.info("No ATC configs registered. Start the watcher daemon to auto-register from configuration/.")

    st.markdown("---")
    st.subheader("Register a New ATC Config Manually")
    st.caption(
        "Upload a JSON file in the same format as the existing "
        "`*-atc-main-configuration-*.json` files."
    )

    with st.form("register_atc_config"):
        atc_type_name   = st.text_input("Type Name",             placeholder="e.g. R2R20")
        atc_corridor    = st.text_input("Corridor",              placeholder="e.g. I285")
        atc_description = st.text_input("Description (optional)", placeholder="e.g. I-285 R2R 20-gantry configuration")
        atc_file        = st.file_uploader("ATC Config JSON", type=["json"])
        atc_submitted   = st.form_submit_button("Register")

    if atc_submitted:
        if not atc_type_name.strip():
            st.error("Type name is required.")
        elif atc_file is None:
            st.error("Please upload a JSON file.")
        else:
            try:
                raw = json.load(atc_file)
                if not isinstance(raw, list):
                    raise ValueError("ATC config must be a JSON array.")
                config_json = json.dumps(raw)
                with get_connection(db_path) as conn:
                    repo.register_atc_config(
                        conn,
                        type_name=atc_type_name.strip(),
                        config_json=config_json,
                        corridor=atc_corridor.strip(),
                        description=atc_description.strip(),
                    )
                st.success(f"✅ ATC config '{atc_type_name}' registered ({len(raw)} gantry sections).")
                st.rerun()
            except (json.JSONDecodeError, ValueError) as exc:
                st.error(f"Invalid JSON: {exc}")

    st.markdown("---")
    st.subheader("Refresh from configuration/ Folder")
    if st.button("🔄 Re-scan configuration/ and register any missing ATC configs"):
        from revenue.storage.database import _auto_register_atc_configs
        _auto_register_atc_configs(db_path, configuration_path)
        st.success("Re-scan complete.")
        st.rerun()
