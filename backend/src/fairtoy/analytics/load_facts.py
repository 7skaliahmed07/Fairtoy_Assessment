
import csv
from datetime import date
from pathlib import Path

from sqlalchemy.dialects.sqlite import insert

from fairtoy.analytics.database import get_analytics_engine
from fairtoy.analytics.models import (
    fact_factory_labour,
    fact_inspection,
    metadata,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
PROCESSED_DIR = REPO_ROOT / "data" / "warehouse" / "processed"


def read_csv(filename: str) -> list[dict]:
    file_path = PROCESSED_DIR / filename

    with file_path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def load_factory_facts():
    engine = get_analytics_engine()

    try:
        metadata.create_all(engine)

        labour_records = read_csv("labour.csv")
        inspection_records = read_csv("inspections.csv")

        for row in labour_records:
            row.pop("address", None)
            row["last_refreshed"] = date.fromisoformat(row["last_refreshed"])

        for row in inspection_records:
            row["inspection_date"] = date.fromisoformat(row["inspection_date"])

        with engine.begin() as connection:
            if labour_records:
                statement = insert(fact_factory_labour).values(labour_records)
                statement = statement.on_conflict_do_update(
                    index_elements=["factory_id", "last_refreshed"],
                    set_={
                        "prevalence_per_1000": statement.excluded.prevalence_per_1000,
                        "data_source": statement.excluded.data_source,
                    },
                )
                connection.execute(statement)

            if inspection_records:
                statement = insert(fact_inspection).values(inspection_records)
                statement = statement.on_conflict_do_update(
                    index_elements=["inspection_id"],
                    set_={
                        "factory_id": statement.excluded.factory_id,
                        "inspection_date": statement.excluded.inspection_date,
                        "inspector_id": statement.excluded.inspector_id,
                        "result": statement.excluded.result,
                        "notes": statement.excluded.notes,
                    },
                )
                connection.execute(statement)

        print(f"Factory labour records processed: {len(labour_records)}")
        print(f"Inspection records processed: {len(inspection_records)}")

    finally:
        engine.dispose()


if __name__ == "__main__":
    load_factory_facts()
