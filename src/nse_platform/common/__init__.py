"""Shared domain primitives: exceptions, enums, and time utilities."""

from nse_platform.common.exceptions import (
    ConfigurationError,
    NormalizationError,
    PersistenceError,
    PlatformError,
    SourceConnectionError,
    SourceError,
    SourceRateLimitError,
    SourceSchemaDriftError,
    SourceTimeoutError,
    ValidationAbortError,
)
from nse_platform.common.types import (
    DataOrigin,
    DatasetType,
    IngestionStatus,
    PriceBasis,
    ValidationSeverity,
)

__all__ = [
    "PlatformError",
    "ConfigurationError",
    "SourceError",
    "SourceConnectionError",
    "SourceRateLimitError",
    "SourceTimeoutError",
    "SourceSchemaDriftError",
    "NormalizationError",
    "ValidationAbortError",
    "PersistenceError",
    "ValidationSeverity",
    "DatasetType",
    "IngestionStatus",
    "DataOrigin",
    "PriceBasis",
]
