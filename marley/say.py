"""Dates and times the way people say them."""
from __future__ import annotations

import calendar
import datetime as dt
import re

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def day(iso: str | dt.date, us: bool = False, year: bool = False) -> str:
    d = iso if isinstance(iso, dt.date) else dt.date.fromisoformat(iso[:10])
    y = f", {d.year}" if us else f" {d.year}"
    return (f"{d:%A}, {d:%B} {d.day}" if us else f"{d:%A} {d.day} {d:%B}") + (y if year else "")


def clock(hhmm: str) -> str:
    """15:30 is 3:30pm, 09:00 is 9am."""
    h, m = int(hhmm[:2]), hhmm[3:5]
    return "noon" if (h, m) == (12, "00") else f"{h % 12 or 12}{'' if m == '00' else ':' + m}{'am' if h < 12 else 'pm'}"


# -- things that repeat ----------------------------------------------------------------
# Kept as "day", "3 days", "week", "2 weeks", "month", "year" or "weekday".
EVERY = re.compile(r"\b(?:(?P<adv>daily|weekly|fortnightly|biweekly|monthly|yearly|annually)|every\s+(?:(?P<other>other|second)\s+|(?P<n>\d{1,2})\s+)?(?P<unit>weekday|day|night|morning|evening|week|fortnight|month|year|" + "|".join(DAYS) + r")s?)\b", re.I)
ADV = {"daily": "day", "weekly": "week", "fortnightly": "2 weeks", "biweekly": "2 weeks", "monthly": "month", "yearly": "year", "annually": "year"}
ALLOWED = re.compile(r"(?:weekday|day|week|month|quarter|year|(?:[2-9]|[1-9]\d) (?:days|weeks|months))?")


def repeats(text: str, today: dt.date) -> tuple[str, str, dt.date | None, str] | None:
    """(what is left, how often, first day or None, a time of day it implies)"""
    m = EVERY.search(text)
    if not m:
        return None
    left, first, hint = " ".join((text[:m.start()] + " " + text[m.end():]).split()), None, ""
    if m["adv"]:
        return left, ADV[m["adv"].lower()], None, ""
    unit, n = m["unit"].lower(), 2 if m["other"] else int(m["n"] or 1)
    if unit in DAYS:
        first = today + dt.timedelta(days=(DAYS.index(unit) - today.weekday()) % 7)
        unit = "week"
    elif unit in ("night", "morning", "evening"): hint, unit = {"night": "21:00", "morning": "08:00", "evening": "18:00"}[unit], "day"
    elif unit == "fortnight": n, unit = 2 * n, "week"
    elif unit == "weekday": n = 1
    return left, unit if n == 1 else f"{n} {unit}s", first, hint


def following(d: dt.date, every: str, of: int | None = None) -> dt.date:
    """The next time. "The 31st" means the last day of a shorter month."""
    if every == "weekday":
        d += dt.timedelta(days=1)
        while d.weekday() > 4: d += dt.timedelta(days=1)
        return d
    n, unit = (int(every.split()[0]), every.split()[1].rstrip("s")) if " " in every else (1, every)
    if unit in ("day", "week"):
        return d + dt.timedelta(days=n * (7 if unit == "week" else 1))
    months = d.year * 12 + d.month - 1 + n * {"month": 1, "quarter": 3, "year": 12}[unit]
    y, mo = divmod(months, 12)
    return dt.date(y, mo + 1, min(of or d.day, calendar.monthrange(y, mo + 1)[1]))


def next_due(due: str, every: str, today: dt.date) -> str:
    """After ticking something off: the next one that's still to come."""
    d = first = dt.date.fromisoformat(due) if due else today
    while True:
        d = following(d, every, first.day)
        if d > today:
            return d.isoformat()


def how_often(every: str) -> str:
    return f"every {every}" if every else ""
