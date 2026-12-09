"""Tasks, team and members. Permissions are enforced here, not only in the UI.

* Everyone signed in can see every task (the point is team visibility).
* A lead can create, edit, assign and delete any task, and manage members.
* A member can create tasks for themselves (or leave them unassigned), take an
  unassigned task, and change status/details of tasks assigned to them. They cannot
  assign work to someone else or delete tasks.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user, hash_password, require_lead
from ..config import settings
from ..db import get_db
from ..models import CATEGORIES, STATUSES, Activity, Milestone, Project, Task, User, utcnow
from ..services import team, timeline

router = APIRouter(prefix="/api", tags=["team"])

Status = Literal["todo", "doing", "done"]
Category = Literal["identity", "research", "writing", "development", "testing", "other"]


def member_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "title": u.title, "role": u.role}


@router.get("/meta")
def meta(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return {"categories": list(CATEGORIES), "statuses": list(STATUSES),
            "members": [member_out(m) for m in team.load_members(db)],
            "milestones": [{"id": m.id, "title": m.title, "due_date": m.due_date.isoformat()} for m in timeline.load_milestones(db)],
            "ai": {"mode": "live" if settings.ai_live else "demo", "model": settings.ai_model if settings.ai_live else None}}


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return {**team.summary(db), "activity": team.recent_activity(db, 12)}


@router.get("/activity")
def activity(limit: int = Query(30, ge=1, le=200), db: Session = Depends(get_db), _: User = Depends(current_user)):
    return team.recent_activity(db, limit)


# --------------------------------------------------------------------------- programme timeline

@router.get("/timeline")
def get_timeline(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Goal progress, burn-up series, forecast and milestones (all deterministic)."""
    return timeline.timeline(db)


class ProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    goal: str | None = Field(default=None, max_length=2000)
    start_date: date
    end_date: date


@router.put("/project")
def update_project(body: ProjectIn, db: Session = Depends(get_db), _: User = Depends(require_lead)):
    if body.end_date <= body.start_date:
        raise HTTPException(422, "The end date must be after the start date")
    p = timeline.load_project(db) or Project()
    p.name, p.goal, p.start_date, p.end_date = body.name.strip(), (body.goal or "").strip() or None, body.start_date, body.end_date
    db.add(p)
    db.commit()
    return timeline.timeline(db)


class MilestoneIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    due_date: date


@router.post("/milestones", status_code=201)
def add_milestone(body: MilestoneIn, db: Session = Depends(get_db), _: User = Depends(require_lead)):
    db.add(Milestone(title=body.title.strip(), description=(body.description or "").strip() or None, due_date=body.due_date))
    db.commit()
    return timeline.timeline(db)


@router.put("/milestones/{milestone_id}")
def edit_milestone(milestone_id: int, body: MilestoneIn, db: Session = Depends(get_db), _: User = Depends(require_lead)):
    m = db.get(Milestone, milestone_id)
    if m is None:
        raise HTTPException(404, "Milestone not found")
    m.title, m.description, m.due_date = body.title.strip(), (body.description or "").strip() or None, body.due_date
    db.commit()
    return timeline.timeline(db)


@router.delete("/milestones/{milestone_id}", status_code=204)
def delete_milestone(milestone_id: int, db: Session = Depends(get_db), _: User = Depends(require_lead)):
    m = db.get(Milestone, milestone_id)
    if m is None:
        raise HTTPException(404, "Milestone not found")
    for t in m.tasks:
        t.milestone_id = None
    db.delete(m)
    db.commit()


# --------------------------------------------------------------------------- tasks

@router.get("/tasks")
def list_tasks(status: Status | None = None, category: Category | None = None,
               assignee: str | None = Query(None, description="member id, 'me' or 'none'"),
               overdue: bool = False, q: str | None = Query(None, max_length=80),
               milestone: int | None = None,
               db: Session = Depends(get_db), user: User = Depends(current_user)):
    tasks = team.load_tasks(db)
    if status:
        tasks = [t for t in tasks if t.status == status]
    if category:
        tasks = [t for t in tasks if t.category == category]
    if assignee == "me":
        tasks = [t for t in tasks if t.assignee_id == user.id]
    elif assignee == "none":
        tasks = [t for t in tasks if t.assignee_id is None]
    elif assignee:
        if not assignee.isdigit():
            raise HTTPException(422, "assignee must be a member id, 'me' or 'none'")
        tasks = [t for t in tasks if t.assignee_id == int(assignee)]
    if overdue:
        tasks = [t for t in tasks if team.is_overdue(t)]
    if milestone is not None:
        tasks = [t for t in tasks if t.milestone_id == milestone]
    if q:
        needle = q.strip().lower()
        tasks = [t for t in tasks if needle in t.title.lower() or needle in (t.description or "").lower()]
    return [team.task_out(t) for t in tasks]


class TaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    category: Category
    status: Status = "todo"
    assignee_id: int | None = None
    due_date: date | None = None
    milestone_id: int | None = None


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    category: Category | None = None
    status: Status | None = None
    assignee_id: int | None = None
    due_date: date | None = None
    milestone_id: int | None = None


def _get_task(db: Session, task_id: int) -> Task:
    t = db.get(Task, task_id)
    if t is None:
        raise HTTPException(404, "Task not found")
    return t


def _check_milestone(db: Session, milestone_id: int | None) -> None:
    if milestone_id is not None and db.get(Milestone, milestone_id) is None:
        raise HTTPException(422, "Milestone does not exist")


def _check_assignee(db: Session, assignee_id: int | None) -> None:
    if assignee_id is not None and db.get(User, assignee_id) is None:
        raise HTTPException(422, "Assignee does not exist")


def _log(db: Session, task: Task, user: User, action: str, frm: str | None = None, to: str | None = None) -> None:
    db.add(Activity(task=task, user_id=user.id, action=action, from_value=frm, to_value=to, at=utcnow()))


def _set_status(task: Task, status: str) -> None:
    task.status = status
    task.completed_at = utcnow() if status == "done" else None


def _detail(db: Session, t: Task) -> dict:
    db.refresh(t)
    return {**team.task_out(t), "activity": [team.activity_out(a) for a in t.activity]}


@router.get("/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db), _: User = Depends(current_user)):
    return _detail(db, _get_task(db, task_id))


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if user.role != "lead" and body.assignee_id not in (None, user.id):
        raise HTTPException(403, "Only the team lead can assign tasks to other people")
    _check_assignee(db, body.assignee_id)
    _check_milestone(db, body.milestone_id)
    t = Task(title=body.title.strip(), description=(body.description or "").strip() or None, category=body.category,
             assignee_id=body.assignee_id, due_date=body.due_date, milestone_id=body.milestone_id, created_by_id=user.id)
    _set_status(t, body.status)
    db.add(t)
    _log(db, t, user, "created", to=t.title)
    if t.assignee_id:
        _log(db, t, user, "assigned", to=db.get(User, t.assignee_id).name)
    db.commit()
    return _detail(db, t)


@router.patch("/tasks/{task_id}")
def update_task(task_id: int, body: TaskPatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = _get_task(db, task_id)
    changes = body.model_dump(exclude_unset=True)
    if user.role != "lead":
        if t.assignee_id != user.id:
            raise HTTPException(403, "You can only update tasks assigned to you")
        if "assignee_id" in changes and changes["assignee_id"] not in (None, user.id):
            raise HTTPException(403, "Only the team lead can assign tasks to other people")
    if "assignee_id" in changes and changes["assignee_id"] != t.assignee_id:
        _check_assignee(db, changes["assignee_id"])
        old = t.assignee.name if t.assignee else None
        t.assignee_id = changes["assignee_id"]
        new = db.get(User, t.assignee_id).name if t.assignee_id else None
        _log(db, t, user, "assigned", old, new)
    if "status" in changes and changes["status"] and changes["status"] != t.status:
        _log(db, t, user, "status", t.status, changes["status"])
        _set_status(t, changes["status"])
    if "milestone_id" in changes:
        _check_milestone(db, changes["milestone_id"])
    edited = False
    for f in ("title", "description", "category", "due_date", "milestone_id"):
        if f in changes and changes[f] != getattr(t, f):
            if f == "title" and not changes[f]:
                continue
            setattr(t, f, changes[f].strip() if isinstance(changes[f], str) else changes[f])
            edited = True
    if edited:
        _log(db, t, user, "edited")
    t.updated_at = utcnow()
    db.commit()
    return _detail(db, t)


@router.post("/tasks/{task_id}/claim")
def claim_task(task_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Take an unassigned task ("I'll handle it")."""
    t = _get_task(db, task_id)
    if t.assignee_id is not None and t.assignee_id != user.id:
        raise HTTPException(409, "This task already has an owner")
    if t.assignee_id != user.id:
        t.assignee_id = user.id
        _log(db, t, user, "assigned", None, user.name)
        db.commit()
    return _detail(db, t)


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db), _: User = Depends(require_lead)):
    db.delete(_get_task(db, task_id))
    db.commit()


# --------------------------------------------------------------------------- members (lead only)

class MemberIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    title: str | None = Field(default=None, max_length=120)
    role: Literal["lead", "member"] = "member"
    password: str = Field(min_length=8, max_length=200)


@router.post("/members", status_code=201)
def add_member(body: MemberIn, db: Session = Depends(get_db), _: User = Depends(require_lead)):
    email = body.email.strip().lower()
    if db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none():
        raise HTTPException(409, "A member with this email already exists")
    u = User(name=body.name.strip(), email=email, title=(body.title or "").strip() or None, role=body.role,
             password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    return member_out(u)


@router.delete("/members/{member_id}", status_code=204)
def remove_member(member_id: int, db: Session = Depends(get_db), lead: User = Depends(require_lead)):
    if member_id == lead.id:
        raise HTTPException(409, "You cannot remove yourself")
    u = db.get(User, member_id)
    if u is None:
        raise HTTPException(404, "Member not found")
    db.delete(u)  # their open tasks become unassigned (ON DELETE SET NULL)
    db.commit()
