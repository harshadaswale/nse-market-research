"""Page 1: Market Data Overview."""

from __future__ import annotations

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_educational_banner,
    render_freshness_bar,
)

st.set_page_config(page_title="Market Data Overview", layout="wide")
st.header("1. Market Data Overview")
render_educational_banner()

with get_dashboard_service() as svc:
    nifty50 = svc.get_index_history_df("NIFTY 50")
    banknifty = svc.get_index_history_df("NIFTY BANK")
    breadth = svc.get_market_breadth_df()
    runs = svc.get_ingestion_logs_df(limit=10)

col1, col2, col3 = st.columns(3)

with col1:
    if not nifty50.empty:
        latest = nifty50.iloc[-1]
        st.metric(
            label=f"NIFTY 50 ({latest['trade_date']})",
            value=f"{float(latest['close_price']):,.2f}",
            delta=f"{float(latest['pct_change'] or 0):+.2f}%",
        )
        render_freshness_bar(latest["source_as_of_utc"], is_eod=True)
    else:
        st.warning("NIFTY 50 data not yet ingested.")

with col2:
    if not banknifty.empty:
        latest = banknifty.iloc[-1]
        st.metric(
            label=f"NIFTY BANK ({latest['trade_date']})",
            value=f"{float(latest['close_price']):,.2f}",
            delta=f"{float(latest['pct_change'] or 0):+.2f}%",
        )
        render_freshness_bar(latest["source_as_of_utc"], is_eod=True)
    else:
        st.warning("NIFTY BANK data not yet ingested.")

with col3:
    if not breadth.empty:
        latest_b = breadth.iloc[-1]
        st.metric(
            label=f"Advance / Decline Ratio ({latest_b['trade_date']})",
            value=f"{float(latest_b['ad_ratio'] or 0):.2f}",
            delta=f"Adv {latest_b['advances']} / Dec {latest_b['declines']}",
        )
        render_freshness_bar(latest_b["source_as_of_utc"], is_eod=True)
    else:
        st.warning("Market breadth data not yet ingested.")

st.subheader("Recent Pipeline Runs")
if runs.empty:
    st.info("No ingestion runs recorded yet. Run `python scripts/run_ingestion.py` to populate data.")
else:
    st.dataframe(runs, use_container_width=True, hide_index=True)
