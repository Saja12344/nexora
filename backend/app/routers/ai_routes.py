from __future__ import annotations

import logging
from typing import Callable, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai import analyst, coach, quota
from ..auth import current_user
from ..config import demo_mode, settings
from ..db import get_db
from ..models import Task, User

log = logging.getLogger("nexora.ai.routes")

router = APIRouter(prefix="/api/ai", tags=["ai"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class AskContext(BaseModel):
    page: str | None = Field(default=None, max_length=24)
    task_id: int | None = None


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    lang: Literal["en", "ar"] = "en"
    context: AskContext | None = None


class SuggestIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    lang: Literal["en", "ar"] = "en"


LIMIT_TXT = {
    "user": {"ar": "استهلكت حصتك اليومية من الذكاء الاصطناعي المجاني ({n} طلبات). هذه الإجابة من محرك القواعد على نفس البيانات، وتتجدد الحصة غداً.",
             "en": "You have used your free daily AI allowance ({n} requests). This answer comes from the rule engine over the same data; the allowance renews tomorrow."},
    "limit": {"ar": "الذكاء الاصطناعي مشغول حالياً، فهذه الإجابة من محرك القواعد على نفس البيانات. حاول بعد قليل.",
              "en": "The AI is busy right now, so this answer comes from the rule engine over the same data. Try again in a little while."},
    "error": {"ar": "الذكاء الاصطناعي غير متاح الآن، فهذه الإجابة من محرك القواعد على نفس البيانات.",
              "en": "The AI is unavailable right now, so this answer comes from the rule engine over the same data."},
}


def _as_demo(fn: Callable[[], dict], notice: str) -> dict:
    with demo_mode():
        result = fn()
    result["notice"] = notice
    result["limited"] = True
    return result


def _run(fn: Callable[[], dict], lang: str, user: User | None = None) -> dict:
    """Run an AI feature live when allowed; otherwise (limit reached or provider down) answer in demo mode.

    ``user`` is given for actions that count against the person's daily allowance.
    """
    if not settings.ai_live:
        return fn()
    if user is not None and not quota.take_user(user.id):
        return _as_demo(fn, LIMIT_TXT["user"][lang].format(n=quota.limits.user_daily))
    try:
        return fn()
    except analyst.AIUnavailable as exc:
        if user is not None:
            quota.refund_user(user.id)
        if not settings.ai_fallback_to_demo:
            raise HTTPException(502, str(exc)) from None
        if isinstance(exc, analyst.LimitReached):
            return _as_demo(fn, LIMIT_TXT["limit"][lang])
        log.warning("AI unavailable, answering from rules: %s", exc)
        return _as_demo(fn, LIMIT_TXT["error"][lang])


@router.get("/status")
def status(user: User = Depends(current_user)):
    reason = None
    if not settings.ai_live:
        reason = ("forced by NEXORA_AI_FORCE_DEMO" if settings.ai_force_demo
                  else "no AI provider key is set (ANTHROPIC_API_KEY, GEMINI_API_KEY, GROQ_API_KEY or OPENROUTER_API_KEY)")
    return {"mode": "live" if settings.ai_live else "demo", "provider": settings.ai_provider if settings.ai_live else None,
            "model": settings.ai_model if settings.ai_live else None, "reason": reason, "usage": quota.status(user.id),
            "last_error": analyst.last_error if user.role == "lead" else None}


@router.post("/ask")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _run(lambda: analyst.ask(db, body.question.strip(), [t.model_dump() for t in body.history], body.lang,
                                    user.name, body.context.model_dump() if body.context else None), body.lang, user)


@router.post("/tasks/{task_id}/plan")
def plan_task(task_id: int, lang: Literal["en", "ar"] = "en", db: Session = Depends(get_db),
              user: User = Depends(current_user)):
    """AI plan for one task: approach, subtasks, risks, definition of done, suggested owner."""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Task not found")
    return _run(lambda: coach.plan_task(db, task, lang), lang, user)


@router.post("/suggest-task")
def suggest_task(body: SuggestIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Suggest area, owner and milestone for a task being created."""
    return _run(lambda: coach.suggest_task(db, body.title.strip(), body.description, body.lang), body.lang, user)


@router.get("/insights")
def insights(lang: Literal["en", "ar"] = "en", db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Proactive recommendations built from rule-detected risks.

    Not counted per person (it loads with the home page and is cached by its facts); it still
    counts against the server's request limits.
    """
    return _run(lambda: coach.insights(db, lang), lang)
