import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def file_sha256(file_path: Path) -> str:
    """Return the SHA-256 checksum of a file's contents."""
    digest = hashlib.sha256()

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    """Load an ingestion manifest, or return an empty one."""
    if not manifest_path.exists():
        return {}

    with manifest_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_manifest(manifest_path: Path, manifest: dict[str, Any]) -> None:
    """Write a manifest safely using a temporary file."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = manifest_path.with_suffix(".tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=2, ensure_ascii=False)

    temporary_path.replace(manifest_path)


def save_raw_json(
    data: dict[str, Any],
    source: str,
    raw_dir: Path,
) -> Path:
    """Save a JSON source response with a unique timestamped filename."""
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    source_dir = raw_dir / source
    source_dir.mkdir(parents=True, exist_ok=True)

    file_path = source_dir / f"{timestamp}.json"

    with file_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False, default=str)

    return file_path


def save_raw_csv(
    source_file: Path,
    source: str,
    raw_dir: Path,
) -> Path:
    """Save a CSV using its content hash to create a stable filename."""
    checksum = file_sha256(source_file)

    source_dir = raw_dir / source
    source_dir.mkdir(parents=True, exist_ok=True)

    file_path = source_dir / f"{checksum}_{source_file.name}"

    if not file_path.exists():
        shutil.copy2(source_file, file_path)

    return file_path