# Provisional PostgreSQL Database Schema

> **Status:** PROVISIONAL — Do not generate Alembic migrations until Phase 2 verifies actual NSE MCP tool schemas and response payloads.

## Core Entities
1. `ingestion_logs` (UUID PK `run_id`): Audit spine for every extraction/load run.
2. `securities` (BIGSERIAL PK, unique `(symbol, series)`): Master instrument dimension preventing series collisions (`EQ`, `BE`, `SM`, `ST`).
3. `indices` (SERIAL PK, unique `index_code`): Master index dimension (`NIFTY 50`, `NIFTY BANK`, sectoral indices).
4. `daily_stock_data` (unique `(security_id, trade_date)`): Daily OHLCV (`NUMERIC(14,4)` prices, `BIGINT` volume, `price_basis = 'RAW'`).
5. `market_indices` (unique `(index_id, trade_date)`): Daily index OHLC, change, and nullable valuation ratios (`pe_ratio`, `pb_ratio`, `div_yield`).
6. `market_breadth` (unique `(trade_date, market_segment, data_origin)`): Advances, declines, unchanged with explicit `SOURCE` vs. `DERIVED` discriminator.
7. `market_movers` (unique `(trade_date, index_scope, direction, rank)`): Top gainers/losers where supported.
8. `security_52w_observations` (unique `(security_id, observation_date)`): 52-week high/low observations.
9. `market_snapshots` (unique `(security_id, snapshot_at_utc)`): Delayed market snapshots (created only if Phase 2 confirms support; `is_delayed = TRUE` default).
10. `validation_events`: Queryable Critical/Warning/Info findings per `ingestion_run_id`.
11. `quarantined_records`: Verbatim `JSONB` raw payloads for Critical rejected records.
