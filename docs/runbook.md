# Operations & Free-Tier Deployment Runbook

## Local Setup
1. Create virtualenv: `python3.11 -m venv .venv && source .venv/bin/activate`
2. Install package and dev tools: `pip install -e ".[dev]"`
3. Copy `.env.example` to `.env` and set `DATABASE_URL`.
4. Verify PostgreSQL connectivity: `python scripts/init_db.py --check-only`
5. Run test suite: `pytest`

## Free-Tier Deployment (GitHub + Neon/Supabase + Streamlit Community Cloud)
1. Push this repository to a GitHub repository (never commit `.env`).
2. Create a free PostgreSQL database on **Neon** (`neon.tech`) or **Supabase** (`supabase.com`) and copy the PostgreSQL connection string (`postgresql+psycopg://...`).
3. Run Alembic migrations against the hosted database (`alembic upgrade head`, starting in Phase 3).
4. Deploy `src/nse_platform/dashboard/app.py` on **Streamlit Community Cloud** (`share.streamlit.io`) and add `DATABASE_URL` in Streamlit Secrets (starting in Phase 4).
5. Add `DATABASE_URL` to GitHub Actions Secrets to enable scheduled post-market ingestion (starting in Phase 3/5).
