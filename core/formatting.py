"""
formatting.py — Column standardisation utilities for CUBE CSV inputs.
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)


def standardize_id_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Rename source-specific ID columns to the standard "ID" column name.

    CUBE exports the link ID under different names depending on the model version
    (e.g. "ID1", "A_B", or already "ID").  This function detects which variant is
    present and renames it so downstream code can always reference "ID".
    """
    column_map = {"ID": ["ID1", "A_B", "ID"]}
    reverse_map = {name: std for std, variants in column_map.items() for name in variants}
    renamed = {col: reverse_map[col] for col in df.columns if col in reverse_map}
    if renamed:
        df = df.rename(columns=renamed)
        logger.debug("Renamed columns: %s", renamed)
    return df


def convert_id(value):
    """
    Convert a string link ID to an integer if it contains only digits.

    Configuration JSON files store link IDs as strings.  The aggregated model
    DataFrames store IDs as integers.  This ensures DataFrame lookups match.
    """
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value
