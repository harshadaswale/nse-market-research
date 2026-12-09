"""CLI ingestion runner wiring extraction -> normalization -> validation -> PostgreSQL."""

from __future__ import annotations

import argparse
import logging
import sys

from nse_platform.common.exceptions import PlatformError
from nse_platform.common.time_utils import ist_today
from nse_platform.common.types import DatasetType, IngestionStatus
from nse_platform.config.logging_config import (
    clear_run_context,
    configure_logging,
    set_run_context,
)
from nse_platform.config.settings import load_settings
from nse_platform.data_ingestion.base_client import HttpMcpClient
from nse_platform.data_ingestion.bhavcopy_client import NseBhavcopyClient
from nse_platform.data_ingestion.extractors import MarketDataExtractor
from nse_platform.data_ingestion.live_cm_client import NseLiveCmClient
from nse_platform.data_processing.normalizers import (
    normalize_bhavcopy_movers,
    normalize_index_snapshot,
    normalize_market_breadth,
    normalize_stock_history,
)
from nse_platform.database.engine import build_engine, build_session_factory, session_scope
from nse_platform.database.repositories import (
    EquityRepository,
    IngestionRepository,
    MarketStatsRepository,
)
from nse_platform.validation.engine import validate_batch
from nse_platform.validation.rules import (
    validate_daily_stock_record,
    validate_market_breadth_record,
    validate_market_index_record,
)

logger = logging.getLogger("nse_platform.scripts.run_ingestion")

DEFAULT_RESEARCH_SYMBOLS = ("RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run NSE Market Data ingestion pipeline.")
    parser.add_argument("--trade-date", default="today", help="Target date YYYY-MM-DD or 'today'.")
    parser.add_argument(
        "--symbols",
        default=",".join(DEFAULT_RESEARCH_SYMBOLS),
        help="Comma-separated NSE symbols for daily OHLCV history ingestion.",
    )
    parser.add_argument("--months", type=int, default=3, help="Months of history per symbol.")
    args = parser.parse_args(argv)

    settings = load_settings()
    configure_logging(
        level=settings.log_level,
        log_format=settings.log_format,
        log_file_path=settings.log_file_path,
    )

    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    ref_date = ist_today()

    try:
        with (
            HttpMcpClient(
                source_name="nse_bhavcopy",
                endpoint_url=settings.nse_bhavcopy_mcp_url,
                timeout_seconds=settings.http_timeout_seconds,
                max_retries=settings.max_retries,
                backoff_base_seconds=settings.retry_backoff_base_seconds,
            ) as bhav_http,
            HttpMcpClient(
                source_name="nse_live_cm",
                endpoint_url=settings.nse_live_cm_mcp_url,
                timeout_seconds=settings.http_timeout_seconds,
                max_retries=settings.max_retries,
                backoff_base_seconds=settings.retry_backoff_base_seconds,
            ) as live_http,
        ):
            extractor = MarketDataExtractor(
                bhavcopy_client=NseBhavcopyClient(bhav_http),
                live_cm_client=NseLiveCmClient(live_http),
            )

            # 1. EOD Market Summary (Indices, Breadth, Movers)
            summary = extractor.extract_eod_market_summary(trade_date=args.trade_date)

            with session_scope(session_factory) as session:
                ing_repo = IngestionRepository(session)
                stats_repo = MarketStatsRepository(session)

                # Indices
                idx_env = summary[DatasetType.MARKET_INDICES].envelopes[0]
                run_id = ing_repo.start_run(
                    source_name="nse_bhavcopy",
                    dataset_type=DatasetType.MARKET_INDICES,
                    payload_sha256=idx_env.payload_sha256,
                )
                set_run_context(run_id=str(run_id), source_name="nse_bhavcopy", dataset_type="market_indices")
                idx_records = normalize_index_snapshot(idx_env)
                idx_report = validate_batch(
                    idx_records,
                    dataset_type=DatasetType.MARKET_INDICES,
                    record_validator=lambda r: validate_market_index_record(r, reference_ist_date=ref_date),
                    reference_ist_date=ref_date,
                )
                loaded = stats_repo.upsert_market_indices(run_id, idx_report.accepted)
                ing_repo.record_validation_events(run_id, idx_report.issues)
                ing_repo.record_quarantined_items(run_id, "nse_bhavcopy", idx_report.quarantined)
                ing_repo.finish_run(
                    run_id,
                    status=(
                        IngestionStatus.SUCCEEDED_WITH_WARNINGS
                        if idx_report.warning_count or idx_report.critical_count
                        else IngestionStatus.SUCCEEDED
                    ),
                    rows_extracted=len(idx_records),
                    rows_loaded=loaded,
                    rows_warned=idx_report.warning_count,
                    rows_quarantined=len(idx_report.quarantined),
                )

                # Breadth
                br_env = summary[DatasetType.MARKET_BREADTH].envelopes[0]
                br_run_id = ing_repo.start_run(
                    source_name="nse_bhavcopy",
                    dataset_type=DatasetType.MARKET_BREADTH,
                    payload_sha256=br_env.payload_sha256,
                )
                br_rec = normalize_market_breadth(br_env)
                br_report = validate_batch(
                    [br_rec],
                    dataset_type=DatasetType.MARKET_BREADTH,
                    record_validator=lambda r: validate_market_breadth_record(r, reference_ist_date=ref_date),
                    reference_ist_date=ref_date,
                )
                br_loaded = stats_repo.upsert_market_breadth(br_run_id, br_report.accepted)
                ing_repo.record_validation_events(br_run_id, br_report.issues)
                ing_repo.finish_run(
                    br_run_id,
                    status=IngestionStatus.SUCCEEDED,
                    rows_extracted=1,
                    rows_loaded=br_loaded,
                    rows_warned=br_report.warning_count,
                    rows_quarantined=len(br_report.quarantined),
                )

                # Historical Movers
                mov_run_id = ing_repo.start_run(
                    source_name="nse_bhavcopy",
                    dataset_type=DatasetType.MARKET_MOVERS,
                )
                mov_records = []
                for env in summary[DatasetType.MARKET_MOVERS].envelopes:
                    mov_records.extend(normalize_bhavcopy_movers(env))
                mov_loaded = stats_repo.upsert_market_movers(mov_run_id, mov_records)
                ing_repo.finish_run(
                    mov_run_id,
                    status=IngestionStatus.SUCCEEDED,
                    rows_extracted=len(mov_records),
                    rows_loaded=mov_loaded,
                    rows_warned=0,
                    rows_quarantined=0,
                )

            # 2. Daily Equity OHLCV History
            symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
            hist_res = extractor.extract_symbol_history(symbols, months=args.months, end_date=args.trade_date)
            stock_records = []
            for env in hist_res.envelopes:
                stock_records.extend(normalize_stock_history(env))

            with session_scope(session_factory) as session:
                ing_repo = IngestionRepository(session)
                eq_repo = EquityRepository(session)
                eq_run_id = ing_repo.start_run(
                    source_name="nse_bhavcopy",
                    dataset_type=DatasetType.DAILY_STOCK_DATA,
                )
                set_run_context(run_id=str(eq_run_id), source_name="nse_bhavcopy", dataset_type="daily_stock_data")
                eq_report = validate_batch(
                    stock_records,
                    dataset_type=DatasetType.DAILY_STOCK_DATA,
                    record_validator=lambda r: validate_daily_stock_record(r, reference_ist_date=ref_date),
                    reference_ist_date=ref_date,
                )
                eq_loaded = eq_repo.upsert_daily_stock_data(eq_run_id, eq_report.accepted)
                ing_repo.record_validation_events(eq_run_id, eq_report.issues)
                ing_repo.record_quarantined_items(eq_run_id, "nse_bhavcopy", eq_report.quarantined)
                ing_repo.finish_run(
                    eq_run_id,
                    status=(
                        IngestionStatus.SUCCEEDED_WITH_WARNINGS
                        if eq_report.warning_count or eq_report.critical_count
                        else IngestionStatus.SUCCEEDED
                    ),
                    rows_extracted=len(stock_records),
                    rows_loaded=eq_loaded,
                    rows_warned=eq_report.warning_count,
                    rows_quarantined=len(eq_report.quarantined),
                )

        logger.info("Ingestion pipeline completed successfully.")
        return 0
    except PlatformError as exc:
        logger.error("Ingestion pipeline failed: %s", exc)
        return 1
    finally:
        clear_run_context()


if __name__ == "__main__":
    sys.exit(main())
