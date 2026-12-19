import os
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client

project_path = Path(__file__).resolve().parents[1]
load_dotenv(project_path / ".env", override=True)

try:
    SUPABASE_URL = st.secrets["SUPABASE_URL"]
except Exception:
    SUPABASE_URL = os.getenv("SUPABASE_URL")

try:
    SUPABASE_KEY = st.secrets["SUPABASE_KEY"]
except Exception:
    SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError(
        "Supabase credentials are missing. Configure them in Streamlit Secrets."
    )

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
