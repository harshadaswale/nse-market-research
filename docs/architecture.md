# Architecture Overview

## Layered Pipeline

`NSE MCP Sources -> data_ingestion -> data_processing -> validation -> database (PostgreSQL) -> dashboard / reports`

- **`config/`**: Single source of truth for typed environment settings and structured logging.
- **`common/`**: Shared exception hierarchy, domain enums, and IST/UTC time utilities.
- **`data_ingestion/`**: MCP transport (`httpx` + `mcp` SDK), bounded retries, and raw payload extraction with SHA-256 payload hashing. No database writes.
- **`data_processing/`**: Pure normalization into typed DTOs / Pandas DataFrames (`Decimal` prices, UTC timestamps). No network or DB I/O.
- **`validation/`**: Batch-level and record-level quality rules routing records into `accepted` (clean or warning-flagged) vs. `quarantined` (critical failures). Never mutates suspicious values.
- **`database/`**: SQLAlchemy 2.0 Core batched `ON CONFLICT` upserts, Alembic migrations, and read-only query repositories.
- **`dashboard/` & `reports/`**: Read-only Streamlit UI and educational descriptive analytics consuming repositories only.

## Explicit Non-Goals
- No real-time/tick-by-tick trading execution or intraday backtesting from EOD Bhavcopy data.
- No trading signals, price targets, or personalized investment recommendations.
