"""Postgres connection helper. Reads DATABASE_URL from env / Streamlit secrets."""
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# Load .env from the project root regardless of where this script is invoked from
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

def get_engine():
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            import streamlit as st
            url = st.secrets["DATABASE_URL"]
        except Exception:
            raise RuntimeError("DATABASE_URL not set in env or Streamlit secrets")
    return create_engine(url, pool_pre_ping=True)

def init_schema():
    engine = get_engine()
    with open(os.path.join(os.path.dirname(__file__), "schema.sql")) as f:
        ddl = f.read()
    with engine.begin() as conn:
        for statement in ddl.split(";"):
            statement = statement.strip()
            if statement:
                conn.execute(text(statement))
    print("Schema initialized.")

if __name__ == "__main__":
    init_schema()
