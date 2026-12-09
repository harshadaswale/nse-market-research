"""Unit tests for the three-severity validation engine and quarantine routing."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from nse_platform.common.types import DatasetType, ValidationSeverity
from nse_platform.data_processing.schemas import DailyStockRecord
from nse_platform.validation.engine import validate_batch
from nse_platform.validation.rules import validate_daily_stock_record


def _make_stock(**overrides: object) -> DailyStockRecord:
    defaults: dict[str, object] = {
        "symbol": "RELIANCE",
        "series": "EQ",
        "trade_date": date(2026, 12, 8),
        "open_price": Decimal("1330.00"),
        "high_price": Decimal("1345.00"),
        "low_price": Decimal("1320.00"),
        "close_price": Decimal("1327.10"),
        "prev_close": Decimal("1339.00"),
        "ltp": Decimal("1327.10"),
        "volume": 23_141_171,
        "turnover_inr": Decimal("30783647368.1"),
        "source_as_of_utc": datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc),
        "raw_payload": {"symbol": "RELIANCE", "date": "2026-12-08", "close": 1327.1},
    }
    defaults.update(overrides)
    return DailyStockRecord(**defaults)  # type: ignore[arg-type]


class TestValidationEngine(unittest.TestCase):
    """Verify Critical quarantine, Warning flagging, Info telemetry, and zero mutation."""

    REF_DATE = date(2026, 12, 9)

    def test_valid_record_accepted_without_warnings(self) -> None:
        rec = _make_stock()
        report = validate_batch(
            [rec],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=self.REF_DATE),
            reference_ist_date=self.REF_DATE,
        )
        self.assertEqual(len(report.accepted), 1)
        self.assertFalse(report.accepted[0].has_warnings)
        self.assertEqual(len(report.quarantined), 0)

    def test_ohlc_violation_and_negative_volume_quarantined_verbatim(self) -> None:
        bad = _make_stock(
            high_price=Decimal("1300.00"),
            low_price=Decimal("1350.00"),
            volume=-500,
            raw_payload={"symbol": "RELIANCE", "high": 1300.0, "low": 1350.0, "volume": -500},
        )
        report = validate_batch(
            [bad],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=self.REF_DATE),
            reference_ist_date=self.REF_DATE,
        )
        self.assertEqual(len(report.accepted), 0)
        self.assertEqual(len(report.quarantined), 1)
        q = report.quarantined[0]
        self.assertIn("CRIT_OHLC_INCONSISTENT", q.rule_codes)
        self.assertIn("CRIT_NEGATIVE_VOLUME", q.rule_codes)
        # Verifies raw payload is never mutated
        self.assertEqual(q.raw_payload["volume"], -500)

    def test_extreme_move_and_zero_volume_accepted_with_warning_no_mutation(self) -> None:
        # Simulates a 1:1 bonus drop (-50%) with zero volume
        warn_rec = _make_stock(
            open_price=Decimal("670.00"),
            high_price=Decimal("670.00"),
            low_price=Decimal("670.00"),
            close_price=Decimal("670.00"),
            prev_close=Decimal("1340.00"),
            volume=0,
        )
        report = validate_batch(
            [warn_rec],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=self.REF_DATE),
            reference_ist_date=self.REF_DATE,
        )
        self.assertEqual(len(report.accepted), 1)
        self.assertTrue(report.accepted[0].has_warnings)
        self.assertEqual(report.accepted[0].record.close_price, Decimal("670.00"))
        warn_codes = {i.rule_code for i in report.issues if i.severity == ValidationSeverity.WARNING}
        self.assertIn("WARN_EXTREME_MOVE", warn_codes)
        self.assertIn("WARN_ZERO_VOLUME", warn_codes)

    def test_in_batch_conflicting_duplicates_are_quarantined(self) -> None:
        r1 = _make_stock(close_price=Decimal("1327.10"), raw_payload={"close": 1327.10})
        r2 = _make_stock(close_price=Decimal("1330.00"), raw_payload={"close": 1330.00})
        report = validate_batch(
            [r1, r2],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=self.REF_DATE),
            reference_ist_date=self.REF_DATE,
        )
        self.assertEqual(len(report.accepted), 0)
        self.assertEqual(len(report.quarantined), 1)
        self.assertEqual(report.quarantined[0].rule_codes, ("CRIT_IN_BATCH_CONFLICT",))

    def test_exact_duplicate_in_batch_is_deduplicated_with_info(self) -> None:
        r1 = _make_stock()
        r2 = _make_stock()
        report = validate_batch(
            [r1, r2],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=self.REF_DATE),
            reference_ist_date=self.REF_DATE,
        )
        self.assertEqual(len(report.accepted), 1)
        info_codes = {i.rule_code for i in report.issues if i.severity == ValidationSeverity.INFO}
        self.assertIn("INFO_EXACT_DUPLICATE_IN_BATCH", info_codes)

    def test_future_date_quarantined(self) -> None:
        future = _make_stock(trade_date=date(2026, 12, 10))
        report = validate_batch(
            [future],
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=self.REF_DATE),
            reference_ist_date=self.REF_DATE,
        )
        self.assertEqual(len(report.quarantined), 1)
        self.assertIn("CRIT_FUTURE_DATE", report.quarantined[0].rule_codes)


if __name__ == "__main__":
    unittest.main()
