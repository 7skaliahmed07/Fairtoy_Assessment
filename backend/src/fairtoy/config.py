import os
from dataclasses import dataclass, field
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    db_file: Path = field(
        default_factory=lambda: Path(
            os.environ.get(
                "FAIRTOY_DB_FILE",
                REPO_ROOT / "backend" / "var" / "fairtoy.db",
            )
        )
    )

    raw_data_dir: Path = field(
        default_factory=lambda: Path(
            os.environ.get(
                "FAIRTOY_RAW_DATA_DIR",
                REPO_ROOT / "data" / "raw",
            )
        )
    )

    database_url: str | None = field(
        default_factory=lambda: os.environ.get("FAIRTOY_DATABASE_URL")
    )

    labour_api_url: str = field(
        default_factory=lambda: os.environ.get(
            "LABOUR_API_URL",
            "http://localhost:8001",
        )
    )

    cors_origins: tuple[str, ...] = ("http://localhost:5173",)

    @property
    def url(self) -> str:
        return self.database_url or f"sqlite:///{self.db_file}"