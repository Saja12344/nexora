"""Programme timeline, risk signals and the AI coaching features (demo + mocked live)."""
import json
from types import SimpleNamespace

import pytest

from app.ai import analyst, coach, evals
from app.db import SessionLocal
from app.models import Task

from .conftest import PASSWORDS, auth


@pytest.fixture(scope="module")
def tokens(client):
    """Fresh demo data for this module (other test modules modify tasks), then fresh logins."""
    from app.seed import seed

    with SessionLocal() as db:
        seed(db, force=True)
    out = {}
    for email, pwd in PASSWORDS.items():
        out[email.split("@")[0]] = client.post("/api/auth/login", json={"email": email, "password": pwd}).json()["token"]
    return out


def _live(monkeypatch, payload):
    """Pretend live mode is on and make the model return ``payload`` as structured JSON."""
    seen = []

    def fake_create(_client, **kwargs):
        seen.append(kwargs)
        assert kwargs["output_config"]["format"]["type"] == "json_schema"
        return SimpleNamespace(stop_reason="end_turn", model="test-model",
                               content=[SimpleNamespace(type="text", text=json.dumps(payload, ensure_ascii=False))])

    monkeypatch.setattr(analyst.settings.__class__, "ai_live", property(lambda self: True))
    monkeypatch.setattr(analyst, "_client", lambda: object())
    monkeypatch.setattr(analyst, "_create", fake_create)
    return seen


def test_timeline_is_consistent(client, tokens):
    tl = client.get("/api/timeline", headers=auth(tokens["fahad"])).json()
    p, pr = tl["project"], tl["progress"]
    assert p["days_total"] == 70 and p["days_elapsed"] == 30 and p["days_left"] == 40
    assert pr["total"] == sum(m["total"] for m in tl["milestones"])
    assert pr["done"] == sum(m["done"] for m in tl["milestones"])
    assert [m["status"] for m in tl["milestones"]] == ["late", "at_risk", "upcoming", "upcoming"]
    # burn-up ends at today's numbers and never goes down
    assert tl["burnup"][-1]["done"] == pr["done"] and tl["burnup"][-1]["scope"] == pr["total"]
    dones = [d["done"] for d in tl["burnup"]]
    assert dones == sorted(dones)
    assert p["on_track"] is False and p["forecast_gap_days"] > 0


def test_project_and_milestones_lead_only(client, tokens):
    body = {"name": "X", "goal": None, "start_date": "2026-01-01", "end_date": "2026-03-01"}
    assert client.put("/api/project", json=body, headers=auth(tokens["fahad"])).status_code == 403
    bad = {**body, "end_date": "2025-12-01"}
    assert client.put("/api/project", json=bad, headers=auth(tokens["lead"])).status_code == 422
    r = client.post("/api/milestones", json={"title": "Beta", "due_date": "2027-02-01"}, headers=auth(tokens["lead"]))
    assert r.status_code == 201
    mid = next(m["id"] for m in r.json()["milestones"] if m["title"] == "Beta")
    t = client.post("/api/tasks", json={"title": "Beta task", "category": "other", "milestone_id": mid},
                    headers=auth(tokens["lead"])).json()
    assert t["milestone_id"] == mid
    assert [x["id"] for x in client.get(f"/api/tasks?milestone={mid}", headers=auth(tokens["lead"])).json()] == [t["id"]]
    assert client.delete(f"/api/milestones/{mid}", headers=auth(tokens["lead"])).status_code == 204
    assert client.get(f"/api/tasks/{t['id']}", headers=auth(tokens["lead"])).json()["milestone_id"] is None
    client.delete(f"/api/tasks/{t['id']}", headers=auth(tokens["lead"]))


def test_insights_demo_are_grounded(client, tokens):
    r = client.get("/api/ai/insights?lang=ar", headers=auth(tokens["reem"])).json()
    assert r["mode"] == "demo" and r["notice"]
    kinds = [i["kind"] for i in r["insights"]]
    assert kinds[0] == "forecast_late" and "milestone_late" in kinds and "overdue_tasks" in kinds
    from app.ai.grounding import check_grounding
    for i in r["insights"]:
        assert check_grounding(f"{i['title']} {i['advice']}", [i["facts"]])["grounded"], i


def test_plan_demo_and_owner_suggestion(client, tokens):
    unowned = next(t for t in client.get("/api/tasks?assignee=none", headers=auth(tokens["lead"])).json()
                   if t["category"] == "identity")
    r = client.post(f"/api/ai/tasks/{unowned['id']}/plan?lang=en", headers=auth(tokens["fahad"])).json()
    assert r["mode"] == "demo"
    plan = r["plan"]
    assert len(plan["steps"]) >= 3 and plan["subtasks"] and plan["done_when"]
    assert plan["suggested_owner"] == "فهد العتيبي" and plan["suggested_owner_id"]
    assert client.post("/api/ai/tasks/99999/plan", headers=auth(tokens["fahad"])).status_code == 404


def test_plan_live_drops_invented_owner(client, monkeypatch):
    _live(monkeypatch, {"summary": "s", "steps": [{"title": "a", "detail": "b"}],
                        "subtasks": [{"title": "x", "category": "development"}, {"title": "y", "category": "nonsense"}],
                        "risks": ["r"], "done_when": ["d"], "suggested_owner": "Someone Invented",
                        "owner_reason": "made up"})
    with SessionLocal() as db:
        task = db.query(Task).filter(Task.assignee_id.is_(None)).first()
        out = coach.plan_task(db, task, "en")
    assert out["mode"] == "live" and out["model"] == "test-model"
    assert out["plan"]["suggested_owner"] is None and out["plan"]["owner_reason"] == ""
    assert [s["title"] for s in out["plan"]["subtasks"]] == ["x"]


def test_suggest_task_demo_and_live(client, tokens, monkeypatch):
    r = client.post("/api/ai/suggest-task", json={"title": "اختبار صفحة الدفع", "lang": "ar"},
                    headers=auth(tokens["fahad"])).json()
    assert r["mode"] == "demo" and r["category"] == "testing" and r["milestone_id"]
    _live(monkeypatch, {"category": "research", "owner": "ريم القحطاني", "milestone": "nope", "reason": "ok"})
    with SessionLocal() as db:
        out = coach.suggest_task(db, "Talk to 5 shop owners", None, "en")
    assert out["category"] == "research" and out["assignee_id"] and out["milestone_id"] is None


def test_insights_live_falls_back_when_numbers_are_invented(client, monkeypatch):
    coach._insight_cache.clear()
    with SessionLocal() as db:
        ids = [s["id"] for s in coach.signals_svc.detect(db)]
        _live(monkeypatch, {"insights": [{"id": ids[0], "title": "We are 99 days late", "advice": "Panic."},
                                         {"id": ids[1], "title": "Close the late milestone", "advice": "Finish it first."}]})
        out = coach.insights(db, "en")
    assert out["insights"][0].get("fallback") is True and "99" not in out["insights"][0]["title"]
    assert out["insights"][1]["title"] == "Close the late milestone"
    coach._insight_cache.clear()


def test_assistant_uses_page_context(client, tokens):
    task = client.get("/api/tasks?status=doing", headers=auth(tokens["lead"])).json()[0]
    r = client.post("/api/ai/ask", json={"question": "كيف أحل هذه المهمة؟", "lang": "ar",
                                         "context": {"page": "tasks", "task_id": task["id"]}},
                    headers=auth(tokens["lead"])).json()
    assert task["title"] in r["answer"] and r["evidence"][0]["tool"] == "get_task"
    assert r["follow_ups"]
    r = client.post("/api/ai/ask", json={"question": "Will we hit the goal on time?", "lang": "en"},
                    headers=auth(tokens["lead"])).json()
    assert "Forecast finish" in r["answer"] and r["grounding"]["grounded"]


def test_classifier_eval_baseline():
    result = evals.evaluate(evals.demo_classifier)
    assert result["accuracy"] >= 0.8, result["errors"]
