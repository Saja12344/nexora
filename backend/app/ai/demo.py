"""Demo mode: template answers from the team's real task data.

Used only when no AI API key is configured (or NEXORA_AI_FORCE_DEMO=true). Every response
carries ``mode='demo'`` and a notice, and the UI labels it clearly. The facts are real
(from ``services.team`` via the same tools the live model uses); only the wording is templated.
"""
from __future__ import annotations

import re

from .grounding import check_grounding
from .tools import TeamToolbox

NOTICE = {
    "en": "Demo mode — no AI API key is configured. This answer was built by fixed templates from the team's "
          "task data. It is not live AI.",
    "ar": "وضع تجريبي — لم يتم إعداد مفتاح الذكاء الاصطناعي. هذه الإجابة مبنية بقوالب ثابتة من بيانات مهام الفريق، "
          "وليست ذكاءً اصطناعياً حياً.",
}

CAT = {
    "en": {"identity": "Identity & design", "research": "Research", "writing": "Writing & content",
           "development": "Development", "testing": "Testing", "other": "Other"},
    "ar": {"identity": "الهوية والتصميم", "research": "البحث", "writing": "الكتابة والمحتوى",
           "development": "البرمجة", "testing": "الاختبار", "other": "أخرى"},
}
ST = {"en": {"todo": "not started", "doing": "in progress", "done": "done"},
      "ar": {"todo": "لم تبدأ", "doing": "قيد التنفيذ", "done": "مكتملة"}}

CAT_WORDS = {
    "identity": r"identity|brand|design|logo|هوي|تصميم|شعار|براند",
    "research": r"research|interview|بحث|أبحاث|مقابل|دراس",
    "writing": r"writ|content|copy|كتاب|كتب|محتوى|نصوص",
    "development": r"develop|code|coding|program|dev\b|برمج|كود|تطوير|مطور",
    "testing": r"test|qa\b|اختبار|فحص",
}
INTENTS = [
    ("overdue", r"overdue|late|behind|delay|متأخر|تأخر|متأخرة|فات"),
    ("unassigned", r"unassigned|no owner|nobody|who will take|who should take|take it|بدون مسؤول|محد|ما أحد|مين بيمسك|من سيتولى|يمسك|يستلم"),
    ("workload", r"workload|busy|busiest|most tasks|overload|ضغط|أكثر مهام|مشغول|عبء|حمل"),
    ("done", r"finish|finished|done|complete|completed|who did|خلص|خلّص|انتهى|أنجز|اكتمل|سوى|سوّى"),
    ("activity", r"recent|latest|activity|this week|today|آخر|الأسبوع|اليوم|جديد"),
]

T = {
    "en": {
        "summary": "The team has **{total}** tasks: {done} done ({pct}%), {doing} in progress, {todo} not started.",
        "summary2": "{overdue} overdue · {unassigned} open tasks without an owner · {week} finished in the last 7 days.",
        "areas": "By area:",
        "area_line": "**{area}** — {done} of {total} done",
        "overdue_head": "{n} task(s) are past their due date:",
        "overdue_none": "No open task is past its due date.",
        "task_line": "**{title}** — {who} · {area} · due {due}",
        "nobody": "no owner",
        "unassigned_head": "{n} open task(s) have no owner yet:",
        "unassigned_none": "Every open task has an owner.",
        "hint_suggest": "Possible owners (people already working in that area, fewest open tasks first): {names}.",
        "workload_head": "Open tasks per person (in progress + not started):",
        "person_line": "**{name}** ({title}) — {doing} in progress, {todo} not started, {done} done{late}",
        "late": ", {n} overdue",
        "done_head": "Finished{area}:",
        "done_line": "**{title}** — {who}{when}",
        "done_none": "Nothing has been finished{area} yet.",
        "area_head": "**{area}**: {done} of {total} done, {doing} in progress, {todo} not started.",
        "area_task": "**{title}** — {who} · {status}",
        "member_head": "**{name}** ({title}): {doing} in progress, {todo} not started, {done} done.",
        "member_doing": "Working on: {items}.",
        "member_todo": "Next up: {items}.",
        "member_done": "Finished: {items}.",
        "activity_head": "Latest activity:",
        "act_created": "{user} created **{task}**",
        "act_assigned": "{user} assigned **{task}** to {to}",
        "act_status": "{user} moved **{task}** to {to}",
        "act_edited": "{user} edited **{task}**",
        "in": " in {area}",
        "on": " on {d}",
    },
    "ar": {
        "summary": "لدى الفريق **{total}** مهمة: {done} مكتملة ({pct}%)، و{doing} قيد التنفيذ، و{todo} لم تبدأ.",
        "summary2": "{overdue} متأخرة · {unassigned} مهام مفتوحة بدون مسؤول · {week} اكتملت خلال آخر 7 أيام.",
        "areas": "حسب المجال:",
        "area_line": "**{area}** — {done} من {total} مكتملة",
        "overdue_head": "{n} مهمة تجاوزت موعدها:",
        "overdue_none": "لا توجد مهمة مفتوحة تجاوزت موعدها.",
        "task_line": "**{title}** — {who} · {area} · الموعد {due}",
        "nobody": "بدون مسؤول",
        "unassigned_head": "{n} مهام مفتوحة بدون مسؤول حتى الآن:",
        "unassigned_none": "كل المهام المفتوحة لها مسؤول.",
        "hint_suggest": "مرشحون محتملون (يعملون في نفس المجال، الأقل مهاماً مفتوحة أولاً): {names}.",
        "workload_head": "المهام المفتوحة لكل شخص (قيد التنفيذ + لم تبدأ):",
        "person_line": "**{name}** ({title}) — {doing} قيد التنفيذ، {todo} لم تبدأ، {done} مكتملة{late}",
        "late": "، {n} متأخرة",
        "done_head": "المهام المكتملة{area}:",
        "done_line": "**{title}** — {who}{when}",
        "done_none": "لم تكتمل أي مهمة{area} بعد.",
        "area_head": "**{area}**: {done} من {total} مكتملة، {doing} قيد التنفيذ، {todo} لم تبدأ.",
        "area_task": "**{title}** — {who} · {status}",
        "member_head": "**{name}** ({title}): {doing} قيد التنفيذ، {todo} لم تبدأ، {done} مكتملة.",
        "member_doing": "يعمل على: {items}.",
        "member_todo": "التالي: {items}.",
        "member_done": "أنجز: {items}.",
        "activity_head": "آخر التحديثات:",
        "act_created": "{user} أنشأ **{task}**",
        "act_assigned": "{user} أسند **{task}** إلى {to}",
        "act_status": "{user} نقل **{task}** إلى «{to}»",
        "act_edited": "{user} عدّل **{task}**",
        "in": " في {area}",
        "on": " بتاريخ {d}",
    },
}


def _detect_category(q: str) -> str | None:
    for cat, pat in CAT_WORDS.items():
        if re.search(pat, q, re.I):
            return cat
    return None


def _detect_intent(q: str) -> str | None:
    for name, pat in INTENTS:
        if re.search(pat, q, re.I):
            return name
    return None


def answer(tb: TeamToolbox, question: str, lang: str) -> dict:
    lang = "ar" if lang == "ar" else "en"
    t, cat_name, st = T[lang], CAT[lang], ST[lang]
    evidence: list[dict] = []

    def call(tool: str, **kw) -> dict:
        data, err = tb.run(tool, kw)
        evidence.append({"tool": tool, "input": kw, "result": data, "error": err})
        return data

    q = question.strip()
    lines: list[str] = []
    people = tb.summary["members"]
    # A member named in the question (full name or first name)?
    member = next((p for p in people if p["name"] in q or p["name"].split()[0] in q.split()
                   or p["name"].split()[0] in re.sub(r"[^\w\s]", " ", q).split()), None)
    intent = _detect_intent(q)
    category = _detect_category(q)

    if member and intent not in ("overdue", "unassigned", "workload"):
        m = call("get_member", name=member["name"])
        lines.append(t["member_head"].format(name=m["name"], title=m["title"] or "—", doing=m["doing"],
                                             todo=m["todo"], done=m["done"]))
        for key in ("doing", "todo", "done"):
            items = m[f"{key}_tasks"]
            if items:
                sep = "، " if lang == "ar" else ", "
                lines.append("- " + t[f"member_{key}"].format(items=sep.join(x["title"] for x in items)))
    elif intent == "overdue":
        d = call("list_tasks", overdue=True)
        if d["count"]:
            lines.append(t["overdue_head"].format(n=d["count"]))
            lines += ["- " + t["task_line"].format(title=x["title"], who=x["assignee"] or t["nobody"],
                                                   area=cat_name[x["category"]], due=x["due_date"]) for x in d["tasks"]]
        else:
            lines.append(t["overdue_none"])
    elif intent == "unassigned":
        d = call("list_tasks", unassigned=True, **({"category": category} if category else {}))
        if d["count"]:
            lines.append(t["unassigned_head"].format(n=d["count"]))
            s = call("get_team_summary")
            for x in d["tasks"]:
                due = x["due_date"] or "—"
                lines.append("- " + t["task_line"].format(title=x["title"], who=t["nobody"], area=cat_name[x["category"]], due=due))
                cands = sorted((p for p in s["members"] if x["category"] in p["categories"]),
                               key=lambda p: p["todo"] + p["doing"])
                if cands:
                    lines.append("  " + t["hint_suggest"].format(names=", ".join(
                        f"{p['name']} ({p['todo'] + p['doing']})" for p in cands[:2])))
        else:
            lines.append(t["unassigned_none"])
    elif intent == "workload":
        s = call("get_team_summary")
        lines.append(t["workload_head"])
        for p in sorted(s["members"], key=lambda p: -(p["todo"] + p["doing"])):
            lines.append("- " + t["person_line"].format(name=p["name"], title=p["title"] or "—", doing=p["doing"],
                                                        todo=p["todo"], done=p["done"],
                                                        late=t["late"].format(n=p["overdue"]) if p["overdue"] else ""))
    elif intent == "done":
        d = call("list_tasks", status="done", **({"category": category} if category else {}))
        area = t["in"].format(area=cat_name[category]) if category else ""
        if d["count"]:
            lines.append(t["done_head"].format(area=area))
            for x in sorted(d["tasks"], key=lambda x: x["completed_at"] or "", reverse=True):
                when = t["on"].format(d=x["completed_at"][:10]) if x["completed_at"] else ""
                lines.append("- " + t["done_line"].format(title=x["title"], who=x["assignee"] or t["nobody"], when=when))
        else:
            lines.append(t["done_none"].format(area=area))
    elif category:
        s = call("get_team_summary")
        a = next((x for x in s["areas"] if x["category"] == category), None)
        d = call("list_tasks", category=category)
        if a:
            lines.append(t["area_head"].format(area=cat_name[category], done=a["done"], total=a["total"],
                                               doing=a["doing"], todo=a["todo"]))
        lines += ["- " + t["area_task"].format(title=x["title"], who=x["assignee"] or t["nobody"], status=st[x["status"]])
                  for x in d["tasks"]]
    elif intent == "activity":
        d = call("get_recent_activity", limit=10)
        lines.append(t["activity_head"])
        for a in d["activity"]:
            key = f"act_{a['action']}"
            to = st.get(a["to"], a["to"]) if a["action"] == "status" else a["to"]
            lines.append(f"- {a['at'][:10]} · " + t.get(key, t["act_edited"]).format(user=a["user"] or "—", task=a["task"], to=to))
    else:
        s = call("get_team_summary")
        tot = s["totals"]
        lines.append(t["summary"].format(total=tot["total"], done=tot["done"], pct=tot["done_pct"], doing=tot["doing"],
                                         todo=tot["todo"]))
        lines.append(t["summary2"].format(overdue=tot["overdue"], unassigned=s["unassigned_open_tasks"],
                                          week=s["done_last_7_days"]))
        lines.append("")
        lines.append(t["areas"])
        lines += ["- " + t["area_line"].format(area=cat_name[a["category"]], done=a["done"], total=a["total"])
                  for a in s["areas"]]

    text = "\n".join(lines)
    return {"mode": "demo", "model": None, "notice": NOTICE[lang], "answer": text, "evidence": evidence,
            "grounding": check_grounding(text, [e["result"] for e in evidence])}
