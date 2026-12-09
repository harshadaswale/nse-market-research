"""Offline unit tests for failure recovery, timeouts, malformed data, and mixed batches."""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

import httpx

from nse_platform.common.exceptions import NormalizationError, SourceTimeoutError
from nse_platform.common.time_utils import utc_now
from nse_platform.common.types import DatasetType
from nse_platform.data_ingestion.base_client import HttpMcpClient, McpEnvelope
from nse_platform.data_processing.normalizers import (
    normalize_corporate_actions,
    normalize_stock_history,
)
from nse_platform.data_processing.schemas import DailyStockRecord
from nse_platform.validation.engine import validate_batch
from nse_platform.validation.rules import validate_daily_stock_record


class TestFailureRecovery(unittest.TestCase):
    """Verify retry recovery on 503, exhausted timeout handling, and malformed payloads."""

    def test_transient_503_recovers_on_retry(self) -> None:
        calls = 0

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(status_code=503)
            return httpx.Response(
                status_code=200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {"content": [{"type": "text", "text": json.dumps({"ok": True})}]},
                },
            )

        client = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            max_retries=2,
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        env = client.call_tool("get_cache_status")
        self.assertEqual(calls, 2)
        self.assertTrue(env.payload["ok"])
        client.close()

    def test_exhausted_timeout_raises_source_timeout_error(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out")

        client = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            max_retries=1,
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        with self.assertRaises(SourceTimeoutError):
            client.call_tool("get_cache_status")
        client.close()

    def test_malformed_stock_history_and_ca_error_raise_normalization_error(self) -> None:
        bad_env = McpEnvelope(
            source_name="nse_bhavcopy",
            tool_name="get_stock_history",
            arguments={},
            fetched_at_utc=utc_now(),
            payload_sha256="0" * 64,
            payload={"unexpected": []},
        )
        with self.assertRaises(NormalizationError):
            normalize_stock_history(bad_env)

        ca_err_env = McpEnvelope(
            source_name="nse_bhavcopy",
            tool_name="get_corporate_actions",
            arguments={},
            fetched_at_utc=utc_now(),
            payload_sha256="0" * 64,
            payload={"symbol": "INFY", "error": "NSE upstream unavailable"},
        )
        with self.assertRaises(NormalizationError):
            normalize_corporate_actions(ca_err_env)

    def test_mixed_batch_accepts_valid_and_quarantines_invalid_row(self) -> None:
        ref = date(2026, 12, 9)
        ts = datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc)
        good = DailyStockRecord(
            symbol="TCS",
            series="EQ",
            trade_date=date(2026, 12, 8),
            open_price=Decimal("4100"),
            high_price=Decimal("4150"),
            low_price=Decimal("4080"),
            close_price=Decimal("4125"),
            prev_close=Decimal("4110"),
            ltp=Decimal("4125"),
            volume=1_500_000,
            turnover_inr=Decimal("6187500000"),
            source_as_of_utc=ts,
            raw_payload={"symbol": "TCS"},
        )
        bad = DailyStockRecord(
            symbol="BROKEN",
            series="EQ",
            trade_date=date(2026, 12, 8),
            open_price=Decimal("100"),
            high_price=Decimal("90"),
            low_price=Decimal("95"),
            close_price=Decimal("92"),
            prev_close=Decimal("100"),
            ltp=Decimal("92"),
            volume=-10,
            turnover_inr=Decimal("0"),
            source_as_of_utc=ts,
            raw_payload={"symbol": "BROKEN", "high": 90, "low": 95},
        )
        report = validate_batch(
            [good, bad],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=ref),
            reference_ist_date=ref,
        )
        self.assertEqual(len(report.accepted), 1)
        self.assertEqual(report.accepted[0].record.symbol, "TCS")
        self.assertEqual(len(report.quarantined), 1)
        self.assertEqual(report.quarantined[0].raw_payload["symbol"], "BROKEN")


if __name__ == "__main__":
    unittest.main()
