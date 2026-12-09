"""PostgreSQL Core idempotent upsert and query repository for NSE equity datasets."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from nse_platform.common.time_utils import utc_now
from nse_platform.data_processing.schemas import (
    CorporateActionRecord,
    DailyStockRecord,
    MarketSnapshotRecord,
    Security52WRecord,
)
from nse_platform.database.models import (
    CorporateAction,
    DailyStockData,
    MarketSnapshot,
    Security,
    Security52WObservation,
)
from nse_platform.validation.models import ValidatedRecord


class EquityRepository:
    """Idempotent batched upserts and read-only queries for equity tables."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def ensure_securities(self, pairs: Sequence[tuple[str, str]]) -> dict[tuple[str, str], int]:
        """Upsert ``(symbol, series)`` pairs into ``securities`` and return ID mapping."""
        unique_pairs = sorted({(sym.strip().upper(), ser.strip().upper() or "EQ") for sym, ser in pairs})
        if not unique_pairs:
            return {}

        now = utc_now()
        rows = [
            {
                "symbol": sym,
                "series": ser,
                "is_active": True,
                "first_seen_at_utc": now,
                "updated_at_utc": now,
            }
            for sym, ser in unique_pairs
        ]
        stmt = pg_insert(Security).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_securities_symbol_series",
            set_={"updated_at_utc": stmt.excluded.updated_at_utc},
        )
        self._session.execute(stmt)

        symbols = [sym for sym, _ in unique_pairs]
        fetched = self._session.execute(
            select(Security.symbol, Security.series, Security.security_id).where(
                Security.symbol.in_(symbols)
            )
        ).all()
        return {(sym, ser): sec_id for sym, ser, sec_id in fetched}

    def upsert_daily_stock_data(
        self,
        run_id: uuid.UUID,
        records: Sequence[ValidatedRecord[DailyStockRecord]],
    ) -> int:
        """Idempotently upsert validated daily equity OHLCV records in one batch."""
        if not records:
            return 0

        sec_map = self.ensure_securities([(v.record.symbol, v.record.series) for v in records])
        now = utc_now()
        rows = [
            {
                "security_id": sec_map[(v.record.symbol, v.record.series)],
                "trade_date": v.record.trade_date,
                "open_price": v.record.open_price,
                "high_price": v.record.high_price,
                "low_price": v.record.low_price,
                "close_price": v.record.close_price,
                "prev_close": v.record.prev_close,
                "ltp": v.record.ltp,
                "volume": v.record.volume,
                "turnover_inr": v.record.turnover_inr,
                "price_basis": v.record.price_basis.value,
                "has_warnings": v.has_warnings,
                "source_as_of_utc": v.record.source_as_of_utc,
                "ingested_at_utc": now,
                "ingestion_run_id": run_id,
            }
            for v in records
        ]

        stmt = pg_insert(DailyStockData).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_daily_stock_security_date",
            set_={
                "open_price": stmt.excluded.open_price,
                "high_price": stmt.excluded.high_price,
                "low_price": stmt.excluded.low_price,
                "close_price": stmt.excluded.close_price,
                "prev_close": stmt.excluded.prev_close,
                "ltp": stmt.excluded.ltp,
                "volume": stmt.excluded.volume,
                "turnover_inr": stmt.excluded.turnover_inr,
                "has_warnings": stmt.excluded.has_warnings,
                "source_as_of_utc": stmt.excluded.source_as_of_utc,
                "ingested_at_utc": stmt.excluded.ingested_at_utc,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    def upsert_corporate_actions(
        self,
        run_id: uuid.UUID,
        records: Sequence[CorporateActionRecord],
    ) -> int:
        """Idempotently upsert NSE corporate action events."""
        if not records:
            return 0
        sec_map = self.ensure_securities([(r.symbol, r.series) for r in records])
        rows = [
            {
                "security_id": sec_map[(r.symbol, r.series)],
                "ex_date": r.ex_date,
                "action_type": r.action_type,
                "purpose": r.purpose,
                "adjustment_factor": r.adjustment_factor,
                "source_as_of_utc": r.source_as_of_utc,
                "ingestion_run_id": run_id,
            }
            for r in records
        ]
        stmt = pg_insert(CorporateAction).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_corporate_actions_key",
            set_={
                "adjustment_factor": stmt.excluded.adjustment_factor,
                "source_as_of_utc": stmt.excluded.source_as_of_utc,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    def upsert_52w_observations(
        self,
        run_id: uuid.UUID,
        records: Sequence[Security52WRecord],
    ) -> int:
        """Idempotently upsert 52-week high/low observations."""
        if not records:
            return 0
        sec_map = self.ensure_securities([(r.symbol, r.series) for r in records])
        rows = [
            {
                "security_id": sec_map[(r.symbol, r.series)],
                "observation_date": r.observation_date,
                "last_close": r.last_close,
                "high_52w": r.high_52w,
                "high_52w_date": r.high_52w_date,
                "low_52w": r.low_52w,
                "low_52w_date": r.low_52w_date,
                "position_in_range_pct": r.position_in_range_pct,
                "from_52w_high_pct": r.from_52w_high_pct,
                "from_52w_low_pct": r.from_52w_low_pct,
                "source_as_of_utc": r.source_as_of_utc,
                "ingestion_run_id": run_id,
            }
            for r in records
        ]
        stmt = pg_insert(Security52WObservation).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_52w_security_obs_date",
            set_={
                "last_close": stmt.excluded.last_close,
                "high_52w": stmt.excluded.high_52w,
                "high_52w_date": stmt.excluded.high_52w_date,
                "low_52w": stmt.excluded.low_52w,
                "low_52w_date": stmt.excluded.low_52w_date,
                "position_in_range_pct": stmt.excluded.position_in_range_pct,
                "from_52w_high_pct": stmt.excluded.from_52w_high_pct,
                "from_52w_low_pct": stmt.excluded.from_52w_low_pct,
                "source_as_of_utc": stmt.excluded.source_as_of_utc,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    def upsert_market_snapshots(
        self,
        run_id: uuid.UUID,
        records: Sequence[ValidatedRecord[MarketSnapshotRecord]],
    ) -> int:
        """Idempotently upsert delayed (~1 min) CM quote snapshots."""
        if not records:
            return 0
        sec_map = self.ensure_securities([(v.record.symbol, v.record.series) for v in records])
        rows = [
            {
                "security_id": sec_map[(v.record.symbol, v.record.series)],
                "snapshot_at_utc": v.record.snapshot_at_utc,
                "ltp": v.record.ltp,
                "open_price": v.record.open_price,
                "high_price": v.record.high_price,
                "low_price": v.record.low_price,
                "prev_close": v.record.prev_close,
                "change": v.record.change,
                "pct_change": v.record.pct_change,
                "volume": v.record.volume,
                "turnover_cr": v.record.turnover_cr,
                "is_delayed": v.record.is_delayed,
                "delay_notice": v.record.delay_notice,
                "ingestion_run_id": run_id,
            }
            for v in records
        ]
        stmt = pg_insert(MarketSnapshot).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_market_snapshots_sec_ts",
            set_={
                "ltp": stmt.excluded.ltp,
                "volume": stmt.excluded.volume,
                "turnover_cr": stmt.excluded.turnover_cr,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    # ---- Read-only queries consumed by Streamlit (Phase 4) & Analytics (Phase 6) ----

    def list_symbols(self, *, series: str = "EQ") -> list[str]:
        """Return sorted list of tracked symbols for a series."""
        stmt = (
            select(Security.symbol)
            .where(Security.series == series)
            .order_by(Security.symbol.asc())
        )
        return list(self._session.scalars(stmt).all())

    def get_stock_history(
        self,
        symbol: str,
        *,
        series: str = "EQ",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, object]]:
        """Fetch historical OHLCV rows for one security ordered chronologically."""
        stmt = (
            select(
                Security.symbol,
                Security.series,
                DailyStockData.trade_date,
                DailyStockData.open_price,
                DailyStockData.high_price,
                DailyStockData.low_price,
                DailyStockData.close_price,
                DailyStockData.prev_close,
                DailyStockData.volume,
                DailyStockData.turnover_inr,
                DailyStockData.price_basis,
                DailyStockData.has_warnings,
                DailyStockData.source_as_of_utc,
            )
            .join(Security, DailyStockData.security_id == Security.security_id)
            .where(Security.symbol == symbol.strip().upper(), Security.series == series)
            .order_by(DailyStockData.trade_date.asc())
        )
        if start_date is not None:
            stmt = stmt.where(DailyStockData.trade_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(DailyStockData.trade_date <= end_date)
        return [dict(row._mapping) for row in self._session.execute(stmt).all()]

    def get_corporate_actions(self, symbol: str) -> list[dict[str, object]]:
        """Fetch corporate actions for a symbol ordered by ex_date descending."""
        stmt = (
            select(
                CorporateAction.ex_date,
                CorporateAction.action_type,
                CorporateAction.purpose,
                CorporateAction.adjustment_factor,
            )
            .join(Security, CorporateAction.security_id == Security.security_id)
            .where(Security.symbol == symbol.strip().upper())
            .order_by(desc(CorporateAction.ex_date))
        )
        return [dict(row._mapping) for row in self._session.execute(stmt).all()]
