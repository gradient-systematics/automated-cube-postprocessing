"""
exceptions.py — Custom exceptions for the revenue automation system.
"""


class ManifestMissingError(FileNotFoundError):
    """Raised when manifest.json is absent from a run folder."""


class ManifestValidationError(ValueError):
    """Raised when manifest.json fails Pydantic schema validation."""


class ConfigTypeNotFoundError(KeyError):
    """Raised when a route_config_type or atc_config_type is not in the registry."""


class ProcessingError(RuntimeError):
    """Raised when the processing pipeline encounters an unrecoverable error."""


class TollVolumeError(ValueError):
    """Raised when toll_volume.csv is missing expected columns or OD pairs."""
