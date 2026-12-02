
import csv
from datetime import date
from pathlib import Path


def process_inspections(
    source_files: list[Path],
    factories_file: Path,
    output_file: Path,
) -> int:
    """Combine, validate and clean inspection CSV files."""

    with factories_file.open(encoding="utf-8-sig", newline="") as file:
        factory_ids = {
            row["factory_id"]
            for row in csv.DictReader(file)
        }

    required = {
        "inspection_id",
        "factory_id",
        "inspection_date",
        "inspector_id",
        "result",
        "notes",
    }

    seen_ids = set()
    cleaned = []

    for source_file in source_files:
        with source_file.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)

            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError(f"Invalid inspection CSV columns: {source_file}")

            for original_row in reader:
                row = {
                    key: (value or "").strip()
                    for key, value in original_row.items()
                }

                if any(not row[key] for key in required - {"notes"}):
                    raise ValueError(
                        f"Missing required inspection field in {source_file}"
                    )

                inspection_id = row["inspection_id"]

                if inspection_id in seen_ids:
                    raise ValueError(
                        f"Duplicate inspection ID: {inspection_id}"
                    )

                if row["factory_id"] not in factory_ids:
                    raise ValueError(
                        f"Unknown factory ID: {row['factory_id']}"
                    )

                date.fromisoformat(row["inspection_date"])
                row["result"] = row["result"].lower()

                seen_ids.add(inspection_id)
                cleaned.append(row)

    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open("w", encoding="utf-8", newline="") as file:
        fieldnames = [
            "inspection_id",
            "factory_id",
            "inspection_date",
            "inspector_id",
            "result",
            "notes",
        ]
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(cleaned)

    return len(cleaned)
