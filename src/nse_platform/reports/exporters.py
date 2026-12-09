"""Research export utilities with explicit educational metadata."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from nse_platform.common.time_utils import utc_now
from nse_platform.reports.analytics import StockDescriptiveSummary

EDUCATIONAL_DISCLAIMER = (
    "Educational market-data research output only. Based on raw unadjusted NSE Bhavcopy data "
    "unless noted otherwise. Not investment advice or a trading recommendation."
)


def export_summary_json(summary: StockDescriptiveSummary, output_path: Path) -> Path:
    """Write a descriptive stock summary to JSON with timestamp and educational disclaimer."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at_utc": utc_now().isoformat(),
        "price_basis": "RAW",
        "disclaimer": EDUCATIONAL_DISCLAIMER,
        "summary": asdict(summary),
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def export_dataframe_csv(df: pd.DataFrame, output_path: Path) -> Path:
    """Write a research DataFrame to UTF-8 CSV."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False, encoding="utf-8")
    return output_path
