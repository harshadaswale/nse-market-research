"""Offline unit tests for MCP HTTP transport, retries, Bhavcopy & Live CM clients."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import httpx

from nse_platform.common.exceptions import (
    SourceError,
    SourceRateLimitError,
    SourceSchemaDriftError,
)
from nse_platform.common.types import DatasetType
from nse_platform.data_ingestion.base_client import HttpMcpClient
from nse_platform.data_ingestion.bhavcopy_client import NseBhavcopyClient
from nse_platform.data_ingestion.extractors import MarketDataExtractor
from nse_platform.data_ingestion.live_cm_client import NseLiveCmClient

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"


def _mcp_rpc_response(payload: dict, status_code: int = 200) -> httpx.Response:
    """Wrap a tool payload in a standard MCP JSON-RPC 2.0 response."""
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"content": [{"type": "text", "text": json.dumps(payload)}]},
    }
    return httpx.Response(status_code=status_code, json=body)


class TestMcpClients(unittest.TestCase):
    """Verify MCP extraction, pagination, batching, retries, and error handling offline."""

    def test_bhavcopy_stock_history_pagination_chains_next_end_date(self) -> None:
        fixture = json.loads((FIXTURES_DIR / "bhavcopy_stock_history.json").read_text())
        seen_end_dates: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            req_body = json.loads(request.content)
            args = req_body["params"]["arguments"]
            seen_end_dates.append(args["endDate"])
            page = dict(fixture)
            if len(seen_end_dates) == 2:
                page["next_end_date"] = None
            return _mcp_rpc_response(page)

        mcp = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        client = NseBhavcopyClient(mcp)
        envelopes = client.get_stock_history_paginated("reliance", total_months=6, end_date="today")

        self.assertEqual(len(envelopes), 2)
        self.assertEqual(seen_end_dates, ["today", "2026-12-03"])
        self.assertEqual(len(envelopes[0].payload_sha256), 64)
        mcp.close()

    def test_bulk_quote_chunks_into_batches_of_50(self) -> None:
        batch_sizes: list[int] = []

        def handler(request: httpx.Request) -> httpx.Response:
            req_body = json.loads(request.content)
            symbols = req_body["params"]["arguments"]["symbols"]
            batch_sizes.append(len(symbols))
            return _mcp_rpc_response({"quotes": []})

        mcp = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        client = NseBhavcopyClient(mcp)
        symbols = [f"SYM{i}" for i in range(105)]
        envelopes = client.get_bulk_quote(symbols)

        self.assertEqual(batch_sizes, [50, 50, 5])
        self.assertEqual(len(envelopes), 3)
        mcp.close()

    def test_retry_on_429_honors_retry_after_and_succeeds(self) -> None:
        fixture = json.loads((FIXTURES_DIR / "live_stock_quote.json").read_text())
        attempts = 0
        sleeps: list[float] = []

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return httpx.Response(status_code=429, headers={"Retry-After": "4"})
            return _mcp_rpc_response(fixture)

        mcp = HttpMcpClient(
            source_name="nse_live_cm",
            endpoint_url="https://mcp.nseindia.in/cmmkt/mcp",
            max_retries=2,
            transport=httpx.MockTransport(handler),
            sleep_fn=sleeps.append,
        )
        client = NseLiveCmClient(mcp)
        env = client.get_stock_quote("RELIANCE")

        self.assertEqual(attempts, 2)
        self.assertEqual(sleeps, [4.0])
        self.assertEqual(env.payload["stock"]["symbol"], "RELIANCE")
        mcp.close()

    def test_exhausted_rate_limit_raises_source_rate_limit_error(self) -> None:
        sleeps: list[float] = []

        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code=429)

        mcp = HttpMcpClient(
            source_name="nse_live_cm",
            endpoint_url="https://mcp.nseindia.in/cmmkt/mcp",
            max_retries=2,
            backoff_base_seconds=1.0,
            transport=httpx.MockTransport(handler),
            sleep_fn=sleeps.append,
        )
        with self.assertRaises(SourceRateLimitError):
            mcp.call_tool("cm_get_data_status")
        self.assertEqual(sleeps, [1.0, 2.0])
        mcp.close()

    def test_non_retryable_400_fails_fast_without_retry(self) -> None:
        attempts = 0

        def handler(_: httpx.Request) -> httpx.Response:
            nonlocal attempts
            attempts += 1
            return httpx.Response(status_code=400, text="Bad Request")

        mcp = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            max_retries=3,
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        with self.assertRaises(SourceError):
            mcp.call_tool("get_market_breadth", {"date": "bad-date"})
        self.assertEqual(attempts, 1)
        mcp.close()

    def test_malformed_json_raises_schema_drift_error(self) -> None:
        def handler(_: httpx.Request) -> httpx.Response:
            return httpx.Response(status_code=200, content=b"not-valid-json")

        mcp = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            max_retries=2,
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        with self.assertRaises(SourceSchemaDriftError):
            mcp.call_tool("get_cache_status")
        mcp.close()

    def test_extractor_eod_market_summary_orchestrates_all_datasets(self) -> None:
        fixtures = {
            "get_index_snapshot": json.loads((FIXTURES_DIR / "bhavcopy_index_snapshot.json").read_text()),
            "get_market_breadth": json.loads((FIXTURES_DIR / "bhavcopy_market_breadth.json").read_text()),
            "get_top_movers": json.loads((FIXTURES_DIR / "bhavcopy_top_movers.json").read_text()),
        }

        def handler(request: httpx.Request) -> httpx.Response:
            tool = json.loads(request.content)["params"]["name"]
            return _mcp_rpc_response(fixtures[tool])

        bhav_mcp = HttpMcpClient(
            source_name="nse_bhavcopy",
            endpoint_url="https://mcp.nseindia.in/bhavcopy/cm/mcp",
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        live_mcp = HttpMcpClient(
            source_name="nse_live_cm",
            endpoint_url="https://mcp.nseindia.in/cmmkt/mcp",
            transport=httpx.MockTransport(handler),
            sleep_fn=lambda _: None,
        )
        extractor = MarketDataExtractor(
            bhavcopy_client=NseBhavcopyClient(bhav_mcp),
            live_cm_client=NseLiveCmClient(live_mcp),
        )
        summary = extractor.extract_eod_market_summary(trade_date="2026-12-08")

        self.assertIn(DatasetType.MARKET_INDICES, summary)
        self.assertIn(DatasetType.MARKET_BREADTH, summary)
        self.assertEqual(len(summary[DatasetType.MARKET_MOVERS].envelopes), 2)
        bhav_mcp.close()
        live_mcp.close()


if __name__ == "__main__":
    unittest.main()
