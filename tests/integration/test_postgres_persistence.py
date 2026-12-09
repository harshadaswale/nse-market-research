"""PostgreSQL integration tests for idempotent upserts, quarantine, and transaction rollback."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from nse_platform.common.types import DatasetType, IngestionStatus, ValidationSeverity
from nse_platform.data_processing.schemas import DailyStockRecord
from nse_platform.database.engine import build_session_factory, session_scope
from nse_platform.database.models import DailyStockData
from nse_platform.database.repositories import EquityRepository, IngestionRepository
from nse_platform.validation.models import QuarantinedItem, ValidatedRecord, ValidationIssue


def _sample_record(close: str = "1327.10") -> DailyStockRecord:
    return DailyStockRecord(
        symbol="RELIANCE",
        series="EQ",
        trade_date=date(2026, 12, 8),
        open_price=Decimal("1320.00"),
        high_price=Decimal("1341.50"),
        low_price=Decimal("1318.00"),
        close_price=Decimal(close),
        prev_close=Decimal("1339.00"),
        ltp=Decimal(close),
        volume=23_141_171,
        turnover_inr=Decimal("30783647368.1"),
        source_as_of_utc=datetime(2026, 12, 9, 5, 0, tzinfo=timezone.utc),
        raw_payload={"symbol": "RELIANCE", "close": close},
    )


def test_idempotent_daily_stock_upsert_replays_without_duplicates(pg_session) -> None:
    ing_repo = IngestionRepository(pg_session)
    eq_repo = EquityRepository(pg_session)

    run1 = ing_repo.start_run(source_name="nse_bhavcopy", dataset_type=DatasetType.DAILY_STOCK_DATA)
    eq_repo.upsert_daily_stock_data(run1, [ValidatedRecord(_sample_record("1327.10"), False)])

    run2 = ing_repo.start_run(source_name="nse_bhavcopy", dataset_type=DatasetType.DAILY_STOCK_DATA)
    eq_repo.upsert_daily_stock_data(run2, [ValidatedRecord(_sample_record("1328.50"), True)])

    rows = eq_repo.get_stock_history("RELIANCE")
    assert len(rows) == 1
    assert rows[0]["close_price"] == Decimal("1328.5000")
    assert rows[0]["has_warnings"] is True


def test_quarantine_and_validation_events_persist_with_run(pg_session) -> None:
    ing_repo = IngestionRepository(pg_session)
    run_id = ing_repo.start_run(source_name="nse_bhavcopy", dataset_type=DatasetType.DAILY_STOCK_DATA)

    ing_repo.record_validation_events(
        run_id,
        [
            ValidationIssue(
                dataset_type=DatasetType.DAILY_STOCK_DATA,
                severity=ValidationSeverity.CRITICAL,
                rule_code="CRIT_OHLC_INCONSISTENT",
                entity_key="RELIANCE:EQ:2026-12-08",
                message="high < low",
            )
        ],
    )
    ing_repo.record_quarantined_items(
        run_id,
        "nse_bhavcopy",
        [
            QuarantinedItem(
                dataset_type=DatasetType.DAILY_STOCK_DATA,
                entity_key="RELIANCE:EQ:2026-12-08",
                rule_codes=("CRIT_OHLC_INCONSISTENT",),
                raw_payload={"symbol": "RELIANCE", "high": 100, "low": 200},
            )
        ],
    )
    ing_repo.finish_run(
        run_id,
        status=IngestionStatus.SUCCEEDED_WITH_WARNINGS,
        rows_extracted=1,
        rows_loaded=0,
        rows_warned=0,
        rows_quarantined=1,
    )

    assert len(ing_repo.list_validation_events(severity="CRITICAL")) >= 1
    assert len(ing_repo.list_quarantined_records()) >= 1


def test_session_scope_rolls_back_on_exception(pg_engine) -> None:
    factory = build_session_factory(pg_engine)

    with pytest.raises(RuntimeError, match="simulated crash"):
        with session_scope(factory) as session:
            ing_repo = IngestionRepository(session)
            eq_repo = EquityRepository(session)
            run_id = ing_repo.start_run(
                source_name="nse_bhavcopy", dataset_type=DatasetType.DAILY_STOCK_DATA
            )
            eq_repo.upsert_daily_stock_data(
                run_id, [ValidatedRecord(_sample_record("1327.10"), False)]
            )
            raise RuntimeError("simulated crash")

    with session_scope(factory) as verify_session:
        count = verify_session.query(DailyStockData).count()
        assert count == 0
