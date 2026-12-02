from pathlib import Path

from sqlalchemy import create_engine, text

from fairtoy.ingestion.storage import save_raw_json


SOURCE_TABLES = (
    "finishers",
    "suppliers",
    "factories",
    "parts",
    "toys",
    "bill_of_materials",
    "supplier_flags",
)


def extract_postgres_tables(
    database_url: str,
    raw_dir: Path,
    tables: tuple[str, ...] = SOURCE_TABLES,
) -> list[Path]:
    """Extract selected PostgreSQL tables into raw JSON files."""

    if any(table not in SOURCE_TABLES for table in tables):
        raise ValueError("Unknown source table")

    engine = create_engine(database_url)
    saved_files = []

    try:
        with engine.connect() as connection:
            for table in tables:
                result = connection.execute(
                    text(f'SELECT * FROM "{table}"')
                )

                records = [dict(row) for row in result.mappings()]

                saved_path = save_raw_json(
                    data={
                        "table": table,
                        "records": records,
                    },
                    source="postgresql",
                    raw_dir=raw_dir,
                )

                saved_files.append(saved_path)
    finally:
        engine.dispose()

    return saved_files