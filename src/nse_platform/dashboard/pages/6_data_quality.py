"""Page 6: Data Quality Reports."""

from __future__ import annotations

import streamlit as st

from nse_platform.dashboard.components.ui_helpers import (
    get_dashboard_service,
    render_csv_download,
    render_educational_banner,
)

st.set_page_config(page_title="Data Quality Reports", layout="wide")
st.header("6. Data Quality Reports")
render_educational_banner()

severity_filter = st.selectbox("Filter Validation Events by Severity", options=["ALL", "CRITICAL", "WARNING", "INFO"])

with get_dashboard_service() as svc:
    events_df = svc.get_validation_events_df(
        severity=None if severity_filter == "ALL" else severity_filter,
        limit=300,
    )
    quarantine_df = svc.get_quarantined_records_df(limit=100)

c1, c2, c3 = st.columns(3)
c1.metric("Critical Events", int((events_df["severity"] == "CRITICAL").sum()) if not events_df.empty else 0)
c2.metric("Warning Events", int((events_df["severity"] == "WARNING").sum()) if not events_df.empty else 0)
c3.metric("Quarantined Rows", len(quarantine_df))

st.subheader("Validation Events")
if events_df.empty:
    st.info("No validation events recorded yet.")
else:
    st.dataframe(events_df, use_container_width=True, hide_index=True)
    render_csv_download(events_df, filename="validation_events.csv")

st.subheader("Quarantined Raw Records (Critical Failures)")
if quarantine_df.empty:
    st.success("Zero quarantined records.")
else:
    st.dataframe(
        quarantine_df.drop(columns=["raw_payload"]),
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Inspect Verbatim Quarantined JSON Payloads"):
        for _, row in quarantine_df.head(20).iterrows():
            st.markdown(f"**{row['entity_key']}** — `{row['rule_codes']}`")
            st.json(row["raw_payload"])
