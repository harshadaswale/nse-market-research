"""Domain-specific exception hierarchy for structured error handling."""

from __future__ import annotations


class PlatformError(Exception):
    """Base exception for all NSE Market Data Research Platform errors."""


class ConfigurationError(PlatformError):
    """Raised when required configuration is missing or invalid."""


class SourceError(PlatformError):
    """Base exception for upstream NSE MCP source failures."""

    is_retryable: bool = False


class SourceConnectionError(SourceError):
    """Raised when the MCP endpoint cannot be reached or drops a connection."""

    is_retryable: bool = True


class SourceTimeoutError(SourceError):
    """Raised when an upstream MCP request exceeds the configured timeout."""

    is_retryable: bool = True


class SourceRateLimitError(SourceError):
    """Raised when the upstream NSE endpoint throttles requests (HTTP 429)."""

    is_retryable: bool = True

    def __init__(self, message: str, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class SourceSchemaDriftError(SourceError):
    """Raised when an upstream payload breaks the verified Phase 2 tool schema."""

    is_retryable: bool = False


class NormalizationError(PlatformError):
    """Raised when raw source payloads cannot be mapped into canonical records."""


class ValidationAbortError(PlatformError):
    """Raised when a batch-level critical validation rule halts ingestion."""


class PersistenceError(PlatformError):
    """Raised when a PostgreSQL transaction or repository operation fails."""
