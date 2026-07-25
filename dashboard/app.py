import streamlit as st

st.set_page_config(page_title="Driftwatch", page_icon=":shield:", layout="wide")

st.title("Driftwatch — Behavioral Anomaly Detection")
st.caption("Honeywell Hackathon — placeholder deploy, pipeline pending")

st.info(
    "This is a placeholder deploy proving the Streamlit Cloud + Neon Postgres "
    "pipeline is wired up correctly. Pages will be filled in as the build progresses: "
    "Dashboard, Alerts, Investigation, Analytics, Generator."
)

import os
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
