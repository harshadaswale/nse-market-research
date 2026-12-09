"""Page 8: Educational Research & Analytics (descriptive, non-actionable)."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
    render_freshness_bar,
)
from nse_platform.reports.analytics import (
    compute_descriptive_stats,
    compute_rolling_volatility,
    detect_volume_anomalies,
)

st.set_page_config(page_title="Research & Analytics", layout="wide")
st.header("8. Educational Research & Analytics")
render_educational_banner()

with get_dashboard_service() as svc:
    symbols = svc.list_symbols(series="EQ")
    if not symbols:
        st.info("Ingest equity history first to explore descriptive analytics.")
        st.stop()

    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    symbol = c1.selectbox("Symbol (EQ)", options=symbols)
    start_dt = c2.date_input("Start Date", value=date.today() - timedelta(days=180))
    end_dt = c3.date_input("End Date", value=date.today())
    window = c4.slider("Rolling Window (Days)", min_value=10, max_value=60, value=20, step=5)

    hist_df = svc.get_stock_history_df(symbol, series="EQ", start_date=start_dt, end_date=end_dt)

if hist_df.empty:
    st.warning("No historical records available for the selected range.")
    st.stop()

render_freshness_bar(hist_df["source_as_of_utc"].max(), is_eod=True)
summary = compute_descriptive_stats(hist_df)

if summary is not None:
    if summary.has_potential_ca_discontinuity:
        st.warning(
            "A single-day price move > 20% was detected in raw unadjusted data. "
            "Check Corporate Actions (Page 2) before interpreting raw returns or volatility."
        )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Raw Period Return", f"{summary.raw_return_pct:+.2f}%")
    m2.metric("Max Drawdown (Raw)", f"{summary.max_drawdown_pct:.2f}%")
    m3.metric(
        "Annualized Volatility",
        f"{summary.annualized_volatility_pct:.2f}%"
        if summary.annualized_volatility_pct is not None
        else "N/A",
    )
    m4.metric("Avg Daily Volume", f"{summary.avg_daily_volume:,.0f}")

vol_df = compute_rolling_volatility(hist_df, window=window)
st.subheader(f"{symbol} — {window}-Day Rolling Annualized Volatility (%)")
st.line_chart(vol_df.set_index("trade_date")["rolling_ann_vol_pct"].dropna())

spikes_df = detect_volume_anomalies(hist_df, window=window, threshold_multiple=2.0)
st.subheader(f"{symbol} — Volume Spike Observations (>= 2x {window}-Day Trailing Avg)")
if spikes_df.empty:
    st.info("No trading days exceeded 2x trailing average volume in this window.")
else:
    st.dataframe(spikes_df, use_container_width=True, hide_index=True)
    render_csv_download(spikes_df, filename=f"{symbol}_volume_anomalies.csv")
