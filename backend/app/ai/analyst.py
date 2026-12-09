"""AI Performance Analyst.

Live mode: Claude (Anthropic API) runs a tool-use loop over ``AnalyticsToolbox``. It only
sees structured, pre-computed, RBAC-scoped metrics returned by those tools.
Demo mode: when no API key is configured, ``demo.py`` produces clearly labelled,
template-generated answers from the same deterministic metrics. Demo output is never
presented as live AI analysis.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from ..analytics.engine import Analytics
from ..config import settings
from . import demo
from .grounding import check_grounding
from .tools import TOOL_DEFINITIONS, AnalyticsToolbox, to_json

log = logging.getLogger("nexora.ai")

MAX_TOOL_ROUNDS = 8
FALLBACK_BETA = "server-side-fallback-2026-07-01"

ANALYST_SYSTEM = """You are NEXORA's AI Performance Analyst for an organization's goal and KPI data.

Data access
- You can only see data through the provided tools. They return metrics computed by a deterministic
  analytics engine and are already restricted to the user's access scope. You have no other data.
- Call tools before answering any question about performance. Use the fewest calls that fully answer.

Numbers
- Every number you state must appear in a tool result. Copy values as given (rounding to whole numbers is fine).
- Do not calculate new numbers yourself (no sums, averages, differences, percentages or forecasts).
  If a figure is not available from a tool, say it is not available rather than estimating it.
- Always say which period a figure refers to (YYYY-MM).

Explanations
- Only explain why something happened when the tool results contain supporting evidence, for example a
  department goal falling because specific contributing individual goals fell, or an upstream dependency
  being at risk. Present such links as "the data shows" with the evidence.
- When the data does not show a cause, say so plainly and name what information would be needed
  (e.g. pipeline data, staffing changes). Never invent reasons, events, or employee circumstances.
- Treat anomalies as statistical signals that warrant review, not as proof of a problem.

Recommendations
- Recommendations must follow from the evidence. Keep them specific and actionable (who, what, when).

Style
- Write for executives: lead with the direct answer, then short bullets with evidence. Plain markdown,
  no tables unless asked, no headings for short answers. Use employee and department names as given.
- Status vocabulary: Exceeded (>=105%), Achieved (>=100%), On Track (>=90%), At Risk (>=75%), Below Target (<75%).
"""


class AIUnavailable(Exception):
    """Raised when the live provider fails; message is safe to show to users."""


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=2, timeout=120)


def _create(client: anthropic.Anthropic, **kwargs) -> Any:
    """Create a message, with server-side refusal fallbacks when enabled."""
    if settings.ai_use_fallbacks:
        return client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
    return client.messages.create(**kwargs)


def _call(client: anthropic.Anthropic, **kwargs) -> Any:
    try:
        return _create(client, **kwargs)
    except anthropic.AuthenticationError:
        raise AIUnavailable("The AI provider rejected the configured API key.") from None
    except anthropic.PermissionDeniedError:
        raise AIUnavailable("The API key does not have permission to use the configured model.") from None
    except anthropic.NotFoundError:
        raise AIUnavailable(f"The configured AI model '{settings.ai_model}' was not found.") from None
    except anthropic.RateLimitError:
        raise AIUnavailable("The AI provider is rate limiting requests. Please try again shortly.") from None
    except anthropic.BadRequestError as exc:
        log.warning("AI bad request: %s", exc)
        if "credit balance" in str(exc).lower():
            raise AIUnavailable(
                "The Anthropic account has no API credit. Add credit in the Claude Console "
                "(Settings → Billing), or remove ANTHROPIC_API_KEY to use demo mode."
            ) from None
        raise AIUnavailable("The AI request was rejected by the provider. See the server log for details.") from None
    except anthropic.APIStatusError as exc:
        log.warning("AI API error %s", exc.status_code)
        raise AIUnavailable("The AI provider returned an error. Please try again.") from None
    except anthropic.APIConnectionError:
        raise AIUnavailable("Could not reach the AI provider (network error).") from None


def _text(response: Any) -> str:
    return "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()


def _scope_note(scope_label: str, lang: str, period: str | None) -> str:
    lang_line = ("Respond in Modern Standard Arabic. Keep employee names, codes and periods as given."
                 if lang == "ar" else "Respond in English.")
    return (f"Context: the user's data scope is {scope_label}. Default period if the user does not specify one: "
            f"{period or 'latest available'}. {lang_line}")


def ask(analytics: Analytics, question: str, history: list[dict], lang: str, period: str | None,
        scope_label: str) -> dict:
    """Answer a natural-language question. Returns answer, mode, evidence and grounding report."""
    toolbox = AnalyticsToolbox(analytics)
    if not settings.ai_live:
        return demo.answer(toolbox, question, lang, period)

    client = _client()
    messages: list[dict] = []
    for turn in history[-8:]:
        if turn.get("role") in ("user", "assistant") and isinstance(turn.get("content"), str) and turn["content"].strip():
            messages.append({"role": turn["role"], "content": turn["content"][:4000]})
    # Messages must alternate and start with a user turn.
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    if messages and messages[-1]["role"] == "user":
        messages.pop()
    messages.append({"role": "user", "content": f"{_scope_note(scope_label, lang, period)}\n\nQuestion: {question}"})

    evidence: list[dict] = []
    response = None
    for _ in range(MAX_TOOL_ROUNDS):
        response = _call(client, model=settings.ai_model, max_tokens=16000, system=ANALYST_SYSTEM,
                         tools=TOOL_DEFINITIONS, messages=messages, output_config={"effort": settings.ai_effort})
        if response.stop_reason == "refusal":
            return _result("live", "The AI model declined to answer this request.", evidence, response)
        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue
        tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_uses:
            break
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for tu in tool_uses:
            data, is_error = toolbox.run(tu.name, tu.input if isinstance(tu.input, dict) else {})
            evidence.append({"tool": tu.name, "input": tu.input, "result": data, "error": is_error})
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": to_json(data), "is_error": is_error})
        messages.append({"role": "user", "content": results})
    else:
        log.info("AI analyst hit the tool-round limit")

    answer = _text(response) if response is not None else ""
    if response is not None and response.stop_reason == "max_tokens":
        answer += "\n\n_(Answer truncated.)_"
    return _result("live", answer or "No answer was produced.", evidence, response)


def _result(mode: str, answer: str, evidence: list[dict], response: Any | None) -> dict:
    return {
        "mode": mode,
        "model": getattr(response, "model", settings.ai_model) if response is not None else None,
        "answer": answer,
        "evidence": [{"tool": e["tool"], "input": e["input"], "error": e["error"], "result": e["result"]} for e in evidence],
        "grounding": check_grounding(answer, [e["result"] for e in evidence]),
    }


# --------------------------------------------------------------------------- report insights

INSIGHT_SCHEMA = {
    "type": "object",
    "properties": {
        "executive_summary": {"type": "string"},
        "insights": {"type": "array", "items": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "detail": {"type": "string"},
                           "evidence": {"type": "string"},
                           "severity": {"type": "string", "enum": ["positive", "neutral", "attention", "critical"]}},
            "required": ["title", "detail", "evidence", "severity"], "additionalProperties": False}},
        "recommendations": {"type": "array", "items": {
            "type": "object",
            "properties": {"action": {"type": "string"}, "rationale": {"type": "string"}, "owner": {"type": "string"},
                           "priority": {"type": "string", "enum": ["high", "medium", "low"]}},
            "required": ["action", "rationale", "owner", "priority"], "additionalProperties": False}},
        "data_limitations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["executive_summary", "insights", "recommendations", "data_limitations"],
    "additionalProperties": False,
}

REPORT_SYSTEM = ANALYST_SYSTEM + """
Task: write the narrative sections of a performance report from the verified metrics packet in the user
message. Produce 4-7 insights and 3-6 recommendations. Each insight's "evidence" field must cite the exact
figures from the packet it relies on. List any questions the data cannot answer in data_limitations.
"""


def report_insights(packet: dict, lang: str, scope_label: str) -> dict:
    if not settings.ai_live:
        return demo.report_insights(packet, lang)
    client = _client()
    lang_line = "Write all text in Modern Standard Arabic." if lang == "ar" else "Write all text in English."
    response = _call(
        client, model=settings.ai_model, max_tokens=16000, system=REPORT_SYSTEM,
        output_config={"effort": settings.ai_effort, "format": {"type": "json_schema", "schema": INSIGHT_SCHEMA}},
        messages=[{"role": "user", "content": f"Scope: {scope_label}. {lang_line}\n\nVerified metrics packet (JSON):\n"
                                              f"{to_json(packet)}"}],
    )
    if response.stop_reason == "refusal":
        raise AIUnavailable("The AI model declined to generate insights for this report.")
    try:
        data = json.loads(_text(response))
    except json.JSONDecodeError:
        raise AIUnavailable("The AI returned an unreadable response. Please try again.") from None
    text_blob = " ".join([data.get("executive_summary", "")]
                         + [f"{i['detail']} {i['evidence']}" for i in data.get("insights", [])]
                         + [f"{r['action']} {r['rationale']}" for r in data.get("recommendations", [])])
    data["mode"] = "live"
    data["model"] = getattr(response, "model", settings.ai_model)
    data["grounding"] = check_grounding(text_blob, [packet])
    return data
