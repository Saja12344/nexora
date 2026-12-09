"""Deterministic team statistics. Every number the UI or the AI shows comes from here."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import CATEGORIES, STATUSES, Activity, Task, User, utcnow


def today() -> date:
    return utcnow().date()


def is_overdue(t: Task, on: date | None = None) -> bool:
    return t.status != "done" and t.due_date is not None and t.due_date < (on or today())


def task_out(t: Task, on: date | None = None) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description,
        "category": t.category,
        "status": t.status,
        "assignee_id": t.assignee_id,
        "assignee": t.assignee.name if t.assignee else None,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "milestone_id": t.milestone_id,
        "overdue": is_overdue(t, on),
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "created_by": t.created_by.name if t.created_by else None,
    }


def activity_out(a: Activity) -> dict:
    return {"id": a.id, "task_id": a.task_id, "task": a.task.title if a.task else None,
            "category": a.task.category if a.task else None, "user": a.user.name if a.user else None,
            "user_id": a.user_id, "action": a.action, "from": a.from_value, "to": a.to_value, "at": a.at.isoformat()}


def load_tasks(db: Session) -> list[Task]:
    return list(db.execute(select(Task).options(selectinload(Task.assignee), selectinload(Task.created_by))
                           .order_by(Task.id)).scalars())


def load_members(db: Session) -> list[User]:
    return list(db.execute(select(User).order_by((User.role == "lead").desc(), User.name)).scalars())


def _counts(tasks: list[Task], on: date) -> dict:
    c = {s: sum(1 for t in tasks if t.status == s) for s in STATUSES}
    total = len(tasks)
    return {"total": total, **c, "overdue": sum(1 for t in tasks if is_overdue(t, on)),
            "done_pct": round(c["done"] / total * 100) if total else 0}


def summary(db: Session, on: date | None = None) -> dict:
    """Team-level picture: totals, progress per area, per person, what's late and unowned."""
    on = on or today()
    tasks = load_tasks(db)
    members = load_members(db)
    by_cat = [{"category": c, **_counts([t for t in tasks if t.category == c], on)}
              for c in CATEGORIES if any(t.category == c for t in tasks)]
    people = []
    for m in members:
        mine = [t for t in tasks if t.assignee_id == m.id]
        people.append({
            "id": m.id, "name": m.name, "title": m.title, "role": m.role, **_counts(mine, on),
            "categories": sorted({t.category for t in mine}),
            "doing_tasks": [task_out(t, on) for t in mine if t.status == "doing"],
            "done_tasks": [task_out(t, on) for t in sorted(mine, key=lambda x: x.completed_at or datetime.min, reverse=True)
                           if t.status == "done"],
            "todo_tasks": [task_out(t, on) for t in mine if t.status == "todo"],
        })
    week_ago = utcnow() - timedelta(days=7)
    return {
        "today": on.isoformat(),
        "totals": _counts(tasks, on),
        "unassigned": sum(1 for t in tasks if t.assignee_id is None and t.status != "done"),
        "done_last_7_days": sum(1 for t in tasks if t.completed_at and t.completed_at >= week_ago),
        "categories": by_cat,
        "members": people,
        "overdue_tasks": [task_out(t, on) for t in tasks if is_overdue(t, on)],
        "unassigned_tasks": [task_out(t, on) for t in tasks if t.assignee_id is None and t.status != "done"],
    }


def recent_activity(db: Session, limit: int = 20) -> list[dict]:
    rows = db.execute(select(Activity).options(selectinload(Activity.task), selectinload(Activity.user))
                      .order_by(Activity.at.desc(), Activity.id.desc()).limit(limit)).scalars()
    return [activity_out(a) for a in rows]
