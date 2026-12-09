"""Base MCP over HTTP (JSON-RPC 2.0) client with retry, backoff, and payload hashing."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx

from nse_platform.common.exceptions import (
    SourceConnectionError,
    SourceError,
    SourceRateLimitError,
    SourceSchemaDriftError,
    SourceTimeoutError,
)
from nse_platform.common.time_utils import utc_now

logger = logging.getLogger(__name__)

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class McpEnvelope:
    """Immutable raw response container preserving provenance and payload hash."""

    source_name: str
    tool_name: str
    arguments: dict[str, Any]
    fetched_at_utc: datetime
    payload_sha256: str
    payload: dict[str, Any]


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


def _extract_mcp_json_payload(rpc_body: dict[str, Any], tool_name: str) -> dict[str, Any]:
    """Extract and parse the JSON object from an MCP JSON-RPC 2.0 ``tools/call`` response."""
    if "error" in rpc_body and rpc_body["error"] is not None:
        err = rpc_body["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise SourceError(f"MCP tool '{tool_name}' returned JSON-RPC error: {msg}")

    result = rpc_body.get("result")
    if not isinstance(result, dict):
        raise SourceSchemaDriftError(
            f"MCP tool '{tool_name}' response missing 'result' object."
        )

    if result.get("isError") is True:
        raise SourceError(f"MCP tool '{tool_name}' flagged isError=true.")

    content = result.get("content")
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and isinstance(first.get("text"), str):
            try:
                parsed = json.loads(first["text"])
            except json.JSONDecodeError as exc:
                raise SourceSchemaDriftError(
                    f"MCP tool '{tool_name}' returned non-JSON text payload."
                ) from exc
            if not isinstance(parsed, dict):
                raise SourceSchemaDriftError(
                    f"MCP tool '{tool_name}' JSON text did not decode to an object."
                )
            return parsed

    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]

    return result


class HttpMcpClient:
    """Resilient JSON-RPC 2.0 MCP client over ``httpx.Client``.

    Supports injecting an ``httpx.BaseTransport`` (e.g. ``httpx.MockTransport``)
    and a custom ``sleep_fn`` for deterministic, fast offline unit tests.
    """

    def __init__(
        self,
        *,
        source_name: str,
        endpoint_url: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 2.0,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.source_name = source_name
        self.endpoint_url = endpoint_url
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self._sleep = sleep_fn
        self._request_counter = 0
        self._client = httpx.Client(
            timeout=timeout_seconds,
            transport=transport,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )

    def close(self) -> None:
        """Close the underlying HTTP connection pool."""
        self._client.close()

    def __enter__(self) -> HttpMcpClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> McpEnvelope:
        """Invoke an MCP tool with bounded exponential backoff on retryable errors."""
        args = dict(arguments or {})
        attempt = 0

        while True:
            attempt += 1
            self._request_counter += 1
            rpc_request = {
                "jsonrpc": "2.0",
                "id": self._request_counter,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": args},
            }

            try:
                response = self._client.post(self.endpoint_url, json=rpc_request)
                envelope = self._handle_response(response, tool_name=tool_name, arguments=args)
                return envelope
            except SourceError as exc:
                if not exc.is_retryable or attempt > self.max_retries:
                    logger.error(
                        "MCP call failed permanently (source=%s tool=%s attempt=%d): %s",
                        self.source_name,
                        tool_name,
                        attempt,
                        exc,
                    )
                    raise

                delay = (
                    exc.retry_after_seconds
                    if isinstance(exc, SourceRateLimitError)
                    and exc.retry_after_seconds is not None
                    else self.backoff_base_seconds * (2 ** (attempt - 1))
                )
                logger.warning(
                    "Retryable MCP failure (source=%s tool=%s attempt=%d/%d); sleeping %.2fs: %s",
                    self.source_name,
                    tool_name,
                    attempt,
                    self.max_retries,
                    delay,
                    exc,
                )
                self._sleep(delay)
            except httpx.TimeoutException as exc:
                err = SourceTimeoutError(f"Timeout calling {self.source_name}.{tool_name}: {exc}")
                if attempt > self.max_retries:
                    raise err from exc
                delay = self.backoff_base_seconds * (2 ** (attempt - 1))
                logger.warning("Timeout on %s.%s; retrying in %.2fs", self.source_name, tool_name, delay)
                self._sleep(delay)
            except httpx.TransportError as exc:
                err = SourceConnectionError(
                    f"Connection error calling {self.source_name}.{tool_name}: {exc}"
                )
                if attempt > self.max_retries:
                    raise err from exc
                delay = self.backoff_base_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Connection error on %s.%s; retrying in %.2fs", self.source_name, tool_name, delay
                )
                self._sleep(delay)

    def _handle_response(
        self,
        response: httpx.Response,
        *,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> McpEnvelope:
        status = response.status_code
        if status == 429:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            raise SourceRateLimitError(
                f"Rate limited (HTTP 429) on {self.source_name}.{tool_name}",
                retry_after_seconds=retry_after,
            )
        if status in _RETRYABLE_STATUS_CODES:
            raise SourceConnectionError(
                f"Transient HTTP {status} on {self.source_name}.{tool_name}"
            )
        if status >= 400:
            raise SourceError(f"Non-retryable HTTP {status} on {self.source_name}.{tool_name}")

        raw_bytes = response.content
        payload_hash = hashlib.sha256(raw_bytes).hexdigest()

        try:
            rpc_body = response.json()
        except json.JSONDecodeError as exc:
            raise SourceSchemaDriftError(
                f"Invalid JSON response from {self.source_name}.{tool_name}"
            ) from exc

        if not isinstance(rpc_body, dict):
            raise SourceSchemaDriftError(
                f"Expected JSON object from {self.source_name}.{tool_name}"
            )

        payload = _extract_mcp_json_payload(rpc_body, tool_name)
        return McpEnvelope(
            source_name=self.source_name,
            tool_name=tool_name,
            arguments=arguments,
            fetched_at_utc=utc_now(),
            payload_sha256=payload_hash,
            payload=payload,
        )
