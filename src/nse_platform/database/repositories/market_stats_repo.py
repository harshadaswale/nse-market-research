"""PostgreSQL Core idempotent upsert and query repository for indices, breadth, and movers."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from nse_platform.common.time_utils import utc_now
from nse_platform.data_processing.schemas import (
    MarketBreadthRecord,
    MarketIndexRecord,
    MarketMoverRecord,
)
from nse_platform.database.models import (
    MarketBreadth,
    MarketIndex,
    MarketIndexDaily,
    MarketMover,
    Security,
)
from nse_platform.database.repositories.equity_repo import EquityRepository
from nse_platform.validation.models import ValidatedRecord


class MarketStatsRepository:
    """Idempotent upserts and read-only queries for index, breadth, and mover tables."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._equity_repo = EquityRepository(session)

    def ensure_indices(self, pairs: Sequence[tuple[str, str]]) -> dict[str, int]:
        """Upsert ``(index_code, index_name)`` pairs into ``indices`` and return ID map."""
        by_code = {code.strip().upper(): name.strip() for code, name in pairs if code.strip()}
        if not by_code:
            return {}

        rows = [{"index_code": code, "index_name": name} for code, name in sorted(by_code.items())]
        stmt = pg_insert(MarketIndex).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["index_code"],
            set_={"index_name": stmt.excluded.index_name},
        )
        self._session.execute(stmt)

        fetched = self._session.execute(
            select(MarketIndex.index_code, MarketIndex.index_id).where(
                MarketIndex.index_code.in_(list(by_code.keys()))
            )
        ).all()
        return {code: idx_id for code, idx_id in fetched}

    def upsert_market_indices(
        self,
        run_id: uuid.UUID,
        records: Sequence[ValidatedRecord[MarketIndexRecord]],
    ) -> int:
        """Idempotently upsert daily NSE index rows."""
        if not records:
            return 0
        idx_map = self.ensure_indices([(v.record.index_code, v.record.index_name) for v in records])
        now = utc_now()
        rows = [
            {
                "index_id": idx_map[v.record.index_code],
                "trade_date": v.record.trade_date,
                "open_price": v.record.open_price,
                "high_price": v.record.high_price,
                "low_price": v.record.low_price,
                "close_price": v.record.close_price,
                "points_change": v.record.points_change,
                "pct_change": v.record.pct_change,
                "volume": v.record.volume,
                "turnover_cr": v.record.turnover_cr,
                "pe_ratio": v.record.pe_ratio,
                "pb_ratio": v.record.pb_ratio,
                "div_yield": v.record.div_yield,
                "has_warnings": v.has_warnings,
                "source_as_of_utc": v.record.source_as_of_utc,
                "ingested_at_utc": now,
                "ingestion_run_id": run_id,
            }
            for v in records
        ]
        stmt = pg_insert(MarketIndexDaily).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_market_indices_index_date",
            set_={
                "open_price": stmt.excluded.open_price,
                "high_price": stmt.excluded.high_price,
                "low_price": stmt.excluded.low_price,
                "close_price": stmt.excluded.close_price,
                "points_change": stmt.excluded.points_change,
                "pct_change": stmt.excluded.pct_change,
                "volume": stmt.excluded.volume,
                "turnover_cr": stmt.excluded.turnover_cr,
                "pe_ratio": stmt.excluded.pe_ratio,
                "pb_ratio": stmt.excluded.pb_ratio,
                "div_yield": stmt.excluded.div_yield,
                "has_warnings": stmt.excluded.has_warnings,
                "source_as_of_utc": stmt.excluded.source_as_of_utc,
                "ingested_at_utc": stmt.excluded.ingested_at_utc,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    def upsert_market_breadth(
        self,
        run_id: uuid.UUID,
        records: Sequence[ValidatedRecord[MarketBreadthRecord]],
    ) -> int:
        """Idempotently upsert daily market breadth rows."""
        if not records:
            return 0
        now = utc_now()
        rows = [
            {
                "trade_date": v.record.trade_date,
                "market_segment": v.record.market_segment,
                "data_origin": v.record.data_origin.value,
                "total_stocks": v.record.total_stocks,
                "advances": v.record.advances,
                "declines": v.record.declines,
                "unchanged": v.record.unchanged,
                "ad_ratio": v.record.ad_ratio,
                "total_volume": v.record.total_volume,
                "has_warnings": v.has_warnings,
                "source_as_of_utc": v.record.source_as_of_utc,
                "ingested_at_utc": now,
                "ingestion_run_id": run_id,
            }
            for v in records
        ]
        stmt = pg_insert(MarketBreadth).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_market_breadth_key",
            set_={
                "total_stocks": stmt.excluded.total_stocks,
                "advances": stmt.excluded.advances,
                "declines": stmt.excluded.declines,
                "unchanged": stmt.excluded.unchanged,
                "ad_ratio": stmt.excluded.ad_ratio,
                "total_volume": stmt.excluded.total_volume,
                "has_warnings": stmt.excluded.has_warnings,
                "source_as_of_utc": stmt.excluded.source_as_of_utc,
                "ingested_at_utc": stmt.excluded.ingested_at_utc,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    def upsert_market_movers(
        self,
        run_id: uuid.UUID,
        records: Sequence[MarketMoverRecord],
    ) -> int:
        """Idempotently upsert daily/segment top gainers and losers."""
        if not records:
            return 0
        sec_map = self._equity_repo.ensure_securities(
            [(r.symbol, r.series or "EQ") for r in records]
        )
        now = utc_now()
        rows = [
            {
                "trade_date": r.trade_date,
                "index_scope": r.index_scope,
                "direction": r.direction,
                "rank": r.rank,
                "security_id": sec_map[(r.symbol, r.series or "EQ")],
                "ltp": r.ltp,
                "prev_close": r.prev_close,
                "pct_change": r.pct_change,
                "volume": r.volume,
                "turnover_cr": r.turnover_cr,
                "source_as_of_utc": r.source_as_of_utc,
                "ingested_at_utc": now,
                "ingestion_run_id": run_id,
            }
            for r in records
        ]
        stmt = pg_insert(MarketMover).values(rows)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_market_movers_key",
            set_={
                "security_id": stmt.excluded.security_id,
                "ltp": stmt.excluded.ltp,
                "prev_close": stmt.excluded.prev_close,
                "pct_change": stmt.excluded.pct_change,
                "volume": stmt.excluded.volume,
                "turnover_cr": stmt.excluded.turnover_cr,
                "source_as_of_utc": stmt.excluded.source_as_of_utc,
                "ingested_at_utc": stmt.excluded.ingested_at_utc,
                "ingestion_run_id": stmt.excluded.ingestion_run_id,
            },
        )
        self._session.execute(stmt)
        return len(rows)

    # ---- Read-only queries for Streamlit (Phase 4) ----

    def list_index_codes(self) -> list[str]:
        stmt = select(MarketIndex.index_code).order_by(MarketIndex.index_code.asc())
        return list(self._session.scalars(stmt).all())

    def get_index_history(
        self,
        index_code: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, object]]:
        stmt = (
            select(
                MarketIndex.index_code,
                MarketIndex.index_name,
                MarketIndexDaily.trade_date,
                MarketIndexDaily.open_price,
                MarketIndexDaily.high_price,
                MarketIndexDaily.low_price,
                MarketIndexDaily.close_price,
                MarketIndexDaily.points_change,
                MarketIndexDaily.pct_change,
                MarketIndexDaily.turnover_cr,
                MarketIndexDaily.pe_ratio,
                MarketIndexDaily.pb_ratio,
                MarketIndexDaily.div_yield,
                MarketIndexDaily.source_as_of_utc,
            )
            .join(MarketIndex, MarketIndexDaily.index_id == MarketIndex.index_id)
            .where(MarketIndex.index_code == index_code.strip().upper())
            .order_by(MarketIndexDaily.trade_date.asc())
        )
        if start_date is not None:
            stmt = stmt.where(MarketIndexDaily.trade_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(MarketIndexDaily.trade_date <= end_date)
        return [dict(row._mapping) for row in self._session.execute(stmt).all()]

    def get_market_breadth_history(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, object]]:
        stmt = select(MarketBreadth).order_by(MarketBreadth.trade_date.asc())
        if start_date is not None:
            stmt = stmt.where(MarketBreadth.trade_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(MarketBreadth.trade_date <= end_date)
        rows = self._session.scalars(stmt).all()
        return [
            {
                "trade_date": r.trade_date,
                "market_segment": r.market_segment,
                "data_origin": r.data_origin,
                "total_stocks": r.total_stocks,
                "advances": r.advances,
                "declines": r.declines,
                "unchanged": r.unchanged,
                "ad_ratio": r.ad_ratio,
                "total_volume": r.total_volume,
                "source_as_of_utc": r.source_as_of_utc,
            }
            for r in rows
        ]

    def get_market_movers(
        self,
        *,
        trade_date: date | None = None,
        direction: str | None = None,
        index_scope: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, object]]:
        stmt = (
            select(
                MarketMover.trade_date,
                MarketMover.index_scope,
                MarketMover.direction,
                MarketMover.rank,
                Security.symbol,
                Security.series,
                MarketMover.ltp,
                MarketMover.prev_close,
                MarketMover.pct_change,
                MarketMover.volume,
                MarketMover.turnover_cr,
                MarketMover.source_as_of_utc,
            )
            .join(Security, MarketMover.security_id == Security.security_id)
            .order_by(desc(MarketMover.trade_date), MarketMover.rank.asc())
        )
        if trade_date is not None:
            stmt = stmt.where(MarketMover.trade_date == trade_date)
        if direction:
            stmt = stmt.where(MarketMover.direction == direction.upper())
        if index_scope:
            stmt = stmt.where(MarketMover.index_scope == index_scope.upper())
        return [dict(row._mapping) for row in self._session.execute(stmt.limit(limit)).all()]
