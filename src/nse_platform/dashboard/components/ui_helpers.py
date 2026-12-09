"""Shared Streamlit UI helpers: connection bootstrap, freshness banners, and CSV exports."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

import pandas as pd
import streamlit as st

from nse_platform.config.settings import load_settings
from nse_platform.dashboard.data_access import (
    DashboardDataService,
    build_freshness_badge,
    dataframe_to_csv_bytes,
)
from nse_platform.database.engine import build_engine, build_session_factory, session_scope
from nse_platform.database.repositories import (
    EquityRepository,
    IngestionRepository,
    MarketStatsRepository,
)


@st.cache_resource
def _get_session_factory():
    """Initialize a cached SQLAlchemy session factory (supports Streamlit Cloud Secrets)."""
    if "DATABASE_URL" in st.secrets and not os.environ.get("DATABASE_URL"):
        os.environ["DATABASE_URL"] = str(st.secrets["DATABASE_URL"])
    settings = load_settings()
    engine = build_engine(settings)
    return build_session_factory(engine)


@contextmanager
def get_dashboard_service() -> Iterator[DashboardDataService]:
    """Yield a scoped read-only ``DashboardDataService`` per page render."""
    factory = _get_session_factory()
    with session_scope(factory) as session:
        yield DashboardDataService(
            equity_repo=EquityRepository(session),
            market_stats_repo=MarketStatsRepository(session),
            ingestion_repo=IngestionRepository(session),
        )


def render_educational_banner() -> None:
    """Display mandatory educational scope and delayed-data disclosure."""
    st.info(
        "Educational Research Platform: Data reflects official NSE end-of-day Bhavcopy files "
        "(unadjusted raw prices) and delayed 1-5 minute market snapshots where available. "
        "Not real-time market data and not investment advice."
    )


def render_freshness_bar(source_as_of_utc: datetime | None, *, is_eod: bool = True) -> None:
    """Render a clear source timestamp and freshness caption."""
    st.caption(build_freshness_badge(source_as_of_utc, is_eod=is_eod))


def render_csv_download(df: pd.DataFrame, *, filename: str, label: str = "Export CSV") -> None:
    """Render a download button for any non-empty DataFrame."""
    if df.empty:
        return
    st.download_button(
        label=label,
        data=dataframe_to_csv_bytes(df),
        file_name=filename,
        mime="text/csv",
    )
