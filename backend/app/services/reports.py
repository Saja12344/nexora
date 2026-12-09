"""Report assembly (deterministic metrics + AI narrative) and PDF rendering."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape
import logging
import os
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..analytics.engine import Analytics
from ..config import settings

log = logging.getLogger("nexora.reports")

INK = colors.HexColor("#171717")
ACCENT = colors.HexColor("#6E6E6B")  # calm grey labels; no colour accent
MUTED = colors.HexColor("#8E8E8A")
RULE = colors.HexColor("#DADAD6")


def build_packet(a: Analytics, period: str | None, scope_label: str) -> dict:
    """The verified metrics packet: the *only* data the report narrative may use."""
    p = a.period(period)
    summary = a.summary(p)
    summary.pop("thresholds", None)
    alignment = a.alignment(p)
    employees = a.employees(p)
    return {
        "scope": scope_label,
        "period": p,
        "summary": summary,
        "departments": [{k: d[k] for k in ("department_id", "name", "name_ar", "rank", "score", "compare_score",
                                           "compare_period", "period", "change_pp", "status", "employees",
                                           "employees_achieved", "achievement_rate", "employees_at_risk",
                                           "gap_to_target_pp")} for d in a.departments(p)],
        "achievers": [{k: e[k] for k in ("name", "department", "score", "status")}
                      for e in employees if e["score"] is not None and e["score"] >= settings.thresholds.achieved],
        "movers": a.movers(p, 5),
        "at_risk_goals": [{k: g[k] for k in ("code", "title", "title_ar", "level", "achievement", "previous_achievement", "status",
                                             "reasons", "employee", "department")} for g in a.at_risk_goals(p, 15)],
        "anomalies": a.anomalies(p),
        "gaps": a.gaps(p, 8),
        "alignment": {
            "alignment_rate": alignment["alignment_rate"],
            "unaligned_count": len(alignment["unaligned_goals"]),
            "department_goals_behind": alignment["department_goals_behind"],
            "department_goals_without_contributors": alignment["department_goals_without_contributors"],
            "dependencies": alignment["dependencies"],
        },
    }


# --------------------------------------------------------------------------- PDF

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def _register_fonts() -> tuple[str, str, bool]:
    """Return (regular, bold, unicode_capable). Uses a Unicode TTF when available for Arabic."""
    path = settings.pdf_font_path or next((p for p in _FONT_CANDIDATES if os.path.exists(p)), None)
    if not path:
        return "Helvetica", "Helvetica-Bold", False
    try:
        if "NexoraSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("NexoraSans", path))
            bold = path.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
            pdfmetrics.registerFont(TTFont("NexoraSans-Bold", bold if os.path.exists(bold) else path))
        return "NexoraSans", "NexoraSans-Bold", True
    except Exception as exc:  # pragma: no cover - font issues are environment specific
        log.warning("Could not register PDF font %s: %s", path, exc)
        return "Helvetica", "Helvetica-Bold", False


def _wrap_rtl(text: str, font: str, size: float, width: float) -> str:
    """Wrap Arabic text in logical order first, then apply bidi per line (reportlab has no bidi)."""
    import arabic_reshaper
    from bidi.algorithm import get_display

    out_lines: list[str] = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split():
            trial = f"{line} {word}".strip()
            if line and pdfmetrics.stringWidth(arabic_reshaper.reshape(trial), font, size) > width:
                out_lines.append(line)
                line = word
            else:
                line = trial
        out_lines.append(line)
    return "<br/>".join(escape(get_display(arabic_reshaper.reshape(ln))) for ln in out_lines)


STATUS_AR = {"Exceeded": "متجاوز", "Achieved": "محقق", "On Track": "على المسار", "At Risk": "معرض للخطر",
             "Below Target": "دون المستهدف"}
LEVEL_AR = {"organization": "مؤسسي", "department": "قسم", "individual": "فردي"}
PRIORITY_AR = {"high": "عالية", "medium": "متوسطة", "low": "منخفضة"}


def _shape(text: str, rtl: bool) -> str:
    """Shape Arabic text for PDF output (reportlab has no bidi support)."""
    text = "" if text is None else str(text)
    if not rtl:
        return text
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display

        return get_display(arabic_reshaper.reshape(text))
    except ImportError:  # pragma: no cover
        return text


L = {
    "en": {"title": "Performance Intelligence Report", "period": "Period", "scope": "Scope", "generated": "Generated",
           "exec": "Executive summary", "overall": "Overall achievement", "achieved": "Employees achieved",
           "exceeded": "Exceeded", "below": "Below target", "risk": "Goals at risk", "depts": "Department performance",
           "dept": "Department", "score": "Score", "change": "Change", "rate": "Achieved %", "atrisk": "At risk",
           "achievers": "Employees who achieved or exceeded targets", "name": "Name", "status": "Status",
           "gaps": "Performance gaps", "goal": "Goal", "owner": "Owner", "ach": "Achievement",
           "riskgoals": "At-risk goals", "insights": "AI-generated insights", "recs": "Recommended next steps",
           "limits": "Data limitations", "evidence": "Evidence", "demo": "DEMO MODE — template-generated, not live AI analysis",
           "live": "Live AI analysis", "grounding": "Numeric grounding", "verified": "numbers verified against metrics",
           "method": "All figures are computed by NEXORA's deterministic analytics engine. Narrative sections are "
                     "generated from those verified figures only.", "priority": "Priority", "level": "Level"},
    "ar": {"title": "تقرير ذكاء الأداء", "period": "الفترة", "scope": "النطاق", "generated": "تاريخ الإنشاء",
           "exec": "الملخص التنفيذي", "overall": "نسبة الإنجاز الإجمالية", "achieved": "موظفون حققوا المستهدف",
           "exceeded": "تجاوزوا المستهدف", "below": "دون المستهدف", "risk": "أهداف معرضة للخطر", "depts": "أداء الأقسام",
           "dept": "القسم", "score": "النتيجة", "change": "التغير", "rate": "نسبة المحققين", "atrisk": "معرضون للخطر",
           "achievers": "الموظفون الذين حققوا المستهدف أو تجاوزوه", "name": "الاسم", "status": "الحالة",
           "gaps": "فجوات الأداء", "goal": "الهدف", "owner": "المسؤول", "ach": "الإنجاز",
           "riskgoals": "الأهداف المعرضة للخطر", "insights": "رؤى الذكاء الاصطناعي", "recs": "الخطوات التالية الموصى بها",
           "limits": "حدود البيانات", "evidence": "الدليل", "demo": "وضع تجريبي — نص مولد بقوالب وليس تحليلاً حياً بالذكاء الاصطناعي",
           "live": "تحليل حي بالذكاء الاصطناعي", "grounding": "التحقق الرقمي", "verified": "أرقام تم التحقق منها مقابل المؤشرات",
           "method": "جميع الأرقام محسوبة بمحرك التحليلات الحتمي في NEXORA، والأقسام السردية مبنية على هذه الأرقام فقط.",
           "priority": "الأولوية", "level": "المستوى"},
}


def render_pdf(report: dict) -> bytes:
    lang = report.get("lang", "en")
    fonts = _register_fonts()
    rtl = lang == "ar" and fonts[2]
    if lang == "ar" and not fonts[2]:
        lang, rtl = "en", False  # no Arabic-capable font: fall back to English labels
    t = L[lang]
    reg, bold = fonts[0], fonts[1]
    align = TA_RIGHT if rtl else TA_LEFT
    S = lambda x: _shape(x, rtl)  # noqa: E731
    content_width = A4[0] - 36 * mm

    def P(text, style, width=None):
        """Paragraph that wraps correctly in RTL."""
        if rtl:
            return Paragraph(_wrap_rtl(text or "", style.fontName, style.fontSize, (width or content_width) - 6), style)
        return Paragraph(escape(str(text or "")), style)

    ar_dept = {d["name"]: d.get("name_ar") for d in report["metrics"]["departments"]}

    def D(name):
        return (ar_dept.get(name) or name) if rtl else (name or "")

    def ST(x):
        return STATUS_AR.get(x, x or "") if rtl else (x or "")

    def SCOPE(x):
        if not rtl or not x:
            return x or ""
        if x == "Organization-wide":
            return "المؤسسة كاملة"
        if x.startswith("Department: "):
            return "القسم: " + D(x[len("Department: "):])
        return x

    st = {
        "eyebrow": ParagraphStyle("eyebrow", fontName=bold, fontSize=8, textColor=ACCENT, leading=10, alignment=align),
        "title": ParagraphStyle("title", fontName=bold, fontSize=24, leading=28, textColor=INK, alignment=align),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=12, leading=16, textColor=INK, spaceBefore=12, spaceAfter=6,
                             alignment=align),
        "body": ParagraphStyle("body", fontName=reg, fontSize=9.5, leading=14, textColor=INK, alignment=align),
        "muted": ParagraphStyle("muted", fontName=reg, fontSize=8, leading=11, textColor=MUTED, alignment=align),
        "cell": ParagraphStyle("cell", fontName=reg, fontSize=8.5, leading=11, textColor=INK, alignment=align),
        "kpi": ParagraphStyle("kpi", fontName=bold, fontSize=20, leading=22, textColor=INK, alignment=align),
    }
    m = report["metrics"]
    s, ai = m["summary"], report["ai"]
    story: list = []
    story.append(Paragraph(S("NEXORA — " + t["title"]).upper() if not rtl else S("NEXORA — " + t["title"]), st["eyebrow"]))
    story.append(Spacer(1, 4))
    story.append(Paragraph(S(f"{t['title']} · {m['period']}"), st["title"]))
    story.append(Spacer(1, 4))
    created = report.get("created_at") or datetime.now(timezone.utc).isoformat()
    story.append(Paragraph(S(f"{t['scope']}: {SCOPE(m['scope'])}   ·   {t['generated']}: {created[:16].replace('T', ' ')} UTC"), st["muted"]))
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=1.2, color=INK))
    story.append(Spacer(1, 8))

    def fmt(v, suffix=""):
        return "—" if v is None else f"{v:g}{suffix}"

    kpis = [(t["overall"], fmt(s["overall_achievement"], "%")), (t["achieved"], str(s["employees_achieved"])),
            (t["exceeded"], str(s["employees_exceeded"])), (t["below"], str(s["employees_below_target"])),
            (t["risk"], str(s["goals_at_risk_count"]))]
    if rtl:
        kpis = kpis[::-1]
    kt = Table([[Paragraph(S(v), st["kpi"]) for _, v in kpis], [Paragraph(S(k), st["muted"]) for k, _ in kpis]],
               colWidths=[34 * mm] * 5)
    kt.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.6, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, 0), 6)]))
    story.append(kt)

    mode_label = t["demo"] if ai.get("mode") == "demo" else f"{t['live']} · {ai.get('model') or ''}"
    story.append(Paragraph(S(t["exec"]), st["h2"]))
    story.append(Paragraph(S(mode_label), ParagraphStyle("mode", parent=st["eyebrow"], textColor=ACCENT if ai.get("mode") == "demo" else MUTED)))
    story.append(Spacer(1, 3))
    story.append(P(ai.get("executive_summary", ""), st["body"]))

    def table(headers, rows, widths):
        data = [[Paragraph(S(h), ParagraphStyle("th", parent=st["cell"], fontName=bold)) for h in headers]]
        data += [[P(c, st["cell"], w) for c, w in zip(r, widths)] for r in rows]
        if rtl:
            data = [r[::-1] for r in data]
            widths = widths[::-1]
        tb = Table(data, colWidths=widths, repeatRows=1)
        tb.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
                                ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 3),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return tb

    story.append(Paragraph(S(t["depts"]), st["h2"]))
    story.append(table([t["dept"], t["score"], t["change"], t["rate"], t["atrisk"]],
                       [[(d["name_ar"] if rtl and d.get("name_ar") else d["name"]), fmt(d["score"], "%"),
                         ("" if d["change_pp"] is None else f"{d['change_pp']:+g}"), fmt(d["achievement_rate"], "%"),
                         str(d["employees_at_risk"])] for d in m["departments"]],
                       [62 * mm, 26 * mm, 26 * mm, 28 * mm, 28 * mm]))

    story.append(Paragraph(S(t["achievers"]) + f" ({len(m['achievers'])})", st["h2"]))
    story.append(table([t["name"], t["dept"], t["score"], t["status"]],
                       [[e["name"], D(e["department"]), fmt(e["score"], "%"), ST(e["status"])] for e in m["achievers"]],
                       [55 * mm, 50 * mm, 30 * mm, 35 * mm]))

    story.append(Paragraph(S(t["gaps"]), st["h2"]))
    story.append(table([t["goal"], t["owner"], t["ach"]],
                       [[(g.get("title_ar") or g["title"]) if rtl else g["title"], g.get("employee") or "", fmt(g["achievement"], "%")]
                        for g in m["gaps"]["goals"]],
                       [95 * mm, 45 * mm, 30 * mm]))

    story.append(Paragraph(S(t["riskgoals"]), st["h2"]))
    story.append(table([t["goal"], t["level"], t["owner"], t["ach"], t["status"]],
                       [[(g.get("title_ar") or g["title"]) if rtl else g["title"], LEVEL_AR.get(g["level"], g["level"]) if rtl else g["level"],
                         g.get("employee") or D(g.get("department")) or "", fmt(g["achievement"], "%"),
                         ST(g["status"])] for g in m["at_risk_goals"]],
                       [62 * mm, 24 * mm, 36 * mm, 22 * mm, 26 * mm]))

    story.append(Paragraph(S(t["insights"]), st["h2"]))
    story.append(Paragraph(S(mode_label), ParagraphStyle("mode2", parent=st["eyebrow"], textColor=ACCENT if ai.get("mode") == "demo" else MUTED)))
    for ins in ai.get("insights", []):
        story.append(KeepTogether([
            Spacer(1, 5),
            P(ins["title"], ParagraphStyle("it", parent=st["body"], fontName=bold)),
            P(ins["detail"], st["body"]),
            P(f"{t['evidence']}: {ins['evidence']}", st["muted"]),
        ]))
    story.append(Paragraph(S(t["recs"]), st["h2"]))
    story.append(table(["#", t["goal"], t["owner"], t["priority"]],
                       [[str(i), f"{r['action']} — {r['rationale']}", r["owner"], PRIORITY_AR.get(r["priority"], r["priority"]) if rtl else r["priority"]]
                        for i, r in enumerate(ai.get("recommendations", []), 1)],
                       [8 * mm, 112 * mm, 32 * mm, 18 * mm]))
    if ai.get("data_limitations"):
        story.append(Paragraph(S(t["limits"]), st["h2"]))
        for lim in ai["data_limitations"]:
            story.append(P("• " + lim, st["body"]))
    g = ai.get("grounding") or {}
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=0.5, color=RULE))
    story.append(P(f"{t['grounding']}: {g.get('numbers_verified', 0)}/{g.get('numbers_checked', 0)} {t['verified']}. {t['method']}",
                   st["muted"]))

    buf = io.BytesIO()

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(reg, 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, "NEXORA — Goal & Performance Intelligence")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, str(doc.page))
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=f"NEXORA report {m['period']}", author="NEXORA")
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
