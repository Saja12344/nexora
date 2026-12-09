"""Free-tier (OpenAI-compatible) provider, usage limits and demo fallback. No network: the HTTP call is mocked."""
import json

import pytest

from app.ai import analyst, coach, providers, quota
from app.config import settings

from .conftest import auth


@pytest.fixture
def compat(monkeypatch):
    """Switch the app to an OpenAI-compatible provider and capture the payloads it sends."""
    sent: list[dict] = []
    replies: list = []

    def fake_post(self, payload):
        sent.append(dict(payload))
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(settings.__class__, "ai_key_present", property(lambda self: True))
    monkeypatch.setattr(analyst, "_client", lambda: providers.OpenAICompatClient("https://example.invalid/v1", "k"))
    monkeypatch.setattr(providers.OpenAICompatClient, "_post", fake_post)
    monkeypatch.setattr(providers.OpenAICompatClient, "RETRY_DELAYS", (0, 0))
    coach._insight_cache.clear()
    quota.reset()
    saved = (quota.limits.user_daily, quota.limits.daily_requests, quota.limits.minute_requests)
    yield sent, replies
    quota.limits.user_daily, quota.limits.daily_requests, quota.limits.minute_requests = saved
    quota.reset()


def _msg(content=None, tool_calls=None, finish="stop"):
    return {"model": "free-model", "choices": [{"finish_reason": finish,
                                                "message": {"role": "assistant", "content": content, "tool_calls": tool_calls}}]}


def test_message_translation_round_trip():
    msgs = providers.to_openai_messages("sys", [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": [providers.SimpleNamespace(type="text", text="checking"),
                                          providers.SimpleNamespace(type="tool_use", id="c1", name="get_timeline", input={})]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "{}"}]},
    ])
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool"]
    assert msgs[2]["tool_calls"][0]["function"]["name"] == "get_timeline"
    assert msgs[3]["tool_call_id"] == "c1"
    resp = providers.from_openai(_msg("```json\n{\"a\": 1}\n```"), structured=True)
    assert json.loads(resp.content[0].text) == {"a": 1} and resp.stop_reason == "end_turn"


def test_tool_loop_runs_on_free_provider(client, tokens, compat):
    sent, replies = compat
    replies += [
        _msg(tool_calls=[{"id": "c1", "type": "function", "function": {"name": "get_timeline", "arguments": "{}"},
                          "extra_content": {"google": {"thought_signature": "sig-1"}}}],
             finish="tool_calls"),
        _msg("We are behind the needed pace."),
    ]
    r = client.post("/api/ai/ask", json={"question": "Will we make it?", "lang": "en"}, headers=auth(tokens["lead"]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "live" and body["model"] == "free-model"
    assert body["evidence"][0]["tool"] == "get_timeline"
    assert sent[0]["tools"][0]["type"] == "function"
    assert sent[1]["messages"][-1]["role"] == "tool"
    # Gemini's thought signature is sent back with the function call.
    assert sent[1]["messages"][-2]["tool_calls"][0]["extra_content"] == {"google": {"thought_signature": "sig-1"}}
    assert all(p["max_tokens"] <= settings.ai_max_tokens for p in sent)


def test_structured_plan_retries_with_json_object(client, tokens, compat):
    sent, replies = compat
    plan = {"summary": "s", "steps": [{"title": "a", "detail": "b"}], "subtasks": [], "risks": [],
            "done_when": ["x"], "suggested_owner": None, "owner_reason": ""}
    replies += [providers.ProviderError(400, "json_schema not supported"), _msg(json.dumps(plan))]
    r = client.post("/api/ai/tasks/1/plan?lang=en", headers=auth(tokens["lead"]))
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "live"
    assert sent[0]["response_format"]["type"] == "json_schema"
    assert sent[1]["response_format"] == {"type": "json_object"}


def test_user_daily_limit_falls_back_to_demo(client, tokens, compat):
    _, replies = compat
    quota.limits.user_daily = 1
    replies.append(_msg("live answer"))
    h = auth(tokens["fahad"])
    first = client.post("/api/ai/ask", json={"question": "Who is overloaded?", "lang": "ar"}, headers=h).json()
    second = client.post("/api/ai/ask", json={"question": "Who is overloaded?", "lang": "ar"}, headers=h).json()
    assert first["mode"] == "live"
    assert second["mode"] == "demo" and second["limited"] and "حصتك" in second["notice"]
    st = client.get("/api/ai/status", headers=h).json()
    assert st["usage"]["user_remaining_today"] == 0
    # Another person still has their allowance.
    replies.append(_msg("live answer"))
    other = client.post("/api/ai/ask", json={"question": "Who is overloaded?", "lang": "en"}, headers=auth(tokens["reem"]))
    assert other.json()["mode"] == "live"


def test_provider_429_and_server_limit_fall_back_to_demo(client, tokens, compat):
    _, replies = compat
    replies += [providers.ProviderError(429, "quota")] * 3  # first try + 2 retries
    r = client.post("/api/ai/suggest-task", json={"title": "Write the FAQ page", "lang": "en"},
                    headers=auth(tokens["lead"]))
    assert r.status_code == 200 and r.json()["mode"] == "demo" and r.json()["limited"]
    # The failed attempt is refunded to the person.
    assert client.get("/api/ai/status", headers=auth(tokens["lead"])).json()["usage"]["user_used_today"] == 0

    quota.limits.minute_requests = 0
    quota.limits.daily_requests = 1
    replies.append(_msg(json.dumps({"insights": []})))
    client.get("/api/ai/insights?lang=en", headers=auth(tokens["lead"]))  # uses the one request
    coach._insight_cache.clear()
    r = client.get("/api/ai/insights?lang=en", headers=auth(tokens["lead"]))
    assert r.status_code == 200 and r.json()["mode"] == "demo" and r.json()["limited"]
    assert all(i["title"] for i in r.json()["insights"])


def test_grounding_accepts_worded_dates_from_the_data_only():
    from app.ai.grounding import check_grounding
    ev = [{"end_date": "2027-01-18", "remaining": 16}]
    assert check_grounding("الموعد (18 يناير 2027) وباقي 16 مهمة", ev)["grounded"]
    assert check_grounding("Deadline: January 18, 2027.", ev)["grounded"]
    assert check_grounding("الموعد 19 يناير 2027", ev)["unverified"] == ["19", "2027"]


def test_retries_overload_then_uses_fallback_model(client, tokens, compat, monkeypatch):
    sent, replies = compat
    monkeypatch.setattr(settings.__class__, "ai_model_fallbacks", property(lambda self: ["backup-model"]), raising=False)
    busy = providers.ProviderError(503, "high demand")
    replies += [busy, busy, busy, _msg(json.dumps({"category": "writing", "owner": None, "milestone": None, "reason": "ok"}))]
    r = client.post("/api/ai/suggest-task", json={"title": "Write the FAQ page", "lang": "en"}, headers=auth(tokens["lead"]))
    assert r.json()["mode"] == "live"
    assert [p["model"] for p in sent] == [settings.ai_model] * 3 + ["backup-model"]
