"""Bad CSV input must fail with the file, line and reason, and never damage the database."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select

from fairtoy import models as m
from fairtoy.config import REPO_ROOT, Settings
from fairtoy.db import make_engine
from fairtoy.seed import SeedError, read_csvs, seed

RAW = REPO_ROOT / "data" / "raw"


@pytest.fixture
def raw(tmp_path) -> Path:
    d = tmp_path / "raw"
    shutil.copytree(RAW, d)
    return d


def edit(raw: Path, name: str, old: str, new: str) -> None:
    path = raw / f"{name}.csv"
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "old", "new", "message"),
    [
        ("bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-0176,four",
         "bill_of_materials.csv line 2: quantity 'four' must be a whole number from 1 to"),
        ("bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-0176,0",
         "bill_of_materials.csv line 2: quantity '0' must be a whole number from 1 to"),
        ("bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-0176,²",
         "bill_of_materials.csv line 2: quantity '²' must be a whole number"),
        ("toys", "TOY-0275,Copper Camp,FIN-003,39.5,", "TOY-0275,Copper Camp,FIN-003,1e30,",
         "toys.csv line 2: retail_price_usd '1e30' is above 1,000,000 USD"),
        ("toys", "FIN-003,39.5,3173720", "FIN-003,39.5,99999999999999999999",
         "toys.csv line 2: units_per_year '99999999999999999999' must be a whole number from 0 to"),
        ("toys", "TOY-0275,Copper Camp,FIN-003,39.5,", "TOY-0275,Copper Camp,FIN-003,,",
         "toys.csv line 2: retail_price_usd is empty"),
        ("toys", "TOY-0275,Copper Camp,FIN-003,39.5,", "TOY-0275,Copper Camp,FIN-003,abc,",
         "toys.csv line 2: retail_price_usd 'abc' is not a number"),
        ("parts", "PRT-0121,injection-moulded body,SUP-027,FAC-0124,4.83", "PRT-0121,injection-moulded body,SUP-027,FAC-0124,-1",
         "parts.csv line 2: unit_cost_usd '-1' must be at least zero"),
        ("bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-0176,4,extra",
         "bill_of_materials.csv line 2: more cells than the 3 columns in the header"),
        ("bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-0176",
         "bill_of_materials.csv line 2: quantity is empty"),
        ("bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-9999,4",
         "bill_of_materials.csv line 2: part_id PRT-9999 is not in parts.csv"),
        ("finishers", "FIN-002,Kestrel Play", "FIN-001,Kestrel Play",
         "finishers.csv line 3: duplicate finisher_id FIN-001"),
        ("toys", "TOY-0270,Marble Dragon,FIN-002", "TOY-0270,Other Name,FIN-002",
         "has a different name than on an earlier line"),
    ],
)
def test_bad_values_name_file_line_and_reason(raw, name, old, new, message):
    edit(raw, name, old, new)
    with pytest.raises(SeedError, match=message):
        read_csvs(raw)


def test_excel_windows_1252_export_is_explained(raw):
    path = raw / "factories.csv"
    path.write_bytes(path.read_text(encoding="utf-8").encode("cp1252"))  # the em dashes become byte 0x97
    with pytest.raises(SeedError, match="factories.csv: not UTF-8 text; re-export it as 'CSV UTF-8'"):
        read_csvs(raw)


def test_unreadable_csv_names_the_line(raw):
    edit(raw, "finishers", "FIN-002,Kestrel Play", "FIN-002," + "K" * 200_000)  # over csv's field size limit
    with pytest.raises(SeedError, match=r"finishers.csv line \d+: unreadable CSV"):
        read_csvs(raw)


def test_failed_seed_leaves_the_database_untouched(raw, tmp_path):
    engine = make_engine(Settings(db_file=tmp_path / "t.db"))
    seed(engine, RAW)
    edit(raw, "bill_of_materials", "TOY-0275,PRT-0176,4", "TOY-0275,PRT-0176,four")
    with pytest.raises(SeedError):
        seed(engine, raw)
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(m.FinisherToy)) == 305


def test_dropping_a_flagged_supplier_is_refused(raw, tmp_path):
    engine = make_engine(Settings(db_file=tmp_path / "t.db"))
    seed(engine, RAW)
    with engine.begin() as conn:
        conn.execute(m.SupplierFlag.__table__.insert().values(supplier_id="SUP-038", reason="test reason"))
    edit(raw, "suppliers", "SUP-038,Sunrise Group,Philippines\n", "")  # SUP-038 has no factories, so only the flag points at it
    with pytest.raises(SeedError, match="drops a supplier that has flags"):
        seed(engine, raw)


def test_reset_with_a_bad_csv_keeps_the_database(raw, tmp_path):
    db = tmp_path / "t.db"
    seed(make_engine(Settings(db_file=db)), RAW)
    edit(raw, "toys", "TOY-0275,Copper Camp,FIN-003,39.5,", "TOY-0275,Copper Camp,FIN-003,,")
    env = {"FAIRTOY_DB_FILE": str(db), "FAIRTOY_RAW_DATA_DIR": str(raw), "PATH": ""}
    run = subprocess.run([sys.executable, "-m", "fairtoy.cli", "reset"], env=env, capture_output=True, text=True)
    assert run.returncode == 1
    assert "toys.csv line 2: retail_price_usd is empty" in run.stderr
    assert db.exists()
