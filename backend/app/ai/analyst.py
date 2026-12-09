"""AI team assistant.

Live mode: Claude (Anthropic API) runs a tool-use loop over ``TeamToolbox``. It only sees
structured facts computed by ``services.team`` through those read-only tools.
Demo mode: when no API key is configured, ``demo.py`` produces clearly labelled,
template-generated answers from the same facts. Demo output is never presented as live AI.
"""
from __future__ import annotations

import logging
from typing import Any

import anthropic

from sqlalchemy.orm import Session

from ..config import settings
from . import demo
from .grounding import check_grounding
from .tools import TOOL_DEFINITIONS, TeamToolbox, to_json

log = logging.getLogger("nexora.ai")

MAX_TOOL_ROUNDS = 8
FALLBACK_BETA = "server-side-fallback-2026-07-01"

ANALYST_SYSTEM = """You are NEXORA's assistant for a small product/tech team (identity & design, research,
writing, development, testing). You help the team lead and members see who is doing what.

Data access
- You can only see data through the provided tools. They return facts computed from the team's task
  list. You have no other data. Call tools before answering any question about the team or its tasks.

Numbers and facts
- Every number you state must appear in a tool result. Do not calculate new numbers yourself.
- Only mention tasks, people and dates that appear in tool results. Never invent tasks, reasons or
  personal circumstances. If the data does not show why something is late, say so.

Recommendations
- Suggestions (e.g. who could take an unassigned task) must follow from the data, such as current
  workload or the areas a person already works in. Present them as suggestions for the lead to decide.

Style
- Short and plain. Lead with the direct answer, then a few bullets. Use names and task titles as given.
- Status words: todo = not started, doing = in progress, done = finished. Overdue = open and past its due date.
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


def _context_note(user_name: str, lang: str) -> str:
    lang_line = ("Respond in Modern Standard Arabic. Keep names and task titles as given."
                 if lang == "ar" else "Respond in English. Keep names and task titles as given.")
    return f"Context: the person asking is {user_name}. {lang_line}"


def ask(db: Session, question: str, history: list[dict], lang: str, user_name: str) -> dict:
    """Answer a natural-language question about the team. Returns answer, mode, evidence and grounding."""
    toolbox = TeamToolbox(db)
    if not settings.ai_live:
        return demo.answer(toolbox, question, lang)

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
    messages.append({"role": "user", "content": f"{_context_note(user_name, lang)}\n\nQuestion: {question}"})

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
        log.info("AI assistant hit the tool-round limit")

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
