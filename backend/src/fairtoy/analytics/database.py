from pathlib import Path

from sqlalchemy import create_engine

REPO_ROOT = Path(__file__).resolve().parents[4]
WAREHOUSE_DIR = REPO_ROOT / "data" / "warehouse"
DATABASE_FILE = WAREHOUSE_DIR / "analytics.db"


def get_analytics_engine():
    WAREHOUSE_DIR.mkdir(parents=True, exist_ok=True)

    return create_engine(
        f"sqlite:///{DATABASE_FILE}",
        future=True,
    )