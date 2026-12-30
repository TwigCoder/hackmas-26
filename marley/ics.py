from __future__ import annotations

import datetime as dt
import re

from . import say


def _line(name: str, value: str) -> str:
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


def _event(
    ref,
    title,
    start,
    end=None,
    before="-PT1H",
    notes="",
    place="",
    yearly=False,
    every="",
    until="",
    skip=(),
) -> list[str]:
    whole = isinstance(start, dt.date) and not isinstance(start, dt.datetime)
    stamp = (lambda d: f";VALUE=DATE:{d:%Y%m%d}") if whole else (lambda d: f":{d:%Y%m%dT%H%M%S}")
    end = end or start + (dt.timedelta(days=1) if whole else dt.timedelta(minutes=15))
    rows = [
        "BEGIN:VEVENT",
        _line("UID", ref.replace("/", "-").replace(":", "-") + "@marley"),
        f"DTSTAMP:{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
        f"SEQUENCE:{int(dt.datetime.now().timestamp()) // 60 - 29_000_000}",
        "DTSTART" + stamp(start),
        "DTEND" + stamp(end),
        _line("SUMMARY", _text(title)),
    ]
    if notes:
        rows.append(_line("DESCRIPTION", _text(notes)))
    if place:
        rows.append(_line("LOCATION", _text(place)))
    if yearly:
        every = "year"
    if every == "weekday":
        rows.append("RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR")
    elif every.split(" ")[0] in say.NTH:
        rows.append(
            f"RRULE:FREQ=MONTHLY;BYDAY={say.NTH[every.split()[0]]}{every.split()[1][:2].upper()}"
        )
    elif every:
        n, unit = every.split() if " " in every else ("1", every)
        if unit == "quarter":
            n, unit = "3", "month"
        rows.append(
            "RRULE:FREQ="
            + {"day": "DAILY", "week": "WEEKLY", "month": "MONTHLY", "year": "YEARLY"}[
                unit.rstrip("s")
            ]
            + (f";INTERVAL={n}" if n != "1" else "")
        )
    if every and until:
        rows[-1] += f";UNTIL={until.replace('-', '')}" + ("" if whole else "T235959")
    for d in skip if every else ():
        d = dt.date.fromisoformat(d)
        rows.append("EXDATE" + stamp(d if whole else dt.datetime.combine(d, start.time())))
    return rows + [
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        _line("DESCRIPTION", _text(title)),
        f"TRIGGER:{before}",
        "END:VALARM",
        "END:VEVENT",
    ]


def calendar(desk: dict, now: dt.datetime) -> tuple[str, int]:
    """Build a calendar file from events, tasks and bills."""
    today, rows, n = now.date(), [], 0

    def add(*a, **k):
        nonlocal n
        n += 1
        rows.extend(_event(*a, **k))

    for e in desk["event"]:
        start, end = dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])
        if not say.expand(
            [e], today, today + dt.timedelta(days=400 if e.get("every") else 4000)
        ) or (not e.get("every") and end < now):
            continue
        more = {k: e.get(k, "") for k in ("notes", "place", "every", "until")}
        if e.get("allday"):
            add(
                e["ref"],
                e["title"],
                start.date(),
                end.date() + dt.timedelta(days=1),
                before="-PT15H",
                skip=e.get("skip") or (),
                **more,
            )
        else:
            add(
                e["ref"],
                e["title"],
                start,
                end if end > start else None,
                skip=e.get("skip") or (),
                **more,
            )
    for t in desk["task"]:
        if t["done"] or not t["due"] or t["due"] < today.isoformat():
            continue
        day, at = (
            dt.date.fromisoformat(t["due"]),
            re.match(r"(?:At )?(\d\d):(\d\d)", t.get("time") or t["notes"] or ""),
        )
        if at:
            add(
                t["ref"],
                t["title"],
                dt.datetime.combine(day, dt.time(int(at[1]), int(at[2]))),
                before="PT0S",
                every=t.get("every", ""),
            )
        else:
            add(
                t["ref"], t["title"], day, before="PT9H", notes=t["notes"], every=t.get("every", "")
            )
    for b in desk["bill"]:
        if not b["paid"] and b["due"] and b["due"] >= today.isoformat():
            add(
                b["ref"],
                f"Pay {b['title']}, {b['currency']}{b['amount']:.2f}",
                dt.date.fromisoformat(b["due"]),
                before="-PT15H",
                every=b["every"],
            )
    for p in desk["person"]:
        m = re.fullmatch(r"(?:\d{4}-)?(\d\d)-(\d\d)", p["birthday"] or "")
        if m:
            month, day, year = int(m[1]), int(m[2]), today.year
            if (month, day) == (2, 29):
                day = 28
            if dt.date(year, month, day) < today:
                year += 1
            add(
                p["ref"],
                f"{p['name']}'s birthday",
                dt.date(year, month, day),
                before="-P6DT15H",
                yearly=True,
            )
    return "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Marley//EN",
            "CALSCALE:GREGORIAN",
            "X-WR-CALNAME:Marley",
            *rows,
            "END:VCALENDAR",
            "",
        ]
    ), n
