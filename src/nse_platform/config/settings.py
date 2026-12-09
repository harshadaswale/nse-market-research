"""Centralized, environment-driven application configuration.

All runtime configuration flows through :class:`Settings` loaded via
:func:`load_settings`. Other modules must never read ``os.environ`` directly.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

from nse_platform.common.exceptions import ConfigurationError

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
VALID_LOG_FORMATS = frozenset({"console", "json"})
VALID_ENVIRONMENTS = frozenset({"development", "test", "production"})


def redact_database_url(database_url: str) -> str:
    """Return a database URL with password credentials masked for safe logging."""
    parts = urlsplit(database_url)
    if not parts.password:
        return database_url
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    user = parts.username or ""
    netloc = f"{user}:***@{host}{port}" if user else f"{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable runtime settings validated at startup."""

    database_url: str
    test_database_url: str | None
    nse_bhavcopy_mcp_url: str
    nse_live_cm_mcp_url: str
    http_timeout_seconds: float
    max_retries: int
    retry_backoff_base_seconds: float
    app_env: str
    log_level: str
    log_format: str
    log_file_path: Path | None
    market_timezone: str

    def __post_init__(self) -> None:
        if not self.database_url.startswith(("postgresql://", "postgresql+psycopg://")):
            raise ConfigurationError(
                "DATABASE_URL must use a PostgreSQL scheme "
                "(postgresql:// or postgresql+psycopg://)."
            )
        if self.test_database_url is not None and not self.test_database_url.startswith(
            ("postgresql://", "postgresql+psycopg://")
        ):
            raise ConfigurationError(
                "TEST_DATABASE_URL must use a PostgreSQL scheme when provided."
            )
        for name, url in (
            ("NSE_BHAVCOPY_MCP_URL", self.nse_bhavcopy_mcp_url),
            ("NSE_LIVE_CM_MCP_URL", self.nse_live_cm_mcp_url),
        ):
            if not url.startswith("https://"):
                raise ConfigurationError(f"{name} must start with https://.")
        if self.http_timeout_seconds <= 0:
            raise ConfigurationError("HTTP_TIMEOUT_SECONDS must be greater than 0.")
        if self.max_retries < 0:
            raise ConfigurationError("MAX_RETRIES must be 0 or greater.")
        if self.retry_backoff_base_seconds <= 0:
            raise ConfigurationError("RETRY_BACKOFF_BASE_SECONDS must be greater than 0.")
        if self.app_env not in VALID_ENVIRONMENTS:
            raise ConfigurationError(
                f"APP_ENV must be one of {sorted(VALID_ENVIRONMENTS)}, got {self.app_env!r}."
            )
        if self.log_level not in VALID_LOG_LEVELS:
            raise ConfigurationError(
                f"LOG_LEVEL must be one of {sorted(VALID_LOG_LEVELS)}, got {self.log_level!r}."
            )
        if self.log_format not in VALID_LOG_FORMATS:
            raise ConfigurationError(
                f"LOG_FORMAT must be one of {sorted(VALID_LOG_FORMATS)}, got {self.log_format!r}."
            )
        try:
            ZoneInfo(self.market_timezone)
        except ZoneInfoNotFoundError as exc:
            raise ConfigurationError(
                f"MARKET_TIMEZONE is not a valid IANA timezone: {self.market_timezone!r}."
            ) from exc

    @property
    def redacted_database_url(self) -> str:
        """Return the configured database URL with any password masked."""
        return redact_database_url(self.database_url)


def _require_env(env: dict[str, str], key: str) -> str:
    value = env.get(key, "").strip()
    if not value:
        raise ConfigurationError(f"Required environment variable {key!r} is missing or empty.")
    return value


def _parse_float(env: dict[str, str], key: str, default: float) -> float:
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"Environment variable {key!r} must be a number, got {raw!r}.") from exc


def _parse_int(env: dict[str, str], key: str, default: int) -> int:
    raw = env.get(key)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(
            f"Environment variable {key!r} must be an integer, got {raw!r}."
        ) from exc


def load_settings(
    env_file: Path | str | None = ".env",
    environ: dict[str, str] | None = None,
) -> Settings:
    """Load and validate application settings from environment variables.

    Args:
        env_file: Optional path to a ``.env`` file loaded when ``environ`` is not supplied.
        environ: Optional mapping override used primarily in tests.

    Returns:
        A validated, immutable :class:`Settings` instance.

    Raises:
        ConfigurationError: If required variables are missing or values are invalid.
    """
    if environ is None:
        if env_file is not None:
            load_dotenv(dotenv_path=env_file, override=False)
        env = dict(os.environ)
    else:
        env = dict(environ)

    test_db_raw = env.get("TEST_DATABASE_URL", "").strip()
    log_file_raw = env.get("LOG_FILE_PATH", "").strip()

    return Settings(
        database_url=_require_env(env, "DATABASE_URL"),
        test_database_url=test_db_raw or None,
        nse_bhavcopy_mcp_url=env.get(
            "NSE_BHAVCOPY_MCP_URL", "https://mcp.nseindia.in/bhavcopy/cm/mcp"
        ).strip(),
        nse_live_cm_mcp_url=env.get(
            "NSE_LIVE_CM_MCP_URL", "https://mcp.nseindia.in/cmmkt/mcp"
        ).strip(),
        http_timeout_seconds=_parse_float(env, "HTTP_TIMEOUT_SECONDS", 30.0),
        max_retries=_parse_int(env, "MAX_RETRIES", 3),
        retry_backoff_base_seconds=_parse_float(env, "RETRY_BACKOFF_BASE_SECONDS", 2.0),
        app_env=env.get("APP_ENV", "development").strip().lower(),
        log_level=env.get("LOG_LEVEL", "INFO").strip().upper(),
        log_format=env.get("LOG_FORMAT", "console").strip().lower(),
        log_file_path=Path(log_file_raw) if log_file_raw else None,
        market_timezone=env.get("MARKET_TIMEZONE", "Asia/Kolkata").strip(),
    )
