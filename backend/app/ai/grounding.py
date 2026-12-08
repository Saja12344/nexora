"""Numeric grounding check for AI output.

Every number in an AI answer should come from a tool result (deterministic metrics). This
check extracts the numbers from the answer and verifies each one against the numbers that
appeared in the evidence. Unverified numbers are surfaced to the user in the UI.
"""
from __future__ import annotations

import re
from typing import Any

_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")
_PERIOD_RE = re.compile(r"\b\d{4}-\d{2}\b")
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


def reference_constants() -> set[float]:
    """Definitional values (status thresholds) that may appear without coming from data."""
    from ..config import settings

    return {float(v) for v in settings.thresholds.__dict__.values()}


def check_grounding(answer: str, evidence: list[Any]) -> dict:
    sources = collect_numbers(evidence) | reference_constants()
    nums = extract_numbers(answer)
    unverified = sorted({raw for raw, val in nums if not _matches(val, sources)})
    return {
        "numbers_checked": len(nums),
        "numbers_verified": len(nums) - sum(1 for raw, val in nums if raw in unverified),
        "unverified": unverified,
        "grounded": not unverified,
    }
