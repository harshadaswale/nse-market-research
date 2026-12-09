"""Client wrapper for verified NSE Live CM Market MCP tools (polled/delayed 1-5 min)."""

from __future__ import annotations

from nse_platform.data_ingestion.base_client import HttpMcpClient, McpEnvelope

VALID_INDEX_GROUPS = frozenset(
    {"", "all", "derivatives", "broad", "sectoral", "strategy", "thematic", "fixed_income"}
)
VALID_MOVER_SEGMENTS = frozenset({"", "NIFTY", "BANKNIFTY", "NIFTYNEXT50"})


class NseLiveCmClient:
    """Typed wrapper around the NSE Live CM Market MCP server tools.

    Note: Upstream feeds refresh every 1 minute (quotes/indices) or 5 minutes
    (gainers/losers) and are stale outside NSE market hours (09:15-15:30 IST).
    """

    def __init__(self, mcp_client: HttpMcpClient) -> None:
        self._mcp = mcp_client

    def get_data_status(self) -> McpEnvelope:
        """Check crawl freshness for live gainers/losers feeds."""
        return self._mcp.call_tool("cm_get_data_status", {})

    def get_allstocks_status(self) -> McpEnvelope:
        """Check crawl freshness and segment counts for the all-stocks cache."""
        return self._mcp.call_tool("cm_get_allstocks_status", {})

    def get_stock_quote(self, symbol: str) -> McpEnvelope:
        """Fetch latest delayed snapshot for a single NSE CM symbol."""
        return self._mcp.call_tool("cm_get_stock_quote", {"symbol": symbol.strip().upper()})

    def get_index_quote(self, index_name: str) -> McpEnvelope:
        """Fetch latest delayed quote for one exact NSE index name (e.g., 'NIFTY 50')."""
        return self._mcp.call_tool("cm_get_index_quote", {"indexName": index_name.strip()})

    def get_live_indices(self, *, group: str = "all", name_filter: str = "") -> McpEnvelope:
        """Fetch latest delayed values for NSE indices by group and/or substring filter."""
        if group not in VALID_INDEX_GROUPS:
            raise ValueError(f"group must be one of {sorted(VALID_INDEX_GROUPS)}.")
        return self._mcp.call_tool(
            "cm_get_live_indices",
            {"group": group, "nameFilter": name_filter},
        )

    def get_market_movers(self, *, index_name: str = "", limit: int = 10) -> McpEnvelope:
        """Fetch top delayed gainers and losers across all securities or a benchmark segment."""
        normalized_index = index_name.strip().upper()
        if normalized_index not in VALID_MOVER_SEGMENTS:
            raise ValueError(f"index_name must be one of {sorted(VALID_MOVER_SEGMENTS)}.")
        if not 1 <= limit <= 50:
            raise ValueError("limit must be between 1 and 50.")
        return self._mcp.call_tool(
            "nse_get_market_movers",
            {"indexName": normalized_index, "limit": limit},
        )
