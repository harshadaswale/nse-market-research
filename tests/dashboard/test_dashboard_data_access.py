"""Offline unit tests for dashboard data access, freshness labels, and CSV export."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

from nse_platform.dashboard.data_access import (
    DashboardDataService,
    build_freshness_badge,
    dataframe_to_csv_bytes,
    format_ist_timestamp,
)


class _StubEquityRepo:
    def list_symbols(self, *, series: str = "EQ") -> list[str]:
        return ["INFY", "RELIANCE"]

    def get_stock_history(self, symbol: str, **_: object) -> list[dict[str, object]]:
        return [
            {
                "symbol": symbol,
                "series": "EQ",
                "trade_date": date(2026, 12, 8),
                "close_price": Decimal("1327.10"),
                "volume": 23_141_171,
                "source_as_of_utc": datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc),
            }
        ]

    def get_corporate_actions(self, symbol: str) -> list[dict[str, object]]:
        return [{"ex_date": date(2024, 10, 28), "action_type": "BONUS", "purpose": "Bonus 1:1"}]


class _StubStatsRepo:
    def list_index_codes(self) -> list[str]:
        return ["NIFTY 50", "NIFTY BANK"]

    def get_index_history(self, index_code: str, **_: object) -> list[dict[str, object]]:
        return [
            {
                "index_code": index_code,
                "trade_date": date(2026, 12, 8),
                "close_price": Decimal("25935.35"),
                "pct_change": Decimal("0.05"),
                "source_as_of_utc": datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc),
            }
        ]

    def get_market_breadth_history(self, **_: object) -> list[dict[str, object]]:
        return []

    def get_market_movers(self, **_: object) -> list[dict[str, object]]:
        return []


class _StubIngestionRepo:
    def list_recent_runs(self, *, limit: int = 50) -> list[object]:
        return [
            SimpleNamespace(
                run_id="run-1",
                source_name="nse_bhavcopy",
                dataset_type="daily_stock_data",
                target_date=date(2026, 12, 8),
                status="SUCCEEDED",
                started_at_utc=datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc),
                finished_at_utc=datetime(2026, 12, 9, 5, 1, tzinfo=timezone.utc),
                rows_extracted=20,
                rows_loaded=20,
                rows_warned=0,
                rows_quarantined=0,
                error_summary=None,
            )
        ]

    def list_validation_events(self, **_: object) -> list[object]:
        return []

    def list_quarantined_records(self, **_: object) -> list[object]:
        return []


class TestDashboardDataAccess(unittest.TestCase):
    """Verify dashboard data service, IST timestamps, freshness badges, and CSV serialization."""

    def test_freshness_badge_distinguishes_eod_and_delayed_snapshot(self) -> None:
        src_ts = datetime(2026, 12, 9, 5, 50, tzinfo=timezone.utc)
        now_ts = datetime(2026, 12, 9, 5, 55, tzinfo=timezone.utc)

        eod_label = build_freshness_badge(src_ts, is_eod=True, now_utc=now_ts)
        snap_label = build_freshness_badge(src_ts, is_eod=False, now_utc=now_ts)

        self.assertIn("End-of-Day Bhavcopy", eod_label)
        self.assertIn("11:20:00 IST", eod_label)
        self.assertIn("Delayed Snapshot", snap_label)
        self.assertIn("5m ago", snap_label)
        self.assertEqual(format_ist_timestamp(None), "Unavailable")

    def test_dashboard_service_returns_dataframes_and_csv_bytes(self) -> None:
        svc = DashboardDataService(
            equity_repo=_StubEquityRepo(),
            market_stats_repo=_StubStatsRepo(),
            ingestion_repo=_StubIngestionRepo(),
        )
        stock_df = svc.get_stock_history_df("RELIANCE")
        self.assertEqual(len(stock_df), 1)
        csv_bytes = dataframe_to_csv_bytes(stock_df)
        self.assertIn(b"RELIANCE", csv_bytes)

        runs_df = svc.get_ingestion_logs_df()
        self.assertEqual(runs_df.iloc[0]["started_at_ist"], "2026-12-09 10:30:00 IST")
        self.assertTrue(svc.get_market_breadth_df().empty)


if __name__ == "__main__":
    unittest.main()
