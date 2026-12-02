
import argparse
import sys

from .config import Settings
from .db import make_engine
from .seed import SeedError, read_csvs, seed
from .pipeline import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(prog="fairtoy")

    parser.add_argument(
        "command",
        choices=["seed", "reset", "pipeline"],
        help="seed: reload catalogue; reset: delete DB and reseed; "
             "pipeline: process and load analytical data",
    )

    args = parser.parse_args()

    if args.command == "pipeline":
        run_pipeline()
        return

    settings = Settings()

    try:
        if args.command == "reset":
            read_csvs(settings.raw_data_dir)
            settings.db_file.unlink(missing_ok=True)

        engine = make_engine(settings)

        try:
            report = seed(engine, settings.raw_data_dir)
        finally:
            engine.dispose()

    except SeedError as error:
        sys.exit(f"seed failed: {error}")

    print("\n".join(report.lines()))
    print("Catalogue reseeded. A running API picks it up on its next request.")


if __name__ == "__main__":
    main()
