import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from fairtoy.api.app import create_app
from fairtoy.config import Settings
from fairtoy.db import make_engine
from fairtoy.models import Base, FlagFactory, SupplierFlag
from fairtoy.seed import seed


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    """SQLite by default. FAIRTOY_TEST_DATABASE_URL=postgresql+psycopg://... runs the API tests on PostgreSQL."""
    url = os.environ.get("FAIRTOY_TEST_DATABASE_URL")
    s = Settings(db_file=tmp_path_factory.mktemp("db") / "test.db", database_url=url)
    if url:
        Base.metadata.drop_all(make_engine(s))
    seed(make_engine(s), s.raw_data_dir)
    return s


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c
    with make_engine(settings).begin() as conn:  # flags (and their factory snapshots) are the only mutable tables
        conn.execute(delete(FlagFactory))
        conn.execute(delete(SupplierFlag))


@pytest.fixture
def flag(client):
    def _flag(*sids: str):
        for sid in sids:
            r = client.post(f"/api/suppliers/{sid}/flag", json={"reason": "test flag reason", "flagged_by_finisher_id": "FIN-001"})
            assert r.status_code == 201, r.text
    return _flag


def counts(summary: dict) -> tuple[int, int, int]:
    b = summary["by_status"]
    return b["CONFIRMED"]["toys"], b["POSSIBLE"]["toys"], b["CLEAR"]["toys"]
