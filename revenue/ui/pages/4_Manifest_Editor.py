"""
4_Manifest_Editor.py — Enter toll rates for runs waiting for manifest.json.

Workflow:
1. Lists all runs with status='waiting_manifest'.
2. User selects a run and fills in:
   - route_config_type (dropdown from DB registry)
   - atc_config_type (dropdown from DB registry)
   - Segment toll rates (dynamic table: one row per segment)
   - Optional metadata (VOT, trip_table_version, cap_factor)
3. On submit: writes manifest.json to the run folder.
4. The watcher picks it up on the next poll cycle.
"""

import json
import os
import sys

import streamlit as st

_ui_pages     = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(_ui_pages)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from revenue.ui._sidebar import show_project_selector
from revenue.storage.database import get_connection
from revenue.storage import repository as repo

MANIFEST_FILENAME = "manifest.json"

st.set_page_config(page_title="Manifest Editor", layout="wide")
show_project_selector()

db_path         = st.session_state["db_path"]
vehicle_classes = st.session_state["vehicle_classes"]

st.title("📝 Manifest Editor")
st.caption(
    "Enter toll rates for runs waiting for their manifest. "
    "After submitting, the watcher daemon will pick up the manifest automatically."
)

# ── Load waiting runs and available config types ──────────────────────────────
with get_connection(db_path) as conn:
    waiting_runs = repo.get_runs_by_status(conn, "waiting_manifest")
    route_types  = [r["type_name"] for r in repo.get_all_route_config_types(conn)]
    atc_types    = [r["type_name"] for r in repo.get_all_atc_config_types(conn)]

if not waiting_runs:
    st.success("✅ No runs are waiting for manifests.")
    st.stop()

st.info(f"**{len(waiting_runs)} run(s)** are waiting for toll rate input.")

# ── Run selector ──────────────────────────────────────────────────────────────
run_labels = [
    f"{r['scenario_id']} / {r['year']} / {r['time_period']}"
    for r in waiting_runs
]
selected_label = st.selectbox("Select Run", options=run_labels)
if not selected_label:
    st.stop()

selected_run = waiting_runs[run_labels.index(selected_label)]
run_folder   = os.path.dirname(selected_run.get("manifest_path", ""))

st.markdown(
    f"**Folder:** `{run_folder}`  \n"
    f"**Scenario:** `{selected_run['scenario_id']}`  \n"
    f"**Year:** `{selected_run['year']}`  \n"
    f"**Period:** `{selected_run['time_period']}`"
)
st.markdown("---")

# ── Form ──────────────────────────────────────────────────────────────────────
with st.form("manifest_form"):
    st.subheader("Config Type Selection")
    col1, col2 = st.columns(2)
    with col1:
        if route_types:
            route_config_type = st.selectbox(
                "Route Config Type", options=route_types,
                help="Select the design's route config. Register new ones in Config Registry.",
            )
        else:
            route_config_type = st.text_input(
                "Route Config Type",
                help="No route configs registered yet. Go to Config Registry to add one.",
            )
    with col2:
        if atc_types:
            atc_config_type = st.selectbox(
                "ATC Config Type", options=atc_types,
                help="Select the ATC configuration for capture rate calculation.",
            )
        else:
            atc_config_type = st.text_input(
                "ATC Config Type",
                help="No ATC configs registered yet. They are auto-registered from configuration/.",
            )

    st.subheader("Segment Toll Rates")
    st.caption(f"Enter one row per express-lane segment. Vehicle classes: {', '.join(vehicle_classes)}")

    num_segments  = st.number_input("Number of segments", min_value=1, max_value=30, value=1, step=1)
    segments_data = []
    for i in range(int(num_segments)):
        st.markdown(f"**Segment {i + 1}**")
        cols   = st.columns([2] + [1] * len(vehicle_classes))
        seg_id = cols[0].text_input("Segment ID", key=f"seg_id_{i}", value=f"SEG{i+1:02d}")
        rates  = {}
        for j, vc in enumerate(vehicle_classes):
            rates[vc] = cols[j + 1].number_input(
                vc, min_value=0.0, step=0.25, format="%.2f", key=f"rate_{i}_{vc}"
            )
        segments_data.append({"segment_id": seg_id, "toll_rates": rates})

    st.subheader("Optional Metadata")
    col_a, col_b, col_c = st.columns(3)
    vot                = col_a.number_input("VOT ($/hr)", min_value=0.0, step=1.0,  value=0.0)
    trip_table_version = col_b.text_input("Trip Table Version", value="")
    cap_factor         = col_c.number_input("Cap Factor",       min_value=0.0, step=0.01, value=0.0)

    submitted = st.form_submit_button("💾 Save manifest.json")

# ── Write manifest on submit ──────────────────────────────────────────────────
if submitted:
    if not route_config_type or not atc_config_type:
        st.error("Route Config Type and ATC Config Type are required.")
    elif any(not s["segment_id"].strip() for s in segments_data):
        st.error("All segment IDs must be non-empty.")
    else:
        manifest_dict = {
            "scenario_id":       selected_run["scenario_id"],
            "year":              selected_run["year"],
            "time_period":       selected_run["time_period"],
            "route_config_type": route_config_type,
            "atc_config_type":   atc_config_type,
            "segments":          segments_data,
        }
        if vot > 0:
            manifest_dict["vot"] = vot
        if trip_table_version:
            manifest_dict["trip_table_version"] = trip_table_version
        if cap_factor > 0:
            manifest_dict["cap_factor"] = cap_factor

        manifest_path = os.path.join(run_folder, MANIFEST_FILENAME)
        try:
            os.makedirs(run_folder, exist_ok=True)
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump(manifest_dict, f, indent=2)
            st.success(
                f"✅ manifest.json written to `{manifest_path}`  \n"
                "The watcher daemon will process this run on the next poll cycle."
            )
            with st.expander("Preview manifest.json"):
                st.json(manifest_dict)
        except OSError as exc:
            st.error(f"Failed to write manifest: {exc}")
