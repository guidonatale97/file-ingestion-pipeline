"""Configurazione letta da variabili d'ambiente (con default pronti all'uso)."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# SQLite di default; per PostgreSQL: postgresql+psycopg2://utente:password@host:5432/db
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///data/ingestion.db")
INPUT_DIR = Path(os.getenv("INPUT_DIR", "data/input"))
ERROR_DIR = Path(os.getenv("ERROR_DIR", "data/errori"))
REPORT_PATH = Path(os.getenv("REPORT_PATH", "output/report_ingestion.md"))
FILE_PATTERN = "ordini_*.csv"
