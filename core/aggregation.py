"""
aggregation.py — Converts raw CUBE assignment CSV output into a standardised AB/BA format.

CUBE exports one row per link per direction.  For I-24 (bidirectional network) each
physical link appears twice: once with DIR=+1 (AB direction) and once with DIR=-1
(BA direction).  For I-285 (unidirectional network) each link appears once without a
DIR column and is treated as AB-only.

The aggregation step:
    1. Separates AB and BA rows (I-24) or marks the single row as AB (I-285).
    2. Renames raw CUBE volume columns (V_SOV, V_HOV, …) to short internal names.
    3. Derives vehicle-class totals used downstream:
          AUTO       = SOV + LGV   (all passenger/light vehicles)
          HOV        = HOV         (high-occupancy vehicles)
          MT         = MT          (medium trucks)
          HT         = HT          (heavy trucks)
          COMMERCIAL = LGV         (commercial light goods vehicles)
          PASSENGER  = SOV         (private passenger vehicles only)
    4. Produces a single row per link ID with one set of AB/BA columns per period.

When multiple periods are passed in df_dict the per-period DataFrames are merged
on link ID so the final table has all periods side-by-side.
"""

import pandas as pd
from functools import reduce


def aggregate_cube_data(df_dict, project, year="2024"):
    """
    Aggregate raw CUBE volumes into the standardised AB/BA column schema.

    Args:
        df_dict (dict[str, pd.DataFrame]):
            Keys are period codes (e.g. "AM", "PM"), values are the raw CUBE
            DataFrames for that period.
        project (str):
            "I24"  — I-24 Nashville corridor (bidirectional; has a DIR column).
            "I285" — I-285 Atlanta corridor  (unidirectional; no DIR column).
        year (str):
            Optional year suffix appended to every output column name, e.g. "2024"
            → column "AB_AM_AUTO_2024".  Pass "" for no suffix.

    Returns:
        pd.DataFrame: One row per link ID with AB/BA volume and speed columns
                      for every period in df_dict.
    """
    year_str = f"_{year}" if year else ""

    if project == "I24":
        aggregated_df_list = []
        for period, df_p in df_dict.items():

            rename_map = {
                "V_SOV": "sov", "V_HOV": "hov", "V_LGV": "lgv",
                "V_MT":  "mt",  "V_HT":  "ht",  "V_TOT": "tot", "SPEED": "speed"
            }
            src_cols = list(rename_map.keys())

            ab = (df_p[df_p["DIR"] == 1]
                  .set_index("ID")[src_cols]
                  .rename(columns={c: f"ab_{rename_map[c]}" for c in src_cols}))

            ba = (df_p[df_p["DIR"] == -1]
                  .set_index("ID")[src_cols]
                  .rename(columns={c: f"ba_{rename_map[c]}" for c in src_cols}))

            df = ab.join(ba, how="outer").fillna(0).reset_index()

            df[f"AB_{period}_AUTO{year_str}"]       = df["ab_sov"] + df["ab_lgv"]
            df[f"BA_{period}_AUTO{year_str}"]       = df["ba_sov"] + df["ba_lgv"]
            df[f"{period}_AUTO{year_str}"]          = df[f"AB_{period}_AUTO{year_str}"] + df[f"BA_{period}_AUTO{year_str}"]

            df[f"AB_{period}_HOV{year_str}"]        = df["ab_hov"]
            df[f"BA_{period}_HOV{year_str}"]        = df["ba_hov"]
            df[f"{period}_HOV{year_str}"]           = df["ab_hov"] + df["ba_hov"]

            df[f"AB_{period}_MT{year_str}"]         = df["ab_mt"]
            df[f"BA_{period}_MT{year_str}"]         = df["ba_mt"]
            df[f"{period}_MT{year_str}"]            = df["ab_mt"] + df["ba_mt"]

            df[f"AB_{period}_HT{year_str}"]         = df["ab_ht"]
            df[f"BA_{period}_HT{year_str}"]         = df["ba_ht"]
            df[f"{period}_HT{year_str}"]            = df["ab_ht"] + df["ba_ht"]

            df[f"AB_{period}_COMMERCIAL{year_str}"] = df["ab_lgv"]
            df[f"BA_{period}_COMMERCIAL{year_str}"] = df["ba_lgv"]
            df[f"{period}_COMMERCIAL{year_str}"]    = df["ab_lgv"] + df["ba_lgv"]

            df[f"AB_{period}_PASSENGER{year_str}"]  = df["ab_sov"]
            df[f"BA_{period}_PASSENGER{year_str}"]  = df["ba_sov"]
            df[f"{period}_PASSENGER{year_str}"]     = df["ab_sov"] + df["ba_sov"]

            df[f"VOL_{period}AB"]                   = df["ab_tot"]
            df[f"VOL_{period}BA"]                   = df["ba_tot"]

            df[f"AB_{period}_Speed{year_str}"]      = df["ab_speed"]
            df[f"BA_{period}_Speed{year_str}"]      = df["ba_speed"]

            result_cols = [
                "ID",
                f"{period}_AUTO{year_str}",       f"AB_{period}_AUTO{year_str}",       f"BA_{period}_AUTO{year_str}",
                f"{period}_HOV{year_str}",        f"AB_{period}_HOV{year_str}",        f"BA_{period}_HOV{year_str}",
                f"{period}_MT{year_str}",         f"AB_{period}_MT{year_str}",         f"BA_{period}_MT{year_str}",
                f"{period}_HT{year_str}",         f"AB_{period}_HT{year_str}",         f"BA_{period}_HT{year_str}",
                f"{period}_COMMERCIAL{year_str}", f"AB_{period}_COMMERCIAL{year_str}", f"BA_{period}_COMMERCIAL{year_str}",
                f"{period}_PASSENGER{year_str}",  f"AB_{period}_PASSENGER{year_str}",  f"BA_{period}_PASSENGER{year_str}",
                f"VOL_{period}AB", f"VOL_{period}BA",
                f"AB_{period}_Speed{year_str}",   f"BA_{period}_Speed{year_str}",
            ]
            aggregated_df_list.append(df[result_cols])

        return reduce(lambda left, right: pd.merge(left, right, on='ID'), aggregated_df_list)

    elif project == "I285":
        aggregated_df_list = []
        for period, df_p in df_dict.items():

            df_column_names = [
                "ID",
                f"{period}_AUTO{year_str}",       f"AB_{period}_AUTO{year_str}",       f"BA_{period}_AUTO{year_str}",
                f"{period}_HOV{year_str}",        f"AB_{period}_HOV{year_str}",        f"BA_{period}_HOV{year_str}",
                f"{period}_MT{year_str}",         f"AB_{period}_MT{year_str}",         f"BA_{period}_MT{year_str}",
                f"{period}_HT{year_str}",         f"AB_{period}_HT{year_str}",         f"BA_{period}_HT{year_str}",
                f"{period}_COMMERCIAL{year_str}", f"AB_{period}_COMMERCIAL{year_str}", f"BA_{period}_COMMERCIAL{year_str}",
                f"{period}_PASSENGER{year_str}",  f"AB_{period}_PASSENGER{year_str}",  f"BA_{period}_PASSENGER{year_str}",
                f"VOL_{period}AB", f"VOL_{period}BA",
                f"AB_{period}_Speed{year_str}",   f"BA_{period}_Speed{year_str}",
            ]

            required_cols = ["ID", "V_SOV", "V_LGV", "V_HOV", "V_MT", "V_HT", "V_TOT", "SPEED"]
            df_p_clean = df_p[required_cols].copy()

            df_p_clean[f"AB_{period}_AUTO{year_str}"]       = df_p_clean["V_SOV"] + df_p_clean["V_LGV"]
            df_p_clean[f"BA_{period}_AUTO{year_str}"]       = None
            df_p_clean[f"{period}_AUTO{year_str}"]          = df_p_clean[f"AB_{period}_AUTO{year_str}"]

            df_p_clean[f"AB_{period}_HOV{year_str}"]        = df_p_clean["V_HOV"]
            df_p_clean[f"BA_{period}_HOV{year_str}"]        = None
            df_p_clean[f"{period}_HOV{year_str}"]           = df_p_clean["V_HOV"]

            df_p_clean[f"AB_{period}_MT{year_str}"]         = df_p_clean["V_MT"]
            df_p_clean[f"BA_{period}_MT{year_str}"]         = None
            df_p_clean[f"{period}_MT{year_str}"]            = df_p_clean["V_MT"]

            df_p_clean[f"AB_{period}_HT{year_str}"]         = df_p_clean["V_HT"]
            df_p_clean[f"BA_{period}_HT{year_str}"]         = None
            df_p_clean[f"{period}_HT{year_str}"]            = df_p_clean["V_HT"]

            df_p_clean[f"AB_{period}_COMMERCIAL{year_str}"] = df_p_clean["V_LGV"]
            df_p_clean[f"BA_{period}_COMMERCIAL{year_str}"] = None
            df_p_clean[f"{period}_COMMERCIAL{year_str}"]    = df_p_clean["V_LGV"]

            df_p_clean[f"AB_{period}_PASSENGER{year_str}"]  = df_p_clean["V_SOV"]
            df_p_clean[f"BA_{period}_PASSENGER{year_str}"]  = None
            df_p_clean[f"{period}_PASSENGER{year_str}"]     = df_p_clean["V_SOV"]

            df_p_clean[f"VOL_{period}AB"]                   = df_p_clean["V_TOT"]
            df_p_clean[f"VOL_{period}BA"]                   = None

            df_p_clean[f"AB_{period}_Speed{year_str}"]      = df_p_clean["SPEED"]
            df_p_clean[f"BA_{period}_Speed{year_str}"]      = None

            aggregated_df_list.append(df_p_clean[df_column_names].copy())

        return reduce(lambda left, right: pd.merge(left, right, on='ID'), aggregated_df_list)
