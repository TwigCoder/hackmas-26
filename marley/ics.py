"""Dates as a calendar file, so a phone can do the reminding when Marley's page is closed."""
from __future__ import annotations

import datetime as dt
import re


def _line(name: str, value: str) -> str:
    """Calendar files allow 75 bytes a line. Longer ones carry on after a space."""
    raw, out = f"{name}:{value}".encode(), []
    while raw:
        cut = 74 if out else 75
        while len(raw) > cut and raw[cut] & 0xC0 == 0x80:
            cut -= 1
        out.append(raw[:cut].decode())
        raw = raw[cut:]
    return "\r\n ".join(out)


def _text(s: str) -> str:
    return re.sub(r"([\\;,])", r"\\\1", str(s)).replace("\n", "\\n")


def _event(ref, title, start, end=None, before="-PT1H", notes="", place="", yearly=False, every="") -> list[str]:
    whole = isinstance(start, dt.date) and not isinstance(start, dt.datetime)
    stamp = (lambda d: f";VALUE=DATE:{d:%Y%m%d}") if whole else (lambda d: f":{d:%Y%m%dT%H%M%S}")
    end = end or start + (dt.timedelta(days=1) if whole else dt.timedelta(minutes=15))
    rows = ["BEGIN:VEVENT", _line("UID", ref.replace("/", "-").replace(":", "-") + "@marley"), f"DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
            "DTSTART" + stamp(start), "DTEND" + stamp(end), _line("SUMMARY", _text(title))]
    if notes: rows.append(_line("DESCRIPTION", _text(notes)))
    if place: rows.append(_line("LOCATION", _text(place)))
    if yearly: every = "year"
    if every == "weekday": rows.append("RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR")
    elif every:
        n, unit = (every.split() if " " in every else ("1", every))
        if unit == "quarter": n, unit = "3", "month"
        rows.append("RRULE:FREQ=" + {"day": "DAILY", "week": "WEEKLY", "month": "MONTHLY", "year": "YEARLY"}[unit.rstrip("s")] + (f";INTERVAL={n}" if n != "1" else ""))
    return rows + ["BEGIN:VALARM", "ACTION:DISPLAY", _line("DESCRIPTION", _text(title)), f"TRIGGER:{before}", "END:VALARM", "END:VEVENT"]


def calendar(desk: dict, now: dt.datetime) -> tuple[str, int]:
    """Everything still to come. Whole-day things remind you at nine that morning."""
    today, rows, n = now.date(), [], 0
    def add(*a, **k):
        nonlocal n
        n += 1
        rows.extend(_event(*a, **k))
    for e in desk["event"]:
        start, end = dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])
        if end >= now:
            add(e["ref"], e["title"], start, end if end > start else None, notes=e.get("notes", ""), place=e.get("place", ""))
    for t in desk["task"]:
        if t["done"] or not t["due"] or t["due"] < today.isoformat():
            continue
        day, at = dt.date.fromisoformat(t["due"]), re.match(r"(?:At )?(\d\d):(\d\d)", t.get("time") or t["notes"] or "")
        if at: add(t["ref"], t["title"], dt.datetime.combine(day, dt.time(int(at[1]), int(at[2]))), before="PT0S", every=t.get("every", ""))
        else: add(t["ref"], t["title"], day, before="PT9H", notes=t["notes"], every=t.get("every", ""))
    for b in desk["bill"]:
        if not b["paid"] and b["due"] and b["due"] >= today.isoformat():
            add(b["ref"], f"Pay {b['title']}, {b['currency']}{b['amount']:.2f}", dt.date.fromisoformat(b["due"]), before="-PT15H", every=b["every"])
    for p in desk["person"]:
        m = re.fullmatch(r"(?:\d{4}-)?(\d\d)-(\d\d)", p["birthday"] or "")
        if m:
            month, day, year = int(m[1]), int(m[2]), today.year
            if (month, day) == (2, 29): day = 28
            if dt.date(year, month, day) < today: year += 1
            add(p["ref"], f"{p['name']}'s birthday", dt.date(year, month, day), before="-P6DT15H", yearly=True)
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Marley//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:Marley", *rows, "END:VCALENDAR", ""]), n
