# Data Validation Rules Specification

## Severities
- **CRITICAL:** Reject record (save raw payload verbatim to `quarantined_records`) or abort batch on schema drift. Never silently modify financial values.
- **WARNING:** Persist record with `has_warnings = TRUE` and log diagnostic event to `validation_events`.
- **INFO:** Record normal telemetry (row counts, idempotent no-ops, new symbols, market holidays).

## Initial Rule Catalog
- `CRIT_SCHEMA_DRIFT`: Missing required columns or unexpected root payload structure.
- `CRIT_MISSING_MANDATORY`: Null/blank `symbol`, `trade_date`, or required price fields.
- `CRIT_INVALID_TYPE`: Unparseable decimal, integer, or date value.
- `CRIT_OHLC_INCONSISTENT`: `high < low`, `open` or `close` outside `[low, high]`, or non-positive price.
- `CRIT_NEGATIVE_VOLUME`: `volume < 0` or `turnover_value < 0`.
- `CRIT_FUTURE_DATE`: `trade_date` greater than current IST date.
- `CRIT_IN_BATCH_CONFLICT`: Duplicate natural key within one batch with conflicting values.
- `WARN_ZERO_VOLUME`: Zero volume on an active equity series.
- `WARN_EXTREME_MOVE`: Single-day price change > 20% (possible corporate action/split).
- `WARN_STALE_SOURCE`: Source `as_of` timestamp lags expected trading date or freshness window.
- `WARN_LOW_COMPLETENESS`: Daily row count drops > 15% below trailing 20-day median.
- `INFO_NEW_SECURITY`: Newly observed `(symbol, series)` registered in `securities`.
- `INFO_IDEMPOTENT_REPLAY`: Existing record matched on re-run.
