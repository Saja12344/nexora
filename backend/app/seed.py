"""Deterministic fictional demo data.

All organizations, people and numbers are fictional. The generator is seeded, so every
install produces the same dataset (useful for tests and demos). It includes deliberate
"stories" so the analytics and AI have something real to find:

* Marketing dips over the last two months (lead generation falls behind).
* Engineering improves steadily.
* One Sales employee spikes in the latest month; one Operations employee drops sharply.
* A few individual goals are not aligned to any department goal, one department goal has
  no organizational parent, and one has no contributing individual goals.

Run ``python -m app.seed --export sample_data`` to regenerate the sample import files.
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import hash_password
from .db import Base, SessionLocal, engine
from .models import (
    Department,
    Employee,
    Goal,
    GoalDependency,
    ImportBatch,
    PerformanceRecord,
    Report,
    User,
)

PERIODS = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]

DEPARTMENTS = [
    ("SAL", "Sales", "المبيعات"),
    ("MKT", "Marketing", "التسويق"),
    ("OPS", "Operations", "العمليات"),
    ("CS", "Customer Success", "نجاح العملاء"),
    ("FIN", "Finance", "المالية"),
    ("ENG", "Engineering", "الهندسة"),
]

ORG_GOALS = [
    ("ORG-1", "Grow annual revenue by 18%", "نمو الإيرادات السنوية بنسبة 18%"),
    ("ORG-2", "Deliver an excellent customer experience", "تقديم تجربة عملاء متميزة"),
    ("ORG-3", "Improve operational efficiency", "رفع الكفاءة التشغيلية"),
    ("ORG-4", "Accelerate product delivery", "تسريع تسليم المنتجات"),
]

# code, dept, parent org goal, title, title_ar, unit, rollup, direction, individual title, ind title ar, base target
DEPT_GOALS = [
    ("SAL-G1", "SAL", "ORG-1", "Achieve new-business revenue", "تحقيق إيرادات الأعمال الجديدة", "SAR", "sum", "higher",
     "Closed new-business revenue", "إيرادات الأعمال الجديدة المغلقة", 420000),
    ("SAL-G2", "SAL", "ORG-1", "Build qualified sales pipeline", "بناء خط مبيعات مؤهل", "SAR", "sum", "higher",
     "Qualified pipeline generated", "خط المبيعات المؤهل", 1200000),
    ("MKT-G1", "MKT", "ORG-1", "Generate marketing-qualified leads", "توليد عملاء محتملين مؤهلين", "leads", "sum", "higher",
     "Marketing-qualified leads", "العملاء المحتملون المؤهلون", 160),
    ("MKT-G2", "MKT", "ORG-1", "Improve campaign conversion", "تحسين معدل تحويل الحملات", "%", "average", "higher",
     "Campaign conversion rate", "معدل تحويل الحملات", 4.5),
    ("OPS-G1", "OPS", "ORG-3", "On-time order fulfilment", "تنفيذ الطلبات في الوقت المحدد", "%", "average", "higher",
     "Orders fulfilled on time", "الطلبات المنفذة في الوقت", 96),
    ("OPS-G2", "OPS", "ORG-3", "Reduce processing cost per order", "خفض تكلفة معالجة الطلب", "SAR", "average", "lower",
     "Processing cost per order", "تكلفة معالجة الطلب", 38),
    ("CS-G1", "CS", "ORG-2", "Raise customer satisfaction (CSAT)", "رفع رضا العملاء", "score", "average", "higher",
     "CSAT score", "مؤشر رضا العملاء", 4.6),
    ("CS-G2", "CS", "ORG-2", "Reduce first-response time", "خفض زمن الاستجابة الأولى", "minutes", "average", "lower",
     "First-response time", "زمن الاستجابة الأولى", 30),
    ("FIN-G1", "FIN", "ORG-3", "Close the books on schedule", "إقفال الحسابات في موعدها", "days", "average", "lower",
     "Days to monthly close", "أيام الإقفال الشهري", 6),
    ("FIN-G2", "FIN", "ORG-1", "Improve collections", "تحسين التحصيل", "SAR", "sum", "higher",
     "Receivables collected", "الذمم المحصلة", 900000),
    ("ENG-G1", "ENG", "ORG-4", "Ship roadmap features", "إطلاق مزايا خارطة الطريق", "features", "sum", "higher",
     "Roadmap features shipped", "المزايا المطلقة", 3),
    ("ENG-G2", "ENG", "ORG-2", "Resolve incidents within SLA", "حل الأعطال ضمن مستوى الخدمة", "%", "average", "higher",
     "Incidents resolved within SLA", "الأعطال المحلولة ضمن المستوى", 95),
]

# Department goal with no organizational parent (alignment gap, measured on its own record)
UNALIGNED_DEPT_GOAL = ("MKT-G3", "MKT", "Brand awareness survey score", "مؤشر الوعي بالعلامة", "score", 62)
# Department goal with no contributing individual goals
EMPTY_DEPT_GOAL = ("ENG-G3", "ENG", "ORG-4", "Reduce technical debt backlog", "تقليل الديون التقنية")

DEPENDENCIES = [
    ("SAL-G2", "MKT-G1", "Pipeline depends on marketing lead volume"),
    ("SAL-G1", "OPS-G1", "Revenue recognition depends on on-time delivery"),
    ("CS-G1", "ENG-G2", "Satisfaction depends on incident resolution"),
    ("FIN-G2", "SAL-G1", "Collections depend on closed revenue"),
]

FIRST = ["Layla", "Omar", "Nadia", "Karim", "Sara", "Yousef", "Huda", "Tariq", "Lina", "Faris", "Maya", "Ziad",
         "Rania", "Adel", "Dana", "Hadi", "Noura", "Sami", "Reem", "Basel", "Jana", "Malik", "Salma", "Fadi"]
LAST = ["Haddad", "Qasim", "Rahal", "Nasser", "Khalil", "Aziz", "Farouk", "Mansour", "Saleh", "Darwish",
        "Hamdan", "Yassin", "Barakat", "Sabri", "Tamimi", "Zayed"]
TITLES = {
    "SAL": ["Account Executive", "Senior Account Executive", "Sales Lead"],
    "MKT": ["Marketing Specialist", "Campaign Manager", "Growth Marketer"],
    "OPS": ["Operations Analyst", "Fulfilment Coordinator", "Operations Lead"],
    "CS": ["Customer Success Manager", "Support Specialist", "CS Lead"],
    "FIN": ["Financial Analyst", "Accountant", "Collections Specialist"],
    "ENG": ["Software Engineer", "Senior Engineer", "Site Reliability Engineer"],
}
EMPLOYEES_PER_DEPT = 8

DEMO_USERS = [
    ("admin@nexora.demo", "Avery Admin", "admin", None, "NexoraAdmin!26"),
    ("executive@nexora.demo", "Jordan Executive", "executive", None, "NexoraExec!26"),
    ("sales.manager@nexora.demo", "Morgan (Sales Manager)", "manager", "SAL", "NexoraManager!26"),
    ("marketing.manager@nexora.demo", "Riley (Marketing Manager)", "manager", "MKT", "NexoraManager!26"),
]


def _dept_effect(dept: str, month_idx: int) -> float:
    """Department-wide drift in achievement points per month (the 'stories')."""
    if dept == "MKT":
        return [2, 1, 0, -1, -9, -16][month_idx]
    if dept == "ENG":
        return -6 + month_idx * 2.6
    if dept == "SAL":
        return [0, 1, 3, 2, 4, 5][month_idx]
    return 0.0


def _round_value(unit: str, v: float) -> float:
    if unit in ("SAR",) and v > 1000:
        return float(round(v / 100) * 100)
    if unit in ("leads", "features"):
        return float(max(0, round(v)))
    if unit == "score":
        return round(v, 2)
    return round(v, 1)


def build_structure(db: Session) -> dict:
    """Create departments and organization/department goals. Returns lookup maps."""
    depts = {}
    for code, name, name_ar in DEPARTMENTS:
        d = Department(code=code, name=name, name_ar=name_ar)
        db.add(d)
        depts[code] = d
    db.flush()
    goals: dict[str, Goal] = {}
    for code, title, title_ar in ORG_GOALS:
        g = Goal(code=code, title=title, title_ar=title_ar, level="organization", unit="%", weight=1.0)
        db.add(g)
        goals[code] = g
    db.flush()
    for code, dcode, parent, title, title_ar, unit, rollup, direction, *_ in DEPT_GOALS:
        g = Goal(code=code, title=title, title_ar=title_ar, level="department", department_id=depts[dcode].id,
                 parent_id=goals[parent].id, unit=unit, rollup=rollup, direction=direction, weight=1.0)
        db.add(g)
        goals[code] = g
    code, dcode, title, title_ar, unit, _ = UNALIGNED_DEPT_GOAL
    goals[code] = Goal(code=code, title=title, title_ar=title_ar, level="department", department_id=depts[dcode].id,
                       unit=unit, weight=0.5)
    code, dcode, parent, title, title_ar = EMPTY_DEPT_GOAL
    goals[code] = Goal(code=code, title=title, title_ar=title_ar, level="department", department_id=depts[dcode].id,
                       parent_id=goals[parent].id, unit="items", weight=0.5)
    db.add_all([goals["MKT-G3"], goals["ENG-G3"]])
    db.flush()
    for a, b, note in DEPENDENCIES:
        db.add(GoalDependency(goal_id=goals[a].id, depends_on_goal_id=goals[b].id, note=note))
    return {"depts": depts, "goals": goals}


def generate_flat_records() -> pd.DataFrame:
    """Generate the individual performance dataset in the flat import format."""
    rng = random.Random(20261208)
    rows = []
    used_names: set[str] = set()
    emp_no = 0
    dept_goal_map: dict[str, list] = {}
    for dg in DEPT_GOALS:
        dept_goal_map.setdefault(dg[1], []).append(dg)
    for dcode, dname, _ in DEPARTMENTS:
        for i in range(EMPLOYEES_PER_DEPT):
            emp_no += 1
            while True:
                name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
                if name not in used_names:
                    used_names.add(name)
                    break
            ecode = f"EMP-{emp_no:03d}"
            title = TITLES[dcode][0 if i < 4 else 1 if i < 7 else 2]
            ability = rng.gauss(98, 8)
            trend = rng.gauss(0, 1.2)
            scale = rng.uniform(0.8, 1.25)
            # stories
            if ecode == "EMP-003":  # Sales spike in the latest month
                spike = {5: 38}
            elif emp_no == 2 * EMPLOYEES_PER_DEPT + 2:  # an Operations employee drops sharply
                spike = {5: -35}
            else:
                spike = {}
            goals = [(dept_goal_map[dcode][0], 0.6), (dept_goal_map[dcode][1], 0.4)]
            extra_unaligned = i == 5  # one per department: certification goal without alignment
            for m_idx, period in enumerate(PERIODS):
                for (dg, weight) in goals:
                    (gcode, _, _, _, _, unit, _, direction, ititle, ititle_ar, base) = dg
                    target = base * scale * (1 + 0.012 * m_idx) if unit in ("SAR", "leads", "features") else base
                    if unit == "features":
                        target = max(1, round(target))
                    ach = ability + trend * m_idx + _dept_effect(dcode, m_idx) + spike.get(m_idx, 0) + rng.gauss(0, 4.5)
                    ach = max(25.0, ach)
                    if direction == "lower":
                        actual = target * 100 / ach
                    else:
                        actual = target * ach / 100
                    if unit == "%":
                        actual = min(actual, 100.0)
                    if unit == "score":
                        actual = min(actual, 5.0) if gcode == "CS-G1" else actual
                    rows.append({
                        "employee_id": ecode, "employee_name": name, "department": dname, "department_code": dcode,
                        "job_title": title, "goal_code": f"{gcode}-{ecode}", "goal_name": ititle,
                        "goal_name_ar": ititle_ar, "unit": unit, "weight": weight, "direction": direction,
                        "department_goal_code": gcode, "period": period,
                        "target": _round_value(unit, target), "actual": _round_value(unit, actual),
                    })
                if extra_unaligned:
                    rows.append({
                        "employee_id": ecode, "employee_name": name, "department": dname, "department_code": dcode,
                        "job_title": title, "goal_code": f"CERT-{ecode}", "goal_name": "Complete professional certification modules",
                        "goal_name_ar": "إكمال وحدات الشهادة المهنية", "unit": "modules", "weight": 0.2,
                        "direction": "higher", "department_goal_code": "", "period": period,
                        "target": 2.0, "actual": float(rng.choice([1, 2, 2, 3])),
                    })
    return pd.DataFrame(rows)


def _unaligned_dept_goal_records(goals: dict[str, Goal]) -> list[PerformanceRecord]:
    rng = random.Random(7)
    *_, unit, base = UNALIGNED_DEPT_GOAL
    return [PerformanceRecord(goal_id=goals["MKT-G3"].id, period=p, target=base, actual=round(base * rng.uniform(0.84, 1.02), 1))
            for p in PERIODS]


def create_demo_users(db: Session, depts: dict[str, Department]) -> None:
    for email, name, role, dcode, pwd in DEMO_USERS:
        db.add(User(email=email, name=name, role=role, department_id=depts[dcode].id if dcode else None,
                    password_hash=hash_password(pwd)))


def clear_all(db: Session) -> None:
    for model in (Report, PerformanceRecord, ImportBatch, GoalDependency):
        db.execute(delete(model))
    db.execute(delete(Goal).where(Goal.level == "individual"))
    db.execute(delete(Goal).where(Goal.level == "department"))
    db.execute(delete(Goal))
    db.execute(delete(User))
    db.execute(delete(Employee))
    db.execute(delete(Department))
    db.commit()


def clear_performance_data(db: Session) -> None:
    """Remove employees, individual goals and records but keep the goal structure and users."""
    db.execute(delete(Report))
    db.execute(delete(PerformanceRecord))
    db.execute(delete(ImportBatch))
    ind_ids = select(Goal.id).where(Goal.level == "individual")
    db.execute(delete(GoalDependency).where(GoalDependency.goal_id.in_(ind_ids) | GoalDependency.depends_on_goal_id.in_(ind_ids)))
    db.execute(delete(Goal).where(Goal.level == "individual"))
    db.execute(delete(Employee))
    db.commit()


def seed(db: Session, force: bool = False) -> bool:
    """Seed the database with demo data. Returns True if seeding happened."""
    if not force and db.execute(select(Department.id).limit(1)).first():
        return False
    if force:
        clear_all(db)
    maps = build_structure(db)
    create_demo_users(db, maps["depts"])
    db.flush()
    from .services.importer import apply_flat_frame  # local import avoids a cycle

    apply_flat_frame(db, generate_flat_records(), source="seed")
    db.add_all(_unaligned_dept_goal_records(maps["goals"]))
    db.commit()
    return True


def export_samples(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    df = generate_flat_records().drop(columns=["department_code"])
    df.to_csv(out_dir / "nexora_sample_performance.csv", index=False)
    df.to_excel(out_dir / "nexora_sample_performance.xlsx", index=False, sheet_name="Performance")
    # A deliberately flawed file to demonstrate validation, with non-standard (partly Arabic) headers.
    bad = df[df["period"] == "2026-11"].head(14).copy()
    bad = bad.astype(object).rename(columns={"employee_name": "Full Name", "target": "الهدف", "actual": "Achieved",
                              "period": "Month", "department": "Dept"})
    bad.loc[bad.index[1], "Achieved"] = None  # missing value
    bad.loc[bad.index[2], "الهدف"] = "abc"  # non-numeric
    bad.loc[bad.index[3], "Month"] = "Nov-2026x"  # bad period
    bad.loc[bad.index[4], "الهدف"] = -50  # negative target
    bad = pd.concat([bad, bad.iloc[[5]]])  # duplicate record
    bad.to_csv(out_dir / "nexora_sample_with_errors.csv", index=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed NEXORA demo data")
    parser.add_argument("--force", action="store_true", help="wipe and re-seed")
    parser.add_argument("--export", metavar="DIR", help="write sample import files to DIR")
    args = parser.parse_args()
    if args.export:
        export_samples(Path(args.export))
        print(f"Sample files written to {args.export}")
        return
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        print("Seeded." if seed(db, force=args.force) else "Database already has data (use --force).")


if __name__ == "__main__":
    main()
