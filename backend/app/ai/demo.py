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
    "testing": r"\btest|\bqa\b|اختبار|فحص",
    "identity": r"identity|brand|design|logo|colou?r|font|icon|هوي|تصميم|(?<!إ)شعار(?!ات)|ألوان|الوان|خطوط|أيقون|براند",
    "research": r"research|interview|survey|بحث|أبحاث|مقابل|دراس|استبيان",
    "writing": r"writ|content|copy|faq|كتاب|كتب|محتوى|نصوص",
    "development": r"develop|code|coding|program|\bapi\b|database|\bbug|\bfix|dev\b|برمج|كود|تطوير|مطور|ربط|قاعدة البيانات",
}
INTENTS = [
    ("plan", r"how (do|should|can|to|would) (i |we )?(approach|solve|do|tackle|start|handle)|approach|tackle|"
             r"كيف (أحل|احل|نحل|أسوي|اسوي|نسوي|أبدأ|ابدأ|نبدأ|أنجز|ننجز)|طريقة|خطوات|خطة (ل|عمل)"),
    ("timeline", r"on time|deadline|\bgoal\b|milestone|when will|how much is left|left to|remaining|per week|a week|"
                 r"الهدف|المراحل|مرحلة|المرحلة|مايل|متى|نخلص|الموعد النهائي|كم باقي|في الوقت|نوصل|أسبوعياً|اسبوعيا"),
    ("focus", r"focus|priorit|recommend|advice|advise|what should (we|the team|i)|أنصح|انصح|ركز|نركز|أولوي|اولوي|توصي|وش نسوي|ايش نسوي"),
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
        "tl_head": "**{name}**{goal}",
        "tl_time": "{days_elapsed} of {days_total} days used ({time_pct}%); {done_pct}% of tasks done ({done} of {total}).",
        "tl_left": "{remaining} tasks and {days_left} days left. Pace: {per_week} tasks/week; needed: {needed_per_week}.",
        "tl_fc_ok": "Forecast finish: {fc} — on time (deadline {end}).",
        "tl_fc_late": "Forecast finish: {fc} — {gap} days after the deadline ({end}).",
        "tl_fc_none": "No task finished recently, so there is no forecast yet (deadline {end}).",
        "tl_ms": "Milestones:",
        "tl_ms_line": "**{title}** (due {due}) — {done} of {total} done · {status}",
        "ms_status": {"done": "done", "on_track": "on track", "at_risk": "at risk", "late": "late", "upcoming": "upcoming"},
        "goal": " — goal: {g}",
        "focus_head": "What I'd focus on now:",
        "focus_none": "No risks detected — keep the current pace.",
        "plan_pick": "Which task? Open a task and ask again, or name it, e.g. “How should I approach {example}?”",
        "plan_head": "**Suggested approach** for “{title}”",
        "plan_steps": "Steps:",
        "plan_sub": "Possible subtasks:",
        "plan_risks": "Watch out for:",
        "plan_done": "Done when:",
        "plan_owner": "Suggested owner: **{name}** — {why}",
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
        "tl_head": "**{name}**{goal}",
        "tl_time": "مضى {days_elapsed} من {days_total} يوماً ({time_pct}%)، واكتمل {done_pct}% من المهام ({done} من {total}).",
        "tl_left": "باقي {remaining} مهمة و{days_left} يوماً. الوتيرة: {per_week} مهام أسبوعياً، والمطلوب {needed_per_week}.",
        "tl_fc_ok": "التوقع: الانتهاء {fc} — في الموعد (الموعد النهائي {end}).",
        "tl_fc_late": "التوقع: الانتهاء {fc} — بعد الموعد النهائي ({end}) بـ {gap} أيام.",
        "tl_fc_none": "لم تكتمل مهام مؤخراً، لذلك لا يوجد توقع بعد (الموعد النهائي {end}).",
        "tl_ms": "المراحل:",
        "tl_ms_line": "**{title}** (الموعد {due}) — {done} من {total} مكتملة · {status}",
        "ms_status": {"done": "مكتملة", "on_track": "في المسار", "at_risk": "معرّضة للتأخر", "late": "متأخرة", "upcoming": "قادمة"},
        "goal": " — الهدف: {g}",
        "focus_head": "اللي أنصح نركز عليه الحين:",
        "focus_none": "لا توجد مخاطر واضحة — حافظوا على نفس الوتيرة.",
        "plan_pick": "أي مهمة؟ افتح المهمة واسأل مرة ثانية، أو اذكر اسمها، مثلاً: «كيف أحل {example}؟»",
        "plan_head": "**طريقة مقترحة** لـ «{title}»",
        "plan_steps": "الخطوات:",
        "plan_sub": "مهام فرعية مقترحة:",
        "plan_risks": "انتبه لـ:",
        "plan_done": "تعتبر منتهية عندما:",
        "plan_owner": "المسؤول المقترح: **{name}** — {why}",
    },
}


def _detect_category(q: str) -> str | None:
    for cat, pat in CAT_WORDS.items():
        if re.search(pat, q, re.I):
            return cat
    return None


def detect_intent(q: str) -> str | None:
    for name, pat in INTENTS:
        if re.search(pat, q, re.I):
            return name
    return None


def answer(tb: TeamToolbox, question: str, lang: str, context: dict | None = None) -> dict:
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
    intent = detect_intent(q)
    category = _detect_category(q)

    ctx_task = (context or {}).get("task")
    if intent == "plan":
        lines += _plan_lines(tb, call, q, ctx_task, t, lang)
    elif intent == "timeline":
        lines += _timeline_lines(call, t)
    elif intent == "focus":
        from .coach import _demo_insight

        risks = call("get_risks")["risks"]
        if risks:
            lines.append(t["focus_head"])
            for r in risks[:5]:
                title, advice = _demo_insight(r, lang)
                lines.append(f"- **{title}** — {advice}")
        else:
            lines.append(t["focus_none"])
    elif member and intent not in ("overdue", "unassigned", "workload"):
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

    from .coach import follow_ups

    text = "\n".join(lines)
    return {"mode": "demo", "model": None, "notice": NOTICE[lang], "answer": text, "evidence": evidence,
            "grounding": check_grounding(text, [e["result"] for e in evidence]),
            "follow_ups": follow_ups(intent, lang, bool(ctx_task))}


def _timeline_lines(call, t: dict) -> list[str]:
    tl = call("get_timeline")
    p, pr, v = tl["project"], tl["progress"], tl["velocity"]
    lines: list[str] = []
    if p:
        lines.append(t["tl_head"].format(name=p["name"], goal=t["goal"].format(g=p["goal"]) if p["goal"] else ""))
        lines.append("- " + t["tl_time"].format(**p, done_pct=pr["done_pct"], done=pr["done"], total=pr["total"]))
        lines.append("- " + t["tl_left"].format(remaining=pr["remaining"], days_left=p["days_left"],
                                               per_week=v["per_week"], needed_per_week=p["needed_per_week"]))
        if tl["forecast_date"] is None:
            lines.append("- " + t["tl_fc_none"].format(end=p["end_date"]))
        elif p["on_track"]:
            lines.append("- " + t["tl_fc_ok"].format(fc=tl["forecast_date"], end=p["end_date"]))
        else:
            lines.append("- " + t["tl_fc_late"].format(fc=tl["forecast_date"], end=p["end_date"], gap=p["forecast_gap_days"]))
    if tl["milestones"]:
        lines += ["", t["tl_ms"]]
        lines += ["- " + t["tl_ms_line"].format(title=m["title"], due=m["due_date"], done=m["done"], total=m["total"],
                                                status=t["ms_status"][m["status"]]) for m in tl["milestones"]]
    return lines


def _plan_lines(tb: TeamToolbox, call, q: str, ctx_task: dict | None, t: dict, lang: str) -> list[str]:
    from .coach import _demo_plan

    titles = sorted((x.title for x in tb_tasks(tb)), key=len, reverse=True)
    named = next((x for x in titles if x in q), None)
    if named:
        pack = call("get_task", title=named)
    elif ctx_task:
        pack = call("get_task", task_id=ctx_task["id"])
    else:
        open_titles = [x.title for x in tb_tasks(tb) if x.status != "done"]
        return [t["plan_pick"].format(example=open_titles[0] if open_titles else "…")]
    if "error" in pack:
        return [pack["error"]]
    plan = _demo_plan(pack, lang)
    lines = [t["plan_head"].format(title=pack["task"]["title"]), plan["summary"], "", t["plan_steps"]]
    lines += [f"{i}. **{s['title']}** — {s['detail']}" for i, s in enumerate(plan["steps"], 1)]
    lines += ["", t["plan_sub"]] + [f"- {s['title']}" for s in plan["subtasks"]]
    lines += ["", t["plan_risks"]] + [f"- {r}" for r in plan["risks"]]
    lines += ["", t["plan_done"]] + [f"- {d}" for d in plan["done_when"]]
    if plan["suggested_owner"] and plan["owner_reason"]:
        lines += ["", t["plan_owner"].format(name=plan["suggested_owner"], why=plan["owner_reason"])]
    return lines


def tb_tasks(tb: TeamToolbox):
    from ..services import team

    return team.load_tasks(tb.db)
