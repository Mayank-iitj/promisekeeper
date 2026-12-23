"""Unit tests for deterministic IST date resolution."""

from datetime import datetime

from keeper.config import IST
from keeper.dates import resolve_due


BASE_WED = datetime(2026, 12, 23, 10, 0, 0, tzinfo=IST)  # Wednesday


def test_today_and_tomorrow():
    d_today = resolve_due("today", BASE_WED)
    assert d_today is not None
    assert (d_today.year, d_today.month, d_today.day, d_today.hour, d_today.minute) == (2026, 12, 23, 23, 59)

    d_tom = resolve_due("tomorrow", BASE_WED)
    assert d_tom is not None
    assert (d_tom.year, d_tom.month, d_tom.day, d_tom.hour, d_tom.minute) == (2026, 12, 24, 23, 59)


def test_days_and_hours():
    d_3d = resolve_due("in 3 days", BASE_WED)
    assert d_3d is not None and d_3d.strftime("%Y-%m-%d") == "2026-12-26"

    d_2h = resolve_due("within 2 hours", BASE_WED)
    assert d_2h is not None
    assert (d_2h.hour, d_2h.minute) == (12, 0)


def test_working_days_skips_weekend():
    # Wed Dec 23 + 3 working days -> Thu 24, Fri 25, (Sat 26, Sun 27 skipped), Mon Dec 28
    d = resolve_due("3 working days", BASE_WED)
    assert d is not None
    assert d.strftime("%Y-%m-%d") == "2026-12-28"

    # Wed Dec 23 + 5 working days -> Wed Dec 30
    d5 = resolve_due("within 5 working days", BASE_WED)
    assert d5 is not None
    assert d5.strftime("%Y-%m-%d") == "2026-12-30"


def test_by_friday():
    d_fri = resolve_due("by Friday", BASE_WED)
    assert d_fri is not None
    assert d_fri.strftime("%Y-%m-%d") == "2026-12-25"
    assert (d_fri.hour, d_fri.minute) == (23, 59)

    # Sent on Friday -> next Friday (+7 days)
    base_fri = datetime(2026, 12, 25, 10, 0, 0, tzinfo=IST)
    d_next_fri = resolve_due("by Friday", base_fri)
    assert d_next_fri is not None
    assert d_next_fri.strftime("%Y-%m-%d") == "2027-01-01"


def test_vague_phrases_return_none():
    for phrase in ("soon", "shortly", "ASAP", "as soon as possible", "", None):
        assert resolve_due(phrase, BASE_WED) is None
