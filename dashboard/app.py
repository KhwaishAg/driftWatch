import os
import sys

# Streamlit only puts this file's own directory (dashboard/) on sys.path, not the repo
# root, so the top-level `db` package can't be found without this. Same fix applied in
# data_gen/generator.py.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st

st.set_page_config(page_title="Driftwatch", page_icon=":shield:", layout="wide")

st.title("Driftwatch — Behavioral Anomaly Detection")
st.caption("Honeywell Hackathon — placeholder deploy, pipeline pending")

st.info(
    "This is a placeholder deploy proving the Streamlit Cloud + Neon Postgres "
    "pipeline is wired up correctly. Pages will be filled in as the build progresses: "
    "Dashboard, Alerts, Investigation, Analytics, Generator."
)

db_status = "not configured"
try:
    from db.connect import get_engine
    from sqlalchemy import text
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    db_status = "connected"
except Exception as e:
    db_status = f"error: {e}"

st.write(f"**Database status:** {db_status}")
