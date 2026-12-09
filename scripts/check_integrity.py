"""Post-ingestion PostgreSQL integrity audit script."""

from __future__ import annotations

import logging
import sys
from datetime import timedelta

from sqlalchemy import func, select

from nse_platform.common.exceptions import PlatformError
from nse_platform.common.time_utils import utc_now
from nse_platform.common.types import IngestionStatus
from nse_platform.config.logging_config import configure_logging
from nse_platform.config.settings import load_settings
from nse_platform.database.engine import build_engine, build_session_factory, session_scope
from nse_platform.database.models import DailyStockData, IngestionLog, QuarantinedRecord

logger = logging.getLogger("nse_platform.scripts.check_integrity")


def main() -> int:
    settings = load_settings()
    configure_logging(
        level=settings.log_level,
        log_format=settings.log_format,
        log_file_path=settings.log_file_path,
    )

    try:
        engine = build_engine(settings)
        factory = build_session_factory(engine)
        issues_found = 0

        with session_scope(factory) as session:
            # 1. Stalled STARTED runs older than 2 hours
            cutoff = utc_now() - timedelta(hours=2)
            stalled = session.scalar(
                select(func.count())
                .select_from(IngestionLog)
                .where(
                    IngestionLog.status == IngestionStatus.STARTED.value,
                    IngestionLog.started_at_utc < cutoff,
                )
            )
            if stalled:
                logger.warning("Found %d stalled STARTED ingestion runs older than 2h.", stalled)
                issues_found += 1

            # 2. Failed runs in last 24h
            recent_failed = session.scalar(
                select(func.count())
                .select_from(IngestionLog)
                .where(
                    IngestionLog.status == IngestionStatus.FAILED.value,
                    IngestionLog.started_at_utc >= utc_now() - timedelta(hours=24),
                )
            )
            if recent_failed:
                logger.warning("Found %d FAILED ingestion runs in the last 24h.", recent_failed)
                issues_found += 1

            # 3. Total equity rows & quarantine tally
            total_stock_rows = session.scalar(select(func.count()).select_from(DailyStockData)) or 0
            total_quarantined = (
                session.scalar(select(func.count()).select_from(QuarantinedRecord)) or 0
            )
            logger.info(
                "Integrity summary: daily_stock_data=%d, quarantined_records=%d, alerts=%d",
                total_stock_rows,
                total_quarantined,
                issues_found,
            )

        return 1 if issues_found else 0
    except PlatformError as exc:
        logger.error("Integrity check failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
