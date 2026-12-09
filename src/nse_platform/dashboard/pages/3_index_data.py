"""Page 3: Index Data."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
    render_freshness_bar,
)

st.set_page_config(page_title="Index Data", layout="wide")
st.header("3. Index Data")
render_educational_banner()

with get_dashboard_service() as svc:
    index_codes = svc.list_index_codes()
    if not index_codes:
        st.info("No index data ingested yet.")
        st.stop()

    col_a, col_b, col_c = st.columns([2, 1, 1])
    default_idx = index_codes.index("NIFTY 50") if "NIFTY 50" in index_codes else 0
    selected_index = col_a.selectbox("Select NSE Index", options=index_codes, index=default_idx)
    start_dt = col_b.date_input("Start Date", value=date.today() - timedelta(days=180))
    end_dt = col_c.date_input("End Date", value=date.today())

    idx_df = svc.get_index_history_df(selected_index, start_date=start_dt, end_date=end_dt)

if idx_df.empty:
    st.warning(f"No rows found for {selected_index} in the selected date range.")
else:
    render_freshness_bar(idx_df["source_as_of_utc"].max(), is_eod=True)
    chart_df = idx_df.set_index("trade_date")

    st.subheader(f"{selected_index} — Close Level")
    st.line_chart(chart_df["close_price"].astype(float))

    if chart_df["pe_ratio"].notna().any():
        st.subheader(f"{selected_index} — Published P/E Ratio")
        st.line_chart(chart_df["pe_ratio"].dropna().astype(float))

    st.subheader("Daily Index Observations")
    st.dataframe(idx_df, use_container_width=True, hide_index=True)
    render_csv_download(idx_df, filename=f"{selected_index.replace(' ', '_')}_history.csv")
