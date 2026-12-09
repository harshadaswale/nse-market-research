"""Record-level and batch-level validation rules for NSE market data.

All rules are pure functions returning :class:`ValidationIssue` instances.
No rule ever mutates input financial data.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from nse_platform.common.types import DatasetType, ValidationSeverity
from nse_platform.data_processing.schemas import (
    DailyStockRecord,
    MarketBreadthRecord,
    MarketIndexRecord,
    MarketSnapshotRecord,
)
from nse_platform.validation.models import ValidationIssue

EXTREME_DAILY_MOVE_PCT = Decimal("20")


def validate_daily_stock_record(
    rec: DailyStockRecord,
    *,
    reference_ist_date: date,
) -> list[ValidationIssue]:
    """Validate one daily equity OHLCV record across Critical and Warning rules."""
    issues: list[ValidationIssue] = []
    entity_key = f"{rec.symbol}:{rec.series}:{rec.trade_date.isoformat()}"
    ds = DatasetType.DAILY_STOCK_DATA

    # Mandatory fields
    missing = [
        name
        for name, val in (
            ("symbol", rec.symbol),
            ("open_price", rec.open_price),
            ("high_price", rec.high_price),
            ("low_price", rec.low_price),
            ("close_price", rec.close_price),
            ("volume", rec.volume),
        )
        if val is None or val == ""
    ]
    if missing:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_MISSING_MANDATORY",
                entity_key=entity_key,
                message=f"Missing mandatory fields: {', '.join(missing)}",
                observed_values={"missing": missing},
            )
        )

    # Future date check
    if rec.trade_date > reference_ist_date:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_FUTURE_DATE",
                entity_key=entity_key,
                message=f"trade_date {rec.trade_date} is after current IST date {reference_ist_date}",
                observed_values={"trade_date": rec.trade_date.isoformat()},
            )
        )

    # OHLC consistency & positive prices
    if (
        rec.open_price is not None
        and rec.high_price is not None
        and rec.low_price is not None
        and rec.close_price is not None
    ):
        prices = (rec.open_price, rec.high_price, rec.low_price, rec.close_price)
        if any(p <= 0 for p in prices):
            issues.append(
                ValidationIssue(
                    dataset_type=ds,
                    severity=ValidationSeverity.CRITICAL,
                    rule_code="CRIT_NON_POSITIVE_PRICE",
                    entity_key=entity_key,
                    message="OHLC prices must be strictly positive.",
                    observed_values={
                        "open": str(rec.open_price),
                        "high": str(rec.high_price),
                        "low": str(rec.low_price),
                        "close": str(rec.close_price),
                    },
                )
            )
        if (
            rec.high_price < rec.low_price
            or rec.open_price < rec.low_price
            or rec.open_price > rec.high_price
            or rec.close_price < rec.low_price
            or rec.close_price > rec.high_price
        ):
            issues.append(
                ValidationIssue(
                    dataset_type=ds,
                    severity=ValidationSeverity.CRITICAL,
                    rule_code="CRIT_OHLC_INCONSISTENT",
                    entity_key=entity_key,
                    message="OHLC bounds violated (open/close outside [low, high] or high < low).",
                    observed_values={
                        "open": str(rec.open_price),
                        "high": str(rec.high_price),
                        "low": str(rec.low_price),
                        "close": str(rec.close_price),
                    },
                )
            )

    # Non-negative volume & turnover
    if rec.volume is not None and rec.volume < 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_NEGATIVE_VOLUME",
                entity_key=entity_key,
                message=f"Negative volume observed: {rec.volume}",
                observed_values={"volume": rec.volume},
            )
        )
    if rec.turnover_inr is not None and rec.turnover_inr < 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_NEGATIVE_TURNOVER",
                entity_key=entity_key,
                message=f"Negative turnover observed: {rec.turnover_inr}",
                observed_values={"turnover_inr": str(rec.turnover_inr)},
            )
        )

    # Warning: zero volume on EQ series
    if rec.series == "EQ" and rec.volume == 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.WARNING,
                rule_code="WARN_ZERO_VOLUME",
                entity_key=entity_key,
                message="Zero traded volume on active EQ series.",
                observed_values={"volume": 0},
            )
        )

    # Warning: extreme single-day move (>20%, potential split/bonus in unadjusted data)
    if rec.close_price is not None and rec.prev_close is not None and rec.prev_close > 0:
        pct_move = abs((rec.close_price - rec.prev_close) / rec.prev_close * Decimal("100"))
        if pct_move > EXTREME_DAILY_MOVE_PCT:
            issues.append(
                ValidationIssue(
                    dataset_type=ds,
                    severity=ValidationSeverity.WARNING,
                    rule_code="WARN_EXTREME_MOVE",
                    entity_key=entity_key,
                    message=(
                        f"Single-day price move of {pct_move:.2f}% exceeds 20% threshold; "
                        "verify corporate actions before return calculations."
                    ),
                    observed_values={
                        "prev_close": str(rec.prev_close),
                        "close": str(rec.close_price),
                        "abs_pct_move": f"{pct_move:.2f}",
                    },
                )
            )

    return issues


def validate_market_index_record(
    rec: MarketIndexRecord,
    *,
    reference_ist_date: date,
) -> list[ValidationIssue]:
    """Validate one daily NSE index record (allowing nullable valuation ratios)."""
    issues: list[ValidationIssue] = []
    entity_key = f"{rec.index_code}:{rec.trade_date.isoformat()}"
    ds = DatasetType.MARKET_INDICES

    if not rec.index_code or rec.close_price is None:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_MISSING_MANDATORY",
                entity_key=entity_key,
                message="Index record missing index_code or close_price.",
            )
        )
    if rec.trade_date > reference_ist_date:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_FUTURE_DATE",
                entity_key=entity_key,
                message=f"Index trade_date {rec.trade_date} is in the future.",
            )
        )
    if rec.high_price is not None and rec.low_price is not None and rec.high_price < rec.low_price:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_OHLC_INCONSISTENT",
                entity_key=entity_key,
                message="Index high_price is less than low_price.",
                observed_values={"high": str(rec.high_price), "low": str(rec.low_price)},
            )
        )
    if rec.volume is not None and rec.volume < 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_NEGATIVE_VOLUME",
                entity_key=entity_key,
                message=f"Negative index volume: {rec.volume}",
            )
        )
    return issues


def validate_market_breadth_record(
    rec: MarketBreadthRecord,
    *,
    reference_ist_date: date,
) -> list[ValidationIssue]:
    """Validate advance/decline market breadth counts."""
    issues: list[ValidationIssue] = []
    entity_key = f"{rec.market_segment}:{rec.trade_date.isoformat()}"
    ds = DatasetType.MARKET_BREADTH

    if rec.advances is None or rec.declines is None or rec.unchanged is None:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_MISSING_MANDATORY",
                entity_key=entity_key,
                message="Breadth record missing advances, declines, or unchanged counts.",
            )
        )
        return issues

    if rec.trade_date > reference_ist_date:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_FUTURE_DATE",
                entity_key=entity_key,
                message=f"Breadth trade_date {rec.trade_date} is in the future.",
            )
        )

    if rec.advances < 0 or rec.declines < 0 or rec.unchanged < 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_NEGATIVE_COUNT",
                entity_key=entity_key,
                message="Advances, declines, and unchanged counts must be non-negative.",
            )
        )

    if rec.total_stocks is not None and (rec.advances + rec.declines + rec.unchanged) != rec.total_stocks:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.WARNING,
                rule_code="WARN_BREADTH_SUM_MISMATCH",
                entity_key=entity_key,
                message="advances + declines + unchanged does not equal total_stocks.",
                observed_values={
                    "total_stocks": rec.total_stocks,
                    "sum": rec.advances + rec.declines + rec.unchanged,
                },
            )
        )

    return issues


def validate_market_snapshot_record(rec: MarketSnapshotRecord) -> list[ValidationIssue]:
    """Validate a delayed market snapshot record."""
    issues: list[ValidationIssue] = []
    entity_key = f"{rec.symbol}:{rec.series}:{rec.snapshot_at_utc.isoformat()}"
    ds = DatasetType.MARKET_SNAPSHOTS

    if not rec.symbol or rec.ltp is None or rec.ltp <= 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_INVALID_SNAPSHOT_PRICE",
                entity_key=entity_key,
                message="Snapshot requires a valid symbol and strictly positive LTP.",
            )
        )
    if rec.volume is not None and rec.volume < 0:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_NEGATIVE_VOLUME",
                entity_key=entity_key,
                message=f"Negative snapshot volume: {rec.volume}",
            )
        )
    if not rec.is_delayed:
        issues.append(
            ValidationIssue(
                dataset_type=ds,
                severity=ValidationSeverity.WARNING,
                rule_code="WARN_DELAY_FLAG_UNSET",
                entity_key=entity_key,
                message="NSE Live CM snapshots are polled/delayed and must be marked is_delayed=True.",
            )
        )
    return issues
