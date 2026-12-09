"""Page 7: Ingestion Logs."""

from __future__ import annotations

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
)

st.set_page_config(page_title="Ingestion Logs", layout="wide")
st.header("7. Ingestion Logs")
render_educational_banner()

limit = st.slider("Recent Runs to Display", min_value=10, max_value=200, value=50, step=10)

with get_dashboard_service() as svc:
    runs_df = svc.get_ingestion_logs_df(limit=limit)

if runs_df.empty:
    st.info("No ingestion runs found.")
else:
    st.dataframe(runs_df, use_container_width=True, hide_index=True)
    render_csv_download(runs_df, filename="ingestion_logs.csv")
