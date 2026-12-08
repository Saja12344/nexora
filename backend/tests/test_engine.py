import math

import pandas as pd
import pytest

from app.analytics.engine import (
    ACHIEVEMENT_CAP,
    Analytics,
    Dataset,
    achievement_pct,
    status_for,
)


def test_achievement_higher_and_lower():
    assert achievement_pct(200, 150, "higher") == 75.0
    assert achievement_pct(30, 40, "lower") == 75.0  # took longer than target time
    assert achievement_pct(30, 20, "lower") == 150.0
    assert math.isnan(achievement_pct(0, 10, "higher"))
    assert achievement_pct(10, 0, "lower") == ACHIEVEMENT_CAP


@pytest.mark.parametrize("pct,status", [(120, "Exceeded"), (105, "Exceeded"), (100, "Achieved"), (95, "On Track"),
                                        (90, "On Track"), (80, "At Risk"), (74.9, "Below Target"), (None, None)])
def test_status_thresholds(pct, status):
    assert status_for(pct) == status


def _dataset():
    departments = pd.DataFrame([{"id": 1, "code": "D", "name": "Dept", "name_ar": None}])
    employees = pd.DataFrame([
        {"id": 1, "code": "E1", "name": "Alpha", "job_title": None, "department_id": 1},
        {"id": 2, "code": "E2", "name": "Beta", "job_title": None, "department_id": 1},
    ])
    g = lambda **kw: {"title_ar": None, "department_id": 1, "owner_employee_id": None, "parent_id": None,  # noqa: E731
                      "unit": "u", "weight": 1.0, "direction": "higher", "rollup": "sum", **kw}
    goals = pd.DataFrame([
        g(id=10, code="ORG", title="Org", level="organization", department_id=None),
        g(id=20, code="DG", title="Dept goal", level="department", parent_id=10, rollup="sum"),
        g(id=30, code="I1", title="A1", level="individual", owner_employee_id=1, parent_id=20, weight=3.0),
        g(id=31, code="I2", title="A2", level="individual", owner_employee_id=1, parent_id=None, weight=1.0),
        g(id=40, code="I3", title="B1", level="individual", owner_employee_id=2, parent_id=20, weight=1.0),
    ])
    records = pd.DataFrame([
        {"goal_id": 30, "employee_id": 1, "period": "2026-01", "target": 100, "actual": 100},
        {"goal_id": 31, "employee_id": 1, "period": "2026-01", "target": 10, "actual": 30},  # 300% -> capped 150
        {"goal_id": 40, "employee_id": 2, "period": "2026-01", "target": 100, "actual": 50},
        {"goal_id": 30, "employee_id": 1, "period": "2026-02", "target": 100, "actual": 90},
        {"goal_id": 31, "employee_id": 1, "period": "2026-02", "target": 10, "actual": 10},
        {"goal_id": 40, "employee_id": 2, "period": "2026-02", "target": 100, "actual": 80},
    ])
    deps = pd.DataFrame(columns=["goal_id", "depends_on_goal_id", "note"])
    return Dataset(departments, employees, goals, records, deps)


def test_weighted_capped_employee_score():
    a = Analytics(_dataset())
    jan = {e["name"]: e for e in a.employees("2026-01")}
    # Alpha: (100*3 + 150*1) / 4 = 112.5 (the 300% goal is capped at 150)
    assert jan["Alpha"]["score"] == 112.5
    assert jan["Alpha"]["status"] == "Exceeded"
    assert jan["Beta"]["score"] == 50.0


def test_department_goal_sum_rollup_and_org_rollup():
    a = Analytics(_dataset())
    dg = a.dg[a.dg["period"] == "2026-01"].iloc[0]
    # sum rollup: targets 200, actuals 150 -> 75%
    assert dg["target"] == 200 and dg["actual"] == 150 and dg["achievement"] == 75.0
    og = a.og[a.og["period"] == "2026-01"].iloc[0]
    assert og["achievement"] == 75.0


def test_summary_and_period_comparison():
    a = Analytics(_dataset())
    s = a.summary("2026-02")
    # Alpha feb: (90*3+100)/4 = 92.5 ; Beta 80 -> mean 86.25
    assert s["overall_achievement"] == pytest.approx(86.2, abs=0.1)
    assert s["previous_period"] == "2026-01"
    assert s["employees_achieved"] == 0 and s["employees_below_target"] == 2
    cmp = a.compare_periods("2026-02", "2026-01")
    assert cmp["status_moves"]["dropped_below_target"] == 1


def test_alignment_detects_unaligned_goal():
    a = Analytics(_dataset())
    al = a.alignment("2026-01")
    assert [g["code"] for g in al["unaligned_goals"]] == ["I2"]
    assert al["tree"][0]["children"][0]["code"] == "DG"


def test_unknown_period_raises():
    a = Analytics(_dataset())
    with pytest.raises(ValueError):
        a.summary("2030-01")
