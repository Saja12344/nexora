"""Read-only tools the AI assistant may call.

The model never touches the database. Each tool returns facts computed by
``services.team`` (deterministic). Tool inputs come from the model, so they are
validated here.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from ..models import CATEGORIES, STATUSES
from ..services import team

TOOL_DEFINITIONS: list[dict] = [
    {
        "name": "get_team_summary",
        "description": "Team totals (todo/doing/done/overdue, % done), progress per area (identity, research, writing, "
                       "development, testing, other), per-person counts, number of unassigned open tasks, and tasks "
                       "finished in the last 7 days. Includes today's date.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_tasks",
        "description": "Tasks with title, area, status, owner, due date and whether overdue. Filter by any combination.",
        "input_schema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": list(STATUSES)},
                "category": {"type": "string", "enum": list(CATEGORIES)},
                "member": {"type": "string", "description": "Member name (or part of it)."},
                "unassigned": {"type": "boolean", "description": "Only tasks nobody owns yet."},
                "overdue": {"type": "boolean", "description": "Only open tasks past their due date."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_member",
        "description": "One member's role, counts (todo/doing/done/overdue) and their tasks as doing_tasks / todo_tasks / done_tasks (most recent first).",
        "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
                         "additionalProperties": False},
    },
    {
        "name": "get_recent_activity",
        "description": "Latest changes: who created, assigned, started or finished which task, with timestamps.",
        "input_schema": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 60}},
                         "additionalProperties": False},
    },
]


class ToolError(ValueError):
    pass


def _limit(v: Any, default: int, hi: int) -> int:
    try:
        return max(1, min(hi, int(v))) if v is not None else default
    except (TypeError, ValueError):
        return default


class TeamToolbox:
    def __init__(self, db: Session):
        self.db = db
        self._summary: dict | None = None

    @property
    def summary(self) -> dict:
        if self._summary is None:
            self._summary = team.summary(self.db)
        return self._summary

    def _member(self, name: Any) -> dict:
        n = str(name or "").strip().lower()
        if not n:
            raise ToolError("name is required")
        people = self.summary["members"]
        hit = [p for p in people if p["name"].lower() == n] or [p for p in people if n in p["name"].lower()]
        if not hit:
            raise ToolError(f"No member matches '{name}'. Members: {', '.join(p['name'] for p in people)}")
        if len(hit) > 1:
            raise ToolError(f"'{name}' matches several members: {', '.join(p['name'] for p in hit)}")
        return hit[0]

    # -- tools
    def get_team_summary(self):
        s = self.summary
        return {"today": s["today"], "totals": s["totals"], "unassigned_open_tasks": s["unassigned"],
                "done_last_7_days": s["done_last_7_days"], "areas": s["categories"],
                "members": [{k: m[k] for k in ("name", "title", "role", "total", "todo", "doing", "done", "overdue",
                                                "categories")} for m in s["members"]]}

    def list_tasks(self, status=None, category=None, member=None, unassigned=False, overdue=False, limit=None):
        if status and status not in STATUSES:
            raise ToolError(f"status must be one of {STATUSES}")
        if category and category not in CATEGORIES:
            raise ToolError(f"category must be one of {CATEGORIES}")
        rows = [team.task_out(t) for t in team.load_tasks(self.db)]
        if status:
            rows = [r for r in rows if r["status"] == status]
        if category:
            rows = [r for r in rows if r["category"] == category]
        if member:
            m = self._member(member)
            rows = [r for r in rows if r["assignee_id"] == m["id"]]
        if unassigned:
            rows = [r for r in rows if r["assignee_id"] is None and r["status"] != "done"]
        if overdue:
            rows = [r for r in rows if r["overdue"]]
        keep = ("title", "category", "status", "assignee", "due_date", "overdue", "completed_at")
        lim = _limit(limit, 40, 100)
        return {"count": len(rows), "tasks": [{k: r[k] for k in keep} for r in rows[:lim]]}

    def get_member(self, name):
        m = self._member(name)
        keep = ("title", "category", "status", "due_date", "overdue", "completed_at")
        return {**{k: m[k] for k in ("name", "title", "role", "total", "todo", "doing", "done", "overdue")},
                **{f"{g}_tasks": [{k: t[k] for k in keep} for t in m[f"{g}_tasks"]] for g in ("doing", "todo", "done")}}

    def get_recent_activity(self, limit=None):
        return {"activity": [{k: a[k] for k in ("at", "user", "action", "from", "to", "task", "category")}
                             for a in team.recent_activity(self.db, _limit(limit, 20, 60))]}

    # -- dispatch
    def run(self, name: str, args: dict | None) -> tuple[dict, bool]:
        """Execute a tool. Returns (result, is_error)."""
        fn: Callable | None = getattr(self, name, None) if name in {t["name"] for t in TOOL_DEFINITIONS} else None
        if fn is None:
            return {"error": f"Unknown tool '{name}'"}, True
        try:
            return fn(**(args or {})), False
        except ToolError as exc:
            return {"error": str(exc)}, True
        except TypeError as exc:
            return {"error": f"Invalid arguments: {exc}"}, True


def to_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)
