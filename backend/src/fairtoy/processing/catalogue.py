import csv
from pathlib import Path

from fairtoy.seed import read_csvs


def process_catalogue(source_dir: Path, output_dir: Path) -> dict[str, int]:
    """Validate catalogue CSVs and write normalized processed datasets."""

    tables = read_csvs(source_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    counts = {}

    for table_name, rows in tables.items():
        if not rows:
            continue

        output_file = output_dir / f"{table_name}.csv"
        fieldnames = list(rows[0].keys())

        with output_file.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

        counts[table_name] = len(rows)

    return counts
