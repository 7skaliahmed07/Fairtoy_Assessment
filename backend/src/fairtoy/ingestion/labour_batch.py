import csv
from pathlib import Path

from fairtoy.ingestion.labour_api import lookup_factory
from fairtoy.ingestion.storage import (
    load_manifest,
    save_manifest,
    save_raw_json,
)


def ingest_factory_labour_data(
    factories_csv: Path,
    api_url: str,
    raw_dir: Path,
) -> dict[str, int]:
    """
    Fetch labour data for each factory.

    A response is saved only when its last_refreshed date
    is newer than the date already stored for that factory.
    """
    manifest_path = raw_dir / "labour_manifest.json"
    manifest = load_manifest(manifest_path)

    factory_versions = manifest.setdefault("factories", {})

    matched = 0
    new_versions = 0
    unchanged = 0
    unmatched = 0
    skipped = 0
    failed = 0

    with factories_csv.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        factories = csv.DictReader(file)

        for factory in factories:
            factory_id = (factory.get("factory_id") or "").strip()
            address_line = (factory.get("address_line") or "").strip()
            city = (factory.get("city") or "").strip()
            country = (factory.get("country") or "").strip()

            if not factory_id or not address_line or not city or not country:
                skipped += 1
                continue

            address = f"{address_line}, {city}, {country}"

            try:
                result = lookup_factory(
                    address=address,
                    api_url=api_url,
                )

                if result is None:
                    unmatched += 1
                    continue

                matched += 1

                last_refreshed = str(
                    result.get("last_refreshed") or ""
                ).strip()

                if not last_refreshed:
                    print(
                        f"Skipping {factory_id}: "
                        "API response has no last_refreshed date"
                    )
                    skipped += 1
                    continue

                previous_refresh = factory_versions.get(factory_id)

                if previous_refresh == last_refreshed:
                    unchanged += 1
                    print(
                        f"Skipping unchanged labour data: "
                        f"{factory_id}, {last_refreshed}"
                    )
                    continue

                # Save only new versions.
                save_raw_json(
                    data=result,
                    source="labour_api",
                    raw_dir=raw_dir,
                )

                factory_versions[factory_id] = last_refreshed
                save_manifest(manifest_path, manifest)

                new_versions += 1

                print(
                    f"Ingested new labour data: "
                    f"{factory_id}, {last_refreshed}"
                )

            except Exception as error:
                print(f"Failed: {factory_id}: {error}")
                failed += 1

    return {
        "matched": matched,
        "new_versions": new_versions,
        "unchanged": unchanged,
        "unmatched": unmatched,
        "skipped": skipped,
        "failed": failed,
    }