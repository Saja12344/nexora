"""AI coaching features: task plans, new-task suggestions and proactive insights.

Pattern used throughout (the same one the assistant uses):
1. Build a *context pack* deterministically: the task, its milestone, who works in that area
   and how loaded they are, related finished work, and detected risk signals.
2. Live mode: Claude receives only that pack and must answer in a JSON schema
   (structured outputs). Its answer is then *validated*: names it suggests must exist in the
   pack, ids must match, categories must be valid. Anything else is dropped.
3. Demo mode: the same pack is turned into advice by fixed templates and labelled "demo".
"""
from __future__ import annotations

import hashlib
import json
import logging
import re

from sqlalchemy.orm import Session

from ..config import settings
from ..models import CATEGORIES, Task
from ..services import signals as signals_svc
from ..services import team, timeline
from . import analyst
from .demo import CAT, CAT_WORDS, NOTICE
from .grounding import check_grounding

log = logging.getLogger("nexora.ai.coach")


# --------------------------------------------------------------------------- shared

def _lang(lang: str) -> str:
    return "ar" if lang == "ar" else "en"


def _structured(system: str, prompt: str, schema: dict, max_tokens: int = 4000) -> tuple[dict, str]:
    """One structured-output call. Returns (parsed JSON, model id)."""
    client = analyst._client()
    response = analyst._call(client, model=settings.ai_model, max_tokens=max_tokens, system=system,
                             messages=[{"role": "user", "content": prompt}],
                             output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}})
    if response.stop_reason == "refusal":
        raise analyst.AIUnavailable("The AI model declined this request.")
    text = analyst._text(response)
    try:
        return json.loads(text), getattr(response, "model", settings.ai_model)
    except json.JSONDecodeError:
        log.warning("Structured output was not valid JSON (stop_reason=%s)", response.stop_reason)
        raise analyst.AIUnavailable("The AI returned an incomplete answer. Please try again.") from None


def _lang_line(lang: str) -> str:
    return ("Write all text in Modern Standard Arabic. Keep names and task titles exactly as given."
            if lang == "ar" else "Write all text in English. Keep names and task titles exactly as given.")


def _pack_json(pack: dict) -> str:
    return json.dumps(pack, ensure_ascii=False, default=str, indent=1)


# --------------------------------------------------------------------------- task plan

PLAN_SYSTEM = """You are a senior delivery coach for a small product team (identity & design, research,
writing, development, testing). Given one task and its context, propose a practical way to get it done.

Rules
- Use only people listed in "candidates" when suggesting an owner, or null if none fits. Never invent people.
- Base risks on the context (deadlines, milestone status, workload) plus well-known risks for this kind of work.
- Do not state numbers that are not in the context (no invented estimates, percentages or durations).
- Steps are concrete actions someone can start today. Subtasks are small enough for one person.
- Be concise: steps 3–6, subtasks 2–5, risks 1–3, done_when 2–4."""

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "One sentence: what this task is really about."},
        "steps": {"type": "array", "items": {"type": "object", "properties": {
            "title": {"type": "string"}, "detail": {"type": "string"}},
            "required": ["title", "detail"], "additionalProperties": False}},
        "subtasks": {"type": "array", "items": {"type": "object", "properties": {
            "title": {"type": "string"}, "category": {"type": "string", "enum": list(CATEGORIES)}},
            "required": ["title", "category"], "additionalProperties": False}},
        "risks": {"type": "array", "items": {"type": "string"}},
        "done_when": {"type": "array", "items": {"type": "string"}},
        "suggested_owner": {"type": ["string", "null"]},
        "owner_reason": {"type": "string"},
    },
    "required": ["summary", "steps", "subtasks", "risks", "done_when", "suggested_owner", "owner_reason"],
    "additionalProperties": False,
}


def task_context(db: Session, task: Task) -> dict:
    on = team.today()
    s = team.summary(db, on)
    tl = timeline.timeline(db, on)
    ms = next((m for m in tl["milestones"] if m["id"] == task.milestone_id), None)
    tasks = team.load_tasks(db)
    return {
        "today": on.isoformat(),
        "task": {k: v for k, v in team.task_out(task, on).items()
                 if k in ("id", "title", "description", "category", "status", "assignee", "due_date", "overdue")},
        "milestone": {k: ms[k] for k in ("title", "due_date", "days_left", "status", "done_pct", "remaining")} if ms else None,
        "project": {k: tl["project"][k] for k in ("name", "goal", "end_date", "days_left")} if tl["project"] else None,
        "candidates": signals_svc.candidates_for(task.category, s["members"], exclude_id=None),
        "related_done": [t.title for t in tasks if t.category == task.category and t.status == "done"][:6],
        "same_milestone_open": [t.title for t in tasks if task.milestone_id and t.milestone_id == task.milestone_id
                                and t.status != "done" and t.id != task.id][:8],
    }


DEMO_PLANS: dict[str, dict[str, dict]] = {
    "ar": {
        "identity": {
            "steps": [("اجمع المرجع", "راجع الشعار والألوان والخطوط المعتمدة واجمعها في ملف واحد."),
                      ("حدد الاستخدامات", "اكتب أين ستُستخدم المخرجات: التطبيق، المنشورات، العروض."),
                      ("صمّم مسودة أولى", "مسودة سريعة بخيارين أو ثلاثة قبل التفاصيل."),
                      ("راجع مع الفريق", "اعرضها على قائد الفريق ومن سيستخدمها، واجمع الملاحظات في جلسة واحدة."),
                      ("سلّم بصيغ جاهزة", "صدّر الملفات بالأحجام والصيغ المطلوبة وارفعها في مكان مشترك.")],
            "subtasks": ["مسودة أولى بخيارات", "جلسة مراجعة الملاحظات", "تصدير الملفات النهائية"],
            "risks": ["جولات مراجعة كثيرة بدون صاحب قرار واضح.", "عدم اتساق مع دليل الهوية."],
            "done": ["اعتماد قائد الفريق", "الملفات النهائية مرفوعة ومسمّاة بوضوح", "مطابقة لدليل الهوية"],
        },
        "research": {
            "steps": [("حدد السؤال", "اكتب سؤال البحث وما القرار الذي سيُبنى عليه."),
                      ("اختر الطريقة", "مقابلات، استبيان أو اختبار استخدام — حسب السؤال والوقت."),
                      ("جهّز المشاركين والأسئلة", "سكربت قصير وقائمة مشاركين ومواعيد."),
                      ("نفّذ ودوّن", "سجّل الملاحظات مباشرة في قالب موحد."),
                      ("لخّص النتائج", "أهم النتائج مع توصيات واضحة للتصميم والتطوير.")],
            "subtasks": ["سكربت الأسئلة", "تجنيد المشاركين", "ملخص النتائج والتوصيات"],
            "risks": ["صعوبة الوصول للمشاركين في الوقت المحدد.", "نتائج لا تتحول لقرارات."],
            "done": ["ملخص نتائج مشترك مع الفريق", "توصيات مرتبطة بمهام فعلية"],
        },
        "writing": {
            "steps": [("حدد الجمهور والنبرة", "لمن نكتب؟ وما النبرة المعتمدة؟"),
                      ("اجمع المدخلات", "خذ المعلومات من البحث والمنتج والجهات المعنية."),
                      ("اكتب مسودة", "مسودة كاملة بدون تلميع، ثم اختصرها."),
                      ("مراجعة", "مراجعة لغوية ومراجعة دقة المعلومات من صاحب الشأن."),
                      ("انشر في مكانه", "سلّمها للمطور أو ضعها في المكان النهائي.")],
            "subtasks": ["مسودة أولى", "مراجعة لغوية", "مراجعة دقة المحتوى"],
            "risks": ["انتظار معلومات من أطراف أخرى.", "محتوى طويل لا يُقرأ."],
            "done": ["معتمد من صاحب الشأن", "موجود في مكانه النهائي في المنتج"],
        },
        "development": {
            "steps": [("وضّح المتطلبات", "اكتب معايير القبول وحالات الخطأ قبل الكود."),
                      ("صمّم الحل", "حدد الواجهات والبيانات المطلوبة وأي اعتماد على فريق آخر."),
                      ("نفّذ على أجزاء صغيرة", "فرع لكل جزء ومراجعة كود قصيرة لكل جزء."),
                      ("اختبر", "اختبارات آلية للمنطق الأساسي واختبار يدوي للمسار الكامل."),
                      ("انشر وراقب", "انشر في بيئة الاختبار أولاً ثم الإنتاج مع مراقبة الأخطاء.")],
            "subtasks": ["معايير القبول", "التنفيذ ومراجعة الكود", "اختبارات آلية"],
            "risks": ["اعتماد على تصميم أو محتوى لم يجهز بعد.", "حالات خطأ غير مغطاة."],
            "done": ["معايير القبول متحققة", "الاختبارات تنجح", "منشورة في بيئة الاختبار"],
        },
        "testing": {
            "steps": [("حدد النطاق", "ما الذي سيُختبر وما خارج النطاق."),
                      ("اكتب السيناريوهات", "أهم مسارات المستخدم وحالات الخطأ."),
                      ("جهّز البيئة والبيانات", "بيانات اختبار واقعية وبيئة مستقرة."),
                      ("نفّذ وسجّل", "سجل كل خلل بخطوات إعادة إنتاجه وأولويته."),
                      ("تقرير", "ملخص الحالة وما يمنع الإطلاق إن وجد.")],
            "subtasks": ["سيناريوهات الاختبار", "تجهيز بيانات الاختبار", "تقرير النتائج"],
            "risks": ["البدء متأخراً بعد انتهاء التطوير.", "بيئة اختبار غير مستقرة."],
            "done": ["كل السيناريوهات نُفّذت", "الأخطاء الحرجة مغلقة أو موثقة"],
        },
        "other": {
            "steps": [("حدد المخرج", "ما الشكل النهائي المطلوب ومن سيستخدمه؟"),
                      ("اجمع المدخلات", "من كل عضو ما يحتاجه هذا المخرج."),
                      ("جهّز مسودة", "نسخة أولى سريعة."),
                      ("راجع", "مراجعة مع شخص واحد على الأقل."),
                      ("سلّم", "سلّم المخرج في الموعد ووثّقه.")],
            "subtasks": ["جمع المدخلات", "مسودة أولى", "مراجعة نهائية"],
            "risks": ["نطاق غير واضح.", "تأخر المدخلات من الآخرين."],
            "done": ["المخرج معتمد", "مشارك مع الفريق"],
        },
    },
    "en": {
        "identity": {
            "steps": [("Gather references", "Collect the approved logo, colours and fonts in one file."),
                      ("List where it's used", "App, social posts, slides — so the output fits each place."),
                      ("Rough first draft", "Two or three quick options before details."),
                      ("Review with the team", "One feedback session with the lead and the people who will use it."),
                      ("Hand over ready files", "Export the sizes and formats needed and share them in one place.")],
            "subtasks": ["First draft with options", "Feedback session", "Export final files"],
            "risks": ["Endless review rounds without a clear decision-maker.", "Drifting from the brand guide."],
            "done": ["Approved by the lead", "Final files shared and clearly named", "Consistent with the brand guide"],
        },
        "research": {
            "steps": [("Write the question", "State the research question and the decision it informs."),
                      ("Pick the method", "Interviews, survey or usability test — whatever fits the question and time."),
                      ("Prepare script and people", "A short script, a participant list and slots."),
                      ("Run and capture", "Write notes straight into one shared template."),
                      ("Synthesise", "Key findings with clear recommendations for design and development.")],
            "subtasks": ["Interview / survey script", "Recruit participants", "Findings and recommendations"],
            "risks": ["Hard to reach participants in time.", "Findings that never turn into decisions."],
            "done": ["Findings shared with the team", "Recommendations linked to real tasks"],
        },
        "writing": {
            "steps": [("Audience and tone", "Who is it for, and what tone do we use?"),
                      ("Collect inputs", "Get facts from research, product and stakeholders."),
                      ("Draft", "A full rough draft first, then cut it down."),
                      ("Review", "Language review plus a fact check by the owner of the topic."),
                      ("Publish in place", "Hand it to the developer or put it where it will live.")],
            "subtasks": ["First draft", "Language review", "Fact check"],
            "risks": ["Waiting on input from others.", "Text too long to be read."],
            "done": ["Approved by the topic owner", "Live in its final place in the product"],
        },
        "development": {
            "steps": [("Clarify requirements", "Write acceptance criteria and error cases before coding."),
                      ("Design the approach", "Interfaces, data, and any dependency on other people's work."),
                      ("Build in small slices", "One branch per slice with a short code review each."),
                      ("Test", "Automated tests for the core logic and a manual end-to-end pass."),
                      ("Ship and watch", "Staging first, then production with error monitoring.")],
            "subtasks": ["Acceptance criteria", "Implementation and code review", "Automated tests"],
            "risks": ["Depends on design or content that isn't ready.", "Error cases not covered."],
            "done": ["Acceptance criteria met", "Tests pass", "Deployed to staging"],
        },
        "testing": {
            "steps": [("Define scope", "What is tested and what is out of scope."),
                      ("Write scenarios", "Main user journeys and error cases."),
                      ("Prepare environment and data", "Realistic test data and a stable environment."),
                      ("Run and log", "Log every bug with reproduction steps and priority."),
                      ("Report", "Status summary and anything that blocks launch.")],
            "subtasks": ["Test scenarios", "Test data", "Results report"],
            "risks": ["Starting only after development ends.", "Unstable test environment."],
            "done": ["All scenarios run", "Critical bugs fixed or documented"],
        },
        "other": {
            "steps": [("Define the output", "What does the final result look like, and who uses it?"),
                      ("Collect inputs", "What each team member needs to contribute."),
                      ("Quick draft", "A first version, fast."),
                      ("Review", "Review with at least one person."),
                      ("Deliver", "Deliver on time and document it.")],
            "subtasks": ["Collect inputs", "First draft", "Final review"],
            "risks": ["Unclear scope.", "Late input from others."],
            "done": ["Output approved", "Shared with the team"],
        },
    },
}

PLAN_TXT = {
    "ar": {"summary": "«{title}» ضمن {area}{ms}.", "ms": "، في مرحلة «{m}» (الموعد {d})",
           "owner_reason": "يعمل في نفس المجال ولديه أقل عدد من المهام المفتوحة ({n}).",
           "no_owner": "لا يوجد عضو يعمل في هذا المجال حالياً — القرار لقائد الفريق.",
           "risk_overdue": "المهمة تجاوزت موعدها؛ ابدأ بأصغر خطوة تُنهي جزءاً قابلاً للتسليم.",
           "risk_ms": "مرحلة «{m}» حالتها {s}؛ أي تأخير هنا يؤخرها.",
           "risk_unowned": "المهمة بدون مسؤول؛ حدّد شخصاً اليوم.",
           "ms_status": {"late": "متأخرة", "at_risk": "معرّضة للتأخر"}},
    "en": {"summary": "“{title}” is {area} work{ms}.", "ms": " in the “{m}” milestone (due {d})",
           "owner_reason": "Already works in this area and has the fewest open tasks ({n}).",
           "no_owner": "Nobody currently works in this area — the lead should decide.",
           "risk_overdue": "This task is past its due date; start with the smallest slice that can be delivered.",
           "risk_ms": "The “{m}” milestone is {s}; any delay here delays it.",
           "risk_unowned": "This task has no owner; pick someone today.",
           "ms_status": {"late": "late", "at_risk": "at risk"}},
}


def _demo_plan(pack: dict, lang: str) -> dict:
    t = pack["task"]
    tpl = DEMO_PLANS[lang].get(t["category"], DEMO_PLANS[lang]["other"])
    txt = PLAN_TXT[lang]
    ms = pack["milestone"]
    risks = []
    if t["overdue"]:
        risks.append(txt["risk_overdue"])
    if ms and ms["status"] in ("late", "at_risk"):
        risks.append(txt["risk_ms"].format(m=ms["title"], s=txt["ms_status"][ms["status"]]))
    if not t["assignee"]:
        risks.append(txt["risk_unowned"])
    risks += tpl["risks"]
    cand = pack["candidates"][0] if pack["candidates"] else None
    owner = t["assignee"] or (cand["name"] if cand else None)
    reason = "" if t["assignee"] else (txt["owner_reason"].format(n=cand["open"]) if cand else txt["no_owner"])
    return {
        "summary": txt["summary"].format(title=t["title"], area=CAT[lang][t["category"]],
                                         ms=txt["ms"].format(m=ms["title"], d=ms["due_date"]) if ms else ""),
        "steps": [{"title": a, "detail": b} for a, b in tpl["steps"]],
        "subtasks": [{"title": f"{t['title']}: {x}", "category": t["category"]} for x in tpl["subtasks"]],
        "risks": risks[:3],
        "done_when": tpl["done"],
        "suggested_owner": owner,
        "owner_reason": reason,
    }


def plan_task(db: Session, task: Task, lang: str) -> dict:
    lang = _lang(lang)
    pack = task_context(db, task)
    names = {c["name"]: c["id"] for c in pack["candidates"]}
    if task.assignee:
        names[task.assignee.name] = task.assignee_id
    if not settings.ai_live:
        plan, mode, model, notice = _demo_plan(pack, lang), "demo", None, NOTICE[lang]
    else:
        prompt = (f"{_lang_line(lang)}\n\nContext:\n{_pack_json(pack)}\n\n"
                  "Propose how to get this task done. If it already has an assignee, suggested_owner is that person.")
        plan, model = _structured(PLAN_SYSTEM, prompt, PLAN_SCHEMA)
        mode, notice = "live", None
    # Validation: an owner the model suggests must be a real candidate.
    owner = plan.get("suggested_owner")
    if owner is not None and owner not in names:
        log.info("Dropped an owner suggestion that is not a candidate: %r", owner)
        plan["suggested_owner"], plan["owner_reason"] = None, ""
    plan["suggested_owner_id"] = names.get(plan["suggested_owner"]) if plan["suggested_owner"] else None
    plan["subtasks"] = [s for s in plan.get("subtasks", []) if s.get("category") in CATEGORIES and s.get("title")][:5]
    return {"mode": mode, "model": model, "notice": notice, "plan": plan, "context": pack}


# --------------------------------------------------------------------------- new-task suggestion

SUGGEST_SYSTEM = """You classify a new task for a small product team and suggest who should own it and
which milestone it belongs to. Choose only from the options given. Prefer people who already work in the
area and have fewer open tasks. Keep the reason to one short sentence and do not invent numbers."""


def _keyword_category(text: str) -> str | None:
    for cat, pat in CAT_WORDS.items():
        if re.search(pat, text, re.I):
            return cat
    return None


def suggest_task(db: Session, title: str, description: str | None, lang: str) -> dict:
    lang = _lang(lang)
    on = team.today()
    s = team.summary(db, on)
    tl = timeline.timeline(db, on)
    open_ms = [m for m in tl["milestones"] if m["status"] != "done"]
    people = [{"id": m["id"], "name": m["name"], "title": m["title"], "areas": m["categories"],
               "open": m["todo"] + m["doing"], "overdue": m["overdue"]} for m in s["members"]]
    text = f"{title}\n{description or ''}"

    if not settings.ai_live:
        cat = _keyword_category(text) or "other"
        cand = signals_svc.candidates_for(cat, s["members"])
        owner = cand[0] if cand else None
        ms = next((m for m in open_ms if m["status"] in ("on_track", "at_risk")), None) or \
            next((m for m in open_ms if m["status"] == "upcoming"), open_ms[0] if open_ms else None)
        reason = ({"ar": "صُنّفت من كلمات العنوان؛ {o} يعمل في هذا المجال ولديه {n} مهام مفتوحة.",
                   "en": "Classified from keywords in the title; {o} works in this area and has {n} open tasks."}[lang]
                  .format(o=owner["name"], n=owner["open"]) if owner else "")
        return {"mode": "demo", "model": None, "category": cat, "assignee_id": owner["id"] if owner else None,
                "milestone_id": ms["id"] if ms else None, "reason": reason}

    schema = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "owner": {"type": ["string", "null"], "enum": [p["name"] for p in people] + [None]},
            "milestone": {"type": ["string", "null"], "enum": [m["title"] for m in open_ms] + [None]},
            "reason": {"type": "string"},
        },
        "required": ["category", "owner", "milestone", "reason"],
        "additionalProperties": False,
    }
    pack = {"today": on.isoformat(), "new_task": {"title": title, "description": description},
            "team": people, "open_milestones": [{k: m[k] for k in ("title", "start_date", "due_date", "status")} for m in open_ms]}
    data, model = _structured(SUGGEST_SYSTEM, f"{_lang_line(lang)}\n\n{_pack_json(pack)}", schema, max_tokens=1500)
    by_name = {p["name"]: p["id"] for p in people}
    by_ms = {m["title"]: m["id"] for m in open_ms}
    return {"mode": "live", "model": model,
            "category": data.get("category") if data.get("category") in CATEGORIES else "other",
            "assignee_id": by_name.get(data.get("owner")), "milestone_id": by_ms.get(data.get("milestone")),
            "reason": data.get("reason", "")}


# --------------------------------------------------------------------------- insights

INSIGHT_SYSTEM = """You turn detected risk signals for a product team into short, actionable advice for the
team lead. Each signal has exact facts. Write one insight per signal you are given (same id).

Rules
- Use only the facts in each signal. Every number you write must appear in that signal's facts.
- Recommend a concrete next action (who / what / by when) that follows from the facts.
- Title: at most 8 words. Advice: 1–2 sentences. No greetings, no filler."""

INSIGHT_SCHEMA = {
    "type": "object",
    "properties": {"insights": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"}, "title": {"type": "string"}, "advice": {"type": "string"}},
        "required": ["id", "title", "advice"], "additionalProperties": False}}},
    "required": ["insights"],
    "additionalProperties": False,
}

INSIGHT_TXT = {
    "ar": {
        "forecast_late": ("بالوتيرة الحالية سنتأخر {gap_days} أيام",
                          "ننجز {per_week} مهام أسبوعياً ونحتاج {needed_per_week} لننهي {remaining} مهمة قبل {end_date}. "
                          "قلّل النطاق أو أعد توزيع المهام غير المبدوءة."),
        "no_velocity": ("لم تكتمل أي مهمة مؤخراً", "باقي {remaining} مهمة قبل {end_date}. حدّد أول مهمة لكل شخص هذا الأسبوع."),
        "milestone_late": ("مرحلة «{milestone}» تجاوزت موعدها",
                           "متأخرة {days_late} أيام وباقي فيها {remaining}: {open_tasks}. أغلقها أولاً أو انقل الباقي للمرحلة التالية بقرار واضح."),
        "milestone_at_risk": ("مرحلة «{milestone}» معرّضة للتأخر",
                              "مضى {time_pct}% من وقتها واكتمل {done_pct}% فقط، وباقي {days_left} أيام. ركّز الفريق على مهامها المتأخرة ({overdue})."),
        "overdue_tasks": ("{count} مهام تجاوزت موعدها", "{tasks}. تواصل مع أصحابها اليوم لتحديد موعد جديد أو طلب مساعدة."),
        "unassigned_soon": ("{count} مهام قريبة بدون مسؤول", "{tasks}"),
        "overloaded": ("{member} عليه حمل أكبر من الفريق",
                       "لديه {open} مهام مفتوحة مقابل متوسط {team_average_open}{lightest}. فكّر في نقل مهمة غير مبدوءة."),
        "ready_to_start": ("{member} جاهز يبدأ مهمة جديدة", "لا يوجد لديه شيء قيد التنفيذ؛ التالي «{next_task}»."),
        "task_due": "«{title}» ({owner}، متأخرة {days_late} أيام)",
        "unowned_line": "«{title}» ← {cands}",
        "lightest": "، وأخفّ عضو {name} ({open})",
        "nobody": "بدون مسؤول",
    },
    "en": {
        "forecast_late": ("At this pace we finish {gap_days} days late",
                          "We finish {per_week} tasks a week and need {needed_per_week} to close {remaining} tasks by {end_date}. "
                          "Cut scope or redistribute tasks that haven't started."),
        "no_velocity": ("Nothing finished recently", "{remaining} tasks remain before {end_date}. Agree on each person's first task this week."),
        "milestone_late": ("“{milestone}” is past its due date",
                           "{days_late} days late with {remaining} open: {open_tasks}. Close them first, or move them to the next milestone explicitly."),
        "milestone_at_risk": ("“{milestone}” is at risk",
                              "{time_pct}% of its time is used but only {done_pct}% is done, with {days_left} days left. Focus the team on its overdue tasks ({overdue})."),
        "overdue_tasks": ("{count} tasks are overdue", "{tasks}. Check in with their owners today for a new date or help."),
        "unassigned_soon": ("{count} upcoming tasks have no owner", "{tasks}"),
        "overloaded": ("{member} carries more than the team",
                       "{open} open tasks vs a team average of {team_average_open}{lightest}. Consider moving a task that hasn't started."),
        "ready_to_start": ("{member} can pick up new work", "Nothing in progress; next up is “{next_task}”."),
        "task_due": "“{title}” ({owner}, {days_late} days late)",
        "unowned_line": "“{title}” → {cands}",
        "lightest": "; lightest is {name} ({open})",
        "nobody": "no owner",
    },
}


def _demo_insight(sig: dict, lang: str) -> tuple[str, str]:
    txt = INSIGHT_TXT[lang]
    f = dict(sig["facts"])
    sep = "، " if lang == "ar" else ", "
    if sig["kind"] == "overdue_tasks":
        f["tasks"] = sep.join(txt["task_due"].format(title=t["title"], owner=t["owner"] or txt["nobody"], days_late=t["days_late"])
                              for t in f["tasks"])
    elif sig["kind"] == "unassigned_soon":
        f["tasks"] = " · ".join(txt["unowned_line"].format(
            title=t["title"], cands=sep.join(f"{c['name']} ({c['open']})" for c in t["candidates"]) or "—") for t in f["tasks"])
    elif sig["kind"] == "milestone_late":
        f["open_tasks"] = sep.join(f["open_tasks"])
    elif sig["kind"] == "overloaded":
        f["lightest"] = txt["lightest"].format(**f["lightest"]) if f.get("lightest") else ""
    title, body = txt[sig["kind"]]
    return title.format(**f), body.format(**f)


_insight_cache: dict[str, dict] = {}


def insights(db: Session, lang: str) -> dict:
    lang = _lang(lang)
    sigs = signals_svc.detect(db)
    base = [{"id": s["id"], "kind": s["kind"], "severity": s["severity"], "href": s["links"].get("href"),
             "facts": s["facts"]} for s in sigs]
    if not settings.ai_live or not sigs:
        for b, s in zip(base, sigs):
            b["title"], b["advice"] = _demo_insight(s, lang)
        return {"mode": "demo" if not settings.ai_live else "live", "model": None,
                "notice": NOTICE[lang] if not settings.ai_live else None, "insights": base}

    key = hashlib.sha256((_pack_json([s["facts"] for s in sigs]) + lang).encode()).hexdigest()
    if key in _insight_cache:  # same facts → same advice; avoids paying for every page load
        return _insight_cache[key]
    prompt = f"{_lang_line(lang)}\n\nSignals:\n{_pack_json([{k: s[k] for k in ('id', 'kind', 'facts')} for s in sigs])}"
    data, model = _structured(INSIGHT_SYSTEM, prompt, INSIGHT_SCHEMA, max_tokens=3000)
    written = {i["id"]: i for i in data.get("insights", []) if isinstance(i, dict)}
    for b, s in zip(base, sigs):
        w = written.get(s["id"])
        grounded = w and check_grounding(f"{w['title']} {w['advice']}", [s["facts"]])["grounded"]
        if grounded:
            b["title"], b["advice"] = w["title"], w["advice"]
        else:  # missing or contains numbers not in the facts → fall back to the deterministic wording
            b["title"], b["advice"] = _demo_insight(s, lang)
            b["fallback"] = True
    result = {"mode": "live", "model": model, "notice": None, "insights": base}
    _insight_cache.clear()
    _insight_cache[key] = result
    return result


def follow_ups(intent: str | None, lang: str, has_task: bool) -> list[str]:
    """Suggested next questions, chosen from what was just asked."""
    q = {
        "ar": {"plan": ["مين أنسب شخص يمسكها؟", "وش المخاطر في هذه المهمة؟"],
               "timeline": ["وش المرحلة المعرّضة للتأخر؟", "كم مهمة نحتاج ننجز أسبوعياً؟", "وش أنصح الفريق يسوي هالأسبوع؟"],
               "overdue": ["مين ممكن يساعد في المتأخرات؟", "هل نوصل للهدف في الوقت؟"],
               "unassigned": ["مين عنده أكثر مهام الحين؟", "وش المهام المتأخرة؟"],
               "default": ["هل نوصل للهدف في الوقت؟", "وش أنصح الفريق يسوي هالأسبوع؟", "وش المهام المتأخرة؟"]},
        "en": {"plan": ["Who is the best owner for it?", "What are the risks in this task?"],
               "timeline": ["Which milestone is at risk?", "How many tasks a week do we need?", "What should the team focus on this week?"],
               "overdue": ["Who could help with the overdue work?", "Will we hit the goal on time?"],
               "unassigned": ["Who has the most tasks right now?", "Which tasks are overdue?"],
               "default": ["Will we hit the goal on time?", "What should the team focus on this week?", "Which tasks are overdue?"]},
    }[_lang(lang)]
    out = list(q.get(intent or "default", q["default"]))
    if has_task and intent != "plan":
        out.insert(0, "كيف أحل هذه المهمة؟" if lang == "ar" else "How should I approach this task?")
    return out[:3]

