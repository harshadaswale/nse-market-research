"""Shared domain enumerations used across ingestion, validation, storage, and UI."""

from __future__ import annotations

from enum import StrEnum


class ValidationSeverity(StrEnum):
    """Three-tier validation severity contract."""

    CRITICAL = "CRITICAL"
    WARNING = "WARNING"
    INFO = "INFO"


class DatasetType(StrEnum):
    """Canonical dataset identifiers tracked in ingestion logs and validation events."""

    DAILY_STOCK_DATA = "daily_stock_data"
    MARKET_INDICES = "market_indices"
    MARKET_BREADTH = "market_breadth"
    MARKET_MOVERS = "market_movers"
    SECURITY_52W_OBSERVATIONS = "security_52w_observations"
    MARKET_SNAPSHOTS = "market_snapshots"


class IngestionStatus(StrEnum):
    """Lifecycle states for an ingestion run."""

    STARTED = "STARTED"
    SUCCEEDED = "SUCCEEDED"
    SUCCEEDED_WITH_WARNINGS = "SUCCEEDED_WITH_WARNINGS"
    FAILED = "FAILED"


class DataOrigin(StrEnum):
    """Distinguishes source-reported metrics from platform-derived calculations."""

    SOURCE = "SOURCE"
    DERIVED = "DERIVED"


class PriceBasis(StrEnum):
    """Indicates whether stored historical prices are raw or corporate-action adjusted."""

    RAW = "RAW"
    ADJUSTED = "ADJUSTED"
