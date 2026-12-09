"""Page 4: Market Breadth."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
    render_freshness_bar,
)

st.set_page_config(page_title="Market Breadth", layout="wide")
st.header("4. Market Breadth")
render_educational_banner()

col_a, col_b = st.columns(2)
start_dt = col_a.date_input("Start Date", value=date.today() - timedelta(days=90))
end_dt = col_b.date_input("End Date", value=date.today())

with get_dashboard_service() as svc:
    breadth_df = svc.get_market_breadth_df(start_date=start_dt, end_date=end_dt)

if breadth_df.empty:
    st.info("No market breadth records available for the selected date range.")
else:
    render_freshness_bar(breadth_df["source_as_of_utc"].max(), is_eod=True)
    chart_df = breadth_df.set_index("trade_date")

    st.subheader("Advances vs. Declines")
    st.bar_chart(chart_df[["advances", "declines"]])

    st.subheader("Advance / Decline Ratio")
    st.line_chart(chart_df["ad_ratio"].astype(float))

    st.subheader("Market Breadth Observations")
    st.dataframe(breadth_df, use_container_width=True, hide_index=True)
    render_csv_download(breadth_df, filename="nse_market_breadth.csv")
