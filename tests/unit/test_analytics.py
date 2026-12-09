"""Offline unit tests for educational descriptive analytics and exporters."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from nse_platform.reports.analytics import (
    compute_breadth_summary,
    compute_descriptive_stats,
    compute_rolling_volatility,
    detect_volume_anomalies,
)
from nse_platform.reports.exporters import export_summary_json


def _sample_history_df(days: int = 25) -> pd.DataFrame:
    base = date(2026, 11, 1)
    rows = []
    price = 1000.0
    for i in range(days):
        price = price * (1.01 if i % 2 == 0 else 0.995)
        vol = 5_000_000 if i == days - 1 else 1_000_000
        rows.append(
            {
                "symbol": "RELIANCE",
                "trade_date": base + timedelta(days=i),
                "high_price": price * 1.01,
                "low_price": price * 0.99,
                "close_price": price,
                "volume": vol,
            }
        )
    return pd.DataFrame(rows)


class TestAnalytics(unittest.TestCase):
    """Verify descriptive statistics, rolling volatility, volume spikes, and breadth summaries."""

    def test_descriptive_stats_and_json_export(self) -> None:
        df = _sample_history_df(25)
        summary = compute_descriptive_stats(df)
        self.assertIsNotNone(summary)
        assert summary is not None
        self.assertEqual(summary.symbol, "RELIANCE")
        self.assertEqual(summary.trading_days, 25)
        self.assertLessEqual(summary.max_drawdown_pct, 0.0)
        self.assertIsNotNone(summary.annualized_volatility_pct)
        self.assertFalse(summary.has_potential_ca_discontinuity)

        with tempfile.TemporaryDirectory() as tmpdir:
            out = export_summary_json(summary, Path(tmpdir) / "summary.json")
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["price_basis"], "RAW")
            self.assertIn("Educational", data["disclaimer"])
            self.assertEqual(data["summary"]["symbol"], "RELIANCE")

    def test_rolling_volatility_and_volume_spike_detection(self) -> None:
        df = _sample_history_df(25)
        vol_df = compute_rolling_volatility(df, window=10)
        self.assertIn("rolling_ann_vol_pct", vol_df.columns)
        self.assertTrue(vol_df["rolling_ann_vol_pct"].dropna().gt(0).all())

        spikes = detect_volume_anomalies(df, window=10, threshold_multiple=2.0)
        self.assertEqual(len(spikes), 1)
        self.assertAlmostEqual(float(spikes.iloc[0]["volume_multiple"]), 5.0, places=2)

    def test_breadth_summary_counts_regimes(self) -> None:
        bdf = pd.DataFrame(
            [
                {"trade_date": date(2026, 12, 4), "ad_ratio": 1.8},
                {"trade_date": date(2026, 12, 7), "ad_ratio": 1.0},
                {"trade_date": date(2026, 12, 8), "ad_ratio": 0.5},
            ]
        )
        res = compute_breadth_summary(bdf)
        self.assertEqual(res["sessions"], 3)
        self.assertEqual(res["broad_advance_days"], 1)
        self.assertEqual(res["broad_decline_days"], 1)

    def test_empty_inputs_return_safely(self) -> None:
        empty = pd.DataFrame()
        self.assertIsNone(compute_descriptive_stats(empty))
        self.assertTrue(compute_rolling_volatility(empty).empty)
        self.assertTrue(detect_volume_anomalies(empty).empty)
        self.assertEqual(compute_breadth_summary(empty)["sessions"], 0)


if __name__ == "__main__":
    unittest.main()
