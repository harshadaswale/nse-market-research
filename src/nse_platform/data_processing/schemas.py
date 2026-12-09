"""Canonical typed data-transfer objects produced by Phase 3 normalizers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from nse_platform.common.types import DataOrigin, PriceBasis


@dataclass(frozen=True, slots=True)
class DailyStockRecord:
    """Canonical daily EOD equity OHLCV record (unadjusted raw NSE Bhavcopy)."""

    symbol: str
    series: str
    trade_date: date
    open_price: Decimal | None
    high_price: Decimal | None
    low_price: Decimal | None
    close_price: Decimal | None
    prev_close: Decimal | None
    ltp: Decimal | None
    volume: int | None
    turnover_inr: Decimal | None
    source_as_of_utc: datetime
    price_basis: PriceBasis = PriceBasis.RAW
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[str, str, date]:
        return (self.symbol, self.series, self.trade_date)


@dataclass(frozen=True, slots=True)
class MarketIndexRecord:
    """Canonical daily EOD NSE index record with nullable valuation ratios."""

    index_code: str
    index_name: str
    trade_date: date
    open_price: Decimal | None
    high_price: Decimal | None
    low_price: Decimal | None
    close_price: Decimal | None
    points_change: Decimal | None
    pct_change: Decimal | None
    volume: int | None
    turnover_cr: Decimal | None
    pe_ratio: Decimal | None
    pb_ratio: Decimal | None
    div_yield: Decimal | None
    source_as_of_utc: datetime
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[str, date]:
        return (self.index_code, self.trade_date)


@dataclass(frozen=True, slots=True)
class MarketBreadthRecord:
    """Canonical market-wide advance/decline breadth record."""

    trade_date: date
    market_segment: str
    data_origin: DataOrigin
    total_stocks: int | None
    advances: int | None
    declines: int | None
    unchanged: int | None
    ad_ratio: Decimal | None
    total_volume: int | None
    source_as_of_utc: datetime
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[date, str, str]:
        return (self.trade_date, self.market_segment, self.data_origin.value)


@dataclass(frozen=True, slots=True)
class MarketMoverRecord:
    """Canonical top gainer or top loser observation."""

    trade_date: date
    index_scope: str
    direction: str  # 'GAINER' or 'LOSER'
    rank: int
    symbol: str
    series: str | None
    ltp: Decimal | None
    prev_close: Decimal | None
    pct_change: Decimal | None
    volume: int | None
    turnover_cr: Decimal | None
    source_as_of_utc: datetime
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[date, str, str, int]:
        return (self.trade_date, self.index_scope, self.direction, self.rank)


@dataclass(frozen=True, slots=True)
class Security52WRecord:
    """Canonical 52-week high/low observation for a security."""

    symbol: str
    series: str
    observation_date: date
    last_close: Decimal | None
    high_52w: Decimal | None
    high_52w_date: date | None
    low_52w: Decimal | None
    low_52w_date: date | None
    position_in_range_pct: Decimal | None
    from_52w_high_pct: Decimal | None
    from_52w_low_pct: Decimal | None
    source_as_of_utc: datetime
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[str, str, date]:
        return (self.symbol, self.series, self.observation_date)


@dataclass(frozen=True, slots=True)
class CorporateActionRecord:
    """Canonical NSE corporate action event (split, bonus, dividend, other)."""

    symbol: str
    series: str
    ex_date: date
    action_type: str
    purpose: str
    adjustment_factor: Decimal | None
    source_as_of_utc: datetime
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[str, date, str, str]:
        return (self.symbol, self.ex_date, self.action_type, self.purpose)


@dataclass(frozen=True, slots=True)
class MarketSnapshotRecord:
    """Canonical delayed (1-minute polled) CM quote snapshot."""

    symbol: str
    series: str
    snapshot_at_utc: datetime
    ltp: Decimal | None
    open_price: Decimal | None
    high_price: Decimal | None
    low_price: Decimal | None
    prev_close: Decimal | None
    change: Decimal | None
    pct_change: Decimal | None
    volume: int | None
    turnover_cr: Decimal | None
    high_52w: Decimal | None
    low_52w: Decimal | None
    is_delayed: bool = True
    delay_notice: str = "Polled ~1 min cache (stale outside 09:15-15:30 IST)"
    raw_payload: dict[str, Any] = field(default_factory=dict)

    @property
    def natural_key(self) -> tuple[str, str, datetime]:
        return (self.symbol, self.series, self.snapshot_at_utc)
