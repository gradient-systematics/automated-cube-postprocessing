"""
2_View_Results.py — Browse and visualise calibration / ATC output CSV files.

File type is detected from the filename:
    *_calibration_*    — screenline calibration: GEH colour coding, PE as %, total rows highlighted
    *_atc_summary_*    — ATC gantry summary: Total / Direction Total rows highlighted
    *_post_processed_* — corridor aggregation: volume and speed columns formatted
"""

import os
import pathlib
import sys

import pandas as pd
import streamlit as st

_ui_pages     = os.path.dirname(os.path.abspath(__file__))
_project_root = os.path.dirname(os.path.dirname(os.path.dirname(_ui_pages)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from calibration.ui._sidebar import show_project_selector

st.set_page_config(page_title="View Results", layout="wide")
show_project_selector()

st.title("📋 View Results")

# ── Folder input ───────────────────────────────────────────────────────────────
output_dir = st.text_input(
    "Output folder",
    placeholder="e.g. C:/path/to/test/calibration/I285/output",
)

if not output_dir:
    st.info("Enter an output folder path to browse result files.")
    st.stop()

folder = pathlib.Path(output_dir)
if not folder.is_dir():
    st.error("Folder does not exist.")
    st.stop()

csv_files = sorted(
    (f for f in folder.iterdir() if f.is_file() and f.suffix.lower() == ".csv"),
    key=lambda f: f.stat().st_mtime,
    reverse=True,
)

if not csv_files:
    st.warning("No CSV files found in this folder.")
    st.stop()

selected_file = st.selectbox(
    f"{len(csv_files)} file(s) — newest first",
    options=csv_files,
    format_func=lambda p: p.name,
)

df = pd.read_csv(selected_file)
fname_lower = selected_file.name.lower()

col_info, col_dl = st.columns([5, 1])
col_info.caption(
    f"{len(df):,} rows · {len(df.columns)} columns · "
    f"{selected_file.stat().st_size / 1024:.1f} KB"
)
with open(selected_file, "rb") as fh:
    col_dl.download_button(
        "⬇ Download",
        data=fh.read(),
        file_name=selected_file.name,
        mime="text/csv",
    )

st.markdown("---")


# ── Styler helpers ─────────────────────────────────────────────────────────────

def _geh_color(val) -> str:
    try:
        v = float(val)
    except (TypeError, ValueError):
        return ""
    if v < 5:
        return "background-color: #d4edda; color: #155724"   # green
    if v < 10:
        return "background-color: #fff3cd; color: #856404"   # amber
    return "background-color: #f8d7da; color: #721c24"        # red


def _pe_color(val) -> str:
    try:
        v = abs(float(val))
    except (TypeError, ValueError):
        return ""
    if v < 0.10:
        return "background-color: #d4edda; color: #155724"
    if v < 0.25:
        return "background-color: #fff3cd; color: #856404"
    return "background-color: #f8d7da; color: #721c24"


def _row_highlight(row, name_col: str, total_label: str, subtotal_label: str) -> list[str]:
    val = str(row.get(name_col, "")) if hasattr(row, "get") else str(row[name_col])
    if val == subtotal_label:
        return ["background-color: #cfe2ff; font-weight: bold"] * len(row)
    if val == total_label:
        return ["background-color: #e9ecef; font-weight: bold"] * len(row)
    return [""] * len(row)


# ── Calibration view ───────────────────────────────────────────────────────────

def render_calibration(df: pd.DataFrame) -> None:
    geh_cols   = [c for c in df.columns if c.startswith("GEH ")]
    pe_cols    = [c for c in df.columns if c.startswith("PE ")]
    count_cols = [c for c in df.columns if c.startswith("Count ")]
    model_cols = [c for c in df.columns if c.startswith("Model ")]
    rmse_cols  = [c for c in df.columns if c.startswith("RMSE ") or c.startswith("%RMSE ")]

    # ── GEH summary metrics ───────────────────────────────────────────────────
    if geh_cols and "Name" in df.columns:
        link_rows = df[~df["Name"].isin(["Line Total", "Screen Line Total"])]
        st.subheader("GEH Summary")
        cols = st.columns(min(len(geh_cols), 6))
        for i, col_name in enumerate(geh_cols):
            series = pd.to_numeric(link_rows[col_name], errors="coerce").dropna()
            if not series.empty:
                pct_good = (series < 5).mean() * 100
                cols[i % len(cols)].metric(
                    col_name,
                    f"{series.mean():.2f} avg",
                    f"{pct_good:.0f}% links < 5",
                )
        st.markdown("---")

    # ── Row type filter ───────────────────────────────────────────────────────
    if "Name" in df.columns:
        row_types = st.multiselect(
            "Show row types",
            options=["Link rows", "Line Total", "Screen Line Total"],
            default=["Link rows", "Line Total", "Screen Line Total"],
        )
        mask = pd.Series(False, index=df.index)
        if "Link rows" in row_types:
            mask |= ~df["Name"].isin(["Line Total", "Screen Line Total"])
        if "Line Total" in row_types:
            mask |= df["Name"] == "Line Total"
        if "Screen Line Total" in row_types:
            mask |= df["Name"] == "Screen Line Total"
        display_df = df[mask].copy()
    else:
        display_df = df.copy()

    # ── Build format dict ─────────────────────────────────────────────────────
    fmt: dict = {}
    for c in count_cols + model_cols:
        fmt[c] = "{:,.0f}"
    for c in geh_cols + rmse_cols:
        fmt[c] = "{:.2f}"
    for c in pe_cols:
        fmt[c] = "{:.2%}"

    styler = display_df.style.format(fmt, na_rep="—")

    if geh_cols:
        styler = styler.map(_geh_color, subset=geh_cols)
    if pe_cols:
        styler = styler.map(_pe_color, subset=pe_cols)
    if "Name" in display_df.columns:
        styler = styler.apply(
            lambda row: _row_highlight(row, "Name", "Line Total", "Screen Line Total"),
            axis=1,
        )

    st.dataframe(styler, use_container_width=True, height=520)


# ── ATC summary view ───────────────────────────────────────────────────────────

def render_atc_summary(df: pd.DataFrame) -> None:
    meta_cols = {"Location", "Segment", "Direction", "Corridor", "Link Type", "Vehicle Type", "Link ID", "DY"}
    num_cols  = [c for c in df.columns if c not in meta_cols]

    # ── Daily totals per location ─────────────────────────────────────────────
    if "Vehicle Type" in df.columns and "DY" in df.columns:
        dir_totals = df[df["Vehicle Type"] == "Direction Total"]
        if not dir_totals.empty and "Location" in df.columns:
            st.subheader("Daily Volume by Location")
            summary = dir_totals.groupby("Location")["DY"].sum().reset_index()
            n_cols = min(len(summary), 5)
            if n_cols > 0:
                cols = st.columns(n_cols)
                for i, row in summary.iterrows():
                    cols[i % n_cols].metric(str(row["Location"]), f"{row['DY']:,.0f}")
            st.markdown("---")

    fmt = {c: "{:,.0f}" for c in num_cols if c in df.columns}
    if "DY" in df.columns:
        fmt["DY"] = "{:,.0f}"

    def _atc_row(row) -> list[str]:
        vt = str(row.get("Vehicle Type", "")) if hasattr(row, "get") else str(row["Vehicle Type"])
        if vt == "Direction Total":
            return ["background-color: #cfe2ff; font-weight: bold"] * len(row)
        if vt == "Total":
            return ["background-color: #e9ecef; font-weight: bold"] * len(row)
        return [""] * len(row)

    styler = df.style.format(fmt, na_rep="—")
    if "Vehicle Type" in df.columns:
        styler = styler.apply(_atc_row, axis=1)

    st.dataframe(styler, use_container_width=True, height=520)


# ── Post-processed view ────────────────────────────────────────────────────────

def render_post_processed(df: pd.DataFrame) -> None:
    vol_cols   = [c for c in ["AUTO", "HOV", "MT", "HT"] if c in df.columns]
    speed_cols = [c for c in df.columns if "speed" in c.lower()]

    if vol_cols:
        st.subheader("Total Volume by Vehicle Class")
        totals = df[vol_cols].sum()
        cols   = st.columns(len(vol_cols))
        for i, (cls, val) in enumerate(totals.items()):
            cols[i].metric(cls, f"{val:,.0f}")
        st.markdown("---")

    fmt: dict = {c: "{:,.0f}" for c in vol_cols}
    fmt.update({c: "{:.1f}" for c in speed_cols})

    st.dataframe(df.style.format(fmt, na_rep="—"), use_container_width=True, height=520)


# ── Dispatch ───────────────────────────────────────────────────────────────────

if "_calibration_" in fname_lower:
    render_calibration(df)
elif "_atc_summary_" in fname_lower:
    render_atc_summary(df)
elif "_post_processed_" in fname_lower:
    render_post_processed(df)
else:
    st.dataframe(df, use_container_width=True)
