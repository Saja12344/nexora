"""Numeric grounding check for AI output.

Every number in an AI answer should come from a tool result (deterministic team data). This
check extracts the numbers from the answer and verifies each one against the numbers that
appeared in the evidence. Unverified numbers are surfaced to the user in the UI.
"""
from __future__ import annotations

import json
import re
from typing import Any

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_PERIOD_RE = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b")
_CODE_RE = re.compile(r"\b[A-Z]{2,5}(?:-[A-Z]{1,4})?-G?\d+(?:-[A-Z]+-\d+)?\b")
_LIST_MARKER_RE = re.compile(r"(?m)^\s*\d+[.)]\s+")
_NUM_RE = re.compile(r"(?<![\w.])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])[-+]?\d+(?:\.\d+)?")


def _clean(text: str) -> str:
    text = text.translate(_ARABIC_DIGITS)
    text = _PERIOD_RE.sub(" ", text)
    text = _CODE_RE.sub(" ", text)
    return _LIST_MARKER_RE.sub(" ", text)


def extract_numbers(text: str) -> list[tuple[str, float]]:
    out = []
    for m in _NUM_RE.finditer(_clean(text or "")):
        raw = m.group(0)
        try:
            out.append((raw, float(raw.replace(",", ""))))
        except ValueError:
            continue
    return out


def collect_numbers(obj: Any, acc: set[float] | None = None) -> set[float]:
    acc = set() if acc is None else acc
    if isinstance(obj, bool) or obj is None:
        return acc
    if isinstance(obj, (int, float)):
        acc.add(float(obj))
    elif isinstance(obj, str):
        acc.update(v for _, v in extract_numbers(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_numbers(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_numbers(v, acc)
    return acc


_MONTHS = {
    **{m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                   "september", "october", "november", "december"], 1)},
    **{m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)},
    **{m: i for i, m in enumerate(["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس",
                                   "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"], 1)},
    "ابريل": 4, "إبريل": 4, "اغسطس": 8, "اكتوبر": 10,
}
_MONTH_ALT = "|".join(sorted(map(re.escape, _MONTHS), key=len, reverse=True))
# "18 January 2027", "18 يناير 2027", "January 18, 2027", "18 Jan" (year optional)
_WORD_DATE_RE = re.compile(
    rf"(?P<d1>\d{{1,2}})\s+(?P<m1>{_MONTH_ALT})\b,?(?:\s+(?P<y1>\d{{4}}))?"
    rf"|\b(?P<m2>{_MONTH_ALT})\s+(?P<d2>\d{{1,2}})(?:,?\s+(?P<y2>\d{{4}}))?", re.I)
_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def _strip_known_dates(answer: str, evidence: Any) -> str:
    """Remove dates written in words when that date appears in the evidence.

    A worded date that is not in the evidence is left alone, so its numbers are still flagged.
    """
    known = {(int(y), int(m), int(d)) for y, m, d in _ISO_RE.findall(json.dumps(evidence, default=str))}
    month_days = {(m, d) for _, m, d in known}

    def repl(m: re.Match) -> str:
        day = int(m.group("d1") or m.group("d2"))
        month = _MONTHS.get((m.group("m1") or m.group("m2")).lower())
        year = m.group("y1") or m.group("y2")
        ok = (int(year), month, day) in known if year else (month, day) in month_days
        return " " if ok else m.group(0)

    return _WORD_DATE_RE.sub(repl, answer.translate(_ARABIC_DIGITS))


def _matches(x: float, sources: set[float]) -> bool:
    ax = abs(x)
    for v in sources:
        av = abs(v)
        if abs(ax - av) <= 0.051:  # same value at 1-decimal precision (sign may be phrased in words)
            return True
        if x == int(x) and abs(ax - av) < 0.5:  # rounded to an integer
            return True
        if av >= 1000 and abs(ax - av) / av < 0.005:  # rounded large amounts
            return True
    return False


def check_grounding(answer: str, evidence: list[Any]) -> dict:
    sources = collect_numbers(evidence) | {7.0}  # "last 7 days" is a fixed window, not data
    nums = extract_numbers(_strip_known_dates(answer or "", evidence))
    unverified = sorted({raw for raw, val in nums if not _matches(val, sources)})
    return {
        "numbers_checked": len(nums),
        "numbers_verified": len(nums) - sum(1 for raw, val in nums if raw in unverified),
        "unverified": unverified,
        "grounded": not unverified,
    }
