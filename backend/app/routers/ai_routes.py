from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..ai import analyst
from ..auth import current_user
from ..config import settings
from ..db import get_db
from ..models import User

router = APIRouter(prefix="/api/ai", tags=["ai"])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Turn] = Field(default_factory=list, max_length=20)
    lang: Literal["en", "ar"] = "en"


@router.get("/status")
def status(_: User = Depends(current_user)):
    return {"mode": "live" if settings.ai_live else "demo", "model": settings.ai_model if settings.ai_live else None,
            "reason": None if settings.ai_live else ("forced by NEXORA_AI_FORCE_DEMO" if settings.ai_force_demo
                                                     else "ANTHROPIC_API_KEY is not set")}


@router.post("/ask")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        return analyst.ask(db, body.question.strip(), [t.model_dump() for t in body.history], body.lang, user.name)
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None
