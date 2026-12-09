"""Educational, non-actionable descriptive market research analytics.

All functions operate on Pandas DataFrames of historical NSE observations.
They compute purely descriptive statistics (returns, drawdown, volatility,
volume ratios, and breadth summaries) and never generate trading signals or
investment recommendations.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

TRADING_DAYS_PER_YEAR = 252


@dataclass(frozen=True, slots=True)
class StockDescriptiveSummary:
    """Descriptive historical summary for one NSE security over a selected window."""

    symbol: str
    trading_days: int
    start_date: str
    end_date: str
    first_close: float
    last_close: float
    raw_return_pct: float
    period_high: float
    period_low: float
    max_drawdown_pct: float
    annualized_volatility_pct: float | None
    avg_daily_volume: float
    has_potential_ca_discontinuity: bool


def compute_descriptive_stats(df: pd.DataFrame) -> StockDescriptiveSummary | None:
    """Compute descriptive price, drawdown, volatility, and volume statistics.

    Expects columns: ``symbol``, ``trade_date``, ``close_price``, ``high_price``,
    ``low_price``, ``volume``. Returns ``None`` if ``df`` is empty.
    """
    if df.empty:
        return None

    ordered = df.sort_values("trade_date").reset_index(drop=True)
    closes = ordered["close_price"].astype(float)
    highs = ordered["high_price"].astype(float) if "high_price" in ordered else closes
    lows = ordered["low_price"].astype(float) if "low_price" in ordered else closes
    volumes = ordered["volume"].astype(float)

    first_close = float(closes.iloc[0])
    last_close = float(closes.iloc[-1])
    raw_return_pct = ((last_close - first_close) / first_close * 100.0) if first_close > 0 else 0.0

    running_peak = closes.cummax()
    drawdowns = (closes - running_peak) / running_peak * 100.0
    max_drawdown_pct = float(drawdowns.min())

    daily_returns = closes.pct_change().dropna()
    ann_vol: float | None = None
    if len(daily_returns) >= 2:
        ann_vol = float(daily_returns.std(ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0)

    has_ca_jump = bool((daily_returns.abs() > 0.20).any()) if not daily_returns.empty else False

    return StockDescriptiveSummary(
        symbol=str(ordered["symbol"].iloc[0]),
        trading_days=len(ordered),
        start_date=str(ordered["trade_date"].iloc[0]),
        end_date=str(ordered["trade_date"].iloc[-1]),
        first_close=round(first_close, 4),
        last_close=round(last_close, 4),
        raw_return_pct=round(raw_return_pct, 2),
        period_high=round(float(highs.max()), 4),
        period_low=round(float(lows.min()), 4),
        max_drawdown_pct=round(max_drawdown_pct, 2),
        annualized_volatility_pct=round(ann_vol, 2) if ann_vol is not None else None,
        avg_daily_volume=round(float(volumes.mean()), 2),
        has_potential_ca_discontinuity=has_ca_jump,
    )


def compute_rolling_volatility(df: pd.DataFrame, *, window: int = 20) -> pd.DataFrame:
    """Compute daily % returns and rolling annualized volatility (%) over ``window`` days."""
    if df.empty or window < 2:
        return pd.DataFrame(columns=["trade_date", "daily_return_pct", "rolling_ann_vol_pct"])

    ordered = df.sort_values("trade_date").copy()
    closes = ordered["close_price"].astype(float)
    ordered["daily_return_pct"] = closes.pct_change() * 100.0
    ordered["rolling_ann_vol_pct"] = (
        closes.pct_change().rolling(window=window).std(ddof=1)
        * math.sqrt(TRADING_DAYS_PER_YEAR)
        * 100.0
    )
    return ordered[["trade_date", "close_price", "daily_return_pct", "rolling_ann_vol_pct"]]


def detect_volume_anomalies(
    df: pd.DataFrame,
    *,
    window: int = 20,
    threshold_multiple: float = 2.0,
) -> pd.DataFrame:
    """Identify days where traded volume exceeds ``threshold_multiple`` x trailing average."""
    if df.empty or window < 2:
        return pd.DataFrame(
            columns=["trade_date", "volume", "trailing_avg_volume", "volume_multiple"]
        )

    ordered = df.sort_values("trade_date").copy()
    vols = ordered["volume"].astype(float)
    # Shift by 1 so the current day's spike does not inflate its own baseline average
    ordered["trailing_avg_volume"] = vols.shift(1).rolling(window=window, min_periods=min(5, window)).mean()
    ordered["volume_multiple"] = vols / ordered["trailing_avg_volume"]
    spikes = ordered[ordered["volume_multiple"] >= threshold_multiple].copy()
    return spikes[["trade_date", "close_price", "volume", "trailing_avg_volume", "volume_multiple"]]


def compute_breadth_summary(breadth_df: pd.DataFrame) -> dict[str, float | int]:
    """Summarize historical market breadth regimes (purely descriptive)."""
    if breadth_df.empty:
        return {
            "sessions": 0,
            "mean_ad_ratio": 0.0,
            "median_ad_ratio": 0.0,
            "broad_advance_days": 0,
            "broad_decline_days": 0,
        }
    ratios = breadth_df["ad_ratio"].dropna().astype(float)
    return {
        "sessions": len(breadth_df),
        "mean_ad_ratio": round(float(ratios.mean()), 3) if not ratios.empty else 0.0,
        "median_ad_ratio": round(float(ratios.median()), 3) if not ratios.empty else 0.0,
        "broad_advance_days": int((ratios > 1.5).sum()),
        "broad_decline_days": int((ratios < 0.7).sum()),
    }
