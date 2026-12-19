
import os
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

project_path = Path(__file__).resolve().parents[1]

env_file = project_path / ".env"
load_dotenv(dotenv_path=env_file, override=True)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Supabase credentials are missing!")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
