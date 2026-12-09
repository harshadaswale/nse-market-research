"""Page 5: Historical Market Movers."""

from __future__ import annotations

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
    render_freshness_bar,
)

st.set_page_config(page_title="Historical Market Movers", layout="wide")
st.header("5. Historical Market Movers")
render_educational_banner()

col_a, col_b, col_c = st.columns(3)
direction = col_a.selectbox("Direction", options=["ALL", "GAINER", "LOSER"])
scope = col_b.selectbox("Index Scope", options=["ALL", "ALL_NSE", "NIFTY", "BANKNIFTY", "NIFTYNEXT50"])
limit = col_c.slider("Max Rows", min_value=10, max_value=100, value=30, step=10)

with get_dashboard_service() as svc:
    movers_df = svc.get_market_movers_df(
        direction=None if direction == "ALL" else direction,
        index_scope=None if scope == "ALL" else scope,
        limit=limit,
    )

if movers_df.empty:
    st.info("No market mover observations found for the selected filters.")
else:
    render_freshness_bar(movers_df["source_as_of_utc"].max(), is_eod=True)
    st.caption(
        "Note: Large negative % moves (>20%) in unadjusted EOD data may reflect split/bonus ex-dates. "
        "Cross-check Corporate Actions before treating them as market losses."
    )
    st.dataframe(movers_df, use_container_width=True, hide_index=True)
    render_csv_download(movers_df, filename="nse_market_movers.csv")
