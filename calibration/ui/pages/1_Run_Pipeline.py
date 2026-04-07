"""
1_Run_Pipeline.py — Run calibration or ATC pipeline from the Streamlit UI.

Supports two input methods:
    Upload file(s) — one or more loaded_network CSV files uploaded directly
    Folder path    — path to a folder; all CSVs inside are processed in batch

Time period is auto-detected from each filename. Files whose names do not
contain a recognised period code are skipped with an error message.
"""

import os
import pathlib
import re
import sys
import tempfile

import streamlit as st

_ui_pages     = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(_ui_pages)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from calibration.ui._sidebar import list_config_files, show_project_selector
from calibration.pipeline.processor import process

st.set_page_config(page_title="Run Pipeline", layout="wide")
show_project_selector()

project_key        = st.session_state.get("project_key", "")
time_periods       = st.session_state.get("time_periods", [])
configuration_path = st.session_state.get("configuration_path", "")
count_folder       = st.session_state.get("count_folder", "")

st.title("▶️ Run Pipeline")


# ── Period detection helper ────────────────────────────────────────────────────

def detect_period(filename: str, known_periods: list[str]) -> str | None:
    """
    Return the first period code found in filename (case-insensitive), or None.

    Search order (longest first to avoid partial matches):
      1. Exact codes from known_periods  (e.g. AM1, PM2, MD, OP)
      2. Base codes derived by stripping trailing digits  (e.g. AM1→AM, PM2→PM)

    This ensures a file named '..._AM_...' is detected even when the project
    only defines AM1, AM2, etc. in projects.yaml.

    Tokens are matched with non-alphanumeric boundaries to prevent false
    matches (e.g. 'AM' inside 'NAME' or 'FRAME').
    """
    stem = pathlib.Path(filename).stem

    # Build base codes: strip trailing digits, keep only those that differ
    base_codes = list(dict.fromkeys(
        re.sub(r"\d+$", "", p)
        for p in known_periods
        if re.sub(r"\d+$", "", p) != p          # only if it actually changed
    ))

    # Exact codes first, then base codes; longer tokens tried before shorter ones
    search_list = sorted(known_periods, key=len, reverse=True) + \
                  sorted(base_codes,    key=len, reverse=True)

    for p in search_list:
        if re.search(rf"(?<![A-Za-z0-9]){re.escape(p)}(?![A-Za-z0-9])", stem, re.IGNORECASE):
            return p.upper()
    return None


# ── Settings ───────────────────────────────────────────────────────────────────
st.subheader("Settings")
col1, col2 = st.columns(2)

with col1:
    run_type = st.selectbox("Run type", ["calibration", "atc"])

with col2:
    config_map = list_config_files(configuration_path, run_type)
    if config_map:
        config_name = st.selectbox("Configuration file", options=list(config_map.keys()))
        config_path = config_map[config_name]
        st.caption(f"`{config_path}`")
    else:
        st.warning("No matching config files found for this project / run type.")
        config_name = ""
        config_path = ""

st.caption(
    f"Time period is auto-detected from each filename using project periods: "
    f"`{'  |  '.join(time_periods)}`"
)

output_dir = st.text_input(
    "Output folder",
    placeholder="Leave blank to write next to each input file",
)

st.markdown("---")

# ── Input ──────────────────────────────────────────────────────────────────────
st.subheader("Input Files")
upload_tab, folder_tab = st.tabs(["Upload File(s)", "Folder Path"])

# Each entry: (abs_path, is_temp, original_filename)
files_to_run: list[tuple[str, bool, str]] = []

with upload_tab:
    uploaded_files = st.file_uploader(
        "Upload one or more loaded_network CSV files",
        type=["csv"],
        accept_multiple_files=True,
    )
    if uploaded_files:
        rows = []
        for uf in uploaded_files:
            period = detect_period(uf.name, time_periods)
            rows.append({
                "File": uf.name,
                "Detected period": period if period else "❌ not found",
            })
        st.table(rows)

with folder_tab:
    folder_input = st.text_input(
        "Folder containing loaded_network CSV files",
        placeholder="e.g. C:/ModelRuns/I285/scenario_A",
    )
    if folder_input:
        fp = pathlib.Path(folder_input)
        if fp.is_dir():
            found = sorted(f for f in fp.iterdir() if f.is_file() and f.suffix.lower() == ".csv")
            if found:
                rows = []
                for f in found:
                    period = detect_period(f.name, time_periods)
                    rows.append({
                        "File": f.name,
                        "Detected period": period if period else "❌ not found",
                    })
                st.table(rows)
            else:
                st.warning("No CSV files found in that folder.")
        elif folder_input:
            st.error("Folder does not exist.")

st.markdown("---")

# ── Run button ─────────────────────────────────────────────────────────────────
has_input = bool(
    (uploaded_files if "uploaded_files" in dir() else [])
    or (found if "found" in dir() else [])
)
can_run = has_input and bool(config_path)

if st.button("▶  Run", type="primary", use_container_width=True, disabled=not can_run):

    # ── Build file list ────────────────────────────────────────────────────────
    run_list: list[tuple[str, bool, str]] = []

    if uploaded_files:
        for uf in uploaded_files:
            tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False)
            tmp.write(uf.getvalue())
            tmp.close()
            run_list.append((tmp.name, True, uf.name))
    elif "found" in dir() and found:
        for f in found:
            run_list.append((str(f), False, f.name))

    resolved_output = os.path.abspath(output_dir.strip()) if output_dir.strip() else ""
    if resolved_output:
        os.makedirs(resolved_output, exist_ok=True)

    results: dict[str, dict] = {}
    progress_bar = st.progress(0.0, text="Starting…")
    status_msg   = st.empty()

    for i, (fpath, is_temp, original_name) in enumerate(run_list):
        progress_bar.progress(i / len(run_list), text=f"Processing: {original_name}")

        # ── Detect period from original filename ───────────────────────────────
        period = detect_period(original_name, time_periods)
        if period is None:
            results[original_name] = {
                "status": "error",
                "error": (
                    f"Cannot detect time period from filename '{original_name}'. "
                    f"Rename the file to include a period code "
                    f"({', '.join(time_periods)})."
                ),
            }
            if is_temp:
                try:
                    os.unlink(fpath)
                except OSError:
                    pass
            continue

        file_out = resolved_output if resolved_output else str(pathlib.Path(fpath).parent)
        status_msg.info(f"**{original_name}** — `{run_type}` · period `{period}`")

        try:
            output_files = process(
                loaded_network_path=fpath,
                project_key=project_key,
                period=period,
                run_type=run_type,
                config_path=config_path,
                output_dir=file_out,
                count_folder=count_folder if run_type == "calibration" else "",
            )
            results[original_name] = {
                "status": "ok",
                "files": output_files,
                "output_dir": file_out,
                "period": period,
            }
        except Exception as exc:
            results[original_name] = {"status": "error", "error": str(exc)}
        finally:
            if is_temp:
                try:
                    os.unlink(fpath)
                except OSError:
                    pass

    progress_bar.progress(1.0, text="Complete.")
    status_msg.empty()
    st.session_state["run_results"] = results

# ── Results ────────────────────────────────────────────────────────────────────
if "run_results" in st.session_state:
    results = st.session_state["run_results"]
    st.markdown("---")
    st.subheader("Results")

    ok_count  = sum(1 for r in results.values() if r["status"] == "ok")
    err_count = len(results) - ok_count
    c1, c2 = st.columns(2)
    c1.metric("Completed", ok_count)
    c2.metric("Errors",    err_count)

    for fname, result in results.items():
        if result["status"] == "ok":
            with st.expander(
                f"✅  {fname}  (period: {result.get('period', '?')})", expanded=True
            ):
                st.caption(f"Output folder: `{result['output_dir']}`")
                for label, fpath_out in result["files"].items():
                    col_a, col_b = st.columns([4, 1])
                    col_a.code(pathlib.Path(fpath_out).name)
                    try:
                        with open(fpath_out, "rb") as fh:
                            col_b.download_button(
                                "⬇ Download",
                                data=fh.read(),
                                file_name=pathlib.Path(fpath_out).name,
                                mime="text/csv",
                                key=f"dl_{label}_{fname}",
                            )
                    except FileNotFoundError:
                        col_b.warning("File missing")
        else:
            with st.expander(f"❌  {fname}", expanded=True):
                st.error(result["error"])
