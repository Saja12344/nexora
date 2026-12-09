"""Deterministic risk signals: the facts the AI turns into recommendations.

Detection is rule-based and testable; the model (or the demo templates) only words the
advice. Each signal carries the exact facts it is based on plus links for the UI.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from ..models import Task
from . import team, timeline

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def candidates_for(category: str, members: list[dict], exclude_id: int | None = None) -> list[dict]:
    """People who already work in this area, fewest open tasks first (lead last as a tie-breaker)."""
    pool = [m for m in members if category in m["categories"] and m["id"] != exclude_id]
    if not pool:
        pool = [m for m in members if m["role"] != "lead" and m["id"] != exclude_id]
    pool.sort(key=lambda m: (m["todo"] + m["doing"], m["overdue"], m["role"] == "lead"))
    return [{"id": m["id"], "name": m["name"], "title": m["title"], "open": m["todo"] + m["doing"],
             "overdue": m["overdue"]} for m in pool[:3]]


def detect(db: Session, on: date | None = None) -> list[dict]:
    on = on or team.today()
    s = team.summary(db, on)
    tl = timeline.timeline(db, on)
    tasks: list[Task] = team.load_tasks(db)
    out: list[dict] = []

    p = tl["project"]
    if p and tl["progress"]["remaining"]:
        if tl["forecast_date"] is None:
            out.append({"id": "pace-none", "kind": "no_velocity", "severity": "high",
                        "facts": {"remaining": tl["progress"]["remaining"], "end_date": p["end_date"],
                                  "window_days": tl["velocity"]["window_days"]}, "links": {"href": "/tasks"}})
        elif not p["on_track"]:
            out.append({"id": "pace-late", "kind": "forecast_late", "severity": "high",
                        "facts": {"forecast_date": tl["forecast_date"], "end_date": p["end_date"],
                                  "gap_days": p["forecast_gap_days"], "remaining": tl["progress"]["remaining"],
                                  "per_week": tl["velocity"]["per_week"], "needed_per_week": p["needed_per_week"]},
                        "links": {"href": "/tasks?status=todo"}})

    for m in tl["milestones"]:
        open_tasks = [t.title for t in tasks if t.milestone_id == m["id"] and t.status != "done"]
        if m["status"] == "late":
            out.append({"id": f"ms-late-{m['id']}", "kind": "milestone_late", "severity": "high",
                        "facts": {"milestone": m["title"], "due_date": m["due_date"], "days_late": -m["days_left"],
                                  "remaining": m["remaining"], "open_tasks": open_tasks},
                        "links": {"href": f"/tasks?milestone={m['id']}"}})
        elif m["status"] == "at_risk":
            out.append({"id": f"ms-risk-{m['id']}", "kind": "milestone_at_risk", "severity": "medium",
                        "facts": {"milestone": m["title"], "due_date": m["due_date"], "days_left": m["days_left"],
                                  "done_pct": m["done_pct"], "time_pct": m["time_pct"], "remaining": m["remaining"],
                                  "overdue": m["overdue"]},
                        "links": {"href": f"/tasks?milestone={m['id']}"}})

    if s["overdue_tasks"]:
        out.append({"id": "overdue", "kind": "overdue_tasks", "severity": "medium",
                    "facts": {"count": len(s["overdue_tasks"]),
                              "tasks": [{"title": t["title"], "owner": t["assignee"],
                                         "days_late": (on - date.fromisoformat(t["due_date"])).days}
                                        for t in s["overdue_tasks"]]},
                    "links": {"href": "/tasks?overdue=1"}})

    # Unowned work that matters soon: in the current milestone or due within 14 days.
    current = next((m for m in tl["milestones"] if m["status"] not in ("done", "upcoming")), None)
    soon = []
    for t in tasks:
        if t.assignee_id is None and t.status != "done":
            due_soon = t.due_date is not None and (t.due_date - on).days <= 14
            if due_soon or (current and t.milestone_id == current["id"]):
                soon.append({"id": t.id, "title": t.title, "category": t.category,
                             "due_date": t.due_date.isoformat() if t.due_date else None,
                             "candidates": [{"name": c["name"], "open": c["open"]}
                                            for c in candidates_for(t.category, s["members"])[:2]]})
    if soon:
        out.append({"id": "unowned", "kind": "unassigned_soon", "severity": "medium",
                    "facts": {"count": len(soon), "tasks": soon}, "links": {"href": "/tasks?assignee=none"}})

    members = [m for m in s["members"] if m["role"] != "lead"]
    if members:
        avg = sum(m["todo"] + m["doing"] for m in members) / len(members)
        for m in members:
            open_n = m["todo"] + m["doing"]
            if open_n >= 3 and open_n >= avg * 1.5 or m["overdue"] >= 2:
                lightest = min((x for x in members if x["id"] != m["id"]), key=lambda x: x["todo"] + x["doing"], default=None)
                out.append({"id": f"load-{m['id']}", "kind": "overloaded", "severity": "low",
                            "facts": {"member": m["name"], "open": open_n, "overdue": m["overdue"],
                                      "team_average_open": round(avg, 1),
                                      "lightest": {"name": lightest["name"], "open": lightest["todo"] + lightest["doing"]}
                                      if lightest else None},
                            "links": {"href": f"/tasks?assignee={m['id']}"}})
            elif m["doing"] == 0 and m["todo"]:
                out.append({"id": f"idle-{m['id']}", "kind": "ready_to_start", "severity": "low",
                            "facts": {"member": m["name"], "next_task": m["todo_tasks"][0]["title"]},
                            "links": {"href": f"/tasks?assignee={m['id']}"}})

    out.sort(key=lambda x: SEVERITY_ORDER[x["severity"]])
    return out
