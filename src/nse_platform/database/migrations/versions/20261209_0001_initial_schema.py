"""Initial PostgreSQL schema verified against Phase 2 NSE MCP contracts.

Revision ID: 20261209_0001
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261209_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ingestion_logs",
        sa.Column("run_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_name", sa.String(64), nullable=False),
        sa.Column("dataset_type", sa.String(64), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("started_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at_utc", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rows_extracted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_loaded", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_warned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_quarantined", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("payload_sha256", sa.String(64), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
    )
    op.create_index("ix_ingestion_logs_started_at", "ingestion_logs", ["started_at_utc"])
    op.create_index("ix_ingestion_logs_dataset_status", "ingestion_logs", ["dataset_type", "status"])

    op.create_table(
        "securities",
        sa.Column("security_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("series", sa.String(10), nullable=False, server_default="EQ"),
        sa.Column("isin", sa.String(16), nullable=True),
        sa.Column("company_name", sa.String(256), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("first_seen_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("symbol", "series", name="uq_securities_symbol_series"),
    )

    op.create_table(
        "indices",
        sa.Column("index_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("index_code", sa.String(64), nullable=False, unique=True),
        sa.Column("index_name", sa.String(128), nullable=False),
        sa.Column("category", sa.String(32), nullable=True),
    )

    op.create_table(
        "daily_stock_data",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("security_id", sa.BigInteger(), sa.ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("open_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("high_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("low_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("close_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("prev_close", sa.Numeric(14, 4), nullable=True),
        sa.Column("ltp", sa.Numeric(14, 4), nullable=True),
        sa.Column("volume", sa.BigInteger(), nullable=False),
        sa.Column("turnover_inr", sa.Numeric(18, 4), nullable=True),
        sa.Column("price_basis", sa.String(16), nullable=False, server_default="RAW"),
        sa.Column("has_warnings", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("source_as_of_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("security_id", "trade_date", name="uq_daily_stock_security_date"),
        sa.CheckConstraint("high_price >= low_price", name="ck_daily_stock_data_ohlc_high_ge_low"),
        sa.CheckConstraint("open_price >= low_price AND open_price <= high_price", name="ck_daily_stock_data_ohlc_open_bounds"),
        sa.CheckConstraint("close_price >= low_price AND close_price <= high_price", name="ck_daily_stock_data_ohlc_close_bounds"),
        sa.CheckConstraint("volume >= 0", name="ck_daily_stock_data_volume_non_negative"),
    )
    op.create_index("ix_daily_stock_trade_date", "daily_stock_data", ["trade_date"])
    op.create_index("ix_daily_stock_sec_date", "daily_stock_data", ["security_id", "trade_date"])

    op.create_table(
        "market_indices",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("index_id", sa.Integer(), sa.ForeignKey("indices.index_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("open_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("high_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("low_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("close_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("points_change", sa.Numeric(14, 4), nullable=True),
        sa.Column("pct_change", sa.Numeric(8, 4), nullable=True),
        sa.Column("volume", sa.BigInteger(), nullable=True),
        sa.Column("turnover_cr", sa.Numeric(18, 4), nullable=True),
        sa.Column("pe_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("pb_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("div_yield", sa.Numeric(8, 4), nullable=True),
        sa.Column("has_warnings", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("source_as_of_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("index_id", "trade_date", name="uq_market_indices_index_date"),
    )
    op.create_index("ix_market_indices_trade_date", "market_indices", ["trade_date"])

    op.create_table(
        "market_breadth",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("market_segment", sa.String(32), nullable=False, server_default="ALL_NSE"),
        sa.Column("data_origin", sa.String(16), nullable=False, server_default="SOURCE"),
        sa.Column("total_stocks", sa.Integer(), nullable=True),
        sa.Column("advances", sa.Integer(), nullable=False),
        sa.Column("declines", sa.Integer(), nullable=False),
        sa.Column("unchanged", sa.Integer(), nullable=False),
        sa.Column("ad_ratio", sa.Numeric(10, 4), nullable=True),
        sa.Column("total_volume", sa.BigInteger(), nullable=True),
        sa.Column("has_warnings", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("source_as_of_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("trade_date", "market_segment", "data_origin", name="uq_market_breadth_key"),
        sa.CheckConstraint("advances >= 0 AND declines >= 0 AND unchanged >= 0", name="ck_market_breadth_breadth_non_negative"),
    )

    op.create_table(
        "market_movers",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("index_scope", sa.String(32), nullable=False),
        sa.Column("direction", sa.String(16), nullable=False),
        sa.Column("rank", sa.SmallInteger(), nullable=False),
        sa.Column("security_id", sa.BigInteger(), sa.ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ltp", sa.Numeric(14, 4), nullable=True),
        sa.Column("prev_close", sa.Numeric(14, 4), nullable=True),
        sa.Column("pct_change", sa.Numeric(10, 4), nullable=True),
        sa.Column("volume", sa.BigInteger(), nullable=True),
        sa.Column("turnover_cr", sa.Numeric(18, 4), nullable=True),
        sa.Column("source_as_of_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("trade_date", "index_scope", "direction", "rank", name="uq_market_movers_key"),
    )
    op.create_index("ix_market_movers_date_dir", "market_movers", ["trade_date", "direction"])

    op.create_table(
        "security_52w_observations",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("security_id", sa.BigInteger(), sa.ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("observation_date", sa.Date(), nullable=False),
        sa.Column("last_close", sa.Numeric(14, 4), nullable=True),
        sa.Column("high_52w", sa.Numeric(14, 4), nullable=True),
        sa.Column("high_52w_date", sa.Date(), nullable=True),
        sa.Column("low_52w", sa.Numeric(14, 4), nullable=True),
        sa.Column("low_52w_date", sa.Date(), nullable=True),
        sa.Column("position_in_range_pct", sa.Numeric(8, 4), nullable=True),
        sa.Column("from_52w_high_pct", sa.Numeric(8, 4), nullable=True),
        sa.Column("from_52w_low_pct", sa.Numeric(8, 4), nullable=True),
        sa.Column("source_as_of_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("security_id", "observation_date", name="uq_52w_security_obs_date"),
    )

    op.create_table(
        "corporate_actions",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("security_id", sa.BigInteger(), sa.ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("action_type", sa.String(32), nullable=False),
        sa.Column("purpose", sa.String(256), nullable=False),
        sa.Column("adjustment_factor", sa.Numeric(12, 6), nullable=True),
        sa.Column("source_as_of_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("security_id", "ex_date", "action_type", "purpose", name="uq_corporate_actions_key"),
    )
    op.create_index("ix_corporate_actions_sec_exdate", "corporate_actions", ["security_id", "ex_date"])

    op.create_table(
        "market_snapshots",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("security_id", sa.BigInteger(), sa.ForeignKey("securities.security_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("snapshot_at_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ltp", sa.Numeric(14, 4), nullable=False),
        sa.Column("open_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("high_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("low_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("prev_close", sa.Numeric(14, 4), nullable=True),
        sa.Column("change", sa.Numeric(14, 4), nullable=True),
        sa.Column("pct_change", sa.Numeric(8, 4), nullable=True),
        sa.Column("volume", sa.BigInteger(), nullable=True),
        sa.Column("turnover_cr", sa.Numeric(18, 4), nullable=True),
        sa.Column("is_delayed", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("delay_notice", sa.String(256), nullable=False),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("security_id", "snapshot_at_utc", name="uq_market_snapshots_sec_ts"),
    )
    op.create_index("ix_market_snapshots_ts", "market_snapshots", ["snapshot_at_utc"])

    op.create_table(
        "validation_events",
        sa.Column("event_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_type", sa.String(64), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("rule_code", sa.String(64), nullable=False),
        sa.Column("entity_key", sa.String(128), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("observed_values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at_utc", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_validation_events_run_sev", "validation_events", ["ingestion_run_id", "severity"])
    op.create_index("ix_validation_events_rule", "validation_events", ["rule_code"])

    op.create_table(
        "quarantined_records",
        sa.Column("quarantine_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("ingestion_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ingestion_logs.run_id", ondelete="CASCADE"), nullable=False),
        sa.Column("dataset_type", sa.String(64), nullable=False),
        sa.Column("source_name", sa.String(64), nullable=False),
        sa.Column("entity_key", sa.String(128), nullable=False),
        sa.Column("rule_codes", postgresql.ARRAY(sa.String(64)), nullable=False),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("quarantined_at_utc", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_quarantined_records_run", "quarantined_records", ["ingestion_run_id"])


def downgrade() -> None:
    for table in (
        "quarantined_records",
        "validation_events",
        "market_snapshots",
        "corporate_actions",
        "security_52w_observations",
        "market_movers",
        "market_breadth",
        "market_indices",
        "daily_stock_data",
        "indices",
        "securities",
        "ingestion_logs",
    ):
        op.drop_table(table)
