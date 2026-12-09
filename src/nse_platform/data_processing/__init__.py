"""Canonical data schemas and deterministic normalizers."""

from nse_platform.data_processing.normalizers import (
    canonical_index_code,
    normalize_52w_observation,
    normalize_bhavcopy_movers,
    normalize_corporate_actions,
    normalize_index_snapshot,
    normalize_live_movers,
    normalize_live_stock_quote,
    normalize_market_breadth,
    normalize_stock_history,
)
from nse_platform.data_processing.schemas import (
    CorporateActionRecord,
    DailyStockRecord,
    MarketBreadthRecord,
    MarketIndexRecord,
    MarketMoverRecord,
    MarketSnapshotRecord,
    Security52WRecord,
)

__all__ = [
    "DailyStockRecord",
    "MarketIndexRecord",
    "MarketBreadthRecord",
    "MarketMoverRecord",
    "Security52WRecord",
    "CorporateActionRecord",
    "MarketSnapshotRecord",
    "canonical_index_code",
    "normalize_stock_history",
    "normalize_index_snapshot",
    "normalize_market_breadth",
    "normalize_bhavcopy_movers",
    "normalize_live_movers",
    "normalize_corporate_actions",
    "normalize_52w_observation",
    "normalize_live_stock_quote",
]
