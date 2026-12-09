"""Deterministic normalizers converting verified NSE MCP payloads into canonical DTOs.

These functions perform pure data transformation (no network or database I/O)
and never silently alter suspicious numeric values — invalid or unparseable
values are surfaced cleanly for the Phase 3 validation engine.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from nse_platform.common.exceptions import NormalizationError
from nse_platform.common.time_utils import ensure_utc, ist_today
from nse_platform.common.types import DataOrigin, PriceBasis
from nse_platform.data_ingestion.base_client import McpEnvelope
from nse_platform.data_processing.schemas import (
    CorporateActionRecord,
    DailyStockRecord,
    MarketBreadthRecord,
    MarketIndexRecord,
    MarketMoverRecord,
    MarketSnapshotRecord,
    Security52WRecord,
)

_INDIAN_NUM_RE = re.compile(r"^\s*([+-]?[\d,]+(?:\.\d+)?)\s*([A-Za-z]+)?\s*$")
_MULTIPLIERS: dict[str, Decimal] = {
    "K": Decimal("1000"),
    "L": Decimal("100000"),
    "CR": Decimal("10000000"),
}


def parse_decimal(value: Any) -> Decimal | None:
    """Safely convert numeric or string values to ``Decimal`` without float drift."""
    if value is None or value == "":
        return None
    try:
        cleaned = str(value).replace(",", "").strip()
        if not cleaned:
            return None
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


def parse_int(value: Any) -> int | None:
    """Safely convert an integer or whole-number string to ``int``."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value).replace(",", "").strip())
        if dec != dec.to_integral_value():
            return None
        return int(dec)
    except (InvalidOperation, ValueError):
        return None


def parse_indian_quantity(value: Any) -> int | None:
    """Parse NSE Live formatted quantities like ``'391.43 L'`` or ``'33.85 K'`` to whole shares."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return parse_int(value)
    match = _INDIAN_NUM_RE.match(str(value))
    if not match:
        return None
    num = parse_decimal(match.group(1))
    if num is None:
        return None
    unit = (match.group(2) or "").upper()
    if not unit:
        return int(num.to_integral_value())
    mult = _MULTIPLIERS.get(unit)
    if mult is None:
        return None
    return int((num * mult).to_integral_value())


def parse_crore_string(value: Any) -> Decimal | None:
    """Parse turnover strings like ``'1,553.83 Cr'`` into a ``Decimal`` in ₹ Crores."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float, Decimal)):
        return parse_decimal(value)
    match = _INDIAN_NUM_RE.match(str(value))
    if not match:
        return None
    num = parse_decimal(match.group(1))
    unit = (match.group(2) or "").upper()
    if num is None:
        return None
    if unit in ("", "CR"):
        return num
    if unit == "L":
        return num / Decimal("100")
    return None


def parse_iso_date(value: Any) -> date:
    """Parse a strict ``YYYY-MM-DD`` date string."""
    if not isinstance(value, str) or not value.strip():
        raise NormalizationError(f"Expected ISO date string, got {value!r}")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise NormalizationError(f"Invalid ISO date {value!r}") from exc


def parse_nse_timestamp_to_utc(value: Any) -> datetime:
    """Parse UTC ISO-8601, naive IST ``YYYY-MM-DD HH:MM:SS``, or ``DD-Mon-YYYY HH:MM:SS`` to UTC."""
    if not isinstance(value, str) or not value.strip():
        raise NormalizationError(f"Expected timestamp string, got {value!r}")
    text = value.strip()

    # ISO-8601 with Z or offset (e.g., 2026-12-09T05:53:26.771671676Z)
    if "T" in text:
        normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
        # Python 3.11 handles up to 6 fractional digits; truncate nanoseconds cleanly
        frac_match = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d+)([+-]\d{2}:\d{2})$", normalized)
        if frac_match:
            normalized = f"{frac_match.group(1)}.{frac_match.group(2)[:6]}{frac_match.group(3)}"
        return ensure_utc(datetime.fromisoformat(normalized))

    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M"):
        try:
            dt = datetime.strptime(text, fmt)
            return ensure_utc(dt, assume_ist_if_naive=True)
        except ValueError:
            continue

    raise NormalizationError(f"Unrecognized NSE timestamp format: {value!r}")


def canonical_index_code(name: str) -> str:
    """Normalize index names across Bhavcopy ('Nifty 50') and Live ('NIFTY 50')."""
    return " ".join(name.strip().upper().split())


def normalize_stock_history(envelope: McpEnvelope) -> list[DailyStockRecord]:
    """Normalize ``get_stock_history`` envelope into canonical daily stock records.

    Explicitly ignores unpopulated Bhavcopy zero placeholders (``ch52WeekHigh``,
    ``ch52WeekLow``, ``deliveryQty``).
    """
    rows = envelope.payload.get("data")
    if not isinstance(rows, list):
        raise NormalizationError("Bhavcopy stock history payload missing 'data' list.")

    records: list[DailyStockRecord] = []
    for row in rows:
        if not isinstance(row, dict):
            raise NormalizationError(f"Expected dict row in stock history, got {type(row).__name__}")
        symbol = str(row.get("symbol", "")).strip().upper()
        series = str(row.get("series", "EQ")).strip().upper() or "EQ"
        trade_date = parse_iso_date(row.get("date"))
        records.append(
            DailyStockRecord(
                symbol=symbol,
                series=series,
                trade_date=trade_date,
                open_price=parse_decimal(row.get("open")),
                high_price=parse_decimal(row.get("high")),
                low_price=parse_decimal(row.get("low")),
                close_price=parse_decimal(row.get("close")),
                prev_close=parse_decimal(row.get("prevClose")),
                ltp=parse_decimal(row.get("ltp")),
                volume=parse_int(row.get("volume")),
                turnover_inr=parse_decimal(row.get("totalTradedValue")),
                source_as_of_utc=envelope.fetched_at_utc,
                price_basis=PriceBasis.RAW,
                raw_payload=dict(row),
            )
        )
    return records


def normalize_index_snapshot(envelope: McpEnvelope) -> list[MarketIndexRecord]:
    """Normalize ``get_index_snapshot`` envelope into canonical market index records."""
    rows = envelope.payload.get("indices")
    if not isinstance(rows, list):
        raise NormalizationError("Index snapshot payload missing 'indices' list.")

    fallback_date = envelope.payload.get("date")
    records: list[MarketIndexRecord] = []
    for row in rows:
        if not isinstance(row, dict):
            raise NormalizationError("Expected dict entry in index snapshot.")
        raw_name = str(row.get("indexName", "")).strip()
        trade_date = parse_iso_date(row.get("date") or fallback_date)
        records.append(
            MarketIndexRecord(
                index_code=canonical_index_code(raw_name),
                index_name=raw_name,
                trade_date=trade_date,
                open_price=parse_decimal(row.get("open")),
                high_price=parse_decimal(row.get("high")),
                low_price=parse_decimal(row.get("low")),
                close_price=parse_decimal(row.get("close")),
                points_change=parse_decimal(row.get("pointsChange")),
                pct_change=parse_decimal(row.get("pctChange")),
                volume=parse_int(row.get("volume")),
                turnover_cr=parse_decimal(row.get("turnoverCr")),
                pe_ratio=parse_decimal(row.get("pe")),
                pb_ratio=parse_decimal(row.get("pb")),
                div_yield=parse_decimal(row.get("divYield")),
                source_as_of_utc=envelope.fetched_at_utc,
                raw_payload=dict(row),
            )
        )
    return records


def normalize_market_breadth(envelope: McpEnvelope) -> MarketBreadthRecord:
    """Normalize ``get_market_breadth`` envelope into a canonical breadth record."""
    p = envelope.payload
    return MarketBreadthRecord(
        trade_date=parse_iso_date(p.get("date")),
        market_segment="ALL_NSE",
        data_origin=DataOrigin.SOURCE,
        total_stocks=parse_int(p.get("total_stocks")),
        advances=parse_int(p.get("advances")),
        declines=parse_int(p.get("declines")),
        unchanged=parse_int(p.get("unchanged")),
        ad_ratio=parse_decimal(p.get("ad_ratio")),
        total_volume=parse_int(p.get("total_volume")),
        source_as_of_utc=envelope.fetched_at_utc,
        raw_payload=dict(p),
    )


def normalize_bhavcopy_movers(envelope: McpEnvelope) -> list[MarketMoverRecord]:
    """Normalize ``get_top_movers`` (Bhavcopy EOD) into canonical mover records."""
    p = envelope.payload
    trade_date = parse_iso_date(p.get("date"))
    raw_dir = str(p.get("direction", "")).lower()
    direction = "GAINER" if "gain" in raw_dir else "LOSER"
    stocks = p.get("stocks")
    if not isinstance(stocks, list):
        raise NormalizationError("Bhavcopy top movers payload missing 'stocks' list.")

    records: list[MarketMoverRecord] = []
    for idx, row in enumerate(stocks, start=1):
        records.append(
            MarketMoverRecord(
                trade_date=trade_date,
                index_scope="ALL_NSE",
                direction=direction,
                rank=idx,
                symbol=str(row.get("symbol", "")).strip().upper(),
                series=None,  # Explicitly absent in Bhavcopy get_top_movers
                ltp=parse_decimal(row.get("close")),
                prev_close=parse_decimal(row.get("prev_close")),
                pct_change=parse_decimal(row.get("pct_change")),
                volume=parse_int(row.get("volume")),
                turnover_cr=None,
                source_as_of_utc=envelope.fetched_at_utc,
                raw_payload=dict(row),
            )
        )
    return records


def normalize_live_movers(envelope: McpEnvelope) -> list[MarketMoverRecord]:
    """Normalize ``nse_get_market_movers`` (Live CM) including Indian unit string parsing."""
    p = envelope.payload
    segment = str(p.get("segment") or "ALL_NSE").strip().upper()
    records: list[MarketMoverRecord] = []

    for key, direction, ts_key in (
        ("gainers", "GAINER", "gainersUpdatedAt"),
        ("losers", "LOSER", "losersUpdatedAt"),
    ):
        updated_utc = (
            parse_nse_timestamp_to_utc(p[ts_key]) if p.get(ts_key) else envelope.fetched_at_utc
        )
        trade_date = ist_today(updated_utc)
        items = p.get(key) or []
        for idx, row in enumerate(items, start=1):
            records.append(
                MarketMoverRecord(
                    trade_date=trade_date,
                    index_scope=segment,
                    direction=direction,
                    rank=idx,
                    symbol=str(row.get("symbol", "")).strip().upper(),
                    series=str(row.get("series", "EQ")).strip().upper() or "EQ",
                    ltp=parse_decimal(row.get("ltp")),
                    prev_close=parse_decimal(row.get("prev_price")),
                    pct_change=parse_decimal(row.get("perChange")),
                    volume=parse_indian_quantity(row.get("trade_quantity")),
                    turnover_cr=parse_crore_string(row.get("turnover")),
                    source_as_of_utc=updated_utc,
                    raw_payload=dict(row),
                )
            )
    return records


def normalize_corporate_actions(envelope: McpEnvelope) -> list[CorporateActionRecord]:
    """Normalize ``get_corporate_actions`` into canonical corporate action events."""
    p = envelope.payload
    if p.get("error"):
        raise NormalizationError(f"Corporate actions lookup returned error: {p['error']}")
    symbol = str(p.get("symbol", "")).strip().upper()
    actions = p.get("actions")
    if not isinstance(actions, list):
        raise NormalizationError("Corporate actions payload missing 'actions' list.")

    return [
        CorporateActionRecord(
            symbol=symbol,
            series="EQ",
            ex_date=parse_iso_date(row.get("exDate")),
            action_type=str(row.get("actionType", "OTHER")).strip().upper(),
            purpose=str(row.get("purpose", "")).strip(),
            adjustment_factor=parse_decimal(row.get("adjustmentFactor")),
            source_as_of_utc=envelope.fetched_at_utc,
            raw_payload=dict(row),
        )
        for row in actions
    ]


def normalize_52w_observation(
    envelope: McpEnvelope,
    *,
    observation_date: date | None = None,
) -> Security52WRecord:
    """Normalize ``get_52_week_high_low`` into a canonical 52-week observation."""
    p = envelope.payload
    obs_date = observation_date or ist_today(envelope.fetched_at_utc)
    return Security52WRecord(
        symbol=str(p.get("symbol", "")).strip().upper(),
        series="EQ",
        observation_date=obs_date,
        last_close=parse_decimal(p.get("last_close")),
        high_52w=parse_decimal(p.get("52w_high")),
        high_52w_date=parse_iso_date(p["52w_high_date"]) if p.get("52w_high_date") else None,
        low_52w=parse_decimal(p.get("52w_low")),
        low_52w_date=parse_iso_date(p["52w_low_date"]) if p.get("52w_low_date") else None,
        position_in_range_pct=parse_decimal(p.get("position_in_range_pct")),
        from_52w_high_pct=parse_decimal(p.get("from_52w_high_pct")),
        from_52w_low_pct=parse_decimal(p.get("from_52w_low_pct")),
        source_as_of_utc=envelope.fetched_at_utc,
        raw_payload=dict(p),
    )


def normalize_live_stock_quote(envelope: McpEnvelope) -> MarketSnapshotRecord:
    """Normalize ``cm_get_stock_quote`` into a delayed market snapshot record."""
    p = envelope.payload
    stock = p.get("stock")
    if not isinstance(stock, dict):
        raise NormalizationError("Live stock quote payload missing 'stock' object.")

    ts_raw = stock.get("latestTimestamp") or p.get("updatedAt")
    snapshot_at_utc = parse_nse_timestamp_to_utc(ts_raw) if ts_raw else envelope.fetched_at_utc

    return MarketSnapshotRecord(
        symbol=str(stock.get("symbol", "")).strip().upper(),
        series=str(stock.get("series", "EQ")).strip().upper() or "EQ",
        snapshot_at_utc=snapshot_at_utc,
        ltp=parse_decimal(stock.get("lastTradedPrice")),
        open_price=parse_decimal(stock.get("openPrice")),
        high_price=parse_decimal(stock.get("highPrice")),
        low_price=parse_decimal(stock.get("lowPrice")),
        prev_close=parse_decimal(stock.get("preClosePrice")),
        change=parse_decimal(stock.get("change")),
        pct_change=parse_decimal(stock.get("perChange")),
        volume=parse_int(stock.get("volume")),
        turnover_cr=parse_decimal(stock.get("value")),
        high_52w=parse_decimal(stock.get("fiftyTwoWeekHigh")),
        low_52w=parse_decimal(stock.get("fiftyTwoWeekLow")),
        is_delayed=True,
        raw_payload=dict(p),
    )
