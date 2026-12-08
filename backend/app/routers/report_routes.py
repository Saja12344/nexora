from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai import analyst
from ..analytics.engine import Analytics
from ..auth import Scope, current_user, user_scope
from ..db import get_db
from ..models import Report, User
from ..services.reports import build_packet, render_pdf
from .deps import check_period, scope_label, scoped_analytics

router = APIRouter(prefix="/api/reports", tags=["reports"])


class ReportIn(BaseModel):
    period: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}$")
    lang: Literal["en", "ar"] = "en"


def _out(r: Report, full: bool = True) -> dict:
    base = {"id": r.id, "created_at": r.created_at.isoformat(), "period": r.period, "lang": r.lang, "scope": r.scope,
            "ai_mode": r.ai_mode}
    if full:
        base.update(r.payload)
    return base


def _visible(r: Report, user: User, scope: Scope, db: Session) -> bool:
    return scope.org_wide or r.scope == scope_label(scope, db)


@router.post("")
def generate(body: ReportIn, a: Analytics = Depends(scoped_analytics), scope: Scope = Depends(user_scope),
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    period = check_period(a, body.period)
    if period is None:
        raise HTTPException(409, "No performance data available yet. Import data first.")
    label = scope_label(scope, db)
    packet = build_packet(a, period, label)
    try:
        ai = analyst.report_insights(packet, body.lang, label)
    except analyst.AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None
    report = Report(user_id=user.id, period=period, lang=body.lang, scope=label, ai_mode=ai["mode"],
                    payload={"metrics": packet, "ai": ai})
    db.add(report)
    db.commit()
    return _out(report)


@router.get("")
def list_reports(user: User = Depends(current_user), scope: Scope = Depends(user_scope), db: Session = Depends(get_db)):
    rows = db.execute(select(Report).order_by(Report.created_at.desc()).limit(50)).scalars().all()
    return [_out(r, full=False) for r in rows if _visible(r, user, scope, db)]


def _get(report_id: int, user: User, scope: Scope, db: Session) -> Report:
    r = db.get(Report, report_id)
    if r is None or not _visible(r, user, scope, db):
        raise HTTPException(404, "Report not found")
    return r


@router.get("/{report_id}")
def get_report(report_id: int, user: User = Depends(current_user), scope: Scope = Depends(user_scope),
               db: Session = Depends(get_db)):
    return _out(_get(report_id, user, scope, db))


@router.get("/{report_id}/pdf")
def report_pdf(report_id: int, user: User = Depends(current_user), scope: Scope = Depends(user_scope),
               db: Session = Depends(get_db)):
    r = _get(report_id, user, scope, db)
    pdf = render_pdf(_out(r))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="nexora-report-{r.period}-{r.id}.pdf"'})
