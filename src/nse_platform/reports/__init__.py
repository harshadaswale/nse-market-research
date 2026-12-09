"""Educational, non-actionable market research analytics and exporters."""

from nse_platform.reports.analytics import (
    StockDescriptiveSummary,
    compute_breadth_summary,
    compute_descriptive_stats,
    compute_rolling_volatility,
    detect_volume_anomalies,
)
from nse_platform.reports.exporters import export_dataframe_csv, export_summary_json

__all__ = [
    "StockDescriptiveSummary",
    "compute_descriptive_stats",
    "compute_rolling_volatility",
    "detect_volume_anomalies",
    "compute_breadth_summary",
    "export_summary_json",
    "export_dataframe_csv",
]
