from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai import analyst, coach
from ..auth import current_user
from ..config import settings
from ..db import get_db
from ..models import Task, User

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


@router.get("/status")
def status(_: User = Depends(current_user)):
    return {"mode": "live" if settings.ai_live else "demo", "model": settings.ai_model if settings.ai_live else None,
            "reason": None if settings.ai_live else ("forced by NEXORA_AI_FORCE_DEMO" if settings.ai_force_demo
                                                     else "ANTHROPIC_API_KEY is not set")}


@router.post("/ask")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        return analyst.ask(db, body.question.strip(), [t.model_dump() for t in body.history], body.lang, user.name,
                           body.context.model_dump() if body.context else None)
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/tasks/{task_id}/plan")
def plan_task(task_id: int, lang: Literal["en", "ar"] = "en", db: Session = Depends(get_db),
              _: User = Depends(current_user)):
    """AI plan for one task: approach, subtasks, risks, definition of done, suggested owner."""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(404, "Task not found")
    try:
        return coach.plan_task(db, task, lang)
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None


@router.post("/suggest-task")
def suggest_task(body: SuggestIn, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Suggest area, owner and milestone for a task being created."""
    try:
        return coach.suggest_task(db, body.title.strip(), body.description, body.lang)
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None


@router.get("/insights")
def insights(lang: Literal["en", "ar"] = "en", db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Proactive recommendations built from rule-detected risks."""
    try:
        return coach.insights(db, lang)
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None
