"""CLI script to verify PostgreSQL connectivity (and run migrations in Phase 3)."""

from __future__ import annotations

import argparse
import logging
import sys

from nse_platform.common.exceptions import PlatformError
from nse_platform.config.logging_config import configure_logging
from nse_platform.config.settings import load_settings
from nse_platform.database.engine import build_engine, verify_connection

logger = logging.getLogger("nse_platform.scripts.init_db")


def main(argv: list[str] | None = None) -> int:
    """Validate configuration and check PostgreSQL connectivity."""
    parser = argparse.ArgumentParser(description="Verify NSE Research Platform DB connectivity.")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Only verify PostgreSQL connectivity without invoking migrations.",
    )
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        configure_logging(
            level=settings.log_level,
            log_format=settings.log_format,
            log_file_path=settings.log_file_path,
        )
        logger.info("Connecting to PostgreSQL at %s", settings.redacted_database_url)
        engine = build_engine(settings)
        verify_connection(engine)
        logger.info("PostgreSQL connectivity verified successfully.")
        if not args.check_only:
            logger.info("Run 'alembic upgrade head' once Phase 3 migrations are generated.")
        return 0
    except PlatformError as exc:
        logger.error("Database initialization check failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
