from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
WAREHOUSE_DIR = PROJECT_ROOT / "warehouse"

SOURCE_DB = RAW_DIR / "b2b_source.sqlite"
WEBLOG_FILE = RAW_DIR / "webserver.log"
LEADS_FILE = RAW_DIR / "marketing_leads.csv"
WAREHOUSE_DB = WAREHOUSE_DIR / "b2b_mart.duckdb"

