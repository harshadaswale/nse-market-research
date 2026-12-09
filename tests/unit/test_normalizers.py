"""Unit tests for NSE MCP payload normalizers against real captured fixtures."""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from nse_platform.common.time_utils import utc_now
from nse_platform.data_ingestion.base_client import McpEnvelope
from nse_platform.data_processing.normalizers import (
    canonical_index_code,
    normalize_bhavcopy_movers,
    normalize_corporate_actions,
    normalize_index_snapshot,
    normalize_live_movers,
    normalize_live_stock_quote,
    normalize_market_breadth,
    normalize_stock_history,
    parse_crore_string,
    parse_indian_quantity,
    parse_nse_timestamp_to_utc,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _wrap_fixture(filename: str, source: str, tool: str) -> McpEnvelope:
    payload = json.loads((FIXTURES_DIR / filename).read_text(encoding="utf-8"))
    return McpEnvelope(
        source_name=source,
        tool_name=tool,
        arguments={},
        fetched_at_utc=utc_now(),
        payload_sha256="0" * 64,
        payload=payload,
    )


class TestNormalizers(unittest.TestCase):
    """Verify deterministic normalization across all verified Phase 2 fixtures."""

    def test_stock_history_preserves_decimal_precision_and_raw_payload(self) -> None:
        env = _wrap_fixture("bhavcopy_stock_history.json", "nse_bhavcopy", "get_stock_history")
        records = normalize_stock_history(env)
        self.assertEqual(len(records), 3)
        first = records[0]
        self.assertEqual(first.symbol, "RELIANCE")
        self.assertEqual(first.series, "EQ")
        self.assertEqual(first.trade_date, date(2026, 12, 4))
        self.assertEqual(first.close_price, Decimal("1341.6"))
        self.assertEqual(first.turnover_inr, Decimal("22227430564.7"))
        self.assertIn("ch52WeekHigh", first.raw_payload)

    def test_index_snapshot_canonicalizes_index_code(self) -> None:
        env = _wrap_fixture("bhavcopy_index_snapshot.json", "nse_bhavcopy", "get_index_snapshot")
        records = normalize_index_snapshot(env)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].index_code, "NIFTY 50")
        self.assertEqual(records[0].pe_ratio, Decimal("21.13"))
        self.assertEqual(canonical_index_code("  Nifty   Bank "), "NIFTY BANK")

    def test_market_breadth_normalization(self) -> None:
        env = _wrap_fixture("bhavcopy_market_breadth.json", "nse_bhavcopy", "get_market_breadth")
        rec = normalize_market_breadth(env)
        self.assertEqual(rec.trade_date, date(2026, 12, 8))
        self.assertEqual(rec.advances, 1870)
        self.assertEqual(rec.declines, 1756)
        self.assertEqual(rec.ad_ratio, Decimal("1.06"))

    def test_live_movers_parses_indian_units_correctly(self) -> None:
        env = _wrap_fixture("live_market_movers.json", "nse_live_cm", "nse_get_market_movers")
        records = normalize_live_movers(env)
        self.assertEqual(len(records), 2)
        gainer = records[0]
        self.assertEqual(gainer.symbol, "ETERNAL")
        self.assertEqual(gainer.direction, "GAINER")
        self.assertEqual(gainer.volume, 39_143_000)
        self.assertEqual(gainer.turnover_cr, Decimal("1553.83"))
        loser = records[1]
        self.assertEqual(loser.direction, "LOSER")
        self.assertEqual(loser.volume, 576_000)

    def test_bhavcopy_movers_keeps_series_none_when_absent(self) -> None:
        env = _wrap_fixture("bhavcopy_top_movers.json", "nse_bhavcopy", "get_top_movers")
        records = normalize_bhavcopy_movers(env)
        self.assertEqual(len(records), 3)
        self.assertIsNone(records[0].series)
        self.assertEqual(records[0].rank, 1)

    def test_corporate_actions_normalization(self) -> None:
        env = _wrap_fixture("bhavcopy_corporate_actions.json", "nse_bhavcopy", "get_corporate_actions")
        records = normalize_corporate_actions(env)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].action_type, "BONUS")
        self.assertEqual(records[0].adjustment_factor, Decimal("0.5"))

    def test_live_stock_quote_converts_ist_timestamp_to_utc_and_marks_delayed(self) -> None:
        env = _wrap_fixture("live_stock_quote.json", "nse_live_cm", "cm_get_stock_quote")
        rec = normalize_live_stock_quote(env)
        self.assertTrue(rec.is_delayed)
        self.assertEqual(rec.turnover_cr, Decimal("620.71454543"))
        # 2026-12-09 11:23:26 IST == 2026-12-09 05:53:26 UTC
        self.assertEqual(rec.snapshot_at_utc, datetime(2026, 12, 9, 5, 53, 26, tzinfo=timezone.utc))

    def test_indian_unit_helpers_edge_cases(self) -> None:
        self.assertEqual(parse_indian_quantity("33.85 K"), 33_850)
        self.assertEqual(parse_crore_string("41.20 Cr"), Decimal("41.20"))
        self.assertIsNone(parse_indian_quantity("bad-unit XYZ"))
        parsed_ts = parse_nse_timestamp_to_utc("09-Dec-2026 11:23:34")
        self.assertEqual(parsed_ts, datetime(2026, 12, 9, 5, 53, 34, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
