"""Programme timeline: goal progress, burn-up series, forecast and milestone status.

All deterministic. The forecast is a plain velocity projection:
remaining tasks ÷ tasks finished per day over the last ``VELOCITY_WINDOW`` days.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Milestone, Project, Task
from .team import is_overdue, load_tasks, today

VELOCITY_WINDOW = 14
AT_RISK_GAP = 25  # milestone is "at risk" when time used exceeds work done by this many points


def load_project(db: Session) -> Project | None:
    return db.execute(select(Project).limit(1)).scalar_one_or_none()


def load_milestones(db: Session) -> list[Milestone]:
    return list(db.execute(select(Milestone).order_by(Milestone.due_date, Milestone.id)).scalars())


def _pct(part: float, whole: float) -> int:
    return round(part / whole * 100) if whole else 0


def _clamp(v: float, lo: float = 0, hi: float = 100) -> float:
    return max(lo, min(hi, v))


def milestone_rows(milestones: list[Milestone], tasks: list[Task], project_start: date | None, on: date) -> list[dict]:
    rows = []
    prev_end = project_start
    for m in milestones:
        mine = [t for t in tasks if t.milestone_id == m.id]
        done = sum(1 for t in mine if t.status == "done")
        total = len(mine)
        start = prev_end or m.due_date
        span = max((m.due_date - start).days, 1)
        time_pct = round(_clamp((on - start).days / span * 100))
        done_pct = _pct(done, total)
        overdue = sum(1 for t in mine if is_overdue(t, on))
        if total and done == total:
            status = "done"
        elif on > m.due_date:
            status = "late"
        elif on < start:
            status = "upcoming"
        elif overdue or time_pct - done_pct > AT_RISK_GAP:
            status = "at_risk"
        else:
            status = "on_track"
        rows.append({
            "id": m.id, "title": m.title, "description": m.description,
            "start_date": start.isoformat(), "due_date": m.due_date.isoformat(),
            "days_left": (m.due_date - on).days,
            "total": total, "done": done, "doing": sum(1 for t in mine if t.status == "doing"),
            "remaining": total - done, "overdue": overdue, "done_pct": done_pct, "time_pct": time_pct,
            "status": status,
        })
        prev_end = m.due_date
    return rows


def timeline(db: Session, on: date | None = None) -> dict:
    on = on or today()
    project = load_project(db)
    tasks = load_tasks(db)
    milestones = load_milestones(db)
    total = len(tasks)
    done = sum(1 for t in tasks if t.status == "done")
    remaining = total - done

    window_start = on - timedelta(days=VELOCITY_WINDOW)
    recent = sum(1 for t in tasks if t.completed_at and t.completed_at.date() > window_start)
    per_day = recent / VELOCITY_WINDOW
    forecast = on + timedelta(days=math.ceil(remaining / per_day)) if per_day and remaining else (on if not remaining else None)

    out: dict = {
        "today": on.isoformat(),
        "project": None,
        "progress": {"total": total, "done": done, "remaining": remaining, "done_pct": _pct(done, total)},
        "velocity": {"window_days": VELOCITY_WINDOW, "done_in_window": recent, "per_week": round(per_day * 7, 1)},
        "forecast_date": forecast.isoformat() if forecast else None,
        "milestones": milestone_rows(milestones, tasks, project.start_date if project else None, on),
        "burnup": [],
    }
    if not project:
        return out

    days_total = max((project.end_date - project.start_date).days, 1)
    days_elapsed = int(_clamp((on - project.start_date).days, 0, days_total))
    days_left = (project.end_date - on).days
    weeks_left = max(days_left, 0) / 7
    out["project"] = {
        "name": project.name, "goal": project.goal,
        "start_date": project.start_date.isoformat(), "end_date": project.end_date.isoformat(),
        "days_total": days_total, "days_elapsed": days_elapsed, "days_left": days_left,
        "time_pct": _pct(days_elapsed, days_total),
        "needed_per_week": round(remaining / weeks_left, 1) if weeks_left >= 1 else remaining,
        "on_track": forecast is not None and forecast <= project.end_date,
        "forecast_gap_days": (forecast - project.end_date).days if forecast else None,
    }

    # Burn-up: scope (tasks that existed) and done, per day, from the start up to today.
    last = min(on, project.end_date)
    d = project.start_date
    series = []
    while d <= last:
        series.append({
            "date": d.isoformat(),
            "scope": sum(1 for t in tasks if t.created_at.date() <= d),
            "done": sum(1 for t in tasks if t.completed_at and t.completed_at.date() <= d),
        })
        d += timedelta(days=1)
    out["burnup"] = series
    return out
