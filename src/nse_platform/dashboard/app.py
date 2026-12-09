"""Streamlit multi-page application entrypoint for NSE Market Data Research Platform."""

from __future__ import annotations

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import render_educational_banner

st.set_page_config(
    page_title="NSE Market Data Research Platform",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("NSE Market Data Research Platform")
render_educational_banner()

st.markdown(
    """
Use the sidebar to explore validated NSE market datasets stored in PostgreSQL:

1. **Market Data Overview** — Latest NIFTY 50 / NIFTY BANK values, market breadth, and pipeline freshness.
2. **Historical Stock Data** — Daily unadjusted OHLCV history, volume trends, and corporate action flags.
3. **Index Data** — Historical index trajectories and NSE-published valuation ratios (P/E, P/B, Dividend Yield).
4. **Market Breadth** — Historical advances, declines, unchanged counts, and Advance/Decline ratio trends.
5. **Historical Market Movers** — Top gainers and losers by date and index scope.
6. **Data Quality Reports** — Critical, Warning, and Informational validation diagnostics plus quarantined raw payloads.
7. **Ingestion Logs** — Run-by-run extraction, load, warning, and quarantine telemetry.
"""
)
