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
from . import coach, demo, quota
from .grounding import check_grounding
from .providers import OpenAICompatClient, ProviderError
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

Timeline and goal
- The team works toward one programme goal with a fixed end date and milestones. Use get_timeline for
  "will we make it", "how much is left", milestones and deadlines.

Recommendations and how-to advice
- Suggestions about people (e.g. who could take a task) must follow from the data: current workload or
  the areas a person already works in. Present them as suggestions for the lead to decide.
- Use get_risks before advising on priorities or "what should we do".
- When asked how to approach or solve a task, call get_task, then give concrete steps from good delivery
  practice for that kind of work, tied to the task's context (deadline, milestone, dependencies). These
  steps are your suggestions: do not attach invented estimates or numbers to them.

Context
- The first line of the user's message says which page and task they are looking at. "This task" or
  "it" refers to that task.

Style
- Short and plain. Lead with the direct answer, then a few bullets. Use names and task titles as given.
- Write for people, not developers: never show raw field names, ids or JSON values (say "behind schedule",
  not "on_track: false").
- Status words: todo = not started, doing = in progress, done = finished. Overdue = open and past its due date.
"""


class AIUnavailable(Exception):
    """Raised when the live provider fails; message is safe to show to users."""


class LimitReached(AIUnavailable):
    """The app's own request limit (per minute or per day) was reached."""


def _client() -> Any:
    if settings.ai_provider != "anthropic":
        return OpenAICompatClient(settings.ai_base_url or "", settings.ai_api_key or "")
    return anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=2, timeout=120)


def _create(client: Any, **kwargs) -> Any:
    """Create a message, with server-side refusal fallbacks when enabled."""
    if isinstance(client, OpenAICompatClient):
        return client.create(**kwargs)
    if settings.ai_use_fallbacks:
        return client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
    return client.messages.create(**kwargs)


# Last provider failure (status + short message, never the key) for the lead's status view.
last_error: dict | None = None


def _provider_error(exc: ProviderError) -> AIUnavailable:
    global last_error
    log.warning("AI provider error %s: %s", exc.status, str(exc)[:300])
    last_error = {"status": exc.status, "detail": " ".join(str(exc).split())[:300]}
    body = str(exc).lower()
    if exc.status in (401, 403) or (exc.status == 400 and ("api key" in body or "api_key" in body)):
        return AIUnavailable("The AI provider rejected the configured API key.")
    if exc.status == 404:
        return AIUnavailable(f"The configured AI model '{settings.ai_model}' was not found at the provider.")
    if exc.status == 429:
        return LimitReached("The free AI quota at the provider is used up for now.")
    if exc.status is None:
        return AIUnavailable("Could not reach the AI provider (network error).")
    return AIUnavailable("The AI provider returned an error. Please try again.")


def _call(client: Any, **kwargs) -> Any:
    blocked = quota.take_request()
    if blocked:
        raise LimitReached("The app's AI request limit for this " + ("minute" if blocked == "minute" else "day")
                           + " was reached.")
    try:
        return _create(client, **kwargs)
    except ProviderError as exc:
        raise _provider_error(exc) from None
    except anthropic.AuthenticationError:
        raise AIUnavailable("The AI provider rejected the configured API key.") from None
    except anthropic.PermissionDeniedError:
        raise AIUnavailable("The API key does not have permission to use the configured model.") from None
    except anthropic.NotFoundError:
        raise AIUnavailable(f"The configured AI model '{settings.ai_model}' was not found.") from None
    except anthropic.RateLimitError:
        raise LimitReached("The AI provider is rate limiting requests. Please try again shortly.") from None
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


PAGES = {"home": "the home overview", "tasks": "the task board", "team": "the team page",
         "assistant": "the assistant page", "timeline": "the goal & milestones page"}


def _context_note(user_name: str, lang: str, context: dict | None = None) -> str:
    lang_line = ("Respond in Modern Standard Arabic. Keep names and task titles as given."
                 if lang == "ar" else "Respond in English. Keep names and task titles as given.")
    ctx = context or {}
    where = PAGES.get(str(ctx.get("page")), "the app")
    task = ctx.get("task")
    task_line = f' They have task #{task["id"]} “{task["title"]}” open.' if task else ""
    return f"Context: the person asking is {user_name}, looking at {where}.{task_line} {lang_line}"


def ask(db: Session, question: str, history: list[dict], lang: str, user_name: str,
        context: dict | None = None) -> dict:
    """Answer a natural-language question about the team. Returns answer, mode, evidence and grounding."""
    toolbox = TeamToolbox(db)
    context = _resolve_context(db, context)
    if not settings.ai_live:
        return demo.answer(toolbox, question, lang, context)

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
    messages.append({"role": "user", "content": f"{_context_note(user_name, lang, context)}\n\nQuestion: {question}"})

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
    result = _result("live", answer or "No answer was produced.", evidence, response)
    result["follow_ups"] = coach.follow_ups(demo.detect_intent(question), lang, bool(context.get("task")))
    return result


def _resolve_context(db: Session, context: dict | None) -> dict:
    """Keep only what we can verify: a known page name and a task that exists."""
    from ..models import Task

    ctx = dict(context or {})
    out: dict = {"page": ctx.get("page") if ctx.get("page") in PAGES else None, "task": None}
    tid = ctx.get("task_id")
    if isinstance(tid, int):
        t = db.get(Task, tid)
        if t:
            out["task"] = {"id": t.id, "title": t.title}
    return out


def _result(mode: str, answer: str, evidence: list[dict], response: Any | None) -> dict:
    return {
        "mode": mode,
        "model": getattr(response, "model", settings.ai_model) if response is not None else None,
        "answer": answer,
        "evidence": [{"tool": e["tool"], "input": e["input"], "error": e["error"], "result": e["result"]} for e in evidence],
        "grounding": check_grounding(answer, [e["result"] for e in evidence]),
    }
