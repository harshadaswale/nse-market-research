"""Finalized SQLAlchemy 2.0 ORM models verified against Phase 2 NSE MCP schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from nse_platform.common.time_utils import utc_now
from nse_platform.database.base import Base


class IngestionLog(Base):
    """Audit spine tracking every extraction/validation/load run."""

    __tablename__ = "ingestion_logs"

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    finished_at_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rows_extracted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_loaded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_warned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_quarantined: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_ingestion_logs_started_at", "started_at_utc"),
        Index("ix_ingestion_logs_dataset_status", "dataset_type", "status"),
    )


class Security(Base):
    """Master NSE instrument dimension preventing cross-series collisions."""

    __tablename__ = "securities"

    security_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    series: Mapped[str] = mapped_column(String(10), nullable=False, default="EQ")
    isin: Mapped[str | None] = mapped_column(String(16), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    first_seen_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (UniqueConstraint("symbol", "series", name="uq_securities_symbol_series"),)


class MarketIndex(Base):
    """Master NSE index dimension (canonicalized uppercase index_code)."""

    __tablename__ = "indices"

    index_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    index_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    index_name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)


class DailyStockData(Base):
    """Daily EOD NSE equity OHLCV facts (raw unadjusted Bhavcopy prices)."""

    __tablename__ = "daily_stock_data"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    open_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    high_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    low_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    close_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    prev_close: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    ltp: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    volume: Mapped[int] = mapped_column(BigInteger, nullable=False)
    turnover_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    price_basis: Mapped[str] = mapped_column(String(16), nullable=False, default="RAW")
    has_warnings: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_as_of_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("security_id", "trade_date", name="uq_daily_stock_security_date"),
        CheckConstraint("high_price >= low_price", name="ohlc_high_ge_low"),
        CheckConstraint("open_price >= low_price AND open_price <= high_price", name="ohlc_open_bounds"),
        CheckConstraint("close_price >= low_price AND close_price <= high_price", name="ohlc_close_bounds"),
        CheckConstraint("volume >= 0", name="volume_non_negative"),
        Index("ix_daily_stock_trade_date", "trade_date"),
        Index("ix_daily_stock_sec_date", "security_id", "trade_date"),
    )


class MarketIndexDaily(Base):
    """Daily EOD NSE index values and nullable valuation ratios."""

    __tablename__ = "market_indices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    index_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("indices.index_id", ondelete="RESTRICT"), nullable=False
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    open_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    high_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    low_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    close_price: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    points_change: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    pct_change: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    volume: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    turnover_cr: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    pe_ratio: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    pb_ratio: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    div_yield: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    has_warnings: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_as_of_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("index_id", "trade_date", name="uq_market_indices_index_date"),
        Index("ix_market_indices_trade_date", "trade_date"),
    )


class MarketBreadth(Base):
    """Daily market breadth (advances, declines, unchanged) with explicit data_origin."""

    __tablename__ = "market_breadth"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    market_segment: Mapped[str] = mapped_column(String(32), nullable=False, default="ALL_NSE")
    data_origin: Mapped[str] = mapped_column(String(16), nullable=False, default="SOURCE")
    total_stocks: Mapped[int | None] = mapped_column(Integer, nullable=True)
    advances: Mapped[int] = mapped_column(Integer, nullable=False)
    declines: Mapped[int] = mapped_column(Integer, nullable=False)
    unchanged: Mapped[int] = mapped_column(Integer, nullable=False)
    ad_ratio: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    total_volume: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    has_warnings: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_as_of_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("trade_date", "market_segment", "data_origin", name="uq_market_breadth_key"),
        CheckConstraint("advances >= 0 AND declines >= 0 AND unchanged >= 0", name="breadth_non_negative"),
    )


class MarketMover(Base):
    """Daily or benchmark-scoped top gainers and losers."""

    __tablename__ = "market_movers"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    index_scope: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    rank: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False
    )
    ltp: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    prev_close: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    pct_change: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    volume: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    turnover_cr: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    source_as_of_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("trade_date", "index_scope", "direction", "rank", name="uq_market_movers_key"),
        Index("ix_market_movers_date_dir", "trade_date", "direction"),
    )


class Security52WObservation(Base):
    """52-week high/low observations for NSE securities."""

    __tablename__ = "security_52w_observations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False
    )
    observation_date: Mapped[date] = mapped_column(Date, nullable=False)
    last_close: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    high_52w: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    high_52w_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    low_52w: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    low_52w_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    position_in_range_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    from_52w_high_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    from_52w_low_pct: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    source_as_of_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("security_id", "observation_date", name="uq_52w_security_obs_date"),
    )


class CorporateAction(Base):
    """NSE corporate actions (splits, bonuses, dividends) explaining raw price discontinuities."""

    __tablename__ = "corporate_actions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False
    )
    ex_date: Mapped[date] = mapped_column(Date, nullable=False)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    purpose: Mapped[str] = mapped_column(String(256), nullable=False)
    adjustment_factor: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    source_as_of_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "security_id", "ex_date", "action_type", "purpose", name="uq_corporate_actions_key"
        ),
        Index("ix_corporate_actions_sec_exdate", "security_id", "ex_date"),
    )


class MarketSnapshot(Base):
    """Delayed (~1 min polled) intraday market snapshots from NSE Live CM."""

    __tablename__ = "market_snapshots"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False
    )
    snapshot_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ltp: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    open_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    high_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    low_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    prev_close: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    change: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    pct_change: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    volume: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    turnover_cr: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    is_delayed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    delay_notice: Mapped[str] = mapped_column(String(256), nullable=False)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("security_id", "snapshot_at_utc", name="uq_market_snapshots_sec_ts"),
        Index("ix_market_snapshots_ts", "snapshot_at_utc"),
    )


class ValidationEvent(Base):
    """Queryable validation diagnostics across Critical, Warning, and Info severities."""

    __tablename__ = "validation_events"

    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="CASCADE"), nullable=False
    )
    dataset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    rule_code: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_key: Mapped[str] = mapped_column(String(128), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    observed_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (
        Index("ix_validation_events_run_sev", "ingestion_run_id", "severity"),
        Index("ix_validation_events_rule", "rule_code"),
    )


class QuarantinedRecord(Base):
    """Verbatim raw payloads rejected by Critical validation rules."""

    __tablename__ = "quarantined_records"

    quarantine_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    ingestion_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ingestion_logs.run_id", ondelete="CASCADE"), nullable=False
    )
    dataset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_key: Mapped[str] = mapped_column(String(128), nullable=False)
    rule_codes: Mapped[list[str]] = mapped_column(ARRAY(String(64)), nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    quarantined_at_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    __table_args__ = (Index("ix_quarantined_records_run", "ingestion_run_id"),)
