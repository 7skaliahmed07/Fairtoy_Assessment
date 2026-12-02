import csv
import json
from pathlib import Path


def normalize_address(address: str) -> str:
    return " ".join(address.lower().split())


def process_labour_data(raw_dir: Path, factories_file: Path, output_file: Path) -> int:
    """Extract successful factory labour records from raw API responses."""

    with factories_file.open(encoding="utf-8-sig", newline="") as file:
        factories = list(csv.DictReader(file))

    factory_lookup = {
        normalize_address(
            f"{row['address_line']}, {row['city']}, {row['country']}"
        ): row["factory_id"]
        for row in factories
        if row["address_line"] and row["city"] and row["country"]
    }

    
    records_by_key = {}

    for file_path in sorted((raw_dir / "labour_api").glob("*.json")):
        with file_path.open(encoding="utf-8") as file:
            data = json.load(file)

        address = data.get("address")
        prevalence = data.get("prevalence_per_1000")
        last_refreshed = data.get("last_refreshed")

        if not address or prevalence is None or not last_refreshed:
            continue

        factory_id = factory_lookup.get(normalize_address(address))

        if not factory_id:
            continue

        record = {
            "factory_id": factory_id,
            "address": address,
            "prevalence_per_1000": prevalence,
            "last_refreshed": last_refreshed,
            "data_source": data.get("source", "synthetic_mock_data"),
        }

        # Keep one observation per factory and refresh date.
        records_by_key[(factory_id, last_refreshed)] = record

    records = list(records_by_key.values())
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open("w", encoding="utf-8", newline="") as file:
        fieldnames = [
            "factory_id",
            "address",
            "prevalence_per_1000",
            "last_refreshed",
            "data_source",
        ]

        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    return len(records)