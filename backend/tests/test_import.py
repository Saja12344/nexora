from pathlib import Path

from tests.conftest import auth

SAMPLES = Path(__file__).resolve().parents[1] / "sample_data"


def _upload(client, token, name):
    with open(SAMPLES / name, "rb") as fh:
        return client.post("/api/admin/import/upload", headers=auth(token), files={"file": (name, fh.read())})


def test_rejects_unsupported_file(client, tokens):
    r = client.post("/api/admin/import/upload", headers=auth(tokens["admin"]), files={"file": ("x.txt", b"hello")})
    assert r.status_code == 422


def test_non_admin_cannot_import(client, tokens):
    r = _upload(client, tokens["executive"], "nexora_sample_with_errors.csv")
    assert r.status_code == 403


def test_validation_detects_errors_and_maps_columns(client, tokens):
    r = _upload(client, tokens["admin"], "nexora_sample_with_errors.csv")
    assert r.status_code == 200, r.text
    body = r.json()
    m = body["mapping"]
    assert m["target"] == "الهدف" and m["actual"] == "Achieved" and m["period"] == "Month"
    assert m["employee_name"] == "Full Name" and m["department"] == "Dept"
    codes = {i["code"] for i in body["issues"]}
    assert {"missing_value", "not_a_number", "invalid_period", "negative_value", "duplicate_record"} <= codes
    s = body["summary"]
    assert s["total_rows"] == 15 and s["invalid_rows"] == 5 and s["valid_rows"] == 10
    assert s["will_update"] == 10  # these records already exist

    # Unmapping a required field is reported
    bad = dict(m, target=None)
    r2 = client.post("/api/admin/import/validate", headers=auth(tokens["admin"]), json={"token": body["token"], "mapping": bad})
    assert any(i["code"] == "unmapped_required" for i in r2.json()["issues"])

    # Strict commit refuses; skip-invalid commit imports the valid rows only
    r3 = client.post("/api/admin/import/commit", headers=auth(tokens["admin"]),
                     json={"token": body["token"], "mapping": m, "skip_invalid": False})
    assert r3.status_code == 422
    r4 = client.post("/api/admin/import/commit", headers=auth(tokens["admin"]),
                     json={"token": body["token"], "mapping": m, "skip_invalid": True})
    assert r4.status_code == 200, r4.text
    assert r4.json()["updated"] == 10 and r4.json()["skipped"] == 5


def test_full_import_round_trip(client, tokens):
    h = auth(tokens["admin"])
    before = client.get("/api/dashboard", headers=auth(tokens["executive"])).json()["summary"]
    assert client.post("/api/admin/data/clear-performance", headers=h).json()["totals"]["employees"] == 0
    empty = client.get("/api/dashboard", headers=auth(tokens["executive"])).json()
    assert empty["empty"] is True
    up = _upload(client, tokens["admin"], "nexora_sample_performance.xlsx").json()
    assert up["summary"]["errors"] == 0 and up["summary"]["will_create"] == 612
    r = client.post("/api/admin/import/commit", headers=h, json={"token": up["token"], "mapping": up["mapping"]})
    assert r.status_code == 200 and r.json()["created"] == 612
    after = client.get("/api/dashboard", headers=auth(tokens["executive"])).json()["summary"]
    assert after["employees_measured"] == 48
    assert after["status_distribution"] == before["status_distribution"]
    # restore for other tests
    client.post("/api/admin/data/reset-demo", headers=h)
