
import csv

from fairtoy.analytics.database import get_analytics_engine
from fairtoy.analytics.models import (
    metadata,
    dim_supplier,
    dim_factory,
    dim_toy,
)

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
CATALOGUE_DIR = REPO_ROOT / "data" / "warehouse" / "processed" / "catalogue"


def read_csv(filename: str) -> list[dict]:
    file_path = CATALOGUE_DIR / filename

    with file_path.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def upsert_rows(connection, table, records, primary_key):
    for record in records:
        existing = connection.execute(
            table.select().where(
                table.c[primary_key] == record[primary_key]
            )
        ).first()

        if existing:
            connection.execute(
                table.update()
                .where(table.c[primary_key] == record[primary_key])
                .values(**record)
            )
        else:
            connection.execute(table.insert().values(**record))


def load_dimensions():
    engine = get_analytics_engine()

    try:
        metadata.create_all(engine)

        suppliers = read_csv("supplier.csv")
        factories = read_csv("factory.csv")
        toys = read_csv("toy.csv")

        with engine.begin() as connection:
            upsert_rows(connection, dim_supplier, suppliers, "supplier_id")
            upsert_rows(connection, dim_factory, factories, "factory_id")
            upsert_rows(connection, dim_toy, toys, "toy_id")

        print(f"Suppliers loaded: {len(suppliers)}")
        print(f"Factories loaded: {len(factories)}")
        print(f"Toys loaded: {len(toys)}")

    finally:
        engine.dispose()


if __name__ == "__main__":
    load_dimensions()
