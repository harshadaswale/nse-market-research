"""Testable read-only data-access service decoupling Streamlit UI from SQLAlchemy."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd

from nse_platform.common.time_utils import to_ist, utc_now


def format_ist_timestamp(dt: datetime | None) -> str:
    """Format a timezone-aware datetime as a human-readable IST string."""
    if dt is None:
        return "Unavailable"
    ist_dt = to_ist(dt)
    return ist_dt.strftime("%Y-%m-%d %H:%M:%S IST")


def build_freshness_badge(
    source_as_of_utc: datetime | None,
    *,
    is_eod: bool = True,
    now_utc: datetime | None = None,
) -> str:
    """Return a clear, honest freshness label that never misrepresents delayed data as live."""
    if source_as_of_utc is None:
        return "No ingested timestamp available"
    ref = now_utc or utc_now()
    age_minutes = max(0, int((ref - source_as_of_utc).total_seconds() // 60))
    ts_str = format_ist_timestamp(source_as_of_utc)
    if is_eod:
        return f"End-of-Day Bhavcopy | Source timestamp: {ts_str}"
    return f"Delayed Snapshot (~1-5 min cache, {age_minutes}m ago) | Source timestamp: {ts_str}"


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a DataFrame to UTF-8 CSV bytes for Streamlit download buttons."""
    return df.to_csv(index=False).encode("utf-8")


class DashboardDataService:
    """Read-only facade returning Pandas DataFrames for all 7 Streamlit views."""

    def __init__(
        self,
        *,
        equity_repo: Any,
        market_stats_repo: Any,
        ingestion_repo: Any,
    ) -> None:
        self._equity = equity_repo
        self._stats = market_stats_repo
        self._ingestion = ingestion_repo

    def list_symbols(self, series: str = "EQ") -> list[str]:
        return list(self._equity.list_symbols(series=series))

    def list_index_codes(self) -> list[str]:
        return list(self._stats.list_index_codes())

    def get_stock_history_df(
        self,
        symbol: str,
        *,
        series: str = "EQ",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        rows = self._equity.get_stock_history(
            symbol, series=series, start_date=start_date, end_date=end_date
        )
        return pd.DataFrame(rows)

    def get_corporate_actions_df(self, symbol: str) -> pd.DataFrame:
        return pd.DataFrame(self._equity.get_corporate_actions(symbol))

    def get_index_history_df(
        self,
        index_code: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        rows = self._stats.get_index_history(
            index_code, start_date=start_date, end_date=end_date
        )
        return pd.DataFrame(rows)

    def get_market_breadth_df(
        self,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        rows = self._stats.get_market_breadth_history(start_date=start_date, end_date=end_date)
        return pd.DataFrame(rows)

    def get_market_movers_df(
        self,
        *,
        trade_date: date | None = None,
        direction: str | None = None,
        index_scope: str | None = None,
        limit: int = 50,
    ) -> pd.DataFrame:
        rows = self._stats.get_market_movers(
            trade_date=trade_date, direction=direction, index_scope=index_scope, limit=limit
        )
        return pd.DataFrame(rows)

    def get_ingestion_logs_df(self, *, limit: int = 50) -> pd.DataFrame:
        runs = self._ingestion.list_recent_runs(limit=limit)
        records = [
            {
                "run_id": str(r.run_id),
                "source_name": r.source_name,
                "dataset_type": r.dataset_type,
                "target_date": r.target_date,
                "status": r.status,
                "started_at_ist": format_ist_timestamp(r.started_at_utc),
                "finished_at_ist": format_ist_timestamp(r.finished_at_utc),
                "rows_extracted": r.rows_extracted,
                "rows_loaded": r.rows_loaded,
                "rows_warned": r.rows_warned,
                "rows_quarantined": r.rows_quarantined,
                "error_summary": r.error_summary or "",
            }
            for r in runs
        ]
        return pd.DataFrame(records)

    def get_validation_events_df(
        self,
        *,
        severity: str | None = None,
        limit: int = 200,
    ) -> pd.DataFrame:
        events = self._ingestion.list_validation_events(severity=severity, limit=limit)
        records = [
            {
                "event_id": e.event_id,
                "run_id": str(e.ingestion_run_id),
                "dataset_type": e.dataset_type,
                "severity": e.severity,
                "rule_code": e.rule_code,
                "entity_key": e.entity_key,
                "message": e.message,
                "created_at_ist": format_ist_timestamp(e.created_at_utc),
            }
            for e in events
        ]
        return pd.DataFrame(records)

    def get_quarantined_records_df(self, *, limit: int = 100) -> pd.DataFrame:
        items = self._ingestion.list_quarantined_records(limit=limit)
        records = [
            {
                "quarantine_id": q.quarantine_id,
                "run_id": str(q.ingestion_run_id),
                "dataset_type": q.dataset_type,
                "source_name": q.source_name,
                "entity_key": q.entity_key,
                "rule_codes": ", ".join(q.rule_codes),
                "quarantined_at_ist": format_ist_timestamp(q.quarantined_at_utc),
                "raw_payload": q.raw_payload,
            }
            for q in items
        ]
        return pd.DataFrame(records)
