"""Fictional demo team and tasks. No real people or personal data.

Run ``python -m app.seed --force`` to wipe and recreate the demo data.
Dates are relative to the day the seed runs, so the demo always has recent
activity, upcoming deadlines and a few overdue tasks.
"""
from __future__ import annotations

import sys
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import hash_password
from .models import Activity, Milestone, Project, Task, User, utcnow

LEAD_PASSWORD = "NexoraLead!26"
MEMBER_PASSWORD = "NexoraTeam!26"

# key, email, name, title, role
TEAM = [
    ("noura", "lead@nexora.demo", "نورة السالم", "قائدة الفريق", "lead"),
    ("fahad", "fahad@nexora.demo", "فهد العتيبي", "مصمم هوية وواجهات", "member"),
    ("reem", "reem@nexora.demo", "ريم القحطاني", "باحثة تجربة مستخدم", "member"),
    ("omar", "omar@nexora.demo", "عمر الشهري", "كاتب محتوى", "member"),
    ("khalid", "khalid@nexora.demo", "خالد الدوسري", "مطور واجهات", "member"),
    ("lama", "lama@nexora.demo", "لمى الحربي", "مطورة أنظمة خلفية", "member"),
]

# title, category, status, assignee key, due (days from today), completed (days ago)
TASKS = [
    ("تصميم الشعار", "identity", "done", "fahad", -18, 20),
    ("اختيار الألوان والخطوط", "identity", "done", "fahad", -13, 15),
    ("دليل الهوية البصرية", "identity", "doing", "fahad", 3, None),
    ("تصميم أيقونات التطبيق", "identity", "todo", "fahad", 10, None),
    ("قوالب منشورات التواصل الاجتماعي", "identity", "todo", None, 14, None),
    ("مقابلات المستخدمين (8 مقابلات)", "research", "done", "reem", -16, 18),
    ("تحليل المنافسين", "research", "done", "reem", -10, 12),
    ("رحلة المستخدم", "research", "doing", "reem", -2, None),
    ("اختبار قابلية الاستخدام للنموذج الأولي", "research", "todo", "reem", 12, None),
    ("استبيان رضا المستخدمين", "research", "todo", None, None, None),
    ("نصوص صفحة الهبوط", "writing", "done", "omar", -5, 6),
    ("كتابة الأسئلة الشائعة", "writing", "doing", "omar", 2, None),
    ("سياسة الخصوصية والشروط", "writing", "doing", "omar", -4, None),
    ("رسائل البريد الترحيبية", "writing", "todo", "omar", 8, None),
    ("محتوى دليل الاستخدام", "writing", "todo", None, 18, None),
    ("إعداد المستودع وبيئة التطوير", "development", "done", "lama", -24, 25),
    ("تصميم قاعدة البيانات", "development", "done", "lama", -12, 14),
    ("واجهة برمجة تسجيل الدخول", "development", "done", "lama", -4, 5),
    ("صفحة تسجيل الدخول", "development", "done", "khalid", -3, 4),
    ("لوحة التحكم الرئيسية", "development", "doing", "khalid", 5, None),
    ("ربط الدفع الإلكتروني", "development", "doing", "lama", -1, None),
    ("الإشعارات الفورية", "development", "todo", "khalid", 15, None),
    ("نسخة الجوال المتجاوبة", "development", "todo", None, 20, None),
    ("خطة الاختبار", "testing", "done", "khalid", -2, 3),
    ("اختبار الأداء والتحميل", "testing", "todo", None, 21, None),
    ("تجهيز عرض الإطلاق للإدارة", "other", "doing", "noura", 6, None),
]

PROJECT = ("إطلاق تطبيق نكسورا — النسخة الأولى",
           "إطلاق النسخة الأولى من التطبيق بهوية مكتملة ومحتوى جاهز ونظام دفع يعمل، قبل نهاية البرنامج.",
           -30, 40)  # start / end, days from today

# title, description, due (days from today), task titles
MILESTONES = [
    ("الهوية والبحث", "هوية بصرية معتمدة وفهم واضح للمستخدمين قبل بدء البناء.", -6,
     ["تصميم الشعار", "اختيار الألوان والخطوط", "مقابلات المستخدمين (8 مقابلات)", "تحليل المنافسين",
      "رحلة المستخدم", "إعداد المستودع وبيئة التطوير", "تصميم قاعدة البيانات"]),
    ("النموذج الأولي (MVP)", "نسخة تعمل: تسجيل دخول، لوحة تحكم، دفع، ومحتوى أساسي.", 10,
     ["دليل الهوية البصرية", "تصميم أيقونات التطبيق", "واجهة برمجة تسجيل الدخول", "صفحة تسجيل الدخول",
      "لوحة التحكم الرئيسية", "ربط الدفع الإلكتروني", "خطة الاختبار", "نصوص صفحة الهبوط",
      "كتابة الأسئلة الشائعة", "سياسة الخصوصية والشروط", "اختبار قابلية الاستخدام للنموذج الأولي"]),
    ("المحتوى والجاهزية", "كل ما يحتاجه المستخدم في أول أسبوع: إشعارات، جوال، رسائل ودليل.", 25,
     ["قوالب منشورات التواصل الاجتماعي", "استبيان رضا المستخدمين", "رسائل البريد الترحيبية",
      "محتوى دليل الاستخدام", "الإشعارات الفورية", "نسخة الجوال المتجاوبة"]),
    ("الاختبار والإطلاق", "اختبار الأداء، ثم العرض على الإدارة والإطلاق.", 40,
     ["اختبار الأداء والتحميل", "تجهيز عرض الإطلاق للإدارة"]),
]

DESCRIPTIONS = {
    "دليل الهوية البصرية": "ملف PDF يوضح استخدام الشعار والألوان والخطوط مع أمثلة.",
    "رحلة المستخدم": "من أول زيارة إلى أول عملية ناجحة، مبنية على نتائج المقابلات.",
    "ربط الدفع الإلكتروني": "بيئة اختبار أولاً، ثم الإنتاج بعد مراجعة الأمان.",
    "لوحة التحكم الرئيسية": "حسب تصميم فهد المعتمد.",
}


def seed(db: Session, force: bool = False) -> bool:
    if not force and db.execute(select(User.id).limit(1)).first():
        return False
    db.execute(delete(Activity))
    db.execute(delete(Task))
    db.execute(delete(Milestone))
    db.execute(delete(Project))
    db.execute(delete(User))
    db.flush()

    now = utcnow().replace(microsecond=0)
    today = now.date()
    people: dict[str, User] = {}
    for key, email, name, title, role in TEAM:
        u = User(email=email, name=name, title=title, role=role,
                 password_hash=hash_password(LEAD_PASSWORD if role == "lead" else MEMBER_PASSWORD))
        db.add(u)
        people[key] = u
    db.flush()
    lead = people["noura"]

    name, goal, start, end = PROJECT
    db.add(Project(name=name, goal=goal, start_date=today + timedelta(days=start), end_date=today + timedelta(days=end)))
    milestone_of: dict[str, int] = {}
    for m_title, m_desc, m_due, m_tasks in MILESTONES:
        m = Milestone(title=m_title, description=m_desc, due_date=today + timedelta(days=m_due))
        db.add(m)
        db.flush()
        milestone_of.update({t: m.id for t in m_tasks})

    for i, (title, cat, status, who, due, done_ago) in enumerate(TASKS):
        created = now - timedelta(days=30, minutes=-i * 7)
        assignee = people.get(who) if who else None
        t = Task(title=title, description=DESCRIPTIONS.get(title), category=cat, status=status,
                 assignee_id=assignee.id if assignee else None, created_by_id=lead.id,
                 due_date=today + timedelta(days=due) if due is not None else None,
                 milestone_id=milestone_of.get(title),
                 created_at=created, updated_at=created)
        db.add(t)
        db.flush()
        db.add(Activity(task_id=t.id, user_id=lead.id, action="created", to_value=title, at=created))
        if assignee:
            db.add(Activity(task_id=t.id, user_id=lead.id, action="assigned", to_value=assignee.name,
                            at=created + timedelta(minutes=5)))
        actor = assignee.id if assignee else lead.id
        if status in ("doing", "done"):
            started = now - timedelta(days=(done_ago or 0) + 4, hours=i)
            db.add(Activity(task_id=t.id, user_id=actor, action="status", from_value="todo", to_value="doing", at=started))
            t.updated_at = started
        if status == "done":
            finished = now - timedelta(days=done_ago, hours=i % 5)
            db.add(Activity(task_id=t.id, user_id=actor, action="status", from_value="doing", to_value="done", at=finished))
            t.completed_at = finished
            t.updated_at = finished
    db.commit()
    return True


if __name__ == "__main__":  # pragma: no cover
    from .db import Base, SessionLocal, engine

    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        print("Seeded." if seed(s, force="--force" in sys.argv) else "Data exists; use --force to reset.")
