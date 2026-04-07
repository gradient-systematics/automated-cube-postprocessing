"""
calibration.py — Screenline calibration summarization.

Compares modelled volumes against observed traffic counts at screenline locations
and produces GEH, PE, RMSE, and %RMSE metrics at link, line, and screenline level.

Four vehicle classifications are produced:
    "Total" — all vehicle types combined (AUTO + HOV + MT + HT)
    "Auto"  — passenger vehicles and HOV (AUTO + HOV)
    "MT"    — medium trucks only
    "HT"    — heavy trucks only
"""

import os

import numpy as np
import pandas as pd

from core.formatting import convert_id


# ── Calibration helpers ───────────────────────────────────────────────────────

def get_selected_count_data(count, id, direction, period_list):
    """
    Extract observed traffic counts for a single link from the count DataFrame.

    Handles single-direction links (e.g. "EB") and bidirectional links (e.g. "EB/WB").
    Returns 0 for missing link IDs rather than raising an error.
    """
    final_selected_df = {"ID": [id]}

    if direction in ["EB", "WB", "NB", "SB"]:
        data = count[count["ID"] == id]
        final_selected_df["AB_DIR"] = [direction]
        final_selected_df["BA_DIR"] = [None]
        for period in period_list:
            final_selected_df[f"Count_{period}_AB"] = [data[f"{period}"].values[0] if not data.empty else 0]
            final_selected_df[f"Count_{period}_BA"] = [0]

    elif direction in ["EB/WB", "NB/SB"]:
        ab_dir = direction.split("/")[0]
        ba_dir = direction.split("/")[1]
        final_selected_df["AB_DIR"] = [ab_dir]
        final_selected_df["BA_DIR"] = [ba_dir]
        ab_df = count[(count["ID"] == id) & (count["Direction"] == ab_dir)]
        ba_df = count[(count["ID"] == id) & (count["Direction"] == ba_dir)]
        for period in period_list:
            final_selected_df[f"Count_{period}_AB"] = [ab_df[f"{period}"].values[0] if not ab_df.empty else 0]
            final_selected_df[f"Count_{period}_BA"] = [ba_df[f"{period}"].values[0] if not ba_df.empty else 0]

    return pd.DataFrame(final_selected_df)


def add_model_data(df, model, period_list, classification="Total"):
    """
    Append model volumes (AB and BA) to a single-link count DataFrame.

    Classification column mapping:
        "Total" → AUTO + HOV + MT + HT
        "Auto"  → AUTO + HOV
        "MT"    → MT
        "HT"    → HT
    """
    classification_cols = {
        "Total": ["AUTO", "HOV", "MT", "HT"],
        "Auto":  ["AUTO", "HOV"],
        "MT":    ["MT"],
        "HT":    ["HT"],
    }
    cols    = classification_cols[classification]
    link_id = df["ID"].values[0]
    model_row = model[model["ID"] == link_id]

    for period in period_list:
        if not model_row.empty:
            ab_total = model_row[[f"AB_{period}_{c}" for c in cols]].sum(axis=1).values[0]
            ba_total = model_row[[f"BA_{period}_{c}" for c in cols]].sum(axis=1).values[0]
            df[f"Model_{period}_AB"] = 0 if pd.isna(ab_total) else ab_total
            df[f"Model_{period}_BA"] = 0 if pd.isna(ba_total) else ba_total
        else:
            df[f"Model_{period}_AB"] = 0
            df[f"Model_{period}_BA"] = 0
    return df


def assign_values(df, screenline_name, line_name, link_id, link_dir, direction,
                  period_list, period_length):
    """
    Build a single output row for one link direction in the calibration summary.

    Metric columns (GEH, PE, RMSE, %RMSE) are left as None at link level;
    they are only computed at line-total and screenline-total level.
    """
    count_data = {f"Count_{p}": df[f"Count_{p}_{direction}"].values[0] for p in period_list}
    model_data = {f"Model_{p}": df[f"Model_{p}_{direction}"].values[0] for p in period_list}
    geh_data   = {f"GEH_{p}":   None for p in period_list}
    pe_data    = {f"PE_{p}":    None for p in period_list}
    rmse_data  = {f"RMSE_{p}":  None for p in period_list}
    prmse_data = {f"%RMSE_{p}": None for p in period_list}

    df_row = {"Screen Line": screenline_name, "Name": line_name,
              "Direction": link_dir, "GNRC ID": link_id}
    for key, variable in {"Count": count_data, "Model": model_data, "GEH": geh_data,
                          "PE": pe_data, "RMSE": rmse_data, "%RMSE": prmse_data}.items():
        for period in period_list:
            df_row[f"{key} {period}"] = variable[f"{key}_{period}"]

    return pd.DataFrame([df_row])


def create_df_row(df, screenline_name, line_name, link_id, link_direction,
                  period_list, period_length):
    """
    Create one or two output rows for a link depending on whether it is bidirectional.
    """
    if link_direction in ["NB/SB", "EB/WB"]:
        direction_1, direction_2 = link_direction.split("/")
        if df["AB_DIR"].values[0] == direction_1 and df["BA_DIR"].values[0] == direction_2:
            ab_df = assign_values(df, screenline_name, line_name, link_id, direction_1, "AB", period_list, period_length)
            ba_df = assign_values(df, screenline_name, line_name, link_id, direction_2, "BA", period_list, period_length)
            df = pd.concat([ab_df, ba_df], ignore_index=True)
        elif df["BA_DIR"].values[0] == direction_1 and df["AB_DIR"].values[0] == direction_2:
            ba_df = assign_values(df, screenline_name, line_name, link_id, direction_1, "BA", period_list, period_length)
            ab_df = assign_values(df, screenline_name, line_name, link_id, direction_2, "AB", period_list, period_length)
            df = pd.concat([ab_df, ba_df], ignore_index=True)
    else:
        df = assign_values(df, screenline_name, line_name, link_id,
                           link_direction, "AB", period_list, period_length)
    return df


def add_line_total(df, columns_to_sum, period_list, period_length):
    """
    Append a "Line Total" row with GEH and PE computed from the summed link volumes.

    GEH = sqrt( 2*(M/h - C/h)^2 / (M/h + C/h) )  where h = period length in hours.
    PE  = (M / C) - 1
    """
    df.loc["Total", columns_to_sum] = df[columns_to_sum].sum()
    df.loc["Total", "Name"]         = "Line Total"
    df.loc["Total", "Screen Line"]  = df["Screen Line"].values[0]
    df["Direction"] = df["Direction"].astype(object)
    df["GNRC ID"]   = df["GNRC ID"].astype(object)
    df.loc["Total", ["Direction", "GNRC ID"]] = ""

    geh_line = {}
    pe_line  = {}
    for idx, period in enumerate(period_list):
        divider    = period_length[idx]
        model_line = float(df.loc["Total", f"Model {period}"])
        count_line = float(df.loc["Total", f"Count {period}"])
        denom_geh = (model_line / divider) + (count_line / divider)
        geh_line[f"GEH_{period}"] = (
            np.sqrt((((model_line / divider - count_line / divider) ** 2) * 2) / denom_geh)
            if denom_geh != 0 else None
        )
        pe_line[f"PE_{period}"] = (
            (model_line / count_line) - 1
            if count_line != 0 else None
        )

    rmse_line  = {f"RMSE_{p}":  None for p in period_list}
    prmse_line = {f"%RMSE_{p}": None for p in period_list}

    for key, variable in {"GEH": geh_line, "PE": pe_line,
                          "RMSE": rmse_line, "%RMSE": prmse_line}.items():
        for period in period_list:
            df.loc["Total", [f"{key} {period}"]] = variable[f"{key}_{period}"]

    return df.reset_index(drop=True)


def add_scrline_total(scrline_dataframe, column_list, columns_to_sum, period_list, period_length):
    """
    Append a "Screen Line Total" row with GEH, PE, RMSE, and %RMSE.

    RMSE  = sqrt( mean( (M_i - C_i)^2 ) )
    %RMSE = RMSE / mean(C_i)
    """
    df = scrline_dataframe[scrline_dataframe["Name"] == "Line Total"].copy()

    df.loc["Scr_Total", columns_to_sum] = df[columns_to_sum].sum()
    df.loc["Scr_Total", "Name"]         = "Screen Line Total"
    df.loc["Scr_Total", "Screen Line"]  = scrline_dataframe["Screen Line"].values[0]
    df["Direction"] = df["Direction"].astype(object)
    df["GNRC ID"]   = df["GNRC ID"].astype(object)
    df.loc["Scr_Total", ["Direction", "GNRC ID"]] = ""

    geh_total = {}
    pe_total  = {}
    for idx, period in enumerate(period_list):
        divider     = period_length[idx]
        model_total = float(df.loc["Scr_Total", f"Model {period}"])
        count_total = float(df.loc["Scr_Total", f"Count {period}"])
        denom_geh = (model_total / divider) + (count_total / divider)
        geh_total[f"GEH_{period}"] = (
            np.sqrt((((model_total / divider - count_total / divider) ** 2) * 2) / denom_geh)
            if denom_geh != 0 else None
        )
        pe_total[f"PE_{period}"] = (
            (model_total / count_total) - 1
            if count_total != 0 else None
        )

    for key, variable in {"GEH": geh_total, "PE": pe_total}.items():
        for period in period_list:
            df.loc["Scr_Total", f"{key} {period}"] = variable[f"{key}_{period}"]

    rmse_df     = scrline_dataframe[scrline_dataframe["Name"] != "Line Total"]
    rmse_total  = {}
    prmse_total = {}
    for period in period_list:
        model     = rmse_df[f"Model {period}"]
        count     = rmse_df[f"Count {period}"]
        avg_count = float(count.mean())
        rmse      = float(np.sqrt(((model - count) ** 2).mean()))
        rmse_total[f"RMSE_{period}"]   = rmse
        prmse_total[f"%RMSE_{period}"] = (rmse / avg_count) if avg_count != 0 else None

    for key, variable in {"RMSE": rmse_total, "%RMSE": prmse_total}.items():
        for period in period_list:
            df.loc["Scr_Total", f"{key} {period}"] = variable[f"{key}_{period}"]

    return df.loc["Scr_Total", column_list].to_frame().T


# ── Public entry point ────────────────────────────────────────────────────────

def summarize_calibration_result(json_screenline_configuration, count_path,
                                  aggregated_data, period_list, period_length):
    """
    Build calibration summary tables comparing model volumes to observed counts.

    Args:
        json_screenline_configuration (list[dict]): Parsed screenline configuration JSON.
        count_path (str): Folder containing Total.csv, Auto.csv, MT.csv, HT.csv.
        aggregated_data (pd.DataFrame): Output of aggregate_cube_data().
        period_list (list[str]): Period codes, e.g. ["AM"].
        period_length (list[int]): Hours per period in same order as period_list.

    Returns:
        dict[str, pd.DataFrame]: Keys are "Total", "Auto", "MT", "HT".
    """
    vhl_classification = ["Total", "Auto", "MT", "HT"]

    columns_list  = ["Screen Line", "Name", "Direction", "GNRC ID"]
    columns_list += [f"Count {p}" for p in period_list]
    columns_list += [f"Model {p}" for p in period_list]
    columns_list += [f"GEH {p}"   for p in period_list]
    columns_list += [f"PE {p}"    for p in period_list]
    columns_list += [f"RMSE {p}"  for p in period_list]
    columns_list += [f"%RMSE {p}" for p in period_list]

    columns_to_sum  = [f"Count {p}" for p in period_list]
    columns_to_sum += [f"Model {p}" for p in period_list]

    count_datasets = {
        cls: pd.read_csv(os.path.join(count_path, f"{cls}.csv"))
        for cls in vhl_classification
    }

    screenline_df = {}
    for classification in vhl_classification:
        count_data     = count_datasets[classification]
        summary_chunks = []

        for scrline in json_screenline_configuration:
            scrline_chunks = []

            for line in scrline["line_name_numbers"].values():
                link_rows = []

                for link in line["links"].values():
                    link_id        = convert_id(link["link_id"])
                    link_direction = link["link_direction"]

                    if link_id and link_direction:
                        selected_id_df = get_selected_count_data(
                            count_data, link_id, link_direction, period_list
                        )
                        model_added_df = add_model_data(
                            selected_id_df, aggregated_data, period_list, classification
                        )
                        if not model_added_df.empty:
                            link_df = create_df_row(
                                model_added_df,
                                scrline["screenline_name"], line["line_name"],
                                link_id, link_direction, period_list, period_length,
                            )
                            link_rows.append(link_df)

                if link_rows:
                    line_df = pd.concat(link_rows, ignore_index=True)
                else:
                    line_df = pd.DataFrame(columns=columns_list)
                final_line_df = add_line_total(line_df, columns_to_sum, period_list, period_length)
                scrline_chunks.append(final_line_df)

            scrline_df = (pd.concat(scrline_chunks, ignore_index=True)
                          if scrline_chunks else pd.DataFrame(columns=columns_list))
            scrline_total = add_scrline_total(
                scrline_df, columns_list, columns_to_sum, period_list, period_length
            )
            scrline_df = pd.concat([scrline_df, scrline_total], ignore_index=True)
            scrline_df = scrline_df.round(2)
            summary_chunks.append(scrline_df)

        screenline_df[classification] = (
            pd.concat(summary_chunks, ignore_index=True)
            if summary_chunks else pd.DataFrame(columns=columns_list)
        )

    return screenline_df
