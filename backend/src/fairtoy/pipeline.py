from pathlib import Path

from fairtoy.config import Settings
from fairtoy.db import make_engine
from fairtoy.seed import seed

from fairtoy.ingestion.inspections import ingest_inspection_csvs
from fairtoy.ingestion.labour_batch import ingest_factory_labour_data


import subprocess
import sys
import time
from contextlib import contextmanager
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import urlopen

from fairtoy.processing.catalogue import process_catalogue
from fairtoy.processing.labour import process_labour_data
from fairtoy.processing.inspections import process_inspections

from fairtoy.analytics.load_dimensions import load_dimensions
from fairtoy.analytics.load_facts import load_factory_facts
from fairtoy.analytics.calculate_risk import calculate_risk


REPO_ROOT = Path(__file__).resolve().parents[3]

SOURCE_DIR = REPO_ROOT / "data" / "raw"
DROPS_DIR = REPO_ROOT / "data" / "drops"

RAW_DIR = REPO_ROOT / "data" / "warehouse" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "warehouse" / "processed"


@contextmanager
def local_labour_api(api_url: str):
    """
    Start the local mock API automatically when it is not already running.

    Docker Compose uses its own labour-api service, so this helper
    only starts a process for localhost URLs.
    """
    parsed_url = urlparse(api_url)

    if parsed_url.hostname not in ("localhost", "127.0.0.1"):
        yield
        return

    health_url = f"{api_url.rstrip('/')}/docs"

    # Reuse an already-running API instead of starting another one.
    try:
        with urlopen(health_url, timeout=2):
            print("Using existing local labour API.")
            yield
            return
    except (URLError, OSError):
        pass

    print("Starting local mock labour API...")

    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "fairtoy.mock_labour_api:app",
            "--host",
            parsed_url.hostname,
            "--port",
            str(parsed_url.port or 8001),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )

    try:
        # Wait until the API is ready.
        for _ in range(30):
            if process.poll() is not None:
                raise RuntimeError(
                    "Mock labour API stopped unexpectedly."
                )

            try:
                with urlopen(health_url, timeout=2):
                    print("Local mock labour API is ready.")
                    break
            except (URLError, OSError):
                time.sleep(1)
        else:
            raise RuntimeError(
                "Mock labour API did not become ready within 30 seconds."
            )

        yield

    finally:
        print("Stopping local mock labour API...")
        process.terminate()

        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run_pipeline():
    settings = Settings()

    print("\n1. Ingesting new inspection CSV files...")

    new_inspection_files = ingest_inspection_csvs(
        source_dir=DROPS_DIR,
        raw_dir=RAW_DIR,
    )

    print("\n2. Ingesting new labour API versions...")

    with local_labour_api(settings.labour_api_url):
        labour_report = ingest_factory_labour_data(
        factories_csv=SOURCE_DIR / "factories.csv",
        api_url=settings.labour_api_url,
        raw_dir=RAW_DIR,
        )

    for key, value in labour_report.items():
        print(f"{key}: {value}")

    print("\n3. Processing catalogue...")

    catalogue_counts = process_catalogue(
        SOURCE_DIR,
        PROCESSED_DIR / "catalogue",
    )

    print(catalogue_counts)

    print("\n4. Processing saved labour API responses...")

    labour_count = process_labour_data(
        RAW_DIR,
        SOURCE_DIR / "factories.csv",
        PROCESSED_DIR / "labour.csv",
    )

    print(f"Labour records: {labour_count}")

    print("\n5. Processing inspection CSV files...")

    inspection_files = sorted(
        (RAW_DIR / "inspections").glob("*.csv")
    )

    if not inspection_files:
        raise FileNotFoundError(
            "No inspection CSV files found in "
            "data/warehouse/raw/inspections"
        )

    inspection_count = process_inspections(
        inspection_files,
        SOURCE_DIR / "factories.csv",
        PROCESSED_DIR / "inspections.csv",
    )

    print(f"Inspection records: {inspection_count}")

    print("\n6. Updating local FairToy operational database...")

    source_engine = make_engine(settings)

    try:
        report = seed(source_engine, settings.raw_data_dir)
        print("\n".join(report.lines()))
    finally:
        source_engine.dispose()

    print("\n7. Loading analytical dimensions...")

    load_dimensions()

    print("\n8. Loading analytical facts...")

    load_factory_facts()

    print("\n9. Calculating supplier and toy risk...")

    calculate_risk()

    print("\nPipeline completed successfully.")


if __name__ == "__main__":
    run_pipeline()