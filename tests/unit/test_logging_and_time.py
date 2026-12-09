"""Unit tests for structured logging, secret scrubbing, and IST/UTC time utilities."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from nse_platform.common.time_utils import IST, ensure_utc, ist_today, to_ist
from nse_platform.config.logging_config import (
    clear_run_context,
    configure_logging,
    scrub_sensitive_text,
    set_run_context,
)


class TestLoggingAndTime(unittest.TestCase):
    """Verify run correlation logging, DSN scrubbing, and timezone conversions."""

    def tearDown(self) -> None:
        clear_run_context()

    def test_scrub_sensitive_text_masks_postgres_password(self) -> None:
        raw = "Failed connecting to postgresql+psycopg://admin:s3cr3t@db.host:5432/nse"
        scrubbed = scrub_sensitive_text(raw)
        self.assertNotIn("s3cr3t", scrubbed)
        self.assertIn("admin:***@db.host:5432/nse", scrubbed)

    def test_json_file_logging_includes_run_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "test.log"
            logger = configure_logging(level="INFO", log_format="json", log_file_path=log_path)
            set_run_context(
                run_id="run-123",
                source_name="nse_bhavcopy",
                dataset_type="daily_stock_data",
            )
            logger.info("Connecting postgresql://u:topsecret@localhost:5432/nse")

            for handler in list(logger.handlers):
                handler.flush()
                handler.close()
                logger.removeHandler(handler)

            record = json.loads(log_path.read_text(encoding="utf-8").strip())
            self.assertEqual(record["run_id"], "run-123")
            self.assertEqual(record["source_name"], "nse_bhavcopy")
            self.assertEqual(record["dataset_type"], "daily_stock_data")
            self.assertNotIn("topsecret", record["message"])

    def test_ensure_utc_rejects_naive_by_default(self) -> None:
        naive = datetime(2026, 12, 9, 15, 30)
        with self.assertRaises(ValueError):
            ensure_utc(naive)

    def test_ensure_utc_converts_ist_to_utc(self) -> None:
        ist_dt = datetime(2026, 12, 9, 15, 30, tzinfo=IST)
        utc_dt = ensure_utc(ist_dt)
        self.assertEqual(utc_dt, datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(to_ist(utc_dt), ist_dt)

    def test_ist_today_crosses_utc_midnight_correctly(self) -> None:
        # 2026-12-08 20:00 UTC is 2026-12-09 01:30 IST
        ref = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)
        self.assertEqual(ist_today(ref), date(2026, 12, 9))


if __name__ == "__main__":
    unittest.main()
