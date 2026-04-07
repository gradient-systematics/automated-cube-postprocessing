"""
post_processing.py — Corridor-level volume and speed summary (single period).

Iterates the ATC configuration JSON and builds one row per link per lane type,
then aggregates to corridor level:
    - Volume columns (AUTO, HOV, MT, HT) are summed across links.
    - Speed is averaged across links.
"""

import pandas as pd


def _add_post_processing_volume_row(section_location, section_number, corridor_name,
                                    direction, link_type, link_id_list,
                                    model_data, period, link_dir):
    """
    Build detail rows for post-processing — one row per link with volumes and speed.

    Unlike the ATC summary, this function handles a single period and puts all four
    vehicle class volumes in separate columns on the same row, along with speed.
    """
    rows = []
    for link_id in link_id_list:
        selected_data = model_data[model_data["ID"] == link_id]
        row = {
            "Location":  section_location,
            "Segment":   section_number,
            "Direction": direction,
            "Corridor":  corridor_name,
            "Link Type": link_type,
        }
        if not selected_data.empty:
            row["AUTO"]  = selected_data[f"{link_dir}_{period}_AUTO"].values[0]
            row["HOV"]   = selected_data[f"{link_dir}_{period}_HOV"].values[0]
            row["MT"]    = selected_data[f"{link_dir}_{period}_MT"].values[0]
            row["HT"]    = selected_data[f"{link_dir}_{period}_HT"].values[0]
            row["Speed"] = selected_data[f"{link_dir}_{period}_Speed"].values[0]
        else:
            row.update({"AUTO": None, "HOV": None, "MT": None, "HT": None, "Speed": None})
        rows.append(row)
    return pd.DataFrame(rows)


def get_post_processed_data(agg_df, period, configuration):
    """
    Produce a corridor-level post-processed volume summary for a single period.

    Args:
        agg_df (pd.DataFrame): Aggregated model data (output of aggregate_cube_data).
        period (str): Time-of-day period code, e.g. "AM1".
        configuration (list[dict]): Parsed ATC configuration JSON.

    Returns:
        pd.DataFrame: Corridor-level summary with columns:
            Location, Segment, Direction, Corridor, Link Type, AUTO, HOV, MT, HT, Speed
    """
    all_chunks = []
    for section in configuration:
        section_location = section["location"]
        section_number   = section["section"]
        for direction, direction_values in section["direction"].items():
            for corridor, value in direction_values["corridor"].items():
                cor_dir = value["dir"]
                for lane_type in ["GP", "HOV", "CD", "EL"]:
                    id_list = value[lane_type]
                    if id_list:
                        lines = _add_post_processing_volume_row(
                            section_location, section_number, corridor,
                            direction, lane_type, id_list, agg_df, period, cor_dir,
                        )
                        all_chunks.append(lines)

    if not all_chunks:
        return pd.DataFrame()

    final_df = pd.concat(all_chunks, ignore_index=True)

    grouped = (
        final_df
        .groupby(["Location", "Segment", "Direction", "Corridor", "Link Type"],
                 sort=False, as_index=False)
        [["AUTO", "HOV", "MT", "HT", "Speed"]]
        .agg({"AUTO": "sum", "HOV": "sum", "MT": "sum", "HT": "sum", "Speed": "mean"})
    )

    first_idx = (
        final_df
        .drop_duplicates(subset=["Location", "Segment", "Direction", "Corridor", "Link Type"], keep="first")
        .reset_index(drop=True)
    )
    return first_idx[["Location", "Segment", "Direction", "Corridor", "Link Type"]].merge(
        grouped,
        on=["Location", "Segment", "Direction", "Corridor", "Link Type"],
        how="left",
    )
