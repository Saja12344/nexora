from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..analytics.engine import STATUSES, Analytics
from ..auth import Scope, resolve_department_filter, user_scope
from ..config import settings
from ..db import get_db
from .deps import check_period, scope_label, scoped_analytics

router = APIRouter(prefix="/api", tags=["analytics"])

PeriodQ = Query(None, pattern=r"^\d{4}-\d{2}$", description="YYYY-MM; defaults to latest")


@router.get("/meta")
def meta(a: Analytics = Depends(scoped_analytics), scope: Scope = Depends(user_scope), db: Session = Depends(get_db)):
    return {
        "periods": a.periods,
        "latest_period": a.ds.latest_period,
        "departments": [{"id": int(d["id"]), "code": d["code"], "name": d["name"], "name_ar": d["name_ar"]}
                        for _, d in a.ds.departments.iterrows()],
        "statuses": STATUSES,
        "thresholds": settings.thresholds.__dict__,
        "scope": scope_label(scope, db),
        "ai": {"mode": "live" if settings.ai_live else "demo", "model": settings.ai_model if settings.ai_live else None},
    }


@router.get("/dashboard")
def dashboard(period: str | None = PeriodQ, a: Analytics = Depends(scoped_analytics)):
    p = check_period(a, period)
    if p is None:
        return {"empty": True}
    return {
        "empty": False,
        "summary": a.summary(p),
        "departments": a.departments(p),
        "trends": a.trends(),
        "at_risk_goals": a.at_risk_goals(p, 8),
        "at_risk_total": len(a.at_risk_goals(p)),
        "movers": a.movers(p, 5),
        "anomalies": a.anomalies(p),
    }


@router.get("/employees")
def employees(period: str | None = PeriodQ, department_id: int | None = None, status: str | None = None,
              search: str | None = Query(None, max_length=80), a: Analytics = Depends(scoped_analytics),
              scope: Scope = Depends(user_scope)):
    if status and status not in STATUSES:
        raise HTTPException(422, f"status must be one of {STATUSES}")
    p = check_period(a, period)
    dept = resolve_department_filter(scope, department_id)
    return {"period": p, "employees": a.employees(p, dept, status, search)}


@router.get("/employees/{employee_id}")
def employee(employee_id: int, period: str | None = PeriodQ, a: Analytics = Depends(scoped_analytics)):
    detail = a.employee_detail(employee_id, check_period(a, period))
    if detail is None:  # also covers employees outside a manager's scope
        raise HTTPException(404, "Employee not found")
    return detail


@router.get("/departments")
def departments(period: str | None = PeriodQ, compare_to: str | None = PeriodQ, a: Analytics = Depends(scoped_analytics)):
    p = check_period(a, period)
    q = check_period(a, compare_to) if compare_to else None
    return {"period": p, "departments": a.departments(p, q), "comparison": a.compare_periods(p, q)}


@router.get("/departments/{department_id}/contributions")
def contributions(department_id: int, period: str | None = PeriodQ, a: Analytics = Depends(scoped_analytics),
                  scope: Scope = Depends(user_scope)):
    resolve_department_filter(scope, department_id)
    if a.ds.departments[a.ds.departments["id"] == department_id].empty:
        raise HTTPException(404, "Department not found")
    return {"period": check_period(a, period), "goals": a.department_contributions(department_id, check_period(a, period))}


@router.get("/trends")
def trends(a: Analytics = Depends(scoped_analytics)):
    return a.trends()


@router.get("/risk")
def risk(period: str | None = PeriodQ, a: Analytics = Depends(scoped_analytics)):
    p = check_period(a, period)
    return {"period": p, "goals": a.at_risk_goals(p), "anomalies": a.anomalies(p), "gaps": a.gaps(p)}


@router.get("/alignment")
def alignment(period: str | None = PeriodQ, a: Analytics = Depends(scoped_analytics)):
    return a.alignment(check_period(a, period))
