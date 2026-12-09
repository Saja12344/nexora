"""Exercises the live tool-use loop with a mocked Anthropic client (no network, no key needed)."""
from types import SimpleNamespace

from app.ai import analyst
from app.ai.tools import TeamToolbox
from app.db import SessionLocal


def _block(**kw):
    return SimpleNamespace(**kw)


def test_live_loop_runs_tools_and_flags_unverified_numbers(client, monkeypatch):
    calls = []

    def fake_create(_client, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            assert kwargs["tools"] and kwargs["model"]
            return SimpleNamespace(stop_reason="tool_use", model="test-model", content=[
                _block(type="tool_use", id="tu_1", name="list_tasks", input={"overdue": True})])
        last = kwargs["messages"][-1]["content"][0]
        assert last["type"] == "tool_result" and last["tool_use_id"] == "tu_1" and not last["is_error"]
        return SimpleNamespace(stop_reason="end_turn", model="test-model", content=[
            _block(type="text", text="3 tasks are overdue. The team is 47 days behind.")])

    monkeypatch.setattr(analyst.settings.__class__, "ai_live", property(lambda self: True))
    monkeypatch.setattr(analyst, "_client", lambda: object())
    monkeypatch.setattr(analyst, "_create", fake_create)
    with SessionLocal() as db:
        out = analyst.ask(db, "What is overdue?", [], "en", "Test User")
    assert out["mode"] == "live" and out["model"] == "test-model"
    assert out["evidence"][0]["tool"] == "list_tasks"
    assert out["grounding"]["unverified"] == ["47"]


def test_tool_input_validation(client):
    with SessionLocal() as db:
        tb = TeamToolbox(db)
        res, err = tb.run("get_member", {"name": "Nobody Here"})
        assert err and "No member" in res["error"]
        res, err = tb.run("drop_tables", {})
        assert err
        res, err = tb.run("list_tasks", {"status": "archived"})
        assert err
