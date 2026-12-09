"""Unit tests for centralized configuration loading and DSN redaction."""

from __future__ import annotations

import unittest
from pathlib import Path

from nse_platform.common.exceptions import ConfigurationError
from nse_platform.config.settings import load_settings, redact_database_url


class TestSettings(unittest.TestCase):
    """Verify environment parsing, defaults, validation, and secret redaction."""

    def test_load_settings_valid_defaults(self) -> None:
        settings = load_settings(
            environ={"DATABASE_URL": "postgresql+psycopg://user:secret@localhost:5432/nse"}
        )
        self.assertEqual(settings.app_env, "development")
        self.assertEqual(settings.log_level, "INFO")
        self.assertEqual(settings.log_format, "console")
        self.assertEqual(settings.http_timeout_seconds, 30.0)
        self.assertEqual(settings.max_retries, 3)
        self.assertEqual(settings.market_timezone, "Asia/Kolkata")
        self.assertEqual(
            settings.redacted_database_url,
            "postgresql+psycopg://user:***@localhost:5432/nse",
        )

    def test_missing_database_url_raises_configuration_error(self) -> None:
        with self.assertRaises(ConfigurationError):
            load_settings(environ={})

    def test_non_postgres_database_url_raises_configuration_error(self) -> None:
        with self.assertRaises(ConfigurationError):
            load_settings(environ={"DATABASE_URL": "sqlite:///local.db"})

    def test_invalid_http_timeout_raises_configuration_error(self) -> None:
        with self.assertRaises(ConfigurationError):
            load_settings(
                environ={
                    "DATABASE_URL": "postgresql://u:p@localhost:5432/db",
                    "HTTP_TIMEOUT_SECONDS": "-5",
                }
            )

    def test_invalid_timezone_raises_configuration_error(self) -> None:
        with self.assertRaises(ConfigurationError):
            load_settings(
                environ={
                    "DATABASE_URL": "postgresql://u:p@localhost:5432/db",
                    "MARKET_TIMEZONE": "Invalid/Timezone",
                }
            )

    def test_log_file_path_parsed_as_path(self) -> None:
        settings = load_settings(
            environ={
                "DATABASE_URL": "postgresql://u:p@localhost:5432/db",
                "LOG_FILE_PATH": "logs/app.log",
            }
        )
        self.assertEqual(settings.log_file_path, Path("logs/app.log"))

    def test_redact_database_url_handles_no_password(self) -> None:
        url = "postgresql://localhost:5432/nse"
        self.assertEqual(redact_database_url(url), url)


if __name__ == "__main__":
    unittest.main()
