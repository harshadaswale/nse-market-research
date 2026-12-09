# NSE Market Data Research Platform

An educational Python platform for collecting, validating, storing, and exploring National Stock Exchange of India (NSE) market data using PostgreSQL, SQLAlchemy 2.0, Alembic, Pandas, and Streamlit.

> **Educational Scope Only:** This platform is strictly for market-data engineering and historical descriptive research. It does **not** generate trading signals, personalized investment recommendations, or trade execution instructions. Delayed/EOD snapshots are explicitly labeled and never presented as live feeds.

## Completed Phases (1–6)

- **Phase 1 — Foundation:** Modular `src/` layout, typed `Settings`, structured JSON/console logging with secret scrubbing, exception hierarchy, IST/UTC utilities, and Alembic setup.
- **Phase 2 — NSE Source Integration:** Verified live **NSE Bhavcopy** & **NSE Live** contracts (`docs/data_sources_contract.md`), `HttpMcpClient` with bounded retries, pagination/chunking clients, and captured offline fixtures.
- **Phase 3 — Data Processing & Storage:** Deterministic normalizers (handling Indian unit strings & mixed units), three-severity validation engine (`CRITICAL` quarantine, `WARNING` flags, `INFO` telemetry), 12 SQLAlchemy 2.0 tables, initial Alembic migration, and PostgreSQL Core idempotent upserts.
- **Phase 4 — Streamlit Dashboard:** Read-only multi-page app with 7 core views + freshness banners and CSV export.
- **Phase 5 — Testing & Reliability:** Offline unit/dashboard suites, PostgreSQL rollback/idempotency integration tests, `scripts/check_integrity.py`, and GitHub Actions CI + Mon–Fri EOD cron workflow.
- **Phase 6 — Educational Research & Analytics:** Descriptive stats, drawdown, rolling annualized volatility, volume-spike observations, and Page 8 Research Analytics.

## 5-Minute Free Deployment (Get Your Live Public URL)

1. **GitHub:** Create a new repository on GitHub and upload all files from this archive (do **not** commit `.env`).
2. **PostgreSQL (Neon or Supabase):** Create a free PostgreSQL database and copy its connection string as `postgresql+psycopg://USER:PASS@HOST:5432/DBNAME?sslmode=require`.
3. **Automated Daily Data (GitHub Actions):** In your GitHub repo, go to **Settings -> Secrets and variables -> Actions**, add `DATABASE_URL`, and manually trigger **Daily NSE EOD Ingestion** once from the **Actions** tab to run Alembic migrations and seed your database.
4. **Live Public Dashboard (Streamlit Community Cloud):** Visit `https://share.streamlit.io`, select your GitHub repo, set **Main file path** to `src/nse_platform/dashboard/app.py`, paste `DATABASE_URL = "postgresql+psycopg://..."` under **Advanced settings -> Secrets**, and click **Deploy**.
