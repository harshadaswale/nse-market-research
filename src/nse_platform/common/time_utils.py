"""Timezone-safe utilities for converting between IST (Asia/Kolkata) and UTC."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(tz=UTC)


def ist_today(reference_utc: datetime | None = None) -> date:
    """Return the current calendar date in IST (Asia/Kolkata)."""
    ref = reference_utc if reference_utc is not None else utc_now()
    return ensure_utc(ref).astimezone(IST).date()


def ensure_utc(dt: datetime, *, assume_ist_if_naive: bool = False) -> datetime:
    """Convert a datetime to timezone-aware UTC.

    Args:
        dt: Input datetime object.
        assume_ist_if_naive: When True, interprets naive datetimes as IST before
            converting to UTC. When False, raises ValueError for naive datetimes.

    Raises:
        ValueError: If ``dt`` is naive and ``assume_ist_if_naive`` is False.
    """
    if dt.tzinfo is None:
        if not assume_ist_if_naive:
            raise ValueError(
                "Naive datetime is not allowed without explicit assume_ist_if_naive=True."
            )
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(UTC)


def to_ist(dt: datetime) -> datetime:
    """Convert a timezone-aware datetime to IST for presentation."""
    return ensure_utc(dt, assume_ist_if_naive=False).astimezone(IST)
