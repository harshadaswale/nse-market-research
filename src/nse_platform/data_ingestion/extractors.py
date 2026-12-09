"""Dataset extraction orchestrators pairing source clients with run metadata."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from nse_platform.common.types import DatasetType
from nse_platform.data_ingestion.base_client import McpEnvelope
from nse_platform.data_ingestion.bhavcopy_client import NseBhavcopyClient
from nse_platform.data_ingestion.live_cm_client import NseLiveCmClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Raw extracted envelopes for one dataset, ready for Phase 3 normalization."""

    dataset_type: DatasetType
    envelopes: tuple[McpEnvelope, ...]


class MarketDataExtractor:
    """High-level extractor coordinating NSE Bhavcopy and Live CM clients.

    Performs strictly read-only source extraction with zero database side effects.
    """

    def __init__(
        self,
        *,
        bhavcopy_client: NseBhavcopyClient,
        live_cm_client: NseLiveCmClient,
    ) -> None:
        self._bhavcopy = bhavcopy_client
        self._live = live_cm_client

    def extract_eod_market_summary(self, trade_date: str = "today") -> dict[DatasetType, ExtractionResult]:
        """Extract daily indices, market breadth, and top gainers/losers for a trading date."""
        logger.info("Extracting EOD market summary for trade_date=%s", trade_date)
        return {
            DatasetType.MARKET_INDICES: ExtractionResult(
                dataset_type=DatasetType.MARKET_INDICES,
                envelopes=(self._bhavcopy.get_index_snapshot(trade_date=trade_date),),
            ),
            DatasetType.MARKET_BREADTH: ExtractionResult(
                dataset_type=DatasetType.MARKET_BREADTH,
                envelopes=(self._bhavcopy.get_market_breadth(trade_date=trade_date),),
            ),
            DatasetType.MARKET_MOVERS: ExtractionResult(
                dataset_type=DatasetType.MARKET_MOVERS,
                envelopes=(
                    self._bhavcopy.get_top_movers(trade_date=trade_date, direction="gain", limit=20),
                    self._bhavcopy.get_top_movers(trade_date=trade_date, direction="loss", limit=20),
                ),
            ),
        }

    def extract_symbol_history(
        self,
        symbols: Sequence[str],
        *,
        months: int = 3,
        end_date: str = "today",
    ) -> ExtractionResult:
        """Extract paginated EOD OHLCV history across a list of NSE symbols."""
        envelopes: list[McpEnvelope] = []
        for symbol in symbols:
            logger.info("Extracting %dM history for symbol=%s", months, symbol)
            envelopes.extend(
                self._bhavcopy.get_stock_history_paginated(
                    symbol, total_months=months, end_date=end_date
                )
            )
        return ExtractionResult(
            dataset_type=DatasetType.DAILY_STOCK_DATA,
            envelopes=tuple(envelopes),
        )

    def extract_delayed_snapshots(self, symbols: Sequence[str]) -> ExtractionResult:
        """Extract latest 1-minute polled snapshots for selected symbols."""
        envelopes = tuple(self._live.get_stock_quote(sym) for sym in symbols)
        return ExtractionResult(
            dataset_type=DatasetType.MARKET_SNAPSHOTS,
            envelopes=envelopes,
        )
