"""Exercises the live tool-use loop with a mocked Anthropic client (no network, no key needed)."""
from types import SimpleNamespace

from app.ai import analyst
from app.analytics.engine import Analytics, load_dataset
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
                _block(type="tool_use", id="tu_1", name="compare_departments", input={"period": "2026-11"})])
        # Second turn: the tool result must have been sent back
        last = kwargs["messages"][-1]["content"][0]
        assert last["type"] == "tool_result" and last["tool_use_id"] == "tu_1" and not last["is_error"]
        return SimpleNamespace(stop_reason="end_turn", model="test-model", content=[
            _block(type="text", text="Marketing is lowest in 2026-11. Revenue grew 123.4% due to a reorg.")])

    monkeypatch.setattr(analyst.settings.__class__, "ai_live", property(lambda self: True))
    monkeypatch.setattr(analyst, "_client", lambda: object())
    monkeypatch.setattr(analyst, "_create", fake_create)
    with SessionLocal() as db:
        a = Analytics(load_dataset(db))
    out = analyst.ask(a, "Which department is lowest?", [], "en", "2026-11", "Organization-wide")
    assert out["mode"] == "live" and out["model"] == "test-model"
    assert out["evidence"][0]["tool"] == "compare_departments"
    # 123.4 was not in any tool result, so the grounding check must flag it.
    assert out["grounding"]["unverified"] == ["123.4"]
    assert not out["grounding"]["grounded"]


def test_tool_input_validation():
    from app.ai.tools import AnalyticsToolbox

    with SessionLocal() as db:
        tb = AnalyticsToolbox(Analytics(load_dataset(db)))
    res, err = tb.run("get_department_contributions", {"department": "Nonexistent"})
    assert err and "not found" in res["error"]
    res, err = tb.run("drop_tables", {})
    assert err
    res, err = tb.run("list_employees", {"period": "1999-01"})
    assert err and "Unknown period" in res["error"]
