"""Deterministic IST date resolution (code, never the LLM).

Rules match docs/DESIGN.md:
- today -> that day, 23:59 IST
- tomorrow -> next day, 23:59 IST
- in N days / within N days -> sent_at + N days, 23:59 IST
- in N hours / within N hours -> sent_at + N hours
- N working/business days -> skip Saturday and Sunday (holidays ignored in v1), 23:59 IST
- by <weekday> -> upcoming weekday (strictly next occurrence if today), 23:59 IST
- soon, shortly, ASAP, etc. -> None (triggers needs_review)
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Optional

from keeper.config import IST

_WORD_NUMBERS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

_WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_VAGUE_PATTERNS = re.compile(
    r"\b(soon|shortly|asap|as soon as possible|later|eventually|when possible|some ?time|short while|briefly|earliest)\b",
    re.IGNORECASE,
)


def _to_ist(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def _end_of_day(dt: datetime) -> datetime:
    return dt.replace(hour=23, minute=59, second=0, microsecond=0)


def _parse_number(token: str) -> Optional[int]:
    t = token.strip().lower()
    if t.isdigit():
        return int(t)
    return _WORD_NUMBERS.get(t)


def _add_working_days(start: datetime, count: int) -> datetime:
    current = start
    remaining = count
    while remaining > 0:
        current += timedelta(days=1)
        if current.weekday() < 5:  # Mon=0 .. Fri=4
            remaining -= 1
    return _end_of_day(current)


def _next_weekday(start: datetime, target_weekday: int, force_next_week: bool = False) -> datetime:
    delta = (target_weekday - start.weekday()) % 7
    if delta == 0 or force_next_week:
        delta += 7
    return _end_of_day(start + timedelta(days=delta))


def resolve_due(phrase: Optional[str], sent_at: datetime) -> Optional[datetime]:
    """Resolve a natural-language deadline phrase relative to sent_at in IST.

    Returns None when the phrase is empty, vague, or cannot be deterministically parsed.
    """
    if not phrase:
        return None
    base = _to_ist(sent_at)
    text = phrase.strip().lower()
    if not text:
        return None

    # Explicit vague phrases always return None -> needs_review
    if _VAGUE_PATTERNS.search(text):
        return None

    # Range like "2-3 days" or "3 to 5 working days" -> use upper bound conservatively
    num_pat = r"(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"

    m = re.search(rf"{num_pat}\s*(?:-|to)\s*(\d+)\s*(working|business)\s+days?", text)
    if m:
        upper = int(m.group(2))
        return _add_working_days(base, upper)

    m = re.search(rf"{num_pat}\s*(?:-|to)\s*(\d+)\s*days?", text)
    if m:
        upper = int(m.group(2))
        return _end_of_day(base + timedelta(days=upper))

    m = re.search(rf"{num_pat}\s*(?:-|to)\s*(\d+)\s*(?:hours?|hrs?)", text)
    if m:
        upper = int(m.group(2))
        return base + timedelta(hours=upper)

    # Hours: "within 2 hours", "in 24 hrs", "next 4 hours"
    m = re.search(rf"\b(?:in|within|next|over)?\s*{num_pat}\s*(?:hours?|hrs?|h)\b", text)
    if m:
        n = _parse_number(m.group(1))
        if n is not None and n >= 0:
            return base + timedelta(hours=n)

    # Working / business days
    m = re.search(rf"\b(?:in|within|next)?\s*{num_pat}\s*(?:working|business)\s+days?\b", text)
    if m:
        n = _parse_number(m.group(1))
        if n is not None and n >= 1:
            return _add_working_days(base, n)

    # Calendar days: "in 3 days", "within 5 days"
    m = re.search(rf"\b(?:in|within|next|after)?\s*{num_pat}\s*days?\b", text)
    if m:
        n = _parse_number(m.group(1))
        if n is not None and n >= 0:
            return _end_of_day(base + timedelta(days=n))

    # Relative keywords
    if re.search(r"\b(today|end of day|eod|tonight|this evening)\b", text):
        return _end_of_day(base)

    if re.search(r"\b(tomorrow|next day)\b", text):
        return _end_of_day(base + timedelta(days=1))

    if re.search(r"\bday after tomorrow\b", text):
        return _end_of_day(base + timedelta(days=2))

    if re.search(r"\bnext week\b", text):
        return _end_of_day(base + timedelta(days=7))

    # Weekday: "by Friday", "on Monday", "next Wednesday"
    weekday_names = "|".join(sorted(_WEEKDAYS.keys(), key=len, reverse=True))
    m = re.search(rf"\b(?:(next)\s+|by\s+|on\s+|this\s+)?({weekday_names})\b", text)
    if m:
        force_next = m.group(1) == "next"
        target = _WEEKDAYS[m.group(2)]
        return _next_weekday(base, target, force_next_week=force_next)

    # ISO date: 2026-12-26
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        try:
            dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), 23, 59, tzinfo=IST)
            return dt
        except ValueError:
            return None

    # Day Month: "25 Dec", "25th December"
    month_names = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_names})\b", text)
    if m:
        day = int(m.group(1))
        month = _MONTHS[m.group(2)]
        year = base.year
        try:
            dt = datetime(year, month, day, 23, 59, tzinfo=IST)
            if dt.date() < base.date():
                dt = datetime(year + 1, month, day, 23, 59, tzinfo=IST)
            return dt
        except ValueError:
            return None

    # Month Day: "Dec 25", "December 25th"
    m = re.search(rf"\b({month_names})\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", text)
    if m:
        month = _MONTHS[m.group(1)]
        day = int(m.group(2))
        year = base.year
        try:
            dt = datetime(year, month, day, 23, 59, tzinfo=IST)
            if dt.date() < base.date():
                dt = datetime(year + 1, month, day, 23, 59, tzinfo=IST)
            return dt
        except ValueError:
            return None

    return None
