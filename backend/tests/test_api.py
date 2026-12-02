"""04 §5.3: X1–X8 exposure on the real seeded data, F1–F7 flag lifecycle and errors."""

from .conftest import counts

FINISHERS = [f"FIN-00{i}" for i in range(1, 9)]


def platform(client) -> list[int]:
    total = [0, 0, 0]
    for fid in FINISHERS:
        for i, n in enumerate(counts(client.get(f"/api/finishers/{fid}/summary").json())):
            total[i] += n
    return total


def test_x1_no_flags_all_clear(client):
    assert platform(client) == [0, 0, 305]


def test_x2_supplier_without_parts(client, flag):
    flag("SUP-038")
    assert platform(client) == [0, 0, 305]


def test_x3_platform_sup011(client, flag):
    flag("SUP-011")
    assert platform(client) == [158, 21, 126]


def test_x4_fin003(client, flag):
    flag("SUP-011")
    s = client.get("/api/finishers/FIN-003/summary").json()
    assert counts(s) == (24, 4, 9)
    assert s["by_status"]["CONFIRMED"]["annual_revenue_cents"] == 143_371_223_269
    row = next(r for r in client.get("/api/finishers/FIN-003/suppliers").json() if r["supplier_id"] == "SUP-011")
    assert (row["finisher_toy_count"], row["factory_count"], row["part_count"]) == (28, 6, 10)


def test_x5_fin004(client, flag):
    flag("SUP-011")
    s = client.get("/api/finishers/FIN-004/summary").json()
    assert counts(s) == (19, 3, 20)
    assert [s["by_status"][k]["units_per_year"] for k in ("CONFIRMED", "POSSIBLE", "CLEAR")] == [40_586_323, 7_728_271, 52_374_858]
    top = s["flagged_suppliers"][0]
    assert (top["supplier_id"], top["confirmed_toys"], top["possible_toys"]) == ("SUP-011", 19, 3)
    rows = client.get("/api/finishers/FIN-004/suppliers").json()
    assert next(r for r in rows if r["supplier_id"] == "SUP-011")["finisher_toy_count"] == 22
    assert sum(r["finisher_toy_count"] > 0 for r in rows) == 49


def test_x6_toy0122_trace(client, flag):
    flag("SUP-011")
    t = client.get("/api/finishers/FIN-003/toys/TOY-0122").json()
    assert (t["status"], t["part_count"]) == ("CONFIRMED", 49)
    lines = {l["part_id"]: l for l in t["bom"] if l["status"] != "CLEAR"}
    assert lines["PRT-0060"]["status"] == "CONFIRMED" and lines["PRT-0060"]["quantity"] == 3
    assert lines["PRT-0060"]["sources"][0]["factory_id"] == "FAC-0049"
    p = lines["PRT-0028"]
    assert p["status"] == "POSSIBLE"
    assert [(x["factory_id"], x["flagged"]) for x in p["sources"]] == [("FAC-0051", True), ("FAC-0185", False)]


def test_x7_both_sources_flagged_is_confirmed(client, flag):
    flag("SUP-011")
    t = client.get("/api/finishers/FIN-003/toys/TOY-0093").json()
    assert t["status"] == "POSSIBLE"
    flag("SUP-040")
    t = client.get("/api/finishers/FIN-003/toys/TOY-0093").json()
    assert t["status"] == "CONFIRMED"
    assert next(l for l in t["bom"] if l["part_id"] == "PRT-0028")["status"] == "CONFIRMED"
    assert counts(client.get("/api/finishers/FIN-003/summary").json()) == (33, 2, 2)


def test_x8_shared_design(client, flag):
    flag("SUP-011")
    for fid, other in (("FIN-004", "FIN-001"), ("FIN-001", "FIN-004")):
        t = client.get(f"/api/finishers/{fid}/toys/TOY-0092").json()
        assert t["status"] == "POSSIBLE"
        assert t["shared_with_finisher_ids"] == [other]


def test_toys_list_order(client, flag):
    flag("SUP-011")
    ids = [r["toy_id"] for r in client.get("/api/finishers/FIN-004/toys").json()[:5]]
    assert ids == ["TOY-0119", "TOY-0244", "TOY-0064", "TOY-0218", "TOY-0160"]


def test_preview_writes_nothing(client, flag):
    flag("SUP-011")
    p = client.get("/api/finishers/FIN-003/suppliers/SUP-040/flag-preview").json()
    assert [p["after"][k]["toys"] for k in ("CONFIRMED", "POSSIBLE", "CLEAR")] == [33, 2, 2]
    assert any(c["toy_id"] == "TOY-0093" and c["to_status"] == "CONFIRMED" for c in p["changed_toys"])
    assert counts(client.get("/api/finishers/FIN-003/summary").json()) == (24, 4, 9)


def test_f1_f2_flag_and_clear_lifecycle(client):
    body = {"reason": "audit found minors", "flagged_by_finisher_id": "FIN-004"}
    assert client.post("/api/suppliers/SUP-011/flag", json=body).status_code == 201
    r = client.post("/api/suppliers/SUP-011/flag", json=body)
    assert r.status_code == 409 and r.json()["error"]["code"] == "SUPPLIER_ALREADY_FLAGGED"
    r = client.post("/api/suppliers/SUP-011/flag/clear", json={"finisher_id": "FIN-004", "clear_note": "reported in error"})
    assert r.status_code == 200 and r.json()["status"] == "cleared"  # the reporter retracts an unverified report
    assert platform(client) == [0, 0, 305]
    r = client.post("/api/suppliers/SUP-011/flag/clear", json={"finisher_id": "FIN-004", "clear_note": "remediated"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "SUPPLIER_NOT_FLAGGED"


def test_f3_history_newest_first(client, flag):
    flag("SUP-011")
    client.post("/api/suppliers/SUP-011/flag/clear", json={"finisher_id": "FIN-001", "clear_note": "reported in error"})
    flag("SUP-011")
    flags = client.get("/api/finishers/FIN-004/suppliers/SUP-011").json()["flags"]
    assert [f["status"] for f in flags] == ["reported", "cleared"]


def test_f4_validation(client):
    r = client.post("/api/suppliers/SUP-011/flag", json={"reason": "   ", "flagged_by_finisher_id": "FIN-001"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post("/api/suppliers/SUP-011/flag", json={"reason": "valid reason", "flagged_by_finisher_id": "FIN-001", "extra": 1})
    assert r.status_code == 422
    r = client.post("/api/suppliers/SUP-011/flag", json={"reason": "valid reason"})  # the reporter is required
    assert r.status_code == 422
    r = client.post("/api/suppliers/SUP-011/flag", json={"reason": "valid reason", "flagged_by_finisher_id": "FIN-999"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "FINISHER_NOT_FOUND"


def test_f5_not_found(client):
    assert client.get("/api/finishers/FIN-999/toys").json()["error"]["code"] == "FINISHER_NOT_FOUND"
    r = client.get("/api/finishers/FIN-003/toys/TOY-0036")
    assert r.status_code == 404 and r.json()["error"]["code"] == "TOY_NOT_FOUND"
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert client.get("/api/finishers/FIN-004/suppliers/SUP-999").json()["error"]["code"] == "SUPPLIER_NOT_FOUND"


def test_f6_timestamps_are_utc(client):
    r = client.post("/api/suppliers/SUP-011/flag", json={"reason": "audit found minors", "flagged_by_finisher_id": "FIN-001"})
    assert r.json()["flags"][0]["flagged_at"].endswith(("Z", "+00:00"))
    detail = client.get("/api/finishers/FIN-004/suppliers/SUP-011").json()
    assert detail["active_flag"]["flagged_at"].endswith(("Z", "+00:00"))


def test_f7_non_json_body(client):
    r = client.post("/api/suppliers/SUP-011/flag", content="reason", headers={"Content-Type": "text/plain"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_action_plan_fin004_sup011(client, flag):
    plan = client.get("/api/finishers/FIN-004/action-plan").json()
    assert not plan["orders_blocked"] and plan["recall"] == [] and plan["verify"] == [] and plan["resource"] == []
    flag("SUP-011")
    plan = client.get("/api/finishers/FIN-004/action-plan").json()
    assert plan["orders_blocked"]
    assert len(plan["recall"]) == 19 and plan["recall"][0]["toy_id"] == "TOY-0119"
    # one purchase-record check (PRT-0028) resolves all 3 Possible toys
    assert [(p["part_id"], sorted(t["toy_id"] for t in p["toys"])) for p in plan["verify"]] == [
        ("PRT-0028", ["TOY-0011", "TOY-0092", "TOY-0201"])
    ]
    assert plan["verify"][0]["clean_sources"][0]["supplier_id"] == "SUP-040"
    switchable = {p["part_id"] for p in plan["resource"] if p["clean_sources"]}
    assert len(plan["resource"]) == 10 and switchable == {"PRT-0028", "PRT-0269"}
    assert plan["unaffected"]["toys"] == 20


def test_action_plan_suggests_alternatives(client, flag):
    flag("SUP-011")
    parts = {p["part_id"]: p for p in client.get("/api/finishers/FIN-004/action-plan").json()["resource"]}
    # dual-sourced part: the existing other source comes first
    led = parts["PRT-0028"]["alternatives"]
    assert (led[0]["supplier_id"], led[0]["match"], led[0]["part_id"]) == ("SUP-040", "same_part", "PRT-0028")
    # single-sourced part: unflagged makers of the same type of part, never the flagged supplier, one row each
    filling = parts["PRT-0060"]["alternatives"]
    assert filling and all(a["match"] == "same_type" for a in filling)
    assert "SUP-011" not in {a["supplier_id"] for a in filling}
    assert len({a["supplier_id"] for a in filling}) == len(filling) == 18
    # suppliers this finisher already uses rank before new ones
    used = [a["your_toys"] > 0 for a in filling]
    assert used == sorted(used, reverse=True)


def test_verify_parts_carry_no_suggestions(client, flag):
    flag("SUP-011")
    plan = client.get("/api/finishers/FIN-004/action-plan").json()
    assert plan["verify"] and all(p["alternatives"] == [] for p in plan["verify"])


def test_405_keeps_allow_header(client):
    r = client.delete("/api/finishers")
    assert r.status_code == 405 and r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert r.headers["allow"] == "GET"


def test_crash_returns_an_error_id_that_is_logged(settings, caplog):
    from fastapi.testclient import TestClient

    from fairtoy.api.app import create_app

    app = create_app(settings)

    @app.get("/api/boom")
    def boom():
        raise RuntimeError("internal detail")

    with TestClient(app, raise_server_exceptions=False) as c:
        body = c.get("/api/boom").json()["error"]
    assert body["code"] == "INTERNAL_ERROR" and "internal detail" not in body["message"]
    error_id = body["details"]["error_id"]
    assert error_id in body["message"]
    assert any(error_id in rec.getMessage() and rec.exc_info for rec in caplog.records)


def test_openapi_lists_only_real_error_codes(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths["/api/health"]["get"]["responses"]) == {"200"}
    toys = paths["/api/finishers/{finisher_id}/toys"]["get"]["responses"]
    assert set(toys) == {"200", "404", "422"}
    flag = paths["/api/suppliers/{supplier_id}/flag"]["post"]["responses"]
    assert set(flag) == {"201", "403", "404", "409", "422"}
    for r in (toys["404"], toys["422"], flag["409"], flag["422"]):  # our envelope, not FastAPI's default body
        assert r["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorResponse")


def test_api_error_message_is_readable():
    from fairtoy.api.errors import not_found

    assert str(not_found("toy", "TOY-1")) == "Toy TOY-1 not found"
