"""Small offline eval for the new-task classifier (area prediction).

    python -m app.ai.evals            # demo classifier (keyword rules)
    python -m app.ai.evals --live     # the configured Claude model (needs ANTHROPIC_API_KEY; costs a few cents)

The labelled set is hand-written and fictional, in Arabic and English, and deliberately
includes titles with no obvious keyword so the rule-based baseline is not perfect. The point
is to compare the baseline and the model on the same set before changing prompts or models.
"""
from __future__ import annotations

import sys
from collections.abc import Callable

LABELLED: list[tuple[str, str]] = [
    ("تصميم شعار النسخة الشتوية", "identity"),
    ("ألوان الوضع الليلي", "identity"),
    ("Design the onboarding illustrations", "identity"),
    ("Brand guidelines for partners", "identity"),
    ("مقابلات مع عملاء المتاجر", "research"),
    ("دراسة أسعار المنافسين", "research"),
    ("User interviews about checkout", "research"),
    ("Survey on notification preferences", "research"),
    ("كتابة نصوص رسائل الخطأ", "writing"),
    ("محتوى صفحة الأسعار", "writing"),
    ("Write the release notes", "writing"),
    ("Copy for the pricing page", "writing"),
    ("برمجة واجهة الطلبات", "development"),
    ("تطوير خدمة الإشعارات", "development"),
    ("Code the export to CSV feature", "development"),
    ("Fix the login API timeout", "development"),
    ("اختبار تسجيل الدخول على الجوال", "testing"),
    ("فحص الأمان قبل الإطلاق", "testing"),
    ("QA pass on the payment flow", "testing"),
    ("Load test the search endpoint", "testing"),
    # no obvious keyword: these measure understanding, not keyword matching
    ("ربط بوابة أبل باي", "development"),
    ("ورشة عمل مع ٥ مستخدمين لفهم احتياجاتهم", "research"),
    ("Migrate the database to Postgres", "development"),
    ("Polish the empty states in the app", "identity"),
    ("FAQ for the help centre", "writing"),
]


def evaluate(classify: Callable[[str], str]) -> dict:
    rows = [(title, gold, classify(title)) for title, gold in LABELLED]
    correct = sum(1 for _, gold, pred in rows if pred == gold)
    return {"n": len(rows), "correct": correct, "accuracy": round(correct / len(rows), 3),
            "errors": [{"title": t, "expected": g, "got": p} for t, g, p in rows if p != g]}


def demo_classifier(title: str) -> str:
    from .coach import _keyword_category

    return _keyword_category(title) or "other"


def live_classifier() -> Callable[[str], str]:  # pragma: no cover - needs network + key
    from ..config import settings
    from ..db import SessionLocal
    from .coach import suggest_task

    if not settings.ai_live:
        sys.exit("Set ANTHROPIC_API_KEY (and unset NEXORA_AI_FORCE_DEMO) to run the live eval.")

    def run(title: str) -> str:
        with SessionLocal() as db:
            return suggest_task(db, title, None, "en")["category"]
    return run


if __name__ == "__main__":  # pragma: no cover
    result = evaluate(live_classifier() if "--live" in sys.argv else demo_classifier)
    print(f"accuracy {result['accuracy']:.0%} ({result['correct']}/{result['n']})")
    for e in result["errors"]:
        print(f"  ✗ {e['title']!r}: expected {e['expected']}, got {e['got']}")
