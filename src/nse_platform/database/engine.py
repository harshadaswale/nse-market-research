"""Database engine factory and transactional session management."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from nse_platform.common.exceptions import PersistenceError
from nse_platform.config.settings import Settings

logger = logging.getLogger(__name__)


def build_engine(settings: Settings, *, use_test_db: bool = False) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL.

    Args:
        settings: Validated application settings.
        use_test_db: When True, uses ``settings.test_database_url``.

    Raises:
        PersistenceError: If ``use_test_db`` is requested without ``TEST_DATABASE_URL``.
    """
    url = settings.test_database_url if use_test_db else settings.database_url
    if not url:
        raise PersistenceError("TEST_DATABASE_URL is required when use_test_db=True.")

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        future=True,
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory with ``expire_on_commit=False`` for safe post-commit reads."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Provide a transactional scope around a series of database operations.

    Commits on clean exit and rolls back immediately on any exception.
    """
    session = session_factory()
    try:
        yield session
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        logger.exception("Database transaction failed; rolled back.")
        raise PersistenceError(f"Database operation failed: {exc}") from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def verify_connection(engine: Engine) -> bool:
    """Run a lightweight ``SELECT 1`` health check against PostgreSQL."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL connectivity check failed: %s", exc)
        raise PersistenceError(f"Could not connect to PostgreSQL: {exc}") from exc
