from sqlalchemy import func, select

from fairtoy import models as m
from fairtoy.db import make_engine
from fairtoy.seed import seed

from .conftest import counts


def test_s1_counts(settings):
    expected = {m.Finisher: 8, m.Supplier: 50, m.Factory: 232, m.Part: 400, m.PartSource: 422,
                m.Toy: 300, m.FinisherToy: 305, m.BomLine: 10_463}
    with make_engine(settings).connect() as conn:
        for model, n in expected.items():
            assert conn.scalar(select(func.count()).select_from(model)) == n, model.__tablename__


def test_s3_quirks(settings):
    with make_engine(settings).connect() as conn:
        src = conn.execute(select(m.Factory.supplier_id, m.PartSource.factory_id, m.PartSource.unit_cost_cents)
                           .join(m.Factory).where(m.PartSource.part_id == "PRT-0028").order_by(m.PartSource.factory_id)).all()
        assert src == [("SUP-011", "FAC-0051", 610), ("SUP-040", "FAC-0185", 741)]
        offers = conn.execute(select(m.FinisherToy.finisher_id, m.FinisherToy.retail_price_cents, m.FinisherToy.units_per_year)
                              .where(m.FinisherToy.toy_id == "TOY-0036").order_by(m.FinisherToy.finisher_id)).all()
        assert offers == [("FIN-004", 1234, 2_371_792), ("FIN-008", 1194, 3_990_473)]
        assert conn.scalar(select(func.count()).select_from(m.BomLine).where(m.BomLine.toy_id == "TOY-0036")) == 28
        assert conn.execute(select(m.Factory.address_line, m.Factory.city).where(m.Factory.factory_id == "FAC-0032")).one() == (None, None)


def test_s4_reseed_keeps_flags(client, flag, settings):
    flag("SUP-032")
    seed(make_engine(settings), settings.raw_data_dir)
    test_s1_counts(settings)
    total = [0, 0, 0]
    for f in client.get("/api/finishers").json():
        for i, n in enumerate(counts(client.get(f"/api/finishers/{f['finisher_id']}/summary").json())):
            total[i] += n
    assert total == [58, 53, 194]


def test_seed_refuses_to_orphan_a_flag(client, flag, settings, tmp_path):
    """Runs on PostgreSQL too: the deferred FK failure is recognised by SQLSTATE there, not by SQLite's message."""
    import shutil

    import pytest

    from fairtoy.config import REPO_ROOT
    from fairtoy.seed import SeedError

    raw = tmp_path / "raw"
    shutil.copytree(REPO_ROOT / "data" / "raw", raw)
    flag("SUP-038")
    f = raw / "suppliers.csv"
    f.write_text(f.read_text().replace("SUP-038,Sunrise Group,Philippines\n", ""))
    with pytest.raises(SeedError, match="drops a supplier that has flags"):
        seed(make_engine(settings), raw)
    test_s1_counts(settings)  # rolled back: the catalogue is intact
