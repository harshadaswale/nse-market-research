"""Client wrapper for verified NSE Bhavcopy MCP tools."""

from __future__ import annotations

from collections.abc import Sequence

from nse_platform.data_ingestion.base_client import HttpMcpClient, McpEnvelope

MAX_BULK_QUOTE_SYMBOLS = 50
MAX_STOCK_HISTORY_MONTHS = 3
MAX_INDEX_HISTORY_MONTHS = 12


class NseBhavcopyClient:
    """Typed wrapper around the NSE Bhavcopy MCP server tools."""

    def __init__(self, mcp_client: HttpMcpClient) -> None:
        self._mcp = mcp_client

    def get_cache_status(self) -> McpEnvelope:
        """Inspect Bhavcopy cache bounds, symbol counts, and latest trading date."""
        return self._mcp.call_tool("get_cache_status", {})

    def get_stock_history(
        self,
        symbol: str,
        *,
        months: int = 3,
        end_date: str = "today",
    ) -> McpEnvelope:
        """Fetch up to 3 months of raw unadjusted daily OHLCV history for one symbol."""
        if not 1 <= months <= MAX_STOCK_HISTORY_MONTHS:
            raise ValueError(f"months must be between 1 and {MAX_STOCK_HISTORY_MONTHS}.")
        return self._mcp.call_tool(
            "get_stock_history",
            {"symbol": symbol.strip().upper(), "months": months, "endDate": end_date},
        )

    def get_stock_history_paginated(
        self,
        symbol: str,
        *,
        total_months: int = 12,
        end_date: str = "today",
    ) -> list[McpEnvelope]:
        """Chain ``get_stock_history`` calls backward using ``next_end_date``."""
        if total_months < 1:
            raise ValueError("total_months must be >= 1.")

        envelopes: list[McpEnvelope] = []
        remaining = total_months
        cursor_end_date: str | None = end_date

        while remaining > 0 and cursor_end_date:
            chunk = min(remaining, MAX_STOCK_HISTORY_MONTHS)
            env = self.get_stock_history(symbol, months=chunk, end_date=cursor_end_date)
            envelopes.append(env)
            remaining -= chunk
            next_end = env.payload.get("next_end_date")
            if not next_end or not env.payload.get("data"):
                break
            cursor_end_date = str(next_end)

        return envelopes

    def get_bulk_quote(self, symbols: Sequence[str]) -> list[McpEnvelope]:
        """Fetch latest EOD snapshots for any number of symbols in batches of 50."""
        cleaned = [s.strip().upper() for s in symbols if s.strip()]
        if not cleaned:
            return []
        envelopes: list[McpEnvelope] = []
        for idx in range(0, len(cleaned), MAX_BULK_QUOTE_SYMBOLS):
            batch = cleaned[idx : idx + MAX_BULK_QUOTE_SYMBOLS]
            envelopes.append(self._mcp.call_tool("get_bulk_quote", {"symbols": batch}))
        return envelopes

    def get_52_week_high_low(self, symbol: str) -> McpEnvelope:
        """Fetch 52-week high/low observations and dates for a single symbol."""
        return self._mcp.call_tool("get_52_week_high_low", {"symbol": symbol.strip().upper()})

    def get_market_breadth(self, trade_date: str = "today") -> McpEnvelope:
        """Fetch market-wide advances, declines, unchanged count, and A/D ratio."""
        return self._mcp.call_tool("get_market_breadth", {"date": trade_date})

    def get_top_movers(
        self,
        *,
        trade_date: str = "today",
        direction: str = "gain",
        limit: int = 20,
    ) -> McpEnvelope:
        """Fetch top gaining ('gain') or losing ('loss') stocks for a trading date."""
        if direction not in {"gain", "loss"}:
            raise ValueError("direction must be 'gain' or 'loss'.")
        if not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50.")
        return self._mcp.call_tool(
            "get_top_movers",
            {"date": trade_date, "direction": direction, "n": limit},
        )

    def get_index_snapshot(
        self,
        *,
        trade_date: str = "today",
        name_filter: str = "",
    ) -> McpEnvelope:
        """Fetch EOD snapshot of all (~153) NSE indices or a filtered subset."""
        return self._mcp.call_tool(
            "get_index_snapshot",
            {"date": trade_date, "filter": name_filter},
        )

    def get_index_history(
        self,
        index_name: str,
        *,
        months: int = 12,
        end_date: str = "today",
    ) -> McpEnvelope:
        """Fetch daily index OHLC and valuation history (up to 12 months per call)."""
        if not 1 <= months <= MAX_INDEX_HISTORY_MONTHS:
            raise ValueError(f"months must be between 1 and {MAX_INDEX_HISTORY_MONTHS}.")
        return self._mcp.call_tool(
            "get_index_history",
            {"indexName": index_name.strip(), "months": months, "endDate": end_date},
        )

    def get_corporate_actions(
        self,
        symbol: str,
        *,
        from_date: str,
        to_date: str,
    ) -> McpEnvelope:
        """Fetch NSE corporate actions (splits, bonuses, dividends) with adjustment factors."""
        return self._mcp.call_tool(
            "get_corporate_actions",
            {
                "symbol": symbol.strip().upper(),
                "fromDate": from_date,
                "toDate": to_date,
            },
        )
