"""The critique's cases: flag ownership, sister companies, platform impact, factory moves, reloads, retailers."""

import shutil
import sqlite3

from fastapi.testclient import TestClient

from fairtoy.api.app import create_app
from fairtoy.config import REPO_ROOT, Settings
from fairtoy.db import make_engine, prepare
from fairtoy.seed import seed

from .conftest import counts

RAW = REPO_ROOT / "data" / "raw"
FLAG, VERIFY, CLEAR = "/api/suppliers/{}/flag", "/api/suppliers/{}/flag/verify", "/api/suppliers/{}/flag/clear"


def post(client, url, **body):
    return client.post(url, json=body)


# ---- ownership: a flag is an allegation until a second finisher verifies it ---------------------------------------

def test_report_verify_and_two_finisher_clear(client):
    assert post(client, FLAG.format("SUP-011"), reason="audit AR-114", flagged_by_finisher_id="FIN-004").status_code == 201

    r = post(client, VERIFY.format("SUP-011"), finisher_id="FIN-004", note="my own report")
    assert r.status_code == 403 and r.json()["error"]["code"] == "SECOND_FINISHER_REQUIRED"
    r = post(client, CLEAR.format("SUP-011"), finisher_id="FIN-002", clear_note="looks fine to me")
    assert r.status_code == 403 and r.json()["error"]["code"] == "CLEAR_NOT_ALLOWED"  # not the reporter's to drop

    r = post(client, VERIFY.format("SUP-011"), finisher_id="FIN-002", note="third-party audit confirms")
    assert r.status_code == 200 and r.json()["status"] == "verified" and r.json()["verified_by_finisher_id"] == "FIN-002"
    assert post(client, VERIFY.format("SUP-011"), finisher_id="FIN-003", note="again").json()["error"]["code"] == "FLAG_ALREADY_VERIFIED"

    r = post(client, CLEAR.format("SUP-011"), finisher_id="FIN-004", clear_note="remediation verified")
    assert r.json()["status"] == "verified" and r.json()["clear_requested_by_finisher_id"] == "FIN-004"
    assert counts(client.get("/api/finishers/FIN-004/summary").json()) == (19, 3, 20)  # still counts until confirmed
    r = post(client, CLEAR.format("SUP-011"), finisher_id="FIN-004", clear_note="please")
    assert r.status_code == 409 and r.json()["error"]["code"] == "CLEAR_ALREADY_REQUESTED"
    r = post(client, CLEAR.format("SUP-011"), finisher_id="FIN-006", clear_note="confirmed remediation")
    assert r.json()["status"] == "cleared" and r.json()["cleared_by_finisher_id"] == "FIN-006"
    assert counts(client.get("/api/finishers/FIN-004/summary").json()) == (0, 0, 42)


# ---- sister companies -----------------------------------------------------------------------------------------------

def test_sister_companies_are_shown_flagged_together_and_never_suggested(client):
    detail = client.get("/api/finishers/FIN-004/suppliers/SUP-047").json()  # Bao Sheng Group
    assert [r["supplier_id"] for r in detail["related"]] == ["SUP-023", "SUP-050"]  # Bao Sheng Industrial, Plastics

    r = post(client, FLAG.format("SUP-047"), reason="audit", flagged_by_finisher_id="FIN-004", also_flag=["SUP-011"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "NOT_RELATED"
    post(client, FLAG.format("SUP-047"), reason="audit", flagged_by_finisher_id="FIN-004")

    plan = client.get("/api/finishers/FIN-004/action-plan").json()
    suggested = {a["supplier_id"] for p in plan["resource"] for a in p["alternatives"]}
    assert not suggested & {"SUP-023", "SUP-050"}
    assert any("Bao Sheng Plastics" in p["excluded_related"] for p in plan["resource"])
    assert {x["supplier_id"] for x in plan["related_risks"]} == {"SUP-023", "SUP-050"}

    post(client, FLAG.format("SUP-050"), reason="audit", flagged_by_finisher_id="FIN-004")  # a second sibling flagged
    risks = client.get("/api/finishers/FIN-004/action-plan").json()["related_risks"]
    assert [(x["supplier_id"], x["related_to_supplier_ids"]) for x in risks] == [("SUP-023", ["SUP-047", "SUP-050"])]  # once
    post(client, CLEAR.format("SUP-050"), finisher_id="FIN-004", clear_note="reported in error")

    r = post(client, FLAG.format("SUP-023"), reason="same owner as Bao Sheng Group", flagged_by_finisher_id="FIN-004",
             also_flag=["SUP-050"])
    assert [(f["supplier_id"], f["related_to_supplier_id"]) for f in r.json()["flags"]] == [("SUP-023", None), ("SUP-050", "SUP-023")]
    assert client.get("/api/finishers/FIN-004/action-plan").json()["related_risks"] == []


# ---- the preview shows every catalogue the flag changes ------------------------------------------------------------

def test_preview_reports_other_finishers(client):
    p = client.get("/api/finishers/FIN-004/suppliers/SUP-011/flag-preview").json()
    assert [p["after"][k]["toys"] for k in ("CONFIRMED", "POSSIBLE", "CLEAR")] == [19, 3, 20]
    others = {o["finisher_id"]: o for o in p["other_finishers"]}
    assert len(others) == 7 and "FIN-004" not in others
    assert sum(o["newly_confirmed"] + o["newly_possible"] for o in others.values()) == 179 - 22
    p = client.get("/api/finishers/FIN-004/suppliers/SUP-047/flag-preview?also=SUP-023&also=SUP-050").json()
    assert p["also"] == ["SUP-023", "SUP-050"]


# ---- what to tell retailers -----------------------------------------------------------------------------------------

def test_retailer_notice(client, flag):
    flag("SUP-011")
    n = client.get("/api/finishers/FIN-004/retailer-notice").json()
    assert (len(n["recall"]), len(n["hold"]), n["unaffected_toys"], n["toy_count"]) == (19, 3, 20, 42)
    assert all(t["parts_to_check"] == ["LED array (PRT-0028)"] for t in n["hold"])
    assert "Recall (19 of 42 toys)" in n["text"] and "reported, under verification" in n["text"]
    csv = client.get("/api/finishers/FIN-004/retailer-notice.csv")
    assert csv.headers["content-type"].startswith("text/csv")
    lines = csv.text.strip().splitlines()
    assert lines[0] == "toy_id,toy_name,action,units_per_year,parts_to_check" and len(lines) == 1 + 19 + 3


# ---- a factory that changes owner stays flagged; the seed says so; the API reloads by itself ----------------------

def test_factory_move_is_reported_and_stays_flagged(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(RAW, raw)
    settings = Settings(db_file=tmp_path / "t.db", raw_data_dir=raw)
    engine = make_engine(settings)
    seed(engine, RAW)
    with TestClient(create_app(settings)) as client:
        post(client, FLAG.format("SUP-011"), reason="audit", flagged_by_finisher_id="FIN-001")
        before = client.get("/api/finishers/FIN-003/toys/TOY-0122").json()
        assert before["status"] == "CONFIRMED"

        # Kalpa Works' Penang plant (FAC-0049) is re-registered under Fortis Industrial (SUP-016)
        f = raw / "factories.csv"
        f.write_text(f.read_text().replace("FAC-0049,SUP-011,", "FAC-0049,SUP-016,"))
        p = raw / "parts.csv"
        p.write_text(p.read_text().replace(",SUP-011,FAC-0049,", ",SUP-016,FAC-0049,"))
        report = seed(engine, raw)
        assert "FAC-0049 moved from SUP-011 to SUP-016; it stays flagged under the SUP-011 flag" in report.flag_notes
        assert report.status_changes == []  # nothing silently cleared

        after = client.get("/api/finishers/FIN-003/toys/TOY-0122").json()  # no restart: the API reloaded
        assert after["status"] == "CONFIRMED"
        src = next(s for line in after["bom"] if line["part_id"] == "PRT-0060" for s in line["sources"])
        assert (src["supplier_id"], src["flagged"], src["flagged_via"], src["flag_supplier_id"]) == ("SUP-016", True, "factory", "SUP-011")


def test_seed_reports_status_changes_under_open_flags(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(RAW, raw)
    engine = make_engine(Settings(db_file=tmp_path / "t.db"))
    seed(engine, RAW)
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO supplier_flag (supplier_id, status, reason, flagged_at) VALUES ('SUP-011', 'reported', 'x', '2026-10-26 00:00:00')")
    b = raw / "bill_of_materials.csv"  # Coral Rover stops using the dual-sourced LED array
    b.write_text("\n".join(l for l in b.read_text().splitlines() if not l.startswith("TOY-0093,PRT-0028,")) + "\n")
    report = seed(engine, raw)
    assert ("FIN-003", "TOY-0093", "POSSIBLE", "CLEAR") in report.status_changes


# ---- schema migration keeps existing flags -----------------------------------------------------------------------

# The v1 table exactly as a v1 database has it (dumped from a real one), including its two indexes.
V1_FLAG_TABLE = """
    DROP TABLE flag_factory; DROP TABLE meta; DROP TABLE supplier_flag;
    CREATE TABLE supplier_flag (
        id INTEGER NOT NULL, supplier_id VARCHAR NOT NULL, status VARCHAR NOT NULL, reason VARCHAR NOT NULL,
        flagged_by_finisher_id VARCHAR, flagged_at DATETIME NOT NULL, cleared_at DATETIME, clear_note VARCHAR,
        PRIMARY KEY (id), CHECK (status IN ('active', 'cleared')), CHECK ((status = 'active') = (cleared_at IS NULL)),
        FOREIGN KEY(supplier_id) REFERENCES supplier (supplier_id),
        FOREIGN KEY(flagged_by_finisher_id) REFERENCES finisher (finisher_id));
    CREATE INDEX ix_supplier_flag_supplier_id ON supplier_flag (supplier_id);
    CREATE UNIQUE INDEX ux_flag_active ON supplier_flag (supplier_id) WHERE status = 'active';
    INSERT INTO supplier_flag VALUES (1, 'SUP-011', 'cleared', 'old', 'FIN-004', '2026-10-01', '2026-10-02', 'fixed');
    INSERT INTO supplier_flag VALUES (2, 'SUP-011', 'active', 'audit', 'FIN-004', '2026-10-03', NULL, NULL);
"""


def v1_database(tmp_path):
    db = tmp_path / "v1.db"
    seed(make_engine(Settings(db_file=db)), RAW)
    with sqlite3.connect(db) as c:
        c.executescript(V1_FLAG_TABLE)
    return db


def test_v1_database_is_migrated_with_its_flags(tmp_path):
    db = v1_database(tmp_path)
    prepare(make_engine(Settings(db_file=db)))
    with sqlite3.connect(db) as c:
        assert c.execute("SELECT id, status FROM supplier_flag ORDER BY id").fetchall() == [(1, "cleared"), (2, "reported")]
        assert c.execute("SELECT count(*) FROM flag_factory WHERE flag_id = 2").fetchone() == (6,)  # Kalpa's 6 factories
        assert c.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone() == ("2",)
        assert c.execute("SELECT count(*) FROM sqlite_master WHERE name = 'supplier_flag_v1'").fetchone() == (0,)
    prepare(make_engine(Settings(db_file=db)))  # idempotent: a second start changes nothing


def test_a_failed_migration_leaves_the_database_untouched(tmp_path):
    db = v1_database(tmp_path)
    with sqlite3.connect(db) as c:  # a stray table that makes the copy step fail after the rename
        c.execute("CREATE TABLE flag_factory (unexpected INTEGER)")
    with sqlite3.connect(db) as c:
        before = c.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()
    try:
        prepare(make_engine(Settings(db_file=db)))
    except Exception:
        pass
    else:
        raise AssertionError("expected the migration to fail")
    with sqlite3.connect(db) as c:
        assert c.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall() == before  # rolled back whole
        assert c.execute("SELECT count(*) FROM supplier_flag").fetchone() == (2,)
