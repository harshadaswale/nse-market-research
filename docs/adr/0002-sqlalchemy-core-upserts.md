# ADR 0002: SQLAlchemy Core Batched Upserts & Quarantine Table

- **Status:** Accepted (Phase 1)
- **Context:** Daily NSE equity loads cover 2,000+ rows per trading day, and historical backfills span hundreds of trading days.
- **Decision:** Use SQLAlchemy Core `postgresql.insert(...).on_conflict_do_update(...)` for idempotent bulk upserts into fact tables, and persist Critical validation failures verbatim in `quarantined_records` (`JSONB`).
- **Consequences:** Fast, deterministic, idempotent ingestion without silent mutation or loss of rejected records.
