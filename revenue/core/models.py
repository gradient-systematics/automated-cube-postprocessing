"""
models.py — Pydantic v2 schemas for manifest.json and route config JSON.

ManifestSchema   — validates the manifest.json placed in each run folder
SegmentTollRates — toll rates per vehicle class for a single segment
RampRoute        — maps one entry/exit ramp pair to a list of segment IDs
RouteConfigSchema — the full route config JSON (list of RampRoute entries)
"""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, field_validator, model_validator

from revenue.core.config import TIME_PERIODS, VALID_YEARS, VEHICLE_CLASSES


class SegmentTollRates(BaseModel):
    """Toll rates for a single express-lane segment, one rate per vehicle class."""

    segment_id: str
    toll_rates: Dict[str, float]

    @field_validator("toll_rates")
    @classmethod
    def all_classes_present(cls, v: Dict[str, float]) -> Dict[str, float]:
        missing = [c for c in VEHICLE_CLASSES if c not in v]
        if missing:
            raise ValueError(
                f"toll_rates is missing vehicle classes: {missing}. "
                f"Expected all of {VEHICLE_CLASSES}."
            )
        for cls_name, rate in v.items():
            if rate < 0:
                raise ValueError(f"toll_rate for {cls_name} must be >= 0, got {rate}")
        return v


class ManifestSchema(BaseModel):
    """
    Schema for manifest.json placed in each run folder.

    Example::

        {
          "scenario_id": "DesignA_VOT35",
          "year": 2033,
          "time_period": "AM1",
          "route_config_type": "Design003",
          "atc_config_type": "R2R20",
          "segments": [
            {
              "segment_id": "SEG01",
              "toll_rates": {"SOV": 2.50, "HOV": 1.25, "LGV": 2.50, "MT": 5.00, "HT": 7.50}
            }
          ],
          "vot": 35.0,
          "trip_table_version": "v2.1",
          "cap_factor": 0.85,
          "adjustment_factors": {}
        }
    """

    scenario_id: str
    year: int
    time_period: str
    route_config_type: str
    atc_config_type: str
    segments: List[SegmentTollRates]

    # Optional metadata
    vot: Optional[float] = None
    trip_table_version: Optional[str] = None
    cap_factor: Optional[float] = None
    adjustment_factors: Optional[Dict] = None

    @field_validator("year")
    @classmethod
    def valid_year(cls, v: int) -> int:
        if v not in VALID_YEARS:
            raise ValueError(f"year {v} is not in valid years {VALID_YEARS}")
        return v

    @field_validator("time_period")
    @classmethod
    def valid_time_period(cls, v: str) -> str:
        if v not in TIME_PERIODS:
            raise ValueError(f"time_period '{v}' is not in {TIME_PERIODS}")
        return v

    @field_validator("scenario_id")
    @classmethod
    def non_empty_scenario_id(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("scenario_id must not be empty")
        return v.strip()

    @model_validator(mode="after")
    def at_least_one_segment(self) -> "ManifestSchema":
        if not self.segments:
            raise ValueError("manifest must define at least one segment with toll rates")
        return self

    def get_toll_map(self) -> Dict[str, Dict[str, float]]:
        """Return {segment_id: {vehicle_class: toll_rate}} for quick lookup."""
        return {seg.segment_id: seg.toll_rates for seg in self.segments}


class RampRoute(BaseModel):
    """Maps one ramp-to-ramp OD pair to an ordered list of segment IDs."""

    entry_ramp_id: str
    exit_ramp_id: str
    segments: List[str]

    @field_validator("segments")
    @classmethod
    def non_empty_segments(cls, v: List[str]) -> List[str]:
        if not v:
            raise ValueError("each ramp route must reference at least one segment")
        return v


class RouteConfigSchema(BaseModel):
    """
    Schema for the route config JSON file (one per design/corridor).

    The file is a JSON array, so wrap it: ``RouteConfigSchema(routes=[...])``.

    Example file content::

        [
          {"entry_ramp_id": "R01", "exit_ramp_id": "R05", "segments": ["SEG01", "SEG02"]},
          {"entry_ramp_id": "R01", "exit_ramp_id": "R03", "segments": ["SEG01"]}
        ]
    """

    routes: List[RampRoute]

    def build_lookup(self) -> Dict[tuple, List[str]]:
        """Return {(entry_ramp_id, exit_ramp_id): [segment_ids]} for O(1) lookup."""
        return {(r.entry_ramp_id, r.exit_ramp_id): r.segments for r in self.routes}
