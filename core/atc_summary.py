"""
atc_summary.py — ATC gantry-level volume summarization.

Produces a flat table showing modelled volumes per gantry section broken down
by direction, corridor, lane type (GP/HOV/CD/EL), and vehicle type.
Corridor totals and direction totals are appended after each group.

Used by both:
  - revenue/pipeline/capture_rate.py  (to compute EL capture rates)
  - calibration/pipeline/processor.py (to write the full ATC summary CSV)
"""

import pandas as pd


# ── Internal helper ───────────────────────────────────────────────────────────

def _make_total_row(df: pd.DataFrame, label: str, source_df: pd.DataFrame = None) -> pd.DataFrame:
    """
    Create a summary row by summing all non-metadata columns from source_df.

    Metadata columns are set to None; all numeric columns (period volumes, DY)
    are summed.
    """
    if source_df is None:
        source_df = df
    meta_cols = {"Location", "Segment", "Direction", "Corridor", "Link Type", "Link ID", "Vehicle Type"}
    row = {col: None for col in df.columns}
    row["Vehicle Type"] = label
    for col in df.columns:
        if col not in meta_cols:
            row[col] = source_df[col].sum()
    return pd.DataFrame([row])


# ── Public helpers (used by summarize_atc_result) ─────────────────────────────

def add_model_row(section_location, section_number, corridor_name, direction,
                  link_type, link_id_list, model_data, period_list, dir_value):
    """
    Build detail rows for the ATC table — one row per link per vehicle type.

    For each link ID and each vehicle type (AUTO, HOV, MT, HT) a row is created
    with the modelled volume for every period plus a daily total (DY).
    """
    rows = []
    for link_id in link_id_list:
        selected_data = model_data[model_data["ID"] == link_id]
        for vehicle_type in ["AUTO", "HOV", "MT", "HT"]:
            row = {
                "Location":     section_location,
                "Segment":      section_number,
                "Direction":    direction,
                "Corridor":     corridor_name,
                "Link Type":    link_type,
                "Vehicle Type": vehicle_type,
                "Link ID":      link_id,
            }
            if not selected_data.empty:
                for period in period_list:
                    row[period] = selected_data[f"{dir_value}_{period}_{vehicle_type}"].values[0]
                row["DY"] = sum(row[period] for period in period_list)
            else:
                for period in period_list:
                    row[period] = None
                row["DY"] = None
            rows.append(row)
    return pd.DataFrame(rows)


def get_corridor_total(df: pd.DataFrame) -> pd.DataFrame:
    """Return a total row summing all lane types within a corridor."""
    return _make_total_row(df, "Total")


def get_direction_total(df: pd.DataFrame) -> pd.DataFrame:
    """Return a total row summing the corridor Total rows within a direction."""
    return _make_total_row(df, "Direction Total",
                           source_df=df[df["Vehicle Type"] == "Total"])


# ── Public entry point ────────────────────────────────────────────────────────

def summarize_atc_result(json_section_configuration, aggregated_data, period_list):
    """
    Build the ATC gantry-level volume summary table.

    Args:
        json_section_configuration (list[dict]): Parsed ATC configuration JSON.
        aggregated_data (pd.DataFrame): Output of aggregate_cube_data().
        period_list (list[str]): Period codes to include, e.g. ["AM1", "PM1"].

    Returns:
        pd.DataFrame: Flat table with Location, Segment, Direction, Corridor,
                      Link Type, Vehicle Type, Link ID, <period>…, DY columns,
                      with corridor-total and direction-total rows interleaved.
    """
    section_chunks = []

    for section in json_section_configuration:
        section_location = section["location"]
        section_number   = section["section"]
        direction_chunks = []

        for direction, direction_values in section["direction"].items():
            corridor_chunks = []

            for corridor, value in direction_values["corridor"].items():
                lane_chunks = []
                dir_value   = value["dir"]

                for lane_type in ["GP", "HOV", "CD", "EL"]:
                    id_list = value[lane_type]
                    if id_list:
                        lines = add_model_row(
                            section_location, section_number, corridor,
                            direction, lane_type, id_list,
                            aggregated_data, period_list, dir_value,
                        )
                        lane_chunks.append(lines)

                if lane_chunks:
                    corridor_df    = pd.concat(lane_chunks, ignore_index=True)
                    total_corridor = get_corridor_total(corridor_df)
                    corridor_chunks.append(corridor_df)
                    corridor_chunks.append(total_corridor)

            if corridor_chunks:
                direction_df    = pd.concat(corridor_chunks, ignore_index=True)
                direction_total = get_direction_total(direction_df)
                direction_chunks.append(direction_df)
                direction_chunks.append(direction_total)

        if direction_chunks:
            section_chunks.append(pd.concat(direction_chunks, ignore_index=True))

    return pd.concat(section_chunks, ignore_index=True) if section_chunks else pd.DataFrame()
