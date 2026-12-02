from pathlib import Path

from fairtoy.ingestion.storage import (
    file_sha256,
    load_manifest,
    save_manifest,
    save_raw_csv,
)


def ingest_inspection_csvs(
    source_dir: Path,
    raw_dir: Path,
) -> list[Path]:
    """
    Ingest new inspection CSV files.

    Files are identified by their SHA-256 content hash.
    A file with the same content is not ingested twice,
    even if its filename is different.
    """
    source_dir = Path(source_dir)
    raw_dir = Path(raw_dir)

    manifest_path = raw_dir / "inspection_manifest.json"
    manifest = load_manifest(manifest_path)

    ingested_hashes = set(manifest.get("files", {}).keys())

    inspection_raw_dir = raw_dir / "inspections"
    inspection_raw_dir.mkdir(parents=True, exist_ok=True)

    # Register older raw files created before hash-based ingestion.
    for existing_file in inspection_raw_dir.glob("*.csv"):
        checksum = file_sha256(existing_file)

        if checksum not in ingested_hashes:
            manifest.setdefault("files", {})[checksum] = {
                "filename": existing_file.name,
                "status": "previously_ingested",
            }
            ingested_hashes.add(checksum)

    save_manifest(manifest_path, manifest)

    source_files = sorted(source_dir.glob("*.csv"))

    if not source_files:
        print(f"No inspection CSV files found in {source_dir}")
        return []

    newly_ingested: list[Path] = []

    for source_file in source_files:
        checksum = file_sha256(source_file)

        if checksum in ingested_hashes:
            print(f"Skipping unchanged inspection file: {source_file.name}")
            continue

        saved_path = save_raw_csv(
            source_file=source_file,
            source="inspections",
            raw_dir=raw_dir,
        )

        manifest.setdefault("files", {})[checksum] = {
            "filename": source_file.name,
            "saved_filename": saved_path.name,
            "status": "ingested",
        }

        ingested_hashes.add(checksum)
        newly_ingested.append(saved_path)

        print(f"Ingested inspection file: {source_file.name}")

        # Save after each file, so a later failure does not lose progress.
        save_manifest(manifest_path, manifest)

    return newly_ingested