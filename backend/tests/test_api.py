from tests.conftest import auth


def test_requires_auth(client):
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/dashboard", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_bad_login(client):
    r = client.post("/api/auth/login", json={"email": "admin@nexora.demo", "password": "wrong"})
    assert r.status_code == 401


def test_executive_dashboard(client, tokens):
    r = client.get("/api/dashboard", headers=auth(tokens["executive"]))
    assert r.status_code == 200
    d = r.json()
    s = d["summary"]
    assert s["period"] == "2026-11"
    assert s["employees_measured"] == 48
    assert s["employees_achieved"] + s["employees_below_target"] == 48
    assert sum(s["status_distribution"].values()) == 48
    assert len(d["departments"]) == 6
    # The seeded Marketing dip should make Marketing the lowest department.
    assert d["departments"][-1]["name"] == "Marketing"


def test_manager_is_scoped_on_backend(client, tokens):
    h = auth(tokens["sales.manager"])
    meta = client.get("/api/meta", headers=h).json()
    assert [d["name"] for d in meta["departments"]] == ["Sales"]
    emps = client.get("/api/employees", headers=h).json()["employees"]
    assert emps and all(e["department"] == "Sales" for e in emps)
    # Another department's employee is invisible
    other = client.get("/api/employees", headers=auth(tokens["executive"]),
                       params={"department_id": 2}).json()["employees"][0]["employee_id"]
    assert client.get(f"/api/employees/{other}", headers=h).status_code == 404
    # Explicit filter for another department is forbidden
    assert client.get("/api/employees", headers=h, params={"department_id": 2}).status_code == 403
    assert client.get("/api/departments/2/contributions", headers=h).status_code == 403


def test_admin_only_endpoints(client, tokens):
    for role in ("executive", "sales.manager"):
        assert client.get("/api/admin/users", headers=auth(tokens[role])).status_code == 403
        assert client.post("/api/admin/data/reset-demo", headers=auth(tokens[role])).status_code == 403
    assert client.get("/api/admin/users", headers=auth(tokens["admin"])).status_code == 200


def test_invalid_period_rejected(client, tokens):
    r = client.get("/api/dashboard", headers=auth(tokens["executive"]), params={"period": "2031-01"})
    assert r.status_code == 422


def test_alignment_and_risk(client, tokens):
    h = auth(tokens["executive"])
    al = client.get("/api/alignment", headers=h).json()
    assert len(al["tree"]) == 4
    assert any(g["code"] == "MKT-G3" for g in al["unaligned_goals"])
    assert any(d["risk"] for d in al["dependencies"])
    risk = client.get("/api/risk", headers=h).json()
    assert any(g["code"].startswith("MKT-G") for g in risk["goals"])
    assert {a["direction"] for a in risk["anomalies"]} == {"spike", "drop"}


def test_ai_demo_mode_is_labelled_and_grounded(client, tokens):
    h = auth(tokens["executive"])
    assert client.get("/api/ai/status", headers=h).json()["mode"] == "demo"
    for q in ["Who achieved 100% of their targets this month?", "Which department has the lowest achievement rate?",
              "Which employees improved the most compared to last month?", "Which targets are currently at risk?",
              "What are the biggest performance gaps?", "Summarize this month's organizational performance.",
              "من حقق 100% من أهدافه هذا الشهر؟"]:
        r = client.post("/api/ai/ask", headers=h, json={"question": q, "lang": "ar" if "من" in q else "en"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["mode"] == "demo" and "not live AI" in body["notice"] or "ليست تحليلاً" in body["notice"]
        assert body["evidence"], q
        assert body["grounding"]["grounded"], (q, body["grounding"])


def test_manager_ai_scope(client, tokens):
    r = client.post("/api/ai/ask", headers=auth(tokens["marketing.manager"]),
                    json={"question": "Rank the departments"})
    body = r.json()
    depts = body["evidence"][0]["result"]["departments"]
    assert [d["name"] for d in depts] == ["Marketing"]


def test_report_generation_and_pdf(client, tokens):
    h = auth(tokens["executive"])
    for lang in ("en", "ar"):
        r = client.post("/api/reports", headers=h, json={"lang": lang})
        assert r.status_code == 200, r.text
        rep = r.json()
        assert rep["ai"]["mode"] == "demo"
        assert rep["metrics"]["summary"]["period"] == "2026-11"
        assert rep["ai"]["grounding"]["grounded"], rep["ai"]["grounding"]
        pdf = client.get(f"/api/reports/{rep['id']}/pdf", headers=h)
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # A manager cannot open an organization-wide report
    assert client.get(f"/api/reports/{rep['id']}", headers=auth(tokens["sales.manager"])).status_code == 404


def test_department_profile(client, tokens):
    h = auth(tokens["executive"])
    r = client.get("/api/departments/2", headers=h)
    assert r.status_code == 200
    d = r.json()
    assert d["department"]["name"] == "Marketing"
    assert d["employees"] and all(e["department_id"] == 2 for e in d["employees"])
    assert sum(d["status_distribution"].values()) == len([e for e in d["employees"] if e["status"]])
    assert len(d["trend"]) == 6 and all("department" in t for t in d["trend"])
    assert all(g["department_id"] == 2 for g in d["at_risk_goals"])
    # Managers only see their own department
    assert client.get("/api/departments/2", headers=auth(tokens["sales.manager"])).status_code == 403
    assert client.get("/api/departments/1", headers=auth(tokens["sales.manager"])).status_code == 200
    assert client.get("/api/departments/999", headers=h).status_code == 404


def test_employee_multi_status_filter(client, tokens):
    h = auth(tokens["executive"])
    both = client.get("/api/employees", headers=h, params={"status": "At Risk,Below Target"}).json()["employees"]
    risk = client.get("/api/employees", headers=h, params={"status": "At Risk"}).json()["employees"]
    below = client.get("/api/employees", headers=h, params={"status": "Below Target"}).json()["employees"]
    assert len(both) == len(risk) + len(below) > 0
    assert client.get("/api/employees", headers=h, params={"status": "Nope"}).status_code == 422
