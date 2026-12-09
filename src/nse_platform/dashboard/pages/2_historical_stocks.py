"""Page 2: Historical Stock Data."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
    render_freshness_bar,
)

st.set_page_config(page_title="Historical Stock Data", layout="wide")
st.header("2. Historical Stock Data")
render_educational_banner()

with get_dashboard_service() as svc:
    symbols = svc.list_symbols(series="EQ")
    if not symbols:
        st.info("No equity history ingested yet.")
        st.stop()

    col_a, col_b, col_c = st.columns([2, 1, 1])
    selected_symbol = col_a.selectbox("Select NSE Equity Symbol (EQ)", options=symbols)
    start_dt = col_b.date_input("Start Date", value=date.today() - timedelta(days=90))
    end_dt = col_c.date_input("End Date", value=date.today())

    hist_df = svc.get_stock_history_df(
        selected_symbol, series="EQ", start_date=start_dt, end_date=end_dt
    )
    ca_df = svc.get_corporate_actions_df(selected_symbol)

if hist_df.empty:
    st.warning(f"No historical rows found for {selected_symbol} in the selected range.")
else:
    render_freshness_bar(hist_df["source_as_of_utc"].max(), is_eod=True)
    st.caption("Prices are raw unadjusted NSE Bhavcopy EOD figures (`price_basis = RAW`).")

    if not ca_df.empty:
        st.warning(
            f"Corporate actions recorded for {selected_symbol}. Review splits/bonuses below "
            "before interpreting raw multi-period price drops."
        )
        st.dataframe(ca_df, use_container_width=True, hide_index=True)

    chart_df = hist_df.set_index("trade_date")
    st.subheader(f"{selected_symbol} — Daily Close Price (INR)")
    st.line_chart(chart_df["close_price"].astype(float))

    st.subheader(f"{selected_symbol} — Daily Traded Volume")
    st.bar_chart(chart_df["volume"].astype(int))

    st.subheader("Historical OHLCV Table")
    st.dataframe(hist_df, use_container_width=True, hide_index=True)
    render_csv_download(hist_df, filename=f"{selected_symbol}_history.csv")
