# NSE Data Sources Contract (Verified — Phase 2)

> **Verification Date:** 2026-12-09 (IST)  
> **Endpoints:**
> - **NSE Bhavcopy MCP:** `https://mcp.nseindia.in/bhavcopy/cm/mcp`
> - **NSE Live CM Market MCP:** `https://mcp.nseindia.in/cmmkt/mcp`

## 1. Confirmed Coverage & Freshness

| Source | Coverage | Refresh / Latency | Key Constraints |
| :--- | :--- | :--- | :--- |
| **NSE Bhavcopy** | Verified 5-year rolling window (`2021-12-09` to `2026-12-08`, 1,233 trading dates, 7,132 symbols, 3,439,060 records). | End-of-day (official NSE Bhavcopy files). | Raw **unadjusted** prices (no split/bonus adjustment). No full-market single-call daily dump; stock history is symbol-scoped (max 3 months/call) and bulk quotes cap at 50 symbols/call. |
| **NSE Live CM** | 7,440 total instruments (`EQUITY`: 3,165, `SME`: 569, `CALL_AUCTION`: 733, `BONDS`: 3,706) + ~140 indices. | Polled/delayed cache: quotes & indices refresh every **1 minute**; gainers/losers refresh every **5 minutes** (Redis TTL 15 min). Stale outside `09:15–15:30 IST` Mon–Fri. | **Not tick-by-tick real-time.** Always surface `updatedAt` / `nseTimestamp` and mark snapshots `is_delayed = TRUE`. |

## 2. Verified Tools & Parameters

### NSE Bhavcopy MCP
- `get_cache_status()`: Cache date bounds (`cache_from`, `cache_to`), `total_symbols`, `total_dates`, `total_records`.
- `get_stock_history(symbol, months, endDate)`: Daily OHLCV up to 3 months per call; returns `next_end_date` for backward pagination.
- `get_bulk_quote(symbols)`: Latest EOD OHLCV snapshot for up to 50 symbols per call.
- `get_52_week_high_low(symbol)`: 52-week high/low, dates, range position, and % distance from extremes (unadjusted).
- `get_market_breadth(date)`: `total_stocks`, `advances`, `declines`, `unchanged`, `ad_ratio`, `total_volume` (falls back to nearest prior trading day on holidays).
- `get_top_movers(date, direction, n)`: Top `n` (max 50) `'gain'` or `'loss'` stocks with `close`, `high`, `low`, `prev_close`, `pct_change`, `volume`.
- `get_index_snapshot(date, filter)`: EOD snapshot of all ~153 indices (or filtered substring) including `open`, `high`, `low`, `close`, `pointsChange`, `pctChange`, `volume`, `turnoverCr`, `pe`, `pb`, `divYield`.
- `get_index_history(indexName, months, endDate)`: Daily index OHLC + valuation ratios up to 12 months/call with `next_end_date`.
- `get_corporate_actions(symbol, fromDate, toDate)`: Splits, bonuses, dividends with `exDate`, `actionType`, `purpose`, and `adjustmentFactor`.

### NSE Live CM Market MCP
- `cm_get_data_status()`: Crawl freshness for gainers/losers (`crawlIntervalMinutes: 5`).
- `cm_get_allstocks_status()`: Crawl freshness and segment counts (`crawlIntervalMinutes: 1`).
- `cm_get_stock_quote(symbol)`: Single-symbol delayed snapshot (`lastTradedPrice`, `openPrice`, `highPrice`, `lowPrice`, `preClosePrice`, `volume`, `value`, `fiftyTwoWeekHigh`, `fiftyTwoWeekLow`, `series`, `latestTimestamp`, `updatedAt`).
- `cm_get_index_quote(indexName)`: Exact-name index quote (`NIFTY 50`, `NIFTY BANK`, `INDIA VIX`) with `nseTimestamp`, `updatedAt`, OHLC, `yearHigh`/`yearLow`, and 1W/1M/1Y comparisons.
- `cm_get_live_indices(group, nameFilter)`: ~140 indices across 6 groups (`derivatives`, `broad`, `sectoral`, `strategy`, `thematic`, `fixed_income`).
- `nse_get_market_movers(indexName, limit)`: Top `limit` (max 50) gainers and losers for `""` (all), `"NIFTY"`, `"BANKNIFTY"`, or `"NIFTYNEXT50"`.

## 3. Verified Schema Gotchas (Critical for Phase 3 Normalization)

1. **Mixed Monetary Units:**
   - Bhavcopy `get_stock_history.data[].totalTradedValue` is in **raw Rupees** (scientific notation, e.g., `2.59815789324E10`).
   - Live CM `cm_get_stock_quote.stock.value` and Bhavcopy `get_index_snapshot.indices[].turnoverCr` are in **₹ Crores**.
2. **Unpopulated Zero Fields in Bhavcopy History:**
   - `ch52WeekHigh`, `ch52WeekLow`, and `deliveryQty` are returned as `0.0` / `0` in `get_stock_history`. Normalizers must **ignore** these placeholders and source 52-week stats exclusively from `get_52_week_high_low` or `cm_get_stock_quote`.
3. **Human-Formatted Strings in Live Market Movers:**
   - `nse_get_market_movers` returns `trade_quantity` as strings with Indian suffixes (`"391.43 L"`, `"33.85 K"`) and `turnover` as `"1,553.83 Cr"`. Also, `net_price` mirrors `perChange` rather than `ltp - prev_price`.
4. **Timestamp & Index Naming Differences:**
   - Bhavcopy uses ISO `yyyy-MM-dd` dates and title-cased index names (`"Nifty 50"`).
   - Live CM mixes UTC ISO-8601 (`updatedAt`), naive IST strings (`latestTimestamp: "2026-12-09 11:23:26"`), and `dd-Mon-yyyy HH:MM:SS` (`nseTimestamp: "09-Dec-2026 11:23:34"`) with uppercase index names (`"NIFTY 50"`).
5. **Absent Fields & New Required Table:**
   - Neither MCP returns `isin` or `company_name` (both remain nullable in `securities`), and `get_top_movers` omits `series`.
   - `get_corporate_actions` IS supported—Phase 3 should add a `corporate_actions` table to flag split/bonus distortions in unadjusted Bhavcopy history.
