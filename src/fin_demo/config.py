from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "demo"
POLICIES_DIR = PROJECT_ROOT / "data" / "policies"
DB_PATH = DATA_DIR / "finance_demo.sqlite3"
AB_RUNS_DIR = PROJECT_ROOT / "ab" / "runs"
