"""Deterministic analytics engine (pandas).

Every number shown in NEXORA — and every number the AI analyst is allowed to quote — is
computed here. The LLM never performs arithmetic on raw data.

Definitions (also documented in docs/ARCHITECTURE.md):

* Goal achievement %:    higher-is-better  -> actual / target * 100
                         lower-is-better   -> target / actual * 100   (actual 0 -> capped)
* Capped achievement:    min(achievement, ACHIEVEMENT_CAP) used for *aggregation only*, so one
                         extreme over-achievement cannot hide misses on other goals.
* Employee score:        weight-averaged capped achievement of the employee's goals in a period.
* Department score:      mean of its employees' scores in the period.
* Organization score:    mean of all in-scope employees' scores.
* Department goal:       roll-up of its child individual goals — 'sum' (sum targets/actuals,
                         same unit) or 'average' (weight-averaged child achievement).
* Organization goal:     weight-averaged achievement of its child department goals.
* Status:                thresholds in config.StatusThresholds.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Department, Employee, Goal, GoalDependency, PerformanceRecord

ACHIEVEMENT_CAP = 150.0
STATUSES = ["Exceeded", "Achieved", "On Track", "At Risk", "Below Target"]
ATTENTION_STATUSES = {"At Risk", "Below Target"}
# A two-period decline only counts as a risk signal if the total drop is at least this many points.
MIN_DECLINE_PP = 3.0


# --------------------------------------------------------------------------- helpers


def status_for(pct: float | None) -> str | None:
    if pct is None or (isinstance(pct, float) and math.isnan(pct)):
        return None
    t = settings.thresholds
    if pct >= t.exceeded:
        return "Exceeded"
    if pct >= t.achieved:
        return "Achieved"
    if pct >= t.on_track:
        return "On Track"
    if pct >= t.at_risk:
        return "At Risk"
    return "Below Target"


def achievement_pct(target: float, actual: float, direction: str = "higher") -> float:
    """Achievement percentage for a single goal. Returns NaN when undefined."""
    if target is None or actual is None:
        return float("nan")
    if direction == "lower":
        if actual <= 0:
            return ACHIEVEMENT_CAP if target >= 0 else float("nan")
        return target / actual * 100.0
    if target <= 0:
        return float("nan")
    return actual / target * 100.0


def r1(x: Any) -> float | None:
    """Round to 1 decimal for presentation; None for NaN."""
    if x is None:
        return None
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(xf) or math.isinf(xf):
        return None
    return round(xf, 1)


def prev_period(periods: list[str], period: str) -> str | None:
    if period not in periods:
        return None
    idx = periods.index(period)
    return periods[idx - 1] if idx > 0 else None


# --------------------------------------------------------------------------- dataset


@dataclass
class Dataset:
    departments: pd.DataFrame  # id, code, name, name_ar
    employees: pd.DataFrame  # id, code, name, job_title, department_id
    goals: pd.DataFrame  # id, code, title, title_ar, level, department_id, owner_employee_id, parent_id, unit, weight, direction, rollup
    records: pd.DataFrame  # goal_id, employee_id, period, target, actual
    dependencies: pd.DataFrame  # goal_id, depends_on_goal_id, note

    @property
    def periods(self) -> list[str]:
        return sorted(self.records["period"].unique().tolist()) if not self.records.empty else []

    @property
    def latest_period(self) -> str | None:
        p = self.periods
        return p[-1] if p else None

    def resolve_period(self, period: str | None) -> str | None:
        if period and period in self.periods:
            return period
        if period and period not in self.periods:
            raise ValueError(f"Unknown period '{period}'. Available: {', '.join(self.periods) or 'none'}")
        return self.latest_period

    def dept_name(self, dept_id: int | None) -> str | None:
        if dept_id is None or self.departments.empty:
            return None
        row = self.departments.loc[self.departments["id"] == dept_id]
        return None if row.empty else str(row.iloc[0]["name"])


def _frame(rows: list[dict], columns: list[str]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=columns)


def load_dataset(db: Session, department_id: int | None = None) -> Dataset:
    """Load all analytics inputs, optionally restricted to one department (RBAC scope).

    When scoped, organization goals are kept (for alignment context) but their roll-ups
    only include the in-scope department's goals.
    """
    deps = db.execute(select(Department)).scalars().all()
    emps = db.execute(select(Employee)).scalars().all()
    goals = db.execute(select(Goal)).scalars().all()
    recs = db.execute(select(PerformanceRecord)).scalars().all()
    gdeps = db.execute(select(GoalDependency)).scalars().all()

    d_df = _frame([{"id": d.id, "code": d.code, "name": d.name, "name_ar": d.name_ar} for d in deps],
                  ["id", "code", "name", "name_ar"])
    e_df = _frame(
        [{"id": e.id, "code": e.code, "name": e.name, "job_title": e.job_title, "department_id": e.department_id}
         for e in emps],
        ["id", "code", "name", "job_title", "department_id"],
    )
    g_cols = ["id", "code", "title", "title_ar", "level", "department_id", "owner_employee_id", "parent_id",
              "unit", "weight", "direction", "rollup"]
    g_df = _frame([{c: getattr(g, c) for c in g_cols} for g in goals], g_cols)
    r_df = _frame(
        [{"goal_id": r.goal_id, "employee_id": r.employee_id, "period": r.period, "target": float(r.target),
          "actual": float(r.actual)} for r in recs],
        ["goal_id", "employee_id", "period", "target", "actual"],
    )
    dep_df = _frame([{"goal_id": x.goal_id, "depends_on_goal_id": x.depends_on_goal_id, "note": x.note} for x in gdeps],
                    ["goal_id", "depends_on_goal_id", "note"])

    if department_id is not None:
        d_df = d_df[d_df["id"] == department_id]
        e_df = e_df[e_df["department_id"] == department_id]
        g_df = g_df[(g_df["level"] == "organization") | (g_df["department_id"] == department_id)]
        r_df = r_df[r_df["goal_id"].isin(g_df["id"])]
        dep_df = dep_df[dep_df["goal_id"].isin(g_df["id"]) | dep_df["depends_on_goal_id"].isin(g_df["id"])]

    return Dataset(d_df.reset_index(drop=True), e_df.reset_index(drop=True), g_df.reset_index(drop=True),
                   r_df.reset_index(drop=True), dep_df.reset_index(drop=True))


# --------------------------------------------------------------------------- core computations


def individual_goal_frame(ds: Dataset) -> pd.DataFrame:
    """One row per (individual goal, period) with achievement and status."""
    cols = ["goal_id", "code", "title", "title_ar", "unit", "weight", "direction", "parent_id", "employee_id",
            "department_id", "period", "target", "actual", "achievement", "capped", "status", "gap"]
    if ds.records.empty or ds.goals.empty:
        return pd.DataFrame(columns=cols)
    ind = ds.goals[ds.goals["level"] == "individual"]
    df = ds.records.merge(
        ind[["id", "code", "title", "title_ar", "unit", "weight", "direction", "parent_id", "owner_employee_id",
             "department_id"]],
        left_on="goal_id", right_on="id", how="inner",
    )
    if df.empty:
        return pd.DataFrame(columns=cols)
    df["employee_id"] = df["employee_id"].fillna(df["owner_employee_id"])
    df["achievement"] = [achievement_pct(t, a, d) for t, a, d in zip(df["target"], df["actual"], df["direction"])]
    df["capped"] = df["achievement"].clip(upper=ACHIEVEMENT_CAP)
    df["status"] = df["achievement"].map(status_for)
    # Shortfall in goal units (positive = missed). For lower-is-better goals, overshoot is the gap.
    df["gap"] = np.where(df["direction"] == "lower", df["actual"] - df["target"], df["target"] - df["actual"])
    return df[cols]


def employee_scores(ds: Dataset, ind: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per (employee, period): weighted score, status, and goal counts."""
    ind = individual_goal_frame(ds) if ind is None else ind
    cols = ["employee_id", "period", "score", "status", "goals", "goals_met", "target_sum_weight"]
    valid = ind.dropna(subset=["capped"])
    if valid.empty:
        return pd.DataFrame(columns=cols)
    valid = valid.assign(wx=valid["capped"] * valid["weight"], met=(valid["achievement"] >= 100).astype(int))
    g = valid.groupby(["employee_id", "period"], as_index=False).agg(
        wx=("wx", "sum"), w=("weight", "sum"), goals=("goal_id", "count"), goals_met=("met", "sum"))
    g["score"] = g["wx"] / g["w"]
    g["status"] = g["score"].map(status_for)
    g = g.rename(columns={"w": "target_sum_weight"})
    g["employee_id"] = g["employee_id"].astype(int)
    return g[cols]


def department_goal_frame(ds: Dataset, ind: pd.DataFrame | None = None) -> pd.DataFrame:
    """Roll individual goals up into department goals, per period."""
    ind = individual_goal_frame(ds) if ind is None else ind
    cols = ["goal_id", "code", "title", "title_ar", "department_id", "parent_id", "unit", "weight", "rollup",
            "period", "target", "actual", "achievement", "status", "children"]
    dgoals = ds.goals[ds.goals["level"] == "department"]
    rows: list[dict] = []
    for _, g in dgoals.iterrows():
        kids = ind[ind["parent_id"] == g["id"]]
        own = ds.records[ds.records["goal_id"] == g["id"]]
        periods = sorted(set(kids["period"]).union(own["period"]))
        for p in periods:
            k = kids[kids["period"] == p]
            target = actual = float("nan")
            if not k.empty and g["rollup"] == "sum":
                target, actual = float(k["target"].sum()), float(k["actual"].sum())
                ach = achievement_pct(target, actual, g["direction"])
            elif not k.empty:
                kv = k.dropna(subset=["capped"])
                ach = float((kv["capped"] * kv["weight"]).sum() / kv["weight"].sum()) if not kv.empty else float("nan")
            else:
                o = own[own["period"] == p].iloc[0]
                target, actual = float(o["target"]), float(o["actual"])
                ach = achievement_pct(target, actual, g["direction"])
            rows.append({
                "goal_id": int(g["id"]), "code": g["code"], "title": g["title"], "title_ar": g["title_ar"],
                "department_id": g["department_id"], "parent_id": g["parent_id"], "unit": g["unit"],
                "weight": float(g["weight"]), "rollup": g["rollup"], "period": p, "target": target, "actual": actual,
                "achievement": ach, "status": status_for(ach), "children": int(len(k)),
            })
    return pd.DataFrame(rows, columns=cols)


def org_goal_frame(ds: Dataset, dg: pd.DataFrame | None = None) -> pd.DataFrame:
    dg = department_goal_frame(ds) if dg is None else dg
    cols = ["goal_id", "code", "title", "title_ar", "unit", "period", "achievement", "status", "children"]
    ogoals = ds.goals[ds.goals["level"] == "organization"]
    rows: list[dict] = []
    for _, g in ogoals.iterrows():
        kids = dg[dg["parent_id"] == g["id"]].dropna(subset=["achievement"])
        for p, k in kids.groupby("period"):
            capped = k["achievement"].clip(upper=ACHIEVEMENT_CAP)
            ach = float((capped * k["weight"]).sum() / k["weight"].sum())
            rows.append({"goal_id": int(g["id"]), "code": g["code"], "title": g["title"], "title_ar": g["title_ar"],
                         "unit": g["unit"], "period": p, "achievement": ach, "status": status_for(ach),
                         "children": int(len(k))})
    return pd.DataFrame(rows, columns=cols)


# --------------------------------------------------------------------------- analytics API


class Analytics:
    """Facade over the computations for one dataset (one request / one scope)."""

    def __init__(self, ds: Dataset):
        self.ds = ds
        self.ind = individual_goal_frame(ds)
        self.emp = employee_scores(ds, self.ind)
        self.dg = department_goal_frame(ds, self.ind)
        self.og = org_goal_frame(ds, self.dg)
        emp_meta = ds.employees.rename(columns={"id": "employee_id", "name": "employee_name", "code": "employee_code"})
        self.emp = self.emp.merge(emp_meta[["employee_id", "employee_code", "employee_name", "job_title",
                                            "department_id"]], on="employee_id", how="left")

    # ---- periods
    @property
    def periods(self) -> list[str]:
        return self.ds.periods

    def period(self, period: str | None) -> str | None:
        return self.ds.resolve_period(period)

    # ---- summary
    def summary(self, period: str | None) -> dict:
        p = self.period(period)
        if p is None:
            return {"period": None, "periods": [], "empty": True}
        cur = self.emp[self.emp["period"] == p]
        pp = prev_period(self.periods, p)
        prev = self.emp[self.emp["period"] == pp] if pp else self.emp.iloc[0:0]
        overall = float(cur["score"].mean()) if not cur.empty else float("nan")
        prev_overall = float(prev["score"].mean()) if not prev.empty else float("nan")
        dist = {s: int((cur["status"] == s).sum()) for s in STATUSES}
        level_counts = self.ds.goals["level"].value_counts().to_dict()
        at_risk = self.at_risk_goals(p)
        return {
            "period": p,
            "previous_period": pp,
            "periods": self.periods,
            "empty": False,
            "total_goals": int(len(self.ds.goals)),
            "goals_by_level": {lvl: int(level_counts.get(lvl, 0)) for lvl in ("organization", "department", "individual")},
            "employees_measured": int(len(cur)),
            "overall_achievement": r1(overall),
            "overall_achievement_previous": r1(prev_overall),
            "overall_change_pp": r1(overall - prev_overall) if not math.isnan(prev_overall) else None,
            "employees_achieved": int((cur["score"] >= settings.thresholds.achieved).sum()),
            "employees_exceeded": int((cur["score"] >= settings.thresholds.exceeded).sum()),
            "employees_below_target": int((cur["score"] < settings.thresholds.achieved).sum()),
            "status_distribution": dist,
            "goals_at_risk_count": len(at_risk),
            "thresholds": settings.thresholds.__dict__,
        }

    # ---- employees
    def employees(self, period: str | None, department_id: int | None = None, status: str | None = None,
                  search: str | None = None) -> list[dict]:
        p = self.period(period)
        if p is None:
            return []
        cur = self.emp[self.emp["period"] == p].copy()
        pp = prev_period(self.periods, p)
        prev = self.emp[self.emp["period"] == pp][["employee_id", "score"]].rename(columns={"score": "prev_score"}) \
            if pp else pd.DataFrame(columns=["employee_id", "prev_score"])
        cur = cur.merge(prev, on="employee_id", how="left")
        if department_id is not None:
            cur = cur[cur["department_id"] == department_id]
        if status:
            cur = cur[cur["status"] == status]
        if search:
            s = search.lower()
            cur = cur[cur["employee_name"].str.lower().str.contains(s, regex=False)
                      | cur["employee_code"].str.lower().str.contains(s, regex=False)]
        ind_p = self.ind[self.ind["period"] == p]
        sums = ind_p.groupby("employee_id").agg(goal_count=("goal_id", "count")).reset_index()
        cur = cur.merge(sums, on="employee_id", how="left")
        out = []
        for _, r in cur.sort_values("score", ascending=False).iterrows():
            out.append({
                "employee_id": int(r["employee_id"]), "code": r["employee_code"], "name": r["employee_name"],
                "job_title": r["job_title"], "department_id": int(r["department_id"]),
                "department": self.ds.dept_name(int(r["department_id"])), "period": p,
                "score": r1(r["score"]), "previous_score": r1(r["prev_score"]),
                "change_pp": r1(r["score"] - r["prev_score"]) if pd.notna(r["prev_score"]) else None,
                "status": r["status"], "goals": int(r["goals"]), "goals_met": int(r["goals_met"]),
            })
        return out

    def employee_detail(self, employee_id: int, period: str | None) -> dict | None:
        emp = self.ds.employees[self.ds.employees["id"] == employee_id]
        if emp.empty:
            return None
        e = emp.iloc[0]
        p = self.period(period)
        hist = self.emp[self.emp["employee_id"] == employee_id].sort_values("period")
        goals = self.ind[(self.ind["employee_id"] == employee_id) & (self.ind["period"] == p)]
        goal_hist = self.ind[self.ind["employee_id"] == employee_id].sort_values("period")
        parent_titles = self.ds.goals.set_index("id")["title"].to_dict()
        cur = hist[hist["period"] == p]
        return {
            "employee_id": int(e["id"]), "code": e["code"], "name": e["name"], "job_title": e["job_title"],
            "department_id": int(e["department_id"]), "department": self.ds.dept_name(int(e["department_id"])),
            "period": p,
            "score": r1(cur["score"].iloc[0]) if not cur.empty else None,
            "status": cur["status"].iloc[0] if not cur.empty else None,
            "history": [{"period": r["period"], "score": r1(r["score"]), "status": r["status"]} for _, r in hist.iterrows()],
            "goals": [{
                "goal_id": int(g["goal_id"]), "code": g["code"], "title": g["title"], "title_ar": g["title_ar"],
                "unit": g["unit"], "weight": float(g["weight"]), "direction": g["direction"],
                "target": r1(g["target"]), "actual": r1(g["actual"]), "achievement": r1(g["achievement"]),
                "status": g["status"], "gap": r1(g["gap"]),
                "parent_goal": parent_titles.get(g["parent_id"]) if pd.notna(g["parent_id"]) else None,
                "history": [{"period": h["period"], "target": r1(h["target"]), "actual": r1(h["actual"]),
                             "achievement": r1(h["achievement"])}
                            for _, h in goal_hist[goal_hist["goal_id"] == g["goal_id"]].iterrows()],
            } for _, g in goals.iterrows()],
        }

    # ---- departments
    def departments(self, period: str | None, compare_to: str | None = None) -> list[dict]:
        p = self.period(period)
        if p is None:
            return []
        cmp = compare_to if compare_to in self.periods else prev_period(self.periods, p)
        out = []
        for _, d in self.ds.departments.iterrows():
            cur = self.emp[(self.emp["department_id"] == d["id"]) & (self.emp["period"] == p)]
            old = self.emp[(self.emp["department_id"] == d["id"]) & (self.emp["period"] == cmp)] if cmp else cur.iloc[0:0]
            score = float(cur["score"].mean()) if not cur.empty else float("nan")
            old_score = float(old["score"].mean()) if not old.empty else float("nan")
            dg = self.dg[(self.dg["department_id"] == d["id"]) & (self.dg["period"] == p)]
            out.append({
                "department_id": int(d["id"]), "code": d["code"], "name": d["name"], "name_ar": d["name_ar"],
                "period": p, "compare_period": cmp, "score": r1(score), "compare_score": r1(old_score),
                "change_pp": r1(score - old_score) if not (math.isnan(score) or math.isnan(old_score)) else None,
                "status": status_for(score), "employees": int(len(cur)),
                "employees_achieved": int((cur["score"] >= settings.thresholds.achieved).sum()),
                "achievement_rate": r1((cur["score"] >= settings.thresholds.achieved).mean() * 100) if len(cur) else None,
                "employees_at_risk": int(cur["status"].isin(ATTENTION_STATUSES).sum()),
                "gap_to_target_pp": r1(max(0.0, 100 - score)) if not math.isnan(score) else None,
                "department_goals": [{"goal_id": int(g["goal_id"]), "code": g["code"], "title": g["title"],
                                      "title_ar": g["title_ar"], "achievement": r1(g["achievement"]),
                                      "status": g["status"], "unit": g["unit"], "target": r1(g["target"]),
                                      "actual": r1(g["actual"])} for _, g in dg.iterrows()],
            })
        out.sort(key=lambda x: (x["score"] is None, -(x["score"] or 0)))
        for i, d in enumerate(out, 1):
            d["rank"] = i
        return out

    def department_contributions(self, department_id: int, period: str | None) -> list[dict]:
        """How individual goals contribute to each department goal in the period."""
        p = self.period(period)
        out = []
        dg = self.dg[(self.dg["department_id"] == department_id) & (self.dg["period"] == p)]
        names = self.ds.employees.set_index("id")["name"].to_dict()
        for _, g in dg.iterrows():
            kids = self.ind[(self.ind["parent_id"] == g["goal_id"]) & (self.ind["period"] == p)]
            total_actual = float(kids["actual"].sum()) if g["rollup"] == "sum" else None
            wsum = float(kids["weight"].sum()) or 1.0
            out.append({
                "goal_id": int(g["goal_id"]), "code": g["code"], "title": g["title"], "title_ar": g["title_ar"],
                "rollup": g["rollup"], "unit": g["unit"], "achievement": r1(g["achievement"]), "status": g["status"],
                "contributors": sorted([{
                    "employee_id": int(k["employee_id"]), "employee": names.get(int(k["employee_id"])),
                    "goal_code": k["code"], "goal": k["title"], "achievement": r1(k["achievement"]),
                    "status": k["status"], "actual": r1(k["actual"]), "target": r1(k["target"]),
                    "share_of_actual_pct": r1(k["actual"] / total_actual * 100) if total_actual else None,
                    "weight_share_pct": r1(k["weight"] / wsum * 100),
                } for _, k in kids.iterrows()], key=lambda c: -(c["share_of_actual_pct"] or c["weight_share_pct"] or 0)),
            })
        return out

    # ---- trends
    def trends(self) -> dict:
        org = self.emp.groupby("period")["score"].mean()
        series = [{"period": p, "organization": r1(org.get(p))} for p in self.periods]
        names = self.ds.departments.set_index("id")["name"].to_dict()
        dept = self.emp.groupby(["period", "department_id"])["score"].mean()
        for row in series:
            for did, name in names.items():
                row[name] = r1(dept.get((row["period"], did)))
        achieved = self.emp.assign(ok=self.emp["score"] >= settings.thresholds.achieved).groupby("period")["ok"].mean()
        for row in series:
            row["achievement_rate"] = r1(achieved.get(row["period"], float("nan")) * 100)
        return {"periods": self.periods, "departments": list(names.values()), "series": series}

    # ---- risk
    def at_risk_goals(self, period: str | None, limit: int | None = None) -> list[dict]:
        """Goals in an attention status, or below 100% with a declining 2-period trend."""
        p = self.period(period)
        if p is None:
            return []
        pp = prev_period(self.periods, p)
        ppp = prev_period(self.periods, pp) if pp else None
        names = self.ds.employees.set_index("id")["name"].to_dict()
        out: list[dict] = []

        def hist(frame: pd.DataFrame, gid: int, per: str | None) -> float | None:
            if per is None:
                return None
            v = frame[(frame["goal_id"] == gid) & (frame["period"] == per)]["achievement"]
            return float(v.iloc[0]) if not v.empty and pd.notna(v.iloc[0]) else None

        for level, frame in (("department", self.dg), ("individual", self.ind), ("organization", self.og)):
            cur = frame[frame["period"] == p]
            for _, g in cur.iterrows():
                ach = g["achievement"]
                if pd.isna(ach):
                    continue
                a1, a2 = hist(frame, g["goal_id"], pp), hist(frame, g["goal_id"], ppp)
                reasons = []
                if g["status"] in ATTENTION_STATUSES:
                    reasons.append("below_threshold")
                if a1 is not None and a2 is not None and ach < 100 and ach < a1 < a2 and (a2 - ach) >= MIN_DECLINE_PP:
                    reasons.append("declining_two_periods")
                if not reasons:
                    continue
                emp_id = g.get("employee_id") if level == "individual" else None
                dept_id = g.get("department_id")
                out.append({
                    "goal_id": int(g["goal_id"]), "code": g["code"], "title": g["title"], "title_ar": g.get("title_ar"),
                    "level": level, "period": p, "achievement": r1(ach), "previous_achievement": r1(a1),
                    "status": g["status"], "reasons": reasons, "unit": g.get("unit"),
                    "target": r1(g.get("target")), "actual": r1(g.get("actual")),
                    "employee_id": int(emp_id) if emp_id is not None and pd.notna(emp_id) else None,
                    "employee": names.get(int(emp_id)) if emp_id is not None and pd.notna(emp_id) else None,
                    "department_id": int(dept_id) if dept_id is not None and pd.notna(dept_id) else None,
                    "department": self.ds.dept_name(int(dept_id)) if dept_id is not None and pd.notna(dept_id) else None,
                })
        level_rank = {"organization": 0, "department": 1, "individual": 2}
        out.sort(key=lambda x: (level_rank[x["level"]], x["achievement"]))
        return out[:limit] if limit else out

    # ---- period comparison, movers and anomalies
    def compare_periods(self, current: str | None, previous: str | None) -> dict:
        p = self.period(current)
        q = previous if previous in self.periods else prev_period(self.periods, p) if p else None
        if p is None or q is None:
            return {"current": p, "previous": q, "available": False}
        a = self.emp[self.emp["period"] == p][["employee_id", "employee_name", "department_id", "score", "status"]]
        b = self.emp[self.emp["period"] == q][["employee_id", "score", "status"]].rename(
            columns={"score": "prev_score", "status": "prev_status"})
        m = a.merge(b, on="employee_id", how="inner")
        m["delta"] = m["score"] - m["prev_score"]
        org_a, org_b = float(a["score"].mean()), float(b["prev_score"].mean())
        return {
            "current": p, "previous": q, "available": True,
            "organization": {"current": r1(org_a), "previous": r1(org_b), "change_pp": r1(org_a - org_b)},
            "departments": [{k: d[k] for k in ("department_id", "name", "score", "compare_score", "change_pp")}
                            for d in self.departments(p, q)],
            "status_moves": {
                "improved_into_achieved": int(((m["score"] >= 100) & (m["prev_score"] < 100)).sum()),
                "dropped_below_target": int(((m["score"] < 100) & (m["prev_score"] >= 100)).sum()),
            },
            "employees_compared": int(len(m)),
        }

    def movers(self, period: str | None, n: int = 5) -> dict:
        p = self.period(period)
        pp = prev_period(self.periods, p) if p else None
        if not pp:
            return {"period": p, "previous_period": None, "improved": [], "declined": []}
        rows = [e for e in self.employees(p) if e["change_pp"] is not None]
        rows.sort(key=lambda e: e["change_pp"], reverse=True)
        keep = ("employee_id", "name", "department", "score", "previous_score", "change_pp", "status")
        return {
            "period": p, "previous_period": pp,
            "improved": [{k: e[k] for k in keep} for e in rows[:n] if e["change_pp"] > 0],
            "declined": [{k: e[k] for k in keep} for e in reversed(rows[-n:]) if e["change_pp"] < 0],
        }

    def anomalies(self, period: str | None, z_threshold: float = 2.0, min_change_pp: float = 15.0) -> list[dict]:
        """Unusual period-over-period changes: |z| of the change across employees >= threshold
        AND absolute change >= min_change_pp. Purely statistical — not an explanation."""
        p = self.period(period)
        rows = [e for e in self.employees(p) if e["change_pp"] is not None] if p else []
        if len(rows) < 5:
            return []
        changes = np.array([e["change_pp"] for e in rows], dtype=float)
        mu, sd = float(changes.mean()), float(changes.std(ddof=0))
        if sd == 0:
            return []
        out = []
        for e in rows:
            z = (e["change_pp"] - mu) / sd
            if abs(z) >= z_threshold and abs(e["change_pp"]) >= min_change_pp:
                out.append({"type": "employee_score_change", "employee_id": e["employee_id"], "name": e["name"],
                            "department": e["department"], "score": e["score"],
                            "previous_score": e["previous_score"], "change_pp": e["change_pp"], "z_score": r1(z),
                            "direction": "spike" if z > 0 else "drop"})
        out.sort(key=lambda x: -abs(x["z_score"]))
        return out

    def gaps(self, period: str | None, n: int = 10) -> dict:
        """Largest performance gaps: employees furthest below 100 and goals with biggest misses."""
        p = self.period(period)
        emps = [e for e in self.employees(p) if e["score"] is not None and e["score"] < 100]
        emps.sort(key=lambda e: e["score"])
        cur = self.ind[(self.ind["period"] == p) & (self.ind["achievement"] < 100)].sort_values("achievement")
        names = self.ds.employees.set_index("id")["name"].to_dict()
        goals = [{"goal_id": int(g["goal_id"]), "code": g["code"], "title": g["title"],
                  "title_ar": (g["title_ar"] if "title_ar" in g and isinstance(g["title_ar"], str) else None),
                  "employee": names.get(int(g["employee_id"])), "department": self.ds.dept_name(int(g["department_id"])),
                  "target": r1(g["target"]), "actual": r1(g["actual"]), "unit": g["unit"],
                  "achievement": r1(g["achievement"]), "shortfall": r1(g["gap"])} for _, g in cur.head(n).iterrows()]
        depts = [{"name": d["name"], "score": d["score"], "gap_to_target_pp": d["gap_to_target_pp"]}
                 for d in self.departments(p) if d["gap_to_target_pp"]]
        return {"period": p, "employees": [{k: e[k] for k in ("employee_id", "name", "department", "score", "status")}
                                           for e in emps[:n]],
                "goals": goals, "departments": sorted(depts, key=lambda d: -d["gap_to_target_pp"])}

    # ---- alignment
    def alignment(self, period: str | None) -> dict:
        p = self.period(period)
        g = self.ds.goals
        ach: dict[int, dict] = {}
        for frame in (self.og, self.dg, self.ind):
            for _, r in frame[frame["period"] == p].iterrows():
                ach[int(r["goal_id"])] = {"achievement": r1(r["achievement"]), "status": r["status"]}
        names = self.ds.employees.set_index("id")["name"].to_dict()

        def node(row: pd.Series) -> dict:
            gid = int(row["id"])
            return {
                "goal_id": gid, "code": row["code"], "title": row["title"], "title_ar": row["title_ar"],
                "level": row["level"], "unit": row["unit"], "weight": float(row["weight"]),
                "department": self.ds.dept_name(int(row["department_id"])) if pd.notna(row["department_id"]) else None,
                "owner": names.get(int(row["owner_employee_id"])) if pd.notna(row["owner_employee_id"]) else None,
                **ach.get(gid, {"achievement": None, "status": None}),
                "children": [node(c) for _, c in g[g["parent_id"] == gid].iterrows()],
            }

        tree = [node(r) for _, r in g[g["level"] == "organization"].iterrows()]
        unaligned = [{"goal_id": int(r["id"]), "code": r["code"], "title": r["title"], "level": r["level"],
                      "department": self.ds.dept_name(int(r["department_id"])) if pd.notna(r["department_id"]) else None,
                      "owner": names.get(int(r["owner_employee_id"])) if pd.notna(r["owner_employee_id"]) else None,
                      **ach.get(int(r["id"]), {"achievement": None, "status": None})}
                     for _, r in g[(g["level"] != "organization") & g["parent_id"].isna()].iterrows()]
        # Department goals with no contributing individual goals are also an alignment gap.
        child_parents = set(g.loc[g["level"] == "individual", "parent_id"].dropna().astype(int))
        empty_dept_goals = [{"goal_id": int(r["id"]), "code": r["code"], "title": r["title"],
                             "department": self.ds.dept_name(int(r["department_id"])) if pd.notna(r["department_id"]) else None}
                            for _, r in g[(g["level"] == "department")].iterrows() if int(r["id"]) not in child_parents]
        behind = [{"goal_id": int(r["goal_id"]), "code": r["code"], "title": r["title"],
                   "department": self.ds.dept_name(int(r["department_id"])) if pd.notna(r["department_id"]) else None,
                   "achievement": r1(r["achievement"]), "status": r["status"]}
                  for _, r in self.dg[(self.dg["period"] == p) & self.dg["status"].isin(ATTENTION_STATUSES)].iterrows()]
        titles = g.set_index("id")[["code", "title", "department_id"]].to_dict("index")
        dependencies = []
        for _, d in self.ds.dependencies.iterrows():
            a, b = int(d["goal_id"]), int(d["depends_on_goal_id"])
            if a not in titles or b not in titles:
                continue
            up = ach.get(b, {})
            dependencies.append({
                "goal_id": a, "goal": titles[a]["title"], "goal_code": titles[a]["code"],
                "goal_department": self.ds.dept_name(int(titles[a]["department_id"])) if pd.notna(titles[a]["department_id"]) else None,
                "depends_on_goal_id": b, "depends_on": titles[b]["title"], "depends_on_code": titles[b]["code"],
                "depends_on_department": self.ds.dept_name(int(titles[b]["department_id"])) if pd.notna(titles[b]["department_id"]) else None,
                "note": d["note"], "upstream_achievement": up.get("achievement"), "upstream_status": up.get("status"),
                "goal_achievement": ach.get(a, {}).get("achievement"),
                "risk": up.get("status") in ATTENTION_STATUSES,
            })
        total_non_org = int((g["level"] != "organization").sum())
        return {
            "period": p, "tree": tree, "unaligned_goals": unaligned, "department_goals_without_contributors": empty_dept_goals,
            "department_goals_behind": behind, "dependencies": dependencies,
            "alignment_rate": r1((1 - len(unaligned) / total_non_org) * 100) if total_non_org else None,
        }
