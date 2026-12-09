# ADR 0001: Use `httpx` and Official `mcp` Client SDK for NSE MCP Endpoints

- **Status:** Accepted (Phase 1)
- **Context:** Both NSE endpoints (`bhavcopy/cm/mcp` and `cmmkt/mcp`) expose Model Context Protocol (MCP) JSON-RPC interfaces rather than plain REST endpoints.
- **Decision:** Use `httpx` and the official Python `mcp` SDK instead of `requests`.
- **Consequences:** Clean session/protocol handling, async support, and easy offline unit testing via `httpx.MockTransport` and protocol mocks.
