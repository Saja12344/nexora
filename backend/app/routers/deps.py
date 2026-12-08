from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from ..analytics.engine import Analytics, load_dataset
from ..auth import Scope, user_scope
from ..db import get_db
from ..models import Department


def scoped_analytics(scope: Scope = Depends(user_scope), db: Session = Depends(get_db)) -> Analytics:
    """Analytics over exactly the data the current user may see (RBAC enforced here)."""
    return Analytics(load_dataset(db, scope.department_id))


def scope_label(scope: Scope, db: Session) -> str:
    if scope.org_wide:
        return "Organization-wide"
    dept = db.get(Department, scope.department_id)
    return f"Department: {dept.name if dept else scope.department_id}"


def check_period(a: Analytics, period: str | None) -> str | None:
    try:
        return a.period(period)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
