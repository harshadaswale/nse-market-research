"""Pytest configuration and optional PostgreSQL integration fixtures."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest


@pytest.fixture(scope="session")
def pg_engine():
    """Provide a PostgreSQL engine migrated to Base.metadata when TEST_DATABASE_URL is set."""
    test_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not test_url:
        pytest.skip("TEST_DATABASE_URL not set; skipping PostgreSQL integration tests.")

    from nse_platform.config.settings import load_settings
    from nse_platform.database.base import Base
    from nse_platform.database.engine import build_engine

    settings = load_settings(
        environ={"DATABASE_URL": test_url, "TEST_DATABASE_URL": test_url}
    )
    engine = build_engine(settings, use_test_db=True)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def pg_session(pg_engine) -> Iterator[object]:
    """Yield an isolated SQLAlchemy session rolled back after each integration test."""
    from sqlalchemy.orm import sessionmaker

    connection = pg_engine.connect()
    transaction = connection.begin()
    session_factory = sessionmaker(bind=connection, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
