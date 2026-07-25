# Driftwatch — Behavioral Anomaly Detection

AI/ML system for detecting cyber threats via behavioral anomaly detection on
synthetic access logs. Built for the Honeywell hackathon.

## Setup

1. `python -m venv venv && source venv/bin/activate`
2. `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in `DATABASE_URL` (Neon Postgres connection string)
4. `python db/connect.py` to create tables
5. `streamlit run dashboard/app.py`

## Structure

See `data_gen/schema.md` for the data schema, attack taxonomy, and behavioral assumptions.

- `data_gen/` — synthetic access log generator
- `db/` — Postgres schema + connection helper
- `models/` — baseline profiler, sequence detector (GRU autoencoder), classifier
- `explain/` — SHAP-based explainability layer
- `dashboard/` — Streamlit multi-page app (dashboard, alerts, investigation, analytics, generator)
- `eval/` — evaluation metrics and notebooks
- `report/`, `deck/` — final deliverables
