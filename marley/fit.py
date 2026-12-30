from __future__ import annotations

import datetime as dt
import re

from . import ahead, say
from .world import Refused

DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
D = r"(mon|tues?|wed(?:nes)?|thur?s?|fri|sat(?:ur)?|sun)(?:day)?"
DRY = re.compile(
    r"(?i)\b(?:won['’]?t|will not|not|isn['’]?t|doesn['’]?t|no|without|never)\b(?: \w+){0,3} (?:rain|wet)\w*|\b(?:dry|sunny|rainless)\b|\b(?:nice|good|decent|best|clear) (?:weather|skies|sky)\b|\bweather(?:['’]?s| is)? (?:nice|good|best|ok|clear|dry)|\bdepending on the weather\b"
)
TIMED = re.compile(r"(?i)\b\d{1,2}(?::\d\d)?\s*(?:am|pm)\b|\bat (?:\d|noon)|\bnoon\b")
SKY = re.compile(
    r"(?i)\b(?:sunny|sunshine|rain\w*|dry (?:day|afternoon|morning|weather)|forecast|weather|snow\w*)\b"
)


def _day(x: str) -> int:
    return next(n for n, d in enumerate(DAYS) if d.startswith(x.lower()[:3]))


def span(text: str, today: dt.date) -> tuple[dt.date, dt.date]:
    low = text.lower()
    mon = today + dt.timedelta(days=7 - today.weekday())
    sat = today + dt.timedelta(days=(5 - today.weekday()) % 7)
    if "next weekend" in low:
        sat += dt.timedelta(days=7 if today.weekday() < 5 else 0)
    a, b = (
        (sat, sat + dt.timedelta(days=1))
        if "weekend" in low
        else (mon, mon + dt.timedelta(days=6))
        if "next week" in low
        else (today, today + dt.timedelta(days=6 - today.weekday()))
        if "this week" in low and today.weekday() < 6
        else (today, today + dt.timedelta(days=9))
    )
    if x := re.search(rf"\b(?:after|from|starting|past|since) (?:next |this |on )?{D}\b", low):
        first = a + dt.timedelta(days=(_day(x[1]) - a.weekday()) % 7)
        a = first + dt.timedelta(days=x[0].startswith(("after", "past")))
    elif re.search(r"\bafter tomorrow\b", low):
        a = today + dt.timedelta(days=2)
    elif x := re.search(rf"(?<!before )(?<!by )\b(?:on |this |next )?{D}\b", low):
        if not re.search(rf"\b(?:before|by|until) (?:next |this )?{D}\b", low):
            a = b = a + dt.timedelta(days=(_day(x[1]) - a.weekday()) % 7)
    if x := re.search(rf"\b(before|by|until) (?:next |this )?{D}\b", low):
        b = a + dt.timedelta(days=((_day(x[2]) - a.weekday()) % 7 or 7) - (x[1] == "before"))
    return a, max(a, b)


def _hm(t: str, minutes: int) -> str:
    return f"{dt.datetime.fromisoformat(f'2000-01-01T{t}') + dt.timedelta(minutes=minutes):%H:%M}"


def wants(asked: str) -> bool:
    return bool(DRY.search(asked) or ahead.OUT.search(asked))


def sky(m) -> list[dict]:
    try:
        h = ahead.hours(m)
    except (OSError, ValueError, KeyError):
        return []
    return ahead.days(m, h, 14) if h else []


def described(d: dict) -> str:
    return f"{d['odds']}% chance of rain, {d['lo']} to {d['hi']}"


def pick(m, asked: str, events: list[dict], minutes: int = 150) -> dict | None:
    """Pick the best day that fits a request."""
    if not DRY.search(asked):
        return None
    if not m.made_up and not m.journal.get("town"):
        return {
            "day": "",
            "at": "",
            "said": [
                "I don’t know your town, so I couldn’t check the forecast. Add it in Settings."
            ],
        }
    days = {d["day"]: d for d in sky(m)}
    if not days:
        return {
            "day": "",
            "at": "",
            "said": ["I couldn’t get the forecast just now, so check it before you go."],
        }
    now = m.clock()
    a, b = span(asked, now.date())
    us = m.us

    def name(d):
        return say.day(d, us)

    def wet(d):
        return d["kind"] in ("rain", "storm", "ice", "snow") or d["odds"] >= 40

    inside = [d for n in range((b - a).days + 1) if (d := days.get(str(a + dt.timedelta(days=n))))]
    if not inside:
        return {
            "day": "",
            "at": "",
            "said": [
                f"{name(a)} is too far ahead for a forecast, so I couldn’t check for rain yet."
            ],
        }
    part = next((p for p in ("morning", "afternoon", "evening") if p in asked.lower()), "")

    def slot(d):
        return next(
            (
                t
                for p in ([part] if part else ["afternoon", "morning"])
                if (t := say.opening(events, dt.date.fromisoformat(d["day"]), minutes, now, p))
            ),
            "",
        )

    skipped, said = [], []
    dry = [
        d for d in inside if not wet(d) and (d["kind"] == "clear" or "sunny" not in asked.lower())
    ]
    best = next((d for d in dry if slot(d)), None)
    for d in inside:
        if d is best:
            break
        why = (
            f"{d['odds']}% chance of {'snow' if d['kind'] == 'snow' else 'rain'}"
            if wet(d)
            else "not sunny"
            if d not in dry
            else "dry, but you have no room"
        )
        skipped.append(f"{name(dt.date.fromisoformat(d['day']))}: {why}")
    where = (m.journal.get("town") or {}).get("name") or "your town"
    if not best:
        best = min(
            (d for d in inside if slot(d)), key=lambda d: (d["odds"], d["day"]), default=None
        )
        if not best:
            return {
                "day": "",
                "at": "",
                "said": [f"There’s no free {part or 'daytime'} between {name(a)} and {name(b)}."],
            }
        said.append(
            f"No day is likely to stay dry. {name(dt.date.fromisoformat(best['day']))} has the best chance: {described(best)}."
        )
        skipped = [s for s in skipped if not s.startswith(name(dt.date.fromisoformat(best["day"])))]
    else:
        said.append(
            f"Forecast for {where}: {name(dt.date.fromisoformat(best['day']))} is the first dry day{' you’re free' if best is not dry[0] else ''}, {described(best)}."
        )
    if skipped:
        said.append("I skipped " + "; ".join(skipped[:4]) + ".")
    at = slot(best)
    h = ahead.hours(m)
    tags, text = ahead.sum_up(
        m, h, ahead.between(h, f"{best['day']} {at}", f"{best['day']} {_hm(at, minutes)}")
    )

    def high(d):
        return max(
            (
                h["temperature_2m"][n]
                for n, t in enumerate(h["time"])
                if t.startswith(d["day"]) and h["temperature_2m"][n] is not None
            ),
            default=0,
        )

    warmer = (
        max(
            (d for d in dry if d is not best and slot(d) and high(d) >= high(best) + 4),
            key=high,
            default=None,
        )
        if high(best) < 13
        else None
    )
    if high(best) < 13 and not tags & {"cold"}:
        said.append(
            f"It only reaches {best['hi']} that day, so dress warmly."
            + (
                f" {name(dt.date.fromisoformat(warmer['day']))} is dry too and gets to {warmer['hi']}. Say “move it to {dt.date.fromisoformat(warmer['day']):%A}” if you’d rather."
                if warmer
                else ""
            )
        )
    if tags & {"cold", "hot", "wind"}:
        said.append(
            f"At {say.clock(at)} it {'has ' if text.startswith('wind') else ''}{text}. {'Dress warmly' if 'cold' in tags else 'Bring water and shade' if 'hot' in tags else 'Hold on to your hat'}, or tell me to look for another day."
        )
    return {"day": best["day"], "at": at, "minutes": minutes, "said": said}


def on(events: list[dict], day: str, at: str, end: str, but: str = "") -> list[dict]:
    d = dt.date.fromisoformat(day)
    a, z = f"{day} {at}", f"{day} {end}" if end > at else f"{day} 24:00"
    return [
        e
        for e in say.expand([e for e in events if e.get("ref") != but], d - dt.timedelta(days=1), d)
        if not e.get("allday") and e["start"] < z and a < e["end"]
    ]


def free(
    events: list[dict], day: str, at: str, minutes: int, now: dt.datetime, but: str = ""
) -> str:
    events = [e for e in events if e.get("ref") != but]
    want = int(at[:2]) * 60 + int(at[3:])
    out = []
    for t in range(7 * 60, 22 * 60 - minutes + 1, 30):
        hm = f"{t // 60:02d}:{t % 60:02d}"
        if (day != str(now.date()) or hm > f"{now:%H:%M}") and not on(
            events, day, hm, _hm(hm, minutes)
        ):
            out.append((abs(t - want), hm))
    return min(out, default=(0, ""))[1]


def clash(m, start: str, end: str, ref: str = "") -> dict:
    a, b = (dt.datetime.fromisoformat(x.replace("T", " ")[:16]) for x in (start, end or start))
    mins = int((b - a).total_seconds() // 60)
    if mins <= 0:
        mins = 60
    if mins > 900:
        return {"with": [], "free": ""}
    ev = m.apps["desk"].list("event")
    day, at = str(a.date()), f"{a:%H:%M}"
    hits = on(ev, day, at, _hm(at, mins), ref)
    return {
        "with": [{"title": e["title"], "start": e["start"], "end": e["end"]} for e in hits],
        "free": free(ev, day, at, mins, m.clock(), ref) if hits else "",
    }


def trip(m, asked: str) -> tuple[str, list[dict]]:
    x = re.search(
        r"(?i)\b(?:trip|going|travel(?:l?ing)?|fly(?:ing)?|driv(?:e|ing)|visit(?:ing)?|weekend|pack(?:ing)?)\b(?: \w+){0,2}? (?:to|in|for|visiting)\s+([a-z][a-z.'-]+(?: (?!on\b|for\b|this\b|next\b|from\b|in\b|with\b|and\b|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mon|tue|wed|thu|fri|sat|sun)[a-z][a-z.'-]+)?)",
        asked,
    )
    if (
        not x
        or m.made_up
        or x[1].lower().split()[0]
        in ("the", "a", "my", "our", "this", "next", "work", "school", "class", "campus")
    ):
        return "", []
    try:
        p = next((p for p in ahead.places(x[1]) if p["size"] > 40000), None)
        return (p["name"], ahead.days(m, ahead.hours_at(p["lat"], p["lon"]), 14)) if p else ("", [])
    except (Refused, OSError, ValueError, KeyError):
        return "", []
