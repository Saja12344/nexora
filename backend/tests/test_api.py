from tests.conftest import auth


def _me(client, token):
    return client.get("/api/auth/me", headers=auth(token)).json()


def test_requires_auth(client):
    assert client.get("/api/tasks").status_code == 401
    assert client.get("/api/summary", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_bad_login(client):
    assert client.post("/api/auth/login", json={"email": "lead@nexora.demo", "password": "wrong"}).status_code == 401


def test_summary_counts_are_consistent(client, tokens):
    d = client.get("/api/summary", headers=auth(tokens["fahad"])).json()
    tot = d["totals"]
    assert tot["total"] == 26 and tot["todo"] + tot["doing"] + tot["done"] == tot["total"]
    assert sum(c["total"] for c in d["categories"]) == tot["total"]
    assert d["unassigned"] == len(d["unassigned_tasks"]) == 5
    assert tot["overdue"] == len(d["overdue_tasks"]) == 3
    assigned = sum(m["total"] for m in d["members"])
    unassigned_all = len(client.get("/api/tasks", headers=auth(tokens["lead"]), params={"assignee": "none"}).json())
    assert assigned + unassigned_all == tot["total"]
    assert d["members"][0]["role"] == "lead"


def test_everyone_sees_all_tasks_and_filters_work(client, tokens):
    h = auth(tokens["reem"])
    all_tasks = client.get("/api/tasks", headers=h).json()
    assert len(all_tasks) == 26
    ident = client.get("/api/tasks", headers=h, params={"category": "identity", "status": "done"}).json()
    assert ident and all(t["category"] == "identity" and t["status"] == "done" for t in ident)
    mine = client.get("/api/tasks", headers=h, params={"assignee": "me"}).json()
    me = _me(client, tokens["reem"])
    assert mine and all(t["assignee_id"] == me["id"] for t in mine)
    assert all(t["overdue"] for t in client.get("/api/tasks", headers=h, params={"overdue": True}).json())
    assert client.get("/api/tasks", headers=h, params={"assignee": "x"}).status_code == 422


def test_member_updates_own_task_and_history_is_logged(client, tokens):
    h = auth(tokens["fahad"])
    me = _me(client, tokens["fahad"])
    task = next(t for t in client.get("/api/tasks", headers=h, params={"assignee": "me", "status": "todo"}).json())
    r = client.patch(f"/api/tasks/{task['id']}", headers=h, json={"status": "doing"})
    assert r.status_code == 200 and r.json()["status"] == "doing"
    r = client.patch(f"/api/tasks/{task['id']}", headers=h, json={"status": "done"})
    body = r.json()
    assert body["status"] == "done" and body["completed_at"]
    last = body["activity"][0]
    assert last["action"] == "status" and last["to"] == "done" and last["user_id"] == me["id"]


def test_member_cannot_touch_others_tasks_or_assign(client, tokens):
    h = auth(tokens["fahad"])
    me = _me(client, tokens["fahad"])
    reem = _me(client, tokens["reem"])
    other = next(t for t in client.get("/api/tasks", headers=h).json() if t["assignee_id"] not in (None, me["id"]))
    assert client.patch(f"/api/tasks/{other['id']}", headers=h, json={"status": "done"}).status_code == 403
    mine = client.get("/api/tasks", headers=h, params={"assignee": "me"}).json()[0]
    assert client.patch(f"/api/tasks/{mine['id']}", headers=h, json={"assignee_id": reem["id"]}).status_code == 403
    assert client.post("/api/tasks", headers=h, json={"title": "X task", "category": "other",
                                                      "assignee_id": reem["id"]}).status_code == 403
    assert client.delete(f"/api/tasks/{mine['id']}", headers=h).status_code == 403
    assert client.post("/api/members", headers=h, json={"name": "New", "email": "n@x.io", "password": "abcdefgh1"}).status_code == 403


def test_member_can_create_own_task_and_claim_unassigned(client, tokens):
    h = auth(tokens["reem"])
    me = _me(client, tokens["reem"])
    r = client.post("/api/tasks", headers=h, json={"title": "Card sorting study", "category": "research",
                                                   "assignee_id": me["id"], "due_date": "2030-01-15"})
    assert r.status_code == 201 and r.json()["assignee_id"] == me["id"] and r.json()["created_by"] == me["name"]
    free = client.get("/api/tasks", headers=h, params={"assignee": "none"}).json()[0]
    r = client.post(f"/api/tasks/{free['id']}/claim", headers=h)
    assert r.status_code == 200 and r.json()["assignee_id"] == me["id"]
    # Someone else cannot take it now
    assert client.post(f"/api/tasks/{free['id']}/claim", headers=auth(tokens["fahad"])).status_code == 409


def test_lead_full_control(client, tokens):
    h = auth(tokens["lead"])
    fahad = _me(client, tokens["fahad"])
    r = client.post("/api/tasks", headers=h, json={"title": "Brand animation", "category": "identity",
                                                   "assignee_id": fahad["id"]})
    tid = r.json()["id"]
    assert r.status_code == 201
    assert {a["action"] for a in r.json()["activity"]} == {"created", "assigned"}
    assert client.patch(f"/api/tasks/{tid}", headers=h, json={"assignee_id": None}).json()["assignee_id"] is None
    assert client.patch(f"/api/tasks/{tid}", headers=h, json={"assignee_id": 9999}).status_code == 422
    assert client.delete(f"/api/tasks/{tid}", headers=h).status_code == 204
    assert client.get(f"/api/tasks/{tid}", headers=h).status_code == 404
    r = client.post("/api/members", headers=h, json={"name": "Sami Test", "email": "sami@team.io", "title": "QA",
                                                     "password": "abcdefgh1"})
    assert r.status_code == 201
    assert client.post("/api/members", headers=h, json={"name": "Dup", "email": "sami@team.io",
                                                        "password": "abcdefgh1"}).status_code == 409
    assert client.delete(f"/api/members/{r.json()['id']}", headers=h).status_code == 204


def test_ai_demo_mode_is_labelled_and_grounded(client, tokens):
    h = auth(tokens["reem"])
    for q, lang in [("مين خلص الهوية؟", "ar"), ("Which tasks are overdue?", "en"), ("who has the most tasks", "en"),
                    ("Give me a summary", "en"), ("وش المهام اللي بدون مسؤول؟", "ar")]:
        r = client.post("/api/ai/ask", headers=h, json={"question": q, "lang": lang})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["mode"] == "demo" and d["notice"]
        assert d["grounding"]["grounded"], (q, d["grounding"])
        assert d["evidence"]
