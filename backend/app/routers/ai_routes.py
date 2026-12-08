from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai import analyst
from ..analytics.engine import Analytics
from ..auth import Scope, user_scope
from ..config import settings
from ..db import get_db
from .deps import check_period, scope_label, scoped_analytics

router = APIRouter(prefix="/api/ai", tags=["ai"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    lang: Literal["en", "ar"] = "en"
    period: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")


@router.get("/status")
def status():
    return {"mode": "live" if settings.ai_live else "demo", "model": settings.ai_model if settings.ai_live else None,
            "provider": "Anthropic" if settings.ai_live else None,
            "reason": None if settings.ai_live else ("forced by NEXORA_AI_FORCE_DEMO" if settings.ai_force_demo
                                                     else "ANTHROPIC_API_KEY is not set")}


@router.post("/ask")
def ask(body: AskIn, a: Analytics = Depends(scoped_analytics), scope: Scope = Depends(user_scope),
        db: Session = Depends(get_db)):
    period = check_period(a, body.period)
    if period is None:
        raise HTTPException(409, "No performance data available yet. Import data first.")
    try:
        return analyst.ask(a, body.question.strip(), [t.model_dump() for t in body.history], body.lang, period,
                           scope_label(scope, db))
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None
