"""Analytics tools exposed to the AI analyst.

The model never touches the database. It can only call these functions, each of which
returns *pre-computed, validated* metrics from the deterministic engine, already restricted
to the caller's RBAC scope. Inputs are validated here (the model's arguments are untrusted).
"""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from ..analytics.engine import STATUSES, Analytics

PERIOD_PROP = {"type": "string", "description": "Reporting month as YYYY-MM. Omit for the latest period.",
               "pattern": r"^\d{4}-\d{2}$"}

TOOL_DEFINITIONS: list[dict] = [
    {
        "name": "get_organization_summary",
        "description": "Headline KPIs for a period: overall achievement %, employees achieved/exceeded/below target, "
                       "status distribution, goal counts, change vs previous period, and available periods.",
        "input_schema": {"type": "object", "properties": {"period": PERIOD_PROP}, "additionalProperties": False},
    },
    {
        "name": "list_employees",
        "description": "Employees with their weighted achievement score, status, previous score and change for a period. "
                       "Filter by department name and/or status; sort by score or change.",
        "input_schema": {
            "type": "object",
            "properties": {
                "period": PERIOD_PROP,
                "department": {"type": "string", "description": "Department name, e.g. 'Sales'."},
                "status": {"type": "string", "enum": STATUSES},
                "min_score": {"type": "number"},
                "max_score": {"type": "number"},
                "sort_by": {"type": "string", "enum": ["score_desc", "score_asc", "change_desc", "change_asc"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 60},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_employee_detail",
        "description": "One employee's goals (target, actual, achievement, status, parent department goal) and score history.",
        "input_schema": {
            "type": "object",
            "properties": {"employee": {"type": "string", "description": "Employee name or code (e.g. EMP-012)."},
                           "period": PERIOD_PROP},
            "required": ["employee"], "additionalProperties": False,
        },
    },
    {
        "name": "compare_departments",
        "description": "Department ranking for a period: score, achievement rate, employees at risk, gap to target, "
                       "department goal achievement, and change vs a comparison period (default previous).",
        "input_schema": {"type": "object", "properties": {"period": PERIOD_PROP, "compare_period": PERIOD_PROP},
                         "additionalProperties": False},
    },
    {
        "name": "compare_periods",
        "description": "Organization and department score change between two periods, plus counts of employees who moved "
                       "into or out of target.",
        "input_schema": {"type": "object", "properties": {"current": PERIOD_PROP, "previous": PERIOD_PROP},
                         "additionalProperties": False},
    },
    {
        "name": "get_top_movers",
        "description": "Employees with the largest improvement and decline in score vs the previous period.",
        "input_schema": {"type": "object", "properties": {"period": PERIOD_PROP,
                                                           "n": {"type": "integer", "minimum": 1, "maximum": 15}},
                         "additionalProperties": False},
    },
    {
        "name": "get_at_risk_goals",
        "description": "Goals at risk in a period, with reason codes: 'below_threshold' (status At Risk/Below Target) "
                       "and/or 'declining_two_periods'. Covers organization, department and individual goals.",
        "input_schema": {"type": "object", "properties": {
            "period": PERIOD_PROP, "level": {"type": "string", "enum": ["organization", "department", "individual"]},
            "limit": {"type": "integer", "minimum": 1, "maximum": 60}}, "additionalProperties": False},
    },
    {
        "name": "get_anomalies",
        "description": "Statistically unusual score changes vs the previous period (|z| >= 2 and |change| >= 15 points). "
                       "Identifies *what* changed, not why.",
        "input_schema": {"type": "object", "properties": {"period": PERIOD_PROP}, "additionalProperties": False},
    },
    {
        "name": "get_performance_gaps",
        "description": "Largest gaps: employees furthest below 100%, individual goals with the largest shortfall "
                       "(in goal units), and departments' gap to target in points.",
        "input_schema": {"type": "object", "properties": {"period": PERIOD_PROP,
                                                           "n": {"type": "integer", "minimum": 1, "maximum": 20}},
                         "additionalProperties": False},
    },
    {
        "name": "get_goal_alignment",
        "description": "Goal alignment health: alignment rate, unaligned goals, department goals without contributors, "
                       "department goals behind, and cross-team dependencies with upstream status.",
        "input_schema": {"type": "object", "properties": {"period": PERIOD_PROP}, "additionalProperties": False},
    },
    {
        "name": "get_department_contributions",
        "description": "For one department: each department goal and how individual goals contribute to it "
                       "(share of actual or weight share, achievement, status).",
        "input_schema": {"type": "object", "properties": {"department": {"type": "string"}, "period": PERIOD_PROP},
                         "required": ["department"], "additionalProperties": False},
    },
    {
        "name": "get_trends",
        "description": "Monthly score series for the organization and each department, plus monthly achievement rate.",
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


class ToolError(Exception):
    pass


class AnalyticsToolbox:
    def __init__(self, analytics: Analytics):
        self.a = analytics

    # -- helpers
    def _period(self, value: Any) -> str | None:
        if value in (None, ""):
            return None
        try:
            return self.a.period(str(value))
        except ValueError as exc:
            raise ToolError(str(exc)) from None

    def _dept_id(self, name: Any) -> int:
        if not name:
            raise ToolError("department is required")
        n = str(name).strip().lower()
        d = self.a.ds.departments
        hit = d[(d["name"].str.lower() == n) | (d["code"].str.lower() == n) | (d["name_ar"].fillna("") == str(name).strip())]
        if hit.empty:
            hit = d[d["name"].str.lower().str.contains(n, regex=False)]
        if hit.empty:
            raise ToolError(f"Department '{name}' not found in your scope. Available: {', '.join(d['name'])}")
        return int(hit.iloc[0]["id"])

    def _employee_id(self, ref: Any) -> int:
        e = self.a.ds.employees
        s = str(ref or "").strip().lower()
        hit = e[(e["code"].str.lower() == s) | (e["name"].str.lower() == s)]
        if hit.empty:
            hit = e[e["name"].str.lower().str.contains(s, regex=False)] if s else hit
        if hit.empty:
            raise ToolError(f"Employee '{ref}' not found in your scope.")
        if len(hit) > 1:
            raise ToolError(f"'{ref}' matches several employees: {', '.join(hit['name'])}. Be more specific.")
        return int(hit.iloc[0]["id"])

    @staticmethod
    def _limit(v: Any, default: int, hi: int) -> int:
        try:
            return max(1, min(hi, int(v))) if v is not None else default
        except (TypeError, ValueError):
            return default

    # -- tools
    def get_organization_summary(self, period=None):
        s = self.a.summary(self._period(period))
        s.pop("thresholds", None)
        return s

    def list_employees(self, period=None, department=None, status=None, min_score=None, max_score=None,
                       sort_by="score_desc", limit=None):
        if status and status not in STATUSES:
            raise ToolError(f"status must be one of {STATUSES}")
        rows = self.a.employees(self._period(period), self._dept_id(department) if department else None, status)
        if min_score is not None:
            rows = [r for r in rows if r["score"] is not None and r["score"] >= float(min_score)]
        if max_score is not None:
            rows = [r for r in rows if r["score"] is not None and r["score"] <= float(max_score)]
        key = {"score_desc": lambda r: -(r["score"] or 0), "score_asc": lambda r: r["score"] or 0,
               "change_desc": lambda r: -(r["change_pp"] if r["change_pp"] is not None else -1e9),
               "change_asc": lambda r: r["change_pp"] if r["change_pp"] is not None else 1e9}.get(sort_by or "score_desc")
        if key is None:
            raise ToolError("invalid sort_by")
        rows.sort(key=key)
        total = len(rows)
        rows = rows[: self._limit(limit, 25, 60)]
        return {"total_matching": total, "returned": len(rows), "employees": rows}

    def get_employee_detail(self, employee, period=None):
        d = self.a.employee_detail(self._employee_id(employee), self._period(period))
        if d is None:
            raise ToolError("Employee not found")
        return d

    def compare_departments(self, period=None, compare_period=None):
        return {"departments": self.a.departments(self._period(period), self._period(compare_period))}

    def compare_periods(self, current=None, previous=None):
        return self.a.compare_periods(self._period(current), self._period(previous))

    def get_top_movers(self, period=None, n=5):
        return self.a.movers(self._period(period), self._limit(n, 5, 15))

    def get_at_risk_goals(self, period=None, level=None, limit=None):
        rows = self.a.at_risk_goals(self._period(period))
        if level:
            rows = [r for r in rows if r["level"] == level]
        total = len(rows)
        return {"total": total, "goals": rows[: self._limit(limit, 25, 60)]}

    def get_anomalies(self, period=None):
        return {"method": "z-score of period-over-period score change; |z|>=2 and |change|>=15 points",
                "anomalies": self.a.anomalies(self._period(period))}

    def get_performance_gaps(self, period=None, n=10):
        return self.a.gaps(self._period(period), self._limit(n, 10, 20))

    def get_goal_alignment(self, period=None):
        al = self.a.alignment(self._period(period))
        al.pop("tree", None)
        return al

    def get_department_contributions(self, department, period=None):
        return {"department": department,
                "goals": self.a.department_contributions(self._dept_id(department), self._period(period))}

    def get_trends(self):
        return self.a.trends()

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
