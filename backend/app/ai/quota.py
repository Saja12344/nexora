"""Usage limits for the AI features, so a free-tier key is shared fairly and never runs dry.

Two kinds of limit (each 0 = off, configured in ``config.Settings``):
- per person per day: AI actions (a question, a task plan, a smart suggestion);
- per server: provider requests per day and per minute (one action can make several requests
  when the assistant calls tools). Keep these just under the provider's free-tier limits.

Counters live in memory and reset at midnight UTC or when the server restarts. That is enough for
a demo deployment with one process; the provider's own limits still apply on top.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ..config import settings


@dataclass
class Limits:
    user_daily: int = field(default_factory=lambda: settings.ai_user_daily_limit)
    daily_requests: int = field(default_factory=lambda: settings.ai_daily_request_limit)
    minute_requests: int = field(default_factory=lambda: settings.ai_minute_request_limit)


limits = Limits()
_lock = threading.Lock()
_day = ""
_user_used: dict[int, int] = {}
_requests_today = 0
_recent: deque[float] = deque()


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _roll() -> None:
    global _day, _requests_today
    d = _today()
    if d != _day:
        _day, _requests_today = d, 0
        _user_used.clear()


def reset() -> None:
    global _day
    with _lock:
        _day = ""
        _roll()
        _recent.clear()


def take_user(user_id: int) -> bool:
    """Use one AI action for this person. False when their daily allowance is spent."""
    with _lock:
        _roll()
        used = _user_used.get(user_id, 0)
        if limits.user_daily and used >= limits.user_daily:
            return False
        _user_used[user_id] = used + 1
        return True


def refund_user(user_id: int) -> None:
    """Give an action back when it fell back to demo mode because of a provider problem."""
    with _lock:
        if _user_used.get(user_id):
            _user_used[user_id] -= 1


def take_request() -> str | None:
    """Use one provider request. Returns None if allowed, else 'minute' or 'day'."""
    global _requests_today
    with _lock:
        _roll()
        now = time.monotonic()
        while _recent and now - _recent[0] > 60:
            _recent.popleft()
        if limits.daily_requests and _requests_today >= limits.daily_requests:
            return "day"
        if limits.minute_requests and len(_recent) >= limits.minute_requests:
            return "minute"
        _requests_today += 1
        _recent.append(now)
        return None


def status(user_id: int) -> dict:
    with _lock:
        _roll()
        used = _user_used.get(user_id, 0)
        return {
            "user_daily_limit": limits.user_daily or None,
            "user_used_today": used,
            "user_remaining_today": max(limits.user_daily - used, 0) if limits.user_daily else None,
            "daily_request_limit": limits.daily_requests or None,
            "requests_today": _requests_today,
        }
