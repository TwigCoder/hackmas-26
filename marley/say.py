from __future__ import annotations

import calendar
import datetime as dt
import re
from zoneinfo import ZoneInfo

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


today = dt.date.today


def day(iso: str | dt.date, us: bool = False, year: bool | None = None) -> str:
    d = iso if isinstance(iso, dt.date) else dt.date.fromisoformat(iso[:10])
    if year is None:
        year = abs((d - today()).days) > 330
    y = f", {d.year}" if us else f" {d.year}"
    return (f"{d:%A}, {d:%B} {d.day}" if us else f"{d:%A} {d.day} {d:%B}") + (y if year else "")


def clock(hhmm: str) -> str:
    h, m = int(hhmm[:2]), hhmm[3:5]
    return (
        "noon"
        if (h, m) == (12, "00")
        else f"{h % 12 or 12}{'' if m == '00' else ':' + m}{'am' if h < 12 else 'pm'}"
    )


EVERY = re.compile(
    r"\b(?:(?P<adv>daily|weekly|fortnightly|biweekly|monthly|yearly|annually)|every\s+(?:(?P<other>other|second)\s+|(?P<n>\d{1,2})\s+)?(?P<unit>weekday|day|night|morning|evening|week|fortnight|month|year|"
    + "|".join(DAYS)
    + r")s?)\b",
    re.I,
)
ADV = {
    "daily": "day",
    "weekly": "week",
    "fortnightly": "2 weeks",
    "biweekly": "2 weeks",
    "monthly": "month",
    "yearly": "year",
    "annually": "year",
}
NTH = {"first": 1, "second": 2, "third": 3, "fourth": 4, "last": -1}
WHICH = re.compile(
    r"\b(?:every\s+)?(first|1st|second|2nd|third|3rd|fourth|4th|last)\s+("
    + "|".join(DAYS)
    + r")s?\s+(?:of|in)\s+(?:every|each|the)\s+month\b|\bevery\s+(first|1st|third|3rd|fourth|4th|last)\s+("
    + "|".join(DAYS)
    + r")\b",
    re.I,
)
ALLOWED = re.compile(
    r"(?:(?:first|second|third|fourth|last) (?:"
    + "|".join(DAYS)
    + r")|weekday|day|week|month|quarter|year|(?:[2-9]|[1-9]\d) (?:days|weeks|months))?"
)


def repeats(text: str, today: dt.date) -> tuple[str, str, dt.date | None, str] | None:
    if m := WHICH.search(text):
        n, d = (m[1] or m[3]).lower(), (m[2] or m[4]).lower()
        every = (
            f"{ {'1st': 'first', '2nd': 'second', '3rd': 'third', '4th': 'fourth'}.get(n, n) } {d}"
        )
        return (
            " ".join((text[: m.start()] + " " + text[m.end() :]).split()),
            every,
            following(today - dt.timedelta(days=1), every),
            "",
        )
    m = EVERY.search(text)
    if not m:
        return None
    left, first, hint = " ".join((text[: m.start()] + " " + text[m.end() :]).split()), None, ""
    if m["adv"]:
        return left, ADV[m["adv"].lower()], None, ""
    unit, n = m["unit"].lower(), 2 if m["other"] else int(m["n"] or 1)
    if unit in DAYS:
        first = today + dt.timedelta(days=(DAYS.index(unit) - today.weekday()) % 7)
        unit = "week"
    elif unit in ("night", "morning", "evening"):
        hint, unit = {"night": "21:00", "morning": "08:00", "evening": "18:00"}[unit], "day"
    elif unit == "fortnight":
        n, unit = 2 * n, "week"
    elif unit == "weekday":
        n = 1
    return left, unit if n == 1 else f"{n} {unit}s", first, hint


def following(d: dt.date, every: str, of: int | None = None) -> dt.date:
    if every == "weekday":
        d += dt.timedelta(days=1)
        while d.weekday() > 4:
            d += dt.timedelta(days=1)
        return d
    if every.split()[0] in NTH:
        n, w, first = NTH[every.split()[0]], DAYS.index(every.split()[1]), d.replace(day=1)
        while True:
            end = calendar.monthrange(first.year, first.month)[1]
            days = [x for x in range(1, end + 1) if first.replace(day=x).weekday() == w]
            if (hit := first.replace(day=days[n - 1] if n > 0 else days[-1])) > d:
                return hit
            first = first.replace(day=end) + dt.timedelta(days=1)
    n, unit = (int(every.split()[0]), every.split()[1].rstrip("s")) if " " in every else (1, every)
    if unit in ("day", "week"):
        return d + dt.timedelta(days=n * (7 if unit == "week" else 1))
    months = d.year * 12 + d.month - 1 + n * {"month": 1, "quarter": 3, "year": 12}[unit]
    y, mo = divmod(months, 12)
    return dt.date(y, mo + 1, min(of or d.day, calendar.monthrange(y, mo + 1)[1]))


def next_due(due: str, every: str, today: dt.date) -> str:
    d = first = dt.date.fromisoformat(due) if due else today
    while True:
        d = following(d, every, first.day)
        if d > today:
            return d.isoformat()


def how_often(every: str) -> str:
    if every.split(" ")[0] in NTH:
        return f"every {every.split()[0]} {every.split()[1].title()} of the month"
    return f"every {every}" if every else ""


def opening(
    events: list[dict], day: dt.date, minutes: int, now: dt.datetime, said: str = ""
) -> str:
    def at(h, m=0):
        return h * 60 + m

    spans = {
        "morning": (at(8), at(12)),
        "afternoon": (at(12), at(17, 30)),
        "evening": (at(17), at(22)),
        "night": (at(18), at(22, 30)),
    }
    want = next((v for k, v in spans.items() if re.search(rf"\b{k}s?\b", said, re.I)), None)
    parts = (
        [want]
        if want
        else [(at(10), at(21)), (at(8), at(10))]
        if day.weekday() > 4
        else [(at(17), at(22)), (at(9), at(17))]
    )
    busy = []
    for e in events:
        if e.get("allday") or day not in days_of(e, day - dt.timedelta(days=1), day):
            continue
        a, z = (at(int(e[k][11:13]), int(e[k][14:16])) for k in ("start", "end"))
        busy.append((a, z if z > a else at(24)))
    for a, z in parts:
        for t in range(a, z - minutes + 1, 30):
            if day == now.date() and t <= at(now.hour, now.minute):
                continue
            if all(t + minutes <= b or t >= e for b, e in busy):
                return f"{t // 60:02d}:{t % 60:02d}"
    return ""


def days_of(e: dict, a: dt.date, b: dt.date) -> list[dt.date]:
    first, last = dt.date.fromisoformat(e["start"][:10]), dt.date.fromisoformat(e["end"][:10])
    span, every = last - first, e.get("every", "")
    if not every:
        return [first] if first <= b and last >= a else []
    end, skip, out, d = (
        min(b, dt.date.fromisoformat(e["until"])) if e.get("until") else b,
        set(e.get("skip") or []),
        [],
        first,
    )
    n, unit = (
        (int(every.split()[0]), every.split()[1].rstrip("s")) if every[:1].isdigit() else (1, every)
    )
    if unit in ("day", "week") and a - span > first:
        step = n * (7 if unit == "week" else 1)
        d = first + dt.timedelta(days=(a - span - first).days // step * step)
    for _ in range(5000):
        if d > end:
            break
        if d + span >= a and d.isoformat() not in skip:
            out.append(d)
        d = following(d, every, first.day)
    return out


def expand(events: list[dict], a: dt.date, b: dt.date) -> list[dict]:
    out = []
    for e in events:
        first = dt.date.fromisoformat(e["start"][:10])
        for d in days_of(e, a, b):
            by = d - first
            out.append(
                {
                    **e,
                    "start": d.isoformat() + e["start"][10:],
                    "end": (dt.date.fromisoformat(e["end"][:10]) + by).isoformat() + e["end"][10:],
                }
            )
    return sorted(out, key=lambda e: e["start"])


def times(e: dict) -> str:
    return "" if e.get("allday") else f"{clock(e['start'][11:])} to {clock(e['end'][11:])}"


ZONES = {
    **dict.fromkeys(("PT", "PST", "PDT", "PACIFIC"), "America/Los_Angeles"),
    **dict.fromkeys(("MT", "MST", "MDT", "MOUNTAIN"), "America/Denver"),
    **dict.fromkeys(("CT", "CST", "CDT", "CENTRAL"), "America/Chicago"),
    **dict.fromkeys(("ET", "EST", "EDT", "EASTERN"), "America/New_York"),
    **dict.fromkeys(("GMT", "UTC"), "UTC"),
    "BST": "Europe/London",
    **dict.fromkeys(("CET", "CEST"), "Europe/Paris"),
    "IST": "Asia/Kolkata",
    "JST": "Asia/Tokyo",
    "SGT": "Asia/Singapore",
    **dict.fromkeys(("AEST", "AEDT"), "Australia/Sydney"),
}
ZONED = re.compile(
    r"\s*\(?\b(PT|P[SD]T|MT|M[SD]T|CT|C[SD]T|ET|E[SD]T|GMT|UTC|BST|CES?T|IST|JST|SGT|AE[SD]T|(?:pacific|mountain|central|eastern)(?=\s+(?:standard |daylight )?time))\b"
)
TIMED = re.compile(r"\b(\d{1,2})(?:[:.](\d\d))?\s*([ap])?\.?m?\.?(?=\W|$)", re.I)


def zone_of(text: str, at: str) -> str:
    for z in re.finditer(
        ZONED.pattern,
        text,
        re.I
        if re.search(r"(?i)\b(pacific|mountain|central|eastern)\s+(standard |daylight )?time", text)
        else 0,
    ):
        before = text[max(0, z.start() - 26) : z.start()]
        near = list(TIMED.finditer(before))[-2:]
        if not near or near[-1].end() < len(before.rstrip()) or re.search(r"(?i)[ap]m\.$", before):
            continue
        half = next((t[3] for t in reversed(near) if t[3]), "")
        for t in near:
            h, half_ = int(t[1]), (t[3] or half).lower()
            if h > 23:
                continue
            if (h % 12 + 12 if half_ == "p" else h % 12 if half_ == "a" else h) == int(at[:2]) and (
                t[2] or "00"
            ) == at[3:]:
                return ZONES[z[1].upper()]
    return ""


def moved(day: str, at: str, zone: str, home) -> tuple[str, str]:
    t = dt.datetime.fromisoformat(f"{day}T{at}").replace(tzinfo=ZoneInfo(zone)).astimezone(home)
    return f"{t:%Y-%m-%d}", f"{t:%H:%M}"


def later(at: str) -> str:
    return f"{int(at[:2]) + 1:02d}:{at[3:]}" if at < "23:00" else "23:59"


SYMBOL = re.compile(r"([£$€])|(?<=\d)\s?(euros?|eur|pounds|gbp|dollars?|usd)\b", re.I)
WORDS = {"euro": "€", "eur": "€", "poun": "£", "gbp": "£", "doll": "$", "usd": "$"}


def symbol_in(text: str, near: str = "") -> str:
    for part in (near, text):
        if m := SYMBOL.search(part):
            return m[1] or WORDS[m[2][:4].lower()]
    return ""


def costs(title: str, currency: str, amount: float) -> str:
    title = re.sub(r"(?i)\s+(?:costs?|price)$", "", title) or title
    return f"{title} costs {currency}{amount:,.2f}"


def split(said: str) -> str:
    m = re.search(
        r"(?i)^(?:please\s+)?(?:split|divide|share)\b[^£$€]*([£$€])\s?([\d,]+(?:\.\d\d)?)\b(.*)$",
        said.strip(" ?.!"),
    )
    n = m and (
        re.search(
            r"(?i)\b(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)\s*[- ]?(?:ways?|people|persons|friends|of us)\b",
            m[3],
        )
        or re.search(
            r"(?i)\b(?:by|between|among|into)\s+(\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)$",
            m[3],
        )
    )
    if not n:
        return ""
    n = (
        int(n[1])
        if n[1].isdigit()
        else "two three four five six seven eight nine ten".split().index(n[1].lower()) + 2
    )
    total = round(float(m[2].replace(",", "")) * 100)
    if n < 2:
        return ""
    each, over = divmod(total, n)

    def f(c):
        return f"{m[1]}{c / 100:,.2f}"

    return (
        f"{f(each)} each."
        if not over
        else f"{f(each)} each, and {over} {'person pays' if over == 1 else 'people pay'} a {'penny' if m[1] == '£' else 'cent'} more."
    )


def told(changes: list[dict], us: bool) -> str:
    out, got = (
        [],
        [
            c["fields"]["title"].lower()
            for c in changes
            if c["op"] == "create" and c["kind"] == "item"
        ],
    )
    for c in changes:
        f, b, x = c["fields"], c.get("before") or {}, c.get("after") or {}
        name = b.get("title") or b.get("name") or f.get("title") or f.get("name") or ""

        def when(e):
            return f"{day(e['start'][:10], us)}{'' if e.get('allday') else ' at ' + clock(e['start'][11:])}{' to ' + day(e['end'][:10], us) if e['end'][:10] > e['start'][:10] else ''}{', until ' + day(e['until'], us) if e.get('until') else ''}"

        if c["op"] == "create" and c["kind"] == "item":
            continue
        if c["op"] == "create" and c["kind"] == "event":
            out.append(
                f"{name}, {how_often(f['every']) + ' from ' if f.get('every') else ''}{when(f)}"
            )
        elif c["op"] == "create" and c["kind"] == "person":
            out.append(
                f"{name}'s birthday, {day('2028-' + f['birthday'][-5:], us, False).split(' ', 1)[1]}"
            )
        elif c["op"] == "create":
            out.append(
                name
                + (f", {how_often(f['every'])}" if f.get("every") else "")
                + (f", {day(f['due'], us)}" if f.get("due") else "")
                + (f" at {clock(f['time'])}" if f.get("time") else "")
            )
        elif "skip" in f:
            own = re.match(r"[A-Z]\w*['’]s ", name)
            what = name if own else name[:1].lower() + name[1:]
            out.append(f"No {what} on {day(f['skip'][-1], us)}")
        elif "start" in f:
            out.append(f"{name} is now {when(x)}")
        elif any(f.get(k) for k in ("done", "got", "paid")):
            out.append(
                f"{name} is {'paid' if f.get('paid') else 'done' if f.get('done') else 'off the list'}"
            )
        elif "amount" in f:
            out.append(
                f"{name} is now {x.get('currency') or b.get('currency') or ''}{f['amount']:,.2f}".removesuffix(
                    ".00"
                )
            )
        elif f.get("due"):
            out.append(
                f"{name} is now due {day(f['due'], us)}"
                + (f" at {clock(f['time'])}" if f.get("time") else "")
            )
        elif f.get("title") or f.get("name"):
            out.append(f"{name} is now called {f.get('title') or f.get('name')}")
        else:
            out.append(f"Changed {name}")
    if got:
        out.append(
            f"{', '.join(got[:-1]) + ' and ' + got[-1] if len(got) > 1 else got[0]} on the shopping list"
        )
    said = ". ".join(o[:1].upper() + o[1:] for o in out)
    return said + "." if said else ""


def tip(said: str, us: bool) -> str:
    m = re.search(
        r"(?i)^(?:what(?:['’]?s| is| would)?|how much is|calculate|work out)?\s*(?:be )?(?:a |an )?(\d{1,2})\s?(?:%|percent)( tip)?\s+(?:on|of|for)\s+(?:a |an )?([£$€])?\s?([\d,]+(?:\.\d\d?)?)\b[^\d]*$",
        said.strip(" ?.!"),
    )
    if not m:
        return ""
    s, total = m[3] or ("$" if us else "£"), float(m[4].replace(",", ""))
    part = round(total * int(m[1]) / 100 + 1e-9, 2)
    return f"{s}{part:,.2f}" + (f", so {s}{total + part:,.2f} with the tip." if m[2] else ".")
