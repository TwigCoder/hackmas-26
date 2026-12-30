from __future__ import annotations

import csv
import datetime as dt
import html
import io
import re
from collections import defaultdict

from . import say
from .money import MOVED, group_of, key_of
from .say import days_of, following
from .world import Refused, Rehearsal

MONTHS = {
    m: i
    for i, names in enumerate(
        (
            "january jan",
            "february feb",
            "march mar",
            "april apr",
            "may",
            "june jun",
            "july jul",
            "august aug",
            "september sep sept",
            "october oct",
            "november nov",
            "december dec",
        ),
        1,
    )
    for m in names.split()
}
MON = "|".join(sorted(MONTHS, key=len, reverse=True))
DATES = re.compile(
    rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MON})\.?(?:,?\s+(\d{{4}}))?|({MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?"
    r"|(\d{4})-(\d\d)-(\d\d)|(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d\d))\b",
    re.I,
)
CLOCK = re.compile(
    r"\b(\d{1,2})(?:[:.](\d\d))?\s*(am|pm)\b|\b([01]?\d|2[0-3])[:.]([0-5]\d)\b(?!\s*(?:am|pm|%|\d))|\b(noon|midday)\b",
    re.I,
)
MONEY = re.compile(r"([£$€])\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d\d)?")
LAST = re.compile(
    r"\b(by|before|due|deadline|no later than|return(?:ed)? .{0,20}by|rsvp|respond|reply|until|closes?|expires?|payable|pay)\b",
    re.I,
)
ASKS = re.compile(
    r"\b(please|need(?:s)? to|must|remember to|don'?t forget|make sure|required to|kindly)\b", re.I
)
LEAVE = re.compile(
    r"(?i)\b(?:no ?(?:body|one)|not|never|cannot|without|avoid|(?:do|ca|wo|must|should|may)n['’]t)\b[^.:\n]{0,40}?\b(?:bring|pack|need|provide)"
)
BRING = re.compile(
    r"\b(?:bring|pack|(?:will|children|you(?:'ll|’ll)?|they|pupils|students) need|provide)\b(?! (?:to|access|entry|someone|somebody|help|time|permission)\b)[^.:\n]*?(?::|\b(?:a|an|the|their|your|some)\b)\s*([^.\n]+)",
    re.I,
)
JUNK = re.compile(
    r"unsubscribe|view (?:this email )?in (?:your )?browser|manage (?:your )?preferences", re.I
)
SELL = re.compile(
    r"\b(\d+% off|sale|offer|deal|discount|shop now|newsletter|don'?t miss|last chance|limited time)\b",
    re.I,
)


def date_of(m: re.Match, now: dt.date, us: bool) -> dt.date | None:
    g = m.groups()
    try:
        if g[0]:
            d, mo, y = int(g[0]), MONTHS[g[1].lower()], g[2]
        elif g[3]:
            d, mo, y = int(g[4]), MONTHS[g[3].lower()], g[5]
        elif g[6]:
            return dt.date(int(g[6]), int(g[7]), int(g[8]))
        else:
            a, b, y = int(g[9]), int(g[10]), g[11]
            d, mo = (b, a) if (us and a <= 12) or b > 12 else (a, b)
        if y:
            return dt.date(int(y) + (2000 if len(y) == 2 else 0), mo, d)
        if (d, mo) == (29, 2):
            return next(
                dt.date(n, 2, 29)
                for n in range(now.year, now.year + 9)
                if (n % 4 == 0 and n % 100 or n % 400 == 0) and dt.date(n, 2, 29) >= now
            )
        day = dt.date(now.year, mo, d)
        return day if day >= now - dt.timedelta(days=60) else dt.date(now.year + 1, mo, d)
    except ValueError:
        return None


def clock_of(m: re.Match) -> str:
    if m.group(6):
        return "12:00"
    if m.group(1):
        h, mi = (
            int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0),
            int(m.group(2) or 0),
        )
        return f"{h:02d}:{mi:02d}" if mi < 60 else ""
    return f"{int(m.group(4)):02d}:{m.group(5)}"


DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
WEEKDAY = r"(?:mon|tue(?:s)?|wed(?:nes)?|thu(?:rs)?|fri|sat(?:ur)?|sun)(?:day)?"
HELLO = re.compile(
    r"^\s*(?:all|team|everyone|folks|class|families|parents|students|friends)\s*[,:!]\s*$|^\s*(dear|hi|hello|hey|good (?:morning|afternoon|evening)|to whom)\b.{0,45}$",
    re.I,
)
SOON = re.compile(
    rf"\b(?:(?:on|by|before|until|this|next|coming)\s+)*?(?:(this|next|coming)\s+)?({'|'.join(DAYS)})\b(?!\s+(?:to|and|or|mornings?|evenings?)\b|s\b)|\b(tomorrow)\b",
    re.I,
)
WITHIN = re.compile(
    r"\bwithin\s+(?:the next\s+)?(\d{1,2}|seven|ten|fourteen|a|one|two)\s+(working\s+)?(day|week)s?\b",
    re.I,
)
COUNT = {"a": 1, "one": 1, "two": 2, "seven": 7, "ten": 10, "fourteen": 14}
ENDS = re.compile(r"\b(ends?|expires?|runs? out|renews?|renewal|lapses?)\b", re.I)
VAGUE = re.compile(
    r"^(a letter|photo|image|img|scan|picture|screenshot|letter|something|document|untitled|pasted|reminder|information|update|notice|important|newsletter|dates?|.{0,25}\b(?:dates|diary|calendar|newsletter|school|primary|infants|juniors?|secondary|academy|nursery|college|surgery|council|hospital|clinic|ltd|limited|plc|inc|llc|centre|center|church|university|practice|trust)$)",
    re.I,
)


def tidy(text: str) -> str:
    text = re.sub(r"(\w)-\n(?=[a-z])", r"\1", text.replace("\r", ""))
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text, flags=re.I)
    text = re.sub(r"\b(\d{1,2})\.(\d\d)\s*(am|pm)\b", r"\1:\2\3", text, flags=re.I)

    def hours(m):
        a, b, half = int(m[1]), int(m[3]), m[5].lower()
        first = half if a <= b or a == 12 else ("am" if half == "pm" else "pm")
        if half == "pm" and a < 12 <= b:
            first = "am"
        return f"{m[1]}{m[2] or ''}{first} to {m[3]}{m[4] or ''}{half}"

    text = re.sub(
        r"\b(\d{1,2})(:\d\d)?\s*(?:-|–|—|to|until|till)\s*(\d{1,2})(:\d\d)?\s*(am|pm)\b",
        hours,
        text,
        flags=re.I,
    )
    return re.sub(
        rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:-|–|—|to|and|&)\s*({WEEKDAY}\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MON})\b",
        r"\1 \4 to \3 \4",
        text,
        flags=re.I,
    )


def sentences(text: str) -> list[str]:
    lines = re.sub(r"[ \t]+", " ", tidy(text)).split("\n")
    hello = next((n for n, row in enumerate(lines[:25]) if HELLO.match(row)), None)
    if hello is not None:
        lines = [row for row in lines[:hello] if DATES.search(row) and CLOCK.search(row)] + lines[
            hello + 1 :
        ]
    flat = ""
    for n, line in enumerate(lines):
        flat += line
        listed = (
            n + 1 < len(lines)
            and DATES.search(line)
            and DATES.search(lines[n + 1])
            and not re.search(r"\b(by|on|to|from|and|before|until|the|is|of)\s*$", line, re.I)
        )
        flat += "\n\n" if listed else "\n"
    parts = re.split(
        r"\n\s*\n|\n(?=\s*[-•*])|\n(?=Please\b)|(?<=[.!?])(?<!\bMs\.)(?<!\bMr\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bMrs\.)(?<!\b[A-Z]\.)\s+(?=[A-Z£$€])",
        flat,
    )
    return [re.sub(r"\s+", " ", p).strip(" -•*") for p in parts if p.strip()]


def soon(m: re.Match, today: dt.date) -> dt.date:
    if m.group(3):
        return today + dt.timedelta(days=1)
    return today + dt.timedelta(days=(DAYS.index(m.group(2).lower()) - today.weekday()) % 7 or 7)


def name_of(s: str, start: int, end: int) -> str:
    if shout := re.match(r"(?:[A-Z][A-Z&'’.-]+\s+){2,}(?=[A-Z][a-z]|[A-Z]\s)", s[:start]):
        s, start, end = s[shout.end() :], start - shout.end(), end - shout.end()
    after = re.match(r"\s*[:–—-]\s*([A-Za-z][^.;]{2,60})", s[end:])
    before = re.sub(
        rf"[\s,(]*\b(?:(?:is|are|will be|be|starts?|starting|held|taking place|takes place|scheduled|booked|due|arranged|confirmed|now)\s+)*(?:(?:back\s+)?(?:on|for|from|at|by|is|between|the|in)\s+)*(?:{WEEKDAY},?\s*)?$",
        "",
        s[:start],
        flags=re.I,
    )
    kept = re.search(
        r"\b(starts?|starting|begins?|ends?|expires?|reopens?|closes?)\b",
        s[len(before) : start],
        re.I,
    )
    before = re.sub(
        r"^(?:and|but|also|so|please note(?: that)?|our|the|your|we(?:'re|’re| are| will| have|'ll|’ll)?(?: be)?|you(?:'re|’re| are| have)?(?: been)?|there(?:'s| is| will be)?|just to let you know)\s+",
        "",
        re.split(r"[;:]\s|,\s(?:and|but|so)\s", before)[-1].strip(),
        flags=re.I,
    )
    said = (
        after.group(1)
        if after
        else (before + (f" {kept.group(1).lower()}" if kept and before else ""))
    )
    if 3 < len(said) <= 60 and len(said.split()) <= 9 and re.search(r"[a-z]{3}", said, re.I):
        return short(said, 60)
    proper = re.findall(
        r"\b(?:[A-Z][\w'’]+)(?:\s+(?:of|the|and|&)?\s*[A-Z][\w'’]+)+", s[end:]
    ) or re.findall(r"\b(?:[A-Z][\w'’]+)(?:\s+[A-Z][\w'’]+)+", s)
    return next(
        (
            x
            for x in proper
            if not DATES.search(x) and not re.match(WEEKDAY + r"\b", x, re.I) and len(x) < 50
        ),
        "",
    )


PAYDAY = re.compile(
    r"\b(?:next|first|your|the|monthly|annual)\s+(?:\w+\s+)?(?:payment|charge|bill|instal?lment|direct debit)\b|\b(?:will be charged|renews?\b)",
    re.I,
)


def often(cash) -> str:
    m = re.match(
        r"\s*(?:/|(?:a|per|each|every)\s+)\s*(week|month|mo|quarter|year|yr)\b|\s*(monthly|weekly|yearly|annually)\b",
        cash.string[cash.end() :],
        re.I,
    )
    return (
        {
            "mo": "month",
            "yr": "year",
            "monthly": "month",
            "weekly": "week",
            "yearly": "year",
            "annually": "year",
        }.get(w := (m[1] or m[2]).lower(), w)
        if m
        else ""
    )


def step(day: dt.date, every: str, of: int) -> dt.date:
    if every == "week":
        return day + dt.timedelta(days=7)
    n = day.year * 12 + day.month - 1 + {"month": 1, "quarter": 3, "year": 12}[every]
    y, m = n // 12, n % 12 + 1
    last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m, min(of, last))


def short(s: str, n: int = 70) -> str:
    s = re.sub(
        r"^(please|kindly|remember to|don'?t forget to|you (?:need to|must|should|will need to))\s+",
        "",
        s.strip(),
        flags=re.I,
    )
    s = re.sub(r"\s+", " ", s).rstrip(".!")
    if len(s) > n:
        s = s[:n].rsplit(" ", 1)[0] + "…"
    return s[:1].upper() + s[1:]


STREET = re.compile(
    r"\b(lane|road|street|avenue|drive|close|way|court|terrace|crescent|square|hill|park|house|floor|suite|unit|box|rd|st|ave|ln|blvd)\b[.,]?(\s|$)|\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b|\b\d{5}(-\d{4})?$|@|www\.|https?:|\+?\d[\d ()-]{7,}|\b(tel|fax|phone|email|ref|reference|account|page|date)\b\s*[:.\d]",
    re.I,
)


def clocks_in(s: str) -> str:
    return next(
        (t for c in CLOCK.finditer(s) if not DATES.search(c.group(0)) and (t := clock_of(c))), ""
    )


def subject_of(text: str, today: dt.date, us: bool) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) == 1:
        return "Something you pasted"
    hello = next((n for n, line in enumerate(lines[:25]) if HELLO.match(line)), None)

    def fits(line):
        return (
            2 < len(line) < 80
            and re.search(r"[A-Za-z]{3}", line)
            and not STREET.search(line)
            and not DATES.search(line)
            and not HELLO.match(line)
        )

    def nice(line):
        return " ".join(w.capitalize() for w in line.split()) if line.isupper() else line

    about = next(
        (
            re.sub(r"^(re|subject|regarding)\s*:\s*", "", line, flags=re.I)
            for line in lines[:25]
            if re.match(r"(re|subject|regarding)\s*:\s*\S", line, re.I)
        ),
        "",
    )
    if (
        not about
        and hello is not None
        and hello + 1 < len(lines)
        and fits(lines[hello + 1])
        and len(lines[hello + 1].split()) <= 8
        and not re.search(r"[.,;!?]$|[:\d]", lines[hello + 1])
        and lines[hello + 1][0].isupper()
        and hello + 2 < len(lines)
        and lines[hello + 2][0].isupper()
    ):
        about = lines[hello + 1]
    if about:
        return nice(about)
    head = next(
        (line for line in (lines[:hello] if hello is not None else lines[:1]) if fits(line)), ""
    )
    if head:
        return nice(head)
    for s in sentences(text):
        for m in DATES.finditer(s):
            if (
                (d := date_of(m, today, us))
                and d >= today
                and (own := name_of(s, m.start(), m.end()))
            ):
                return own
    return "A letter"


def is_junk(sender: str, subject: str, text: str) -> bool:
    return bool(JUNK.search(text)) and bool(SELL.search(subject + " " + text))


FEE = re.compile(
    r"(?i)\b(?:redeliver|re-delivery|on hold|suspend|locked|verify your|update your (?:address|payment|details)|unusual (?:activity|sign)|gift cards?|claim your|you(?:'ve| have) won|final notice|within \d+ hours)\b"
)
ODD = re.compile(
    r"(?i)https?://[^\s/]*(?:\.(?:top|xyz|click|icu|buzz|cyou|shop|live|info|vip|sbs|rest|cfd)\b|-(?:redeliver|verify|secure|login|support|track)[\w-]*\.)|\bbit\.ly/|\btinyurl\."
)


def fishy(text: str) -> str:
    return (
        "The link isn’t the company’s own, and it pushes you to act fast."
        if ODD.search(text) and FEE.search(text)
        else ""
    )


def selling(subject: str, text: str) -> str:
    s = next((s for s in sentences(text) if SELL.search(s) and not JUNK.search(s)), subject)
    s = " ".join(s.split()).rstrip(".!")
    return s if len(s) < 90 else s[:88].rsplit(" ", 1)[0] + "…"


def unjoined(text: str) -> str:
    return re.sub(
        rf"(?i)\b(\d{{1,2}}) (?=(?:{MON})\.? \d{{1,2}}\b(?!:|\s*(?:am|pm)))", r"\1, ", text
    )


def letter(
    world: Rehearsal,
    subject: str,
    text: str,
    now: dt.datetime,
    source: str = "",
    us: bool = False,
    calendar: str = "desk",
    gone: list | None = None,
    home=None,
) -> dict:
    """Extract dates, bills and tasks from a letter with rules."""
    subject = re.sub(r"^\s*(re|fwd?|fw):\s*", "", subject or "", flags=re.I).strip() or "Letter"
    text = unjoined(text)
    seen, found, today = set(), defaultdict(int), now.date()
    known = {(e["title"].lower(), e["start"][:10]) for e in world.list(calendar, "event")}
    for d in world.list("desk", "bill"):
        seen.add(("had", "bill", d["title"], d["due"]))
    for t in world.list("desk", "task"):
        seen.add(("had", "task", t["title"], t["due"]))
    for i in world.list("desk", "item"):
        seen.add(("had", "item", i["title"], i["for"]))

    def add(kind, fields, why, tally):
        mark = (
            "had",
            kind,
            fields["title"],
            fields.get("due", "") if kind != "item" else fields["for"],
        )
        if mark in seen:
            found["already"] += 1
            return
        seen.add(mark)
        world.change("create", f"desk:{kind}", fields, why)
        found[tally] += 1

    lead = re.match(r"\s*" + re.escape(subject) + r"\s*\n", text)
    above = [line.strip().lower() for line in text.split("\n")]
    sender = (
        subject.lower()
        in above[: next((n for n, line in enumerate(above[:25]) if HELLO.match(line)), 0)]
    )
    said, events, place = (
        sentences(text[lead.end() :] if lead and text[lead.end() :].strip() else text),
        [],
        "",
    )
    if spot := re.search(
        r"^\s*(?:location|venue|where|place|address)\s*:\s*(.{3,80})$", text, re.I | re.M
    ):
        place = spot.group(1).strip()
    for at, s in enumerate(said):
        dates, guess = (
            [(m.start(), m.end(), d) for m in DATES.finditer(s) if (d := date_of(m, today, us))],
            "",
        )
        if not dates and (m := WITHIN.search(s)) and (ASKS.search(s) or LAST.search(s)):
            days = (int(m.group(1)) if m.group(1).isdigit() else COUNT[m.group(1).lower()]) * (
                7 if m.group(3).lower() == "week" else 1
            )
            due = today + dt.timedelta(days=days)
            add(
                "task",
                {
                    "title": short(s[: m.start()].strip() or s),
                    "due": due.isoformat(),
                    "notes": f"For: {subject}",
                },
                f"It says: {short(s, 110)}. I counted from today, so check the date on the letter.",
                "deadlines",
            )
            continue
        if (
            not dates
            and (m := SOON.search(s))
            and (CLOCK.search(s) or LAST.search(s[: m.start() + 12]) or m.group(1) or m.group(3))
        ):
            dates, guess = (
                [(m.start(), m.end(), soon(m, today))],
                f" I took “{m.group(0).strip()}” to mean {say.day(soon(m, today), us)}.",
            )
        cash = MONEY.search(s)
        span = (
            len(dates) == 2
            and dates[1][2] > dates[0][2]
            and re.fullmatch(
                rf"[\s,]*(?:to|until|till|through|-|–|—|and)\s+(?:{WEEKDAY},?\s*)?",
                s[dates[0][1] : dates[1][0]],
                re.I,
            )
        )
        for i, (a, z, d) in enumerate(dates[:1] if span else dates):
            left, right = (
                dates[i - 1][1] if i else 0,
                dates[i + 1][0] if i + 1 < len(dates) and not span else len(s),
            )
            cash = MONEY.search(s[left:a]) or MONEY.search(s[z:right])
            last = dates[1][2] if span else d
            if last < today or d > today + dt.timedelta(days=550):
                found["past"] += last < today
                if last < today and gone is not None and len(gone) < 8:
                    gone.append(
                        {
                            "kind": "event" if clocks_in(s) else "task",
                            "app": "desk",
                            "op": "create",
                            "why": f"It says: {short(s, 120)}",
                            "n": 1000 + len(gone),
                            "needs": [],
                            "flags": [],
                            "fields": {
                                "title": name_of(s, a, z) or short(subject),
                                "start": f"{d} {clocks_in(s)}",
                                "end": f"{last} {say.later(clocks_in(s))}",
                            }
                            if clocks_in(s)
                            else {
                                "title": name_of(s, a, z) or short(subject),
                                "due": str(d),
                                "notes": f"For: {subject}",
                            },
                        }
                    )
                continue
            before = s[max(0, a - 45) : z] if guess else s[max(0, a - 45) : a]
            clocks = [c for c in CLOCK.finditer(s) if not DATES.search(c.group(0))]
            late = (
                LAST.search(before)
                or (i == 0 and re.match(r"\s*(is the deadline|at the latest)", s[z:], re.I))
                or (not clocks and not span and ENDS.search(s[max(0, a - 30) : a]))
            )
            near = (
                [
                    x
                    for x in said[max(0, at - 2) : at] + said[at + 1 : at + 2]
                    if len(MONEY.findall(x)) == 1 and not DATES.search(x)
                ]
                if not cash and PAYDAY.search(s)
                else []
            )
            if len(near) == 1:
                cash, late = MONEY.search(near[0]), True
            elif (
                cash
                and PAYDAY.search(s)
                and re.search(
                    r"(?i)\b(?:payment|charge|bill|instal?lment|debit)\s+(?:is|will be|date)?\s*(?:on|:)?\s*$",
                    before,
                )
            ):
                late = True
            if (
                late
                and cash
                and re.search(
                    r"\b(due|pay|payable|bill|invoice|balance|amount|total|cost|charge|renews?)",
                    s,
                    re.I,
                )
                and not re.search(r"\b(ends?|expires?)\s+(?:on\s+)?$", before, re.I)
                and not re.match(r"\s*(please\s+)?(send|bring|return)\b", s, re.I)
            ):
                if ("bill", d) not in seen:
                    seen.add(("bill", d))
                    add(
                        "bill",
                        {
                            "title": READY.sub(
                                lambda m: m.group(1)[:1].upper() + m.group(1)[1:], subject
                            ),
                            "amount": float(cash.group(2).replace(",", "") + (cash.group(3) or "")),
                            "currency": cash.group(1),
                            "due": d.isoformat(),
                            **({"every": e} if (e := often(cash)) else {}),
                        },
                        f"It says: {short(s, 120)}{guess}",
                        "bills",
                    )
            elif late:
                if ("task", d) not in seen:
                    seen.add(("task", d))
                    todo = re.sub(
                        rf"\s*\b(?:(?:is|are)\s+)?(?:(?:midnight|noon|on|by|before|until|no later than|back)\s*)*(?:{WEEKDAY},?\s*)?$",
                        "",
                        re.split(r"[.!?]\s", s[:a])[-1].strip(),
                        flags=re.I,
                    )
                    todo = re.sub(
                        r"^(?:the )?(?:deadline|last day) (?:to|for)\s+", "", todo, flags=re.I
                    )
                    add(
                        "task",
                        {
                            "title": short(
                                subject
                                if re.match(r"(the following|these|it|this)\b", todo, re.I)
                                or len(todo) < 3
                                else todo
                            ),
                            "due": d.isoformat(),
                            "notes": f"For: {subject}",
                        },
                        f"It says: {short(s, 120)}{guess}",
                        "deadlines",
                    )
            elif ("event", d) not in seen and (
                clocks
                or not cash
                or re.search(r"\b(go(?:es)? up|increas|chang|rise|new price)", s, re.I)
            ):
                seen.add(("event", d))
                times = [t for t in (clock_of(c) for c in clocks) if t]
                follow = said[at + 1] if at + 1 < len(said) else ""
                if not times and follow and not DATES.search(follow):
                    times = [clock_of(c) for c in CLOCK.finditer(follow)]
                start = times[0] if times else "00:00"
                end = (
                    times[1]
                    if len(times) > 1 and (times[1] > start or span)
                    else f"{min(int(start[:2]) + 1, 23):02d}:{start[3:]}"
                )
                if not times:
                    end = "23:59"
                elif (
                    home
                    and (
                        zone := say.zone_of(s, start)
                        or (say.zone_of(follow, start) if follow else "")
                    )
                    and not span
                ):
                    (new, start_), end = (
                        say.moved(str(d), start, zone, home),
                        say.moved(str(d), end, zone, home)[1],
                    )
                    guess += (
                        f" That’s {say.clock(start_)} where you are." if start_ != start else ""
                    )
                    d = last = dt.date.fromisoformat(new)
                    start = start_
                    if end < start:
                        end = "23:59"
                events.append(
                    (
                        {
                            "title": subject,
                            "start": f"{d} {start}",
                            "end": f"{last} {end}",
                            **({} if times else {"allday": True}),
                        },
                        name_of(s, a, z),
                        f"It says: {short(s, 120)}{guess}" + "",
                    )
                )
        b = BRING.search(
            re.split(
                r"(?i),?\s*\b(?:but (?:not?|please don|do not|don)|never|because|since|as (?:we|there|the)|rather than|instead of)\b",
                s,
            )[0]
        )
        if b and LEAVE.search(s[: b.end()]):
            b = None
        if b and not re.search(r"\b(back|together|forward)\b", b.group(1)):
            for thing in re.split(r",|\band\b|&", b.group(1)):
                thing = re.sub(
                    r"^(?:(?:a|an|the|some|their|your|wear)\s+)+", "", thing.strip(), flags=re.I
                )
                thing = re.split(
                    r"\b(?:on|for|with them|to school|by|before|every|each|this letter)\b", thing
                )[0].strip()
                if 2 < len(thing) < 40 and ("item", thing.lower()) not in seen:
                    seen.add(("item", thing.lower()))
                    add(
                        "item",
                        {"title": thing[:1].upper() + thing[1:], "for": subject},
                        f"It says: {short(s, 120)}",
                        "things to get",
                    )
        elif (
            ASKS.search(s)
            and not dates
            and not WITHIN.search(s)
            and not re.search(r"\bif you\b|\bif (?:this|that|there)\b", s, re.I)
            and re.search(
                r"\b(sign|call|ring|confirm|complete|fill in|contact|renew|send|return|register|book)\b",
                s,
                re.I,
            )
        ):
            if ("ask", s) not in seen:
                seen.add(("ask", s))
                add(
                    "task",
                    {"title": short(s), "notes": f"For: {subject}"},
                    "It asks you to",
                    "requests",
                )
    several = len(events) > 1
    for fields, own, why in events:
        if own and (several or sender or VAGUE.match(subject)):
            fields["title"] = own
        if place and not several:
            fields["place"] = place
        if (fields["title"].lower(), fields["start"][:10]) in known:
            found["already"] += 1
            continue
        world.change("create", f"{calendar}:event", fields, why)
        found["dates"] += 1
    return dict(found)


READY = re.compile(
    r"^(?:your|my)\s+(?:latest\s+|new\s+)?([a-z].{2,}?\b(?:bill|invoice|statement))\b(?:\s+(?:is|for)\b.*)?$",
    re.I,
)
SMALL = ("no", "a", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def tell(found: dict, subject: str, past: list = ()) -> str:
    one = {
        "dates": "date",
        "bills": "bill",
        "deadlines": "to-do",
        "things to get": "thing to bring",
    }
    many = {**{k: k for k in one}, "deadlines": "to-dos", "things to get": "things to bring"}
    found = {
        **found,
        "deadlines": found.get("deadlines", 0) + found.get("requests", 0),
        "requests": 0,
    }
    parts = [
        f"{SMALL[n] if n < len(SMALL) else n} {many[k] if n != 1 else one[k]}"
        for k in one
        for n in [found.get(k, 0)]
        if n
    ]
    if found.get("already") and not parts:
        return "You already have everything in this."
    if not parts and found.get("past"):
        return (
            "The date in this has passed."
            if found["past"] == 1
            else "The dates in this have passed."
        )
    if not parts:
        return "There’s nothing to add from this. I’ve kept it, so you can ask about it."
    out = f"I found {', '.join(parts[:-1]) + ' and ' if len(parts) > 1 else ''}{parts[-1]}."
    if found.get("past"):
        out += " I left out dates that have passed."
    if found.get("already"):
        out += " You already have the rest."
    return out


EVERY = (("week", 7, 1), ("month", 30.4, 4), ("quarter", 91, 7), ("year", 365, 12))


CODES = {"USD": "$", "CAD": "$", "AUD": "$", "NZD": "$", "GBP": "£", "EUR": "€"}
PAID_CARD = re.compile(
    r"payment.{0,12}thank|thank you|^autopay|directpay|online payment|(?:mobile|online|electronic|web|ach) (?:pymt|payment|pmt)|payment received|^payment\b|ach deposit|direct debit received",
    re.I,
)
EARNED = re.compile(r"payroll|salary|wages|direct dep|gehalt|\bdeposit\b|interest paid", re.I)
MOMENT = re.compile(r"^\s*(\d{4}-\d\d-\d\d|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})\b")
CASH = re.compile(r"^\s*[(+-]?\s*[£$€]?\s*-?[\d.,]*\d[.,]\d\d\)?-?\s*$")


def _amount(c: str) -> float | None:
    c = c.strip()
    neg = "-" in c or c.startswith("(")
    n = re.sub(r"[^\d.,]", "", c)
    n = n.replace(".", "").replace(",", ".") if re.search(r",\d\d$", n) else n.replace(",", "")
    try:
        return -float(n) if neg else float(n)
    except ValueError:
        return None


def _outgoing(rows: list[tuple]) -> list[tuple]:
    ups, downs = [r for r in rows if r[2] > 0], [r for r in rows if r[2] < 0]
    if ups and downs:

        def real(side):
            return sum(not PAID_CARD.search(r[1]) and not EARNED.search(r[1]) for r in side)

        rows = ups if real(ups) > real(downs) else downs
    return sorted((d, w, abs(v)) for d, w, v in rows if v)


def ofx(text: str) -> tuple[list, str]:
    rows = []
    for block in re.findall(
        r"<STMTTRN>(.*?)(?=<STMTTRN>|</STMTTRN>|</BANKTRANLIST>)", text, re.S | re.I
    ):
        f = {
            k.upper(): html.unescape(v.strip()) for k, v in re.findall(r"<(\w+)>([^<\r\n]*)", block)
        }
        v, m = _amount(f.get("TRNAMT", "")), re.match(r"(\d{4})(\d\d)(\d\d)", f.get("DTPOSTED", ""))
        if v and m:
            rows.append(
                (
                    dt.date(*map(int, m.groups())),
                    f.get("NAME") or f.get("MEMO") or f.get("TRNTYPE", "Payment"),
                    v,
                )
            )
    if not rows:
        raise Refused("I couldn't read any payments in that file")
    code = re.search(r"<CURDEF>\s*(\w{3})", text, re.I)
    return sorted((d, w, -v) for d, w, v in rows if v < 0), CODES.get(
        code[1].upper(), ""
    ) if code else ""


def transactions(text: str, us: bool, now: dt.datetime) -> tuple[list, str]:
    """Parse a bank statement into payments."""
    if "<STMTTRN>" in text.upper():
        return ofx(text)
    top, head = None, []
    for mark in ",;\t":
        rows = [
            r for r in csv.reader(io.StringIO(text), delimiter=mark) if any(c.strip() for c in r)
        ]
        top = next(
            (
                i
                for i, r in enumerate(rows[:25])
                if len(r) > 2
                and any(re.search(r"\bdate|datum|buchungstag|fecha", c, re.I) for c in r)
                and not any(CASH.match(c) for c in r)
            ),
            None,
        )
        if top is not None:
            head = [c.strip().lower() for c in rows[top]]
            break
        if (
            rows
            and len(rows[0]) > 2
            and MOMENT.match(rows[0][0])
            and any(CASH.match(c) for c in rows[0])
        ):
            at = next(n for n, c in enumerate(rows[0]) if CASH.match(c))
            words = max(range(len(rows[0])), key=lambda n: sum(ch.isalpha() for ch in rows[0][n]))
            head, top = (
                [
                    "date"
                    if n == 0
                    else "amount"
                    if n == at
                    else "description"
                    if n == words
                    else ""
                    for n in range(len(rows[0]))
                ],
                -1,
            )
            break
    if top is None:
        raise Refused("I need a statement with a row of headings that includes a date")

    def col(*names, no=r"^$"):
        return next(
            (
                i
                for n in names
                for i, h in enumerate(head)
                if re.search(n, h) and not re.search(no, h)
            ),
            None,
        )

    when = col(
        r"^trans(?:action|\.)? date",
        r"^date$",
        r"^(?:posting |posted |post )?date",
        r"date|datum|buchungstag|fecha",
    )
    what = col(
        r"^(?:transaction )?description",
        r"merchant|payee|beg[uü]+e?nstigter",
        r"^name",
        r"descr",
        r"narrative|verwendungszweck|concepto",
        r"memo",
        r"details|reference",
        no=r"amt|amount",
    )
    out = col(r"^debit|debit amount|paid out|money out|withdraw", no=r"card|date")
    amount = col(
        r"^amount",
        r"^gross",
        r"amount|betrag|importe|montant|value",
        no=r"local|summary|date|credit amount|foreign",
    )
    if what is None or (out is None and amount is None):
        raise Refused("I couldn't tell which columns hold the description and the amount")
    coin, state = col(r"^currency|w[aä]+e?hrung"), col(r"^status$")
    found, symbol = [], (re.search(r"[£$€]", text) or [""])[0]
    for r in rows[top + 1 :]:
        if len(r) <= max(when, what, out or 0, amount or 0):
            continue
        if state is not None and re.match(
            r"(?:pending|denied|failed|cancel|reversed)", r[state].strip(), re.I
        ):
            continue
        m = DATES.search(r[when])
        d = m and date_of(m, now.date(), us)
        v = (
            _amount(r[out])
            if out is not None and r[out].strip()
            else _amount(r[amount])
            if amount is not None and out is None
            else None
        )
        if coin is not None and not symbol:
            symbol = CODES.get(r[coin].strip().upper(), "")
        if d and v:
            found.append(
                (
                    d,
                    re.sub(
                        r"^(?:purchase|recurring payment) authorized on \d\d/\d\d ",
                        "",
                        r[what].strip(),
                        flags=re.I,
                    )
                    or "Payment",
                    v if out is None else abs(v),
                )
            )
    if not found:
        raise Refused("I couldn't read any payments in that file")
    return _outgoing(found) if out is None else sorted(found), symbol


def statement(world: Rehearsal, spent: list, symbol: str, now: dt.datetime) -> str:
    groups, have = defaultdict(list), {b["title"].lower() for b in world.list("desk", "bill")}
    for d, w, v in spent:
        if group_of(w) != MOVED:
            groups[key_of(w)].append((d, w, v))
    total, count, rises = 0.0, 0, []
    for name, pays in sorted(groups.items()):
        days = sorted({d for d, *_ in pays})
        if not name or len(days) < 3:
            continue
        gaps = [(b - a).days for a, b in zip(days, days[1:], strict=False)]
        for every, length, slack in EVERY:
            if all(abs(g - length) <= slack for g in gaps):
                values = [v for *_, v in pays]
                changes = sum(abs(a - b) > 0.005 for a, b in zip(values, values[1:], strict=False))
                steady = re.search(
                    r"gas|electric|energy|power|water|phone|mobile|broadband|council|insurance",
                    name,
                ) and group_of(pays[0][1]) not in (
                    "Groceries",
                    "Eating out",
                    "Getting around",
                    "Shopping",
                )
                if max(values) > 1.6 * min(values) or (changes > len(values) / 3 and not steady):
                    break
                last, first = values[-1], values[0]
                due = days[-1]
                while due <= now.date():
                    due = step(due, every, days[-1].day)
                title = " ".join(x.capitalize() for x in name.split())
                if title.lower() in have:
                    break
                rise = last > first * 1.02 and changes <= 2
                if rise:
                    rises.append(f"{title} went from {symbol}{first:.2f} to {symbol}{last:.2f}")
                world.change(
                    "create",
                    "desk:bill",
                    {
                        "title": title,
                        "amount": last,
                        "currency": symbol,
                        "due": due.isoformat(),
                        "every": every,
                    },
                    f"Paid {len(pays)} times, every {every}."
                    + (f" It went up from {symbol}{first:.2f}." if rise else ""),
                )
                total += last * 365 / length / 12
                count += 1
                break
    if not count:
        return f"I added {len(spent)} payment{'s' * (len(spent) != 1)} to Money. None of them is a new regular payment."
    return (
        f"I added {len(spent)} payment{'s' * (len(spent) != 1)} to Money, and found {count} regular {'payment' if count == 1 else 'payments'}, about {symbol}{total:,.0f} a month in all."
        + (f" {'. '.join(rises[:3])}." if rises else "")
    )


def rule(text: str, start: dt.datetime) -> dict:
    r = dict(x.split("=", 1) for x in text.strip().upper().split(";") if "=" in x)
    unit, n, days = (
        {"DAILY": "day", "WEEKLY": "week", "MONTHLY": "month", "YEARLY": "year"}.get(
            r.get("FREQ", "")
        ),
        r.get("INTERVAL", "1"),
        r.get("BYDAY", "").split(","),
    )
    if not unit or not n.isdigit():
        return {}
    every = (
        "weekday"
        if unit == "week" and set(days) >= {"MO", "TU", "WE", "TH", "FR"} and len(days) == 5
        else unit
        if n == "1"
        else "quarter"
        if (unit, n) == ("month", "3")
        else f"{min(int(n), 99)} {unit}s"
    )
    if every.endswith(" years"):
        every = "year"
    if (
        unit == "month"
        and n == "1"
        and (x := re.fullmatch(r"(-?\d)?(MO|TU|WE|TH|FR|SA|SU)", r.get("BYDAY", "")))
        and (x[1] or r.get("BYSETPOS"))
    ):
        nth = (
            {v: k for k, v in say.NTH.items()}.get(int(x[1] or r["BYSETPOS"]))
            if re.fullmatch(r"-?\d", x[1] or r["BYSETPOS"])
            else None
        )
        if nth:
            every = f"{nth} " + next(d for d in say.DAYS if d[:2].upper() == x[2])
    out = {"every": every}
    if m := re.match(r"(\d{4})(\d\d)(\d\d)", r.get("UNTIL", "")):
        out["until"] = "-".join(m.groups())
    elif r.get("COUNT", "").isdigit() and int(r["COUNT"]) < 1000:
        d = start.date()
        for _ in range(int(r["COUNT"]) - 1):
            d = following(d, every, start.day)
        out["until"] = d.isoformat()
    return out


def calendar_file(world: Rehearsal, text: str, now: dt.datetime, target: str, zone) -> str:
    """Import events from an iCalendar file."""
    text = re.sub(r"\r?\n[ \t]", "", text)
    have = {(e["title"].lower(), e["start"]) for e in world.list(target, "event")}
    added = old = 0
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        got = {}
        for line in block.splitlines():
            if ":" in line:
                left, value = line.split(":", 1)
                got.setdefault(left.split(";")[0].upper(), (left, value))

        def stamp(name):
            if name not in got:
                return None, False
            left, v = got[name]
            m = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?", v.strip())
            if not m:
                return None, False
            if not m.group(4):
                return dt.datetime(*map(int, m.groups()[:3]), 9), True
            t = dt.datetime(*map(int, m.groups()[:6]))
            if m.group(7) and zone:
                t = t.replace(tzinfo=dt.timezone.utc).astimezone(zone).replace(tzinfo=None)
            return t, False

        start, whole = stamp("DTSTART")
        if not start:
            continue
        close = stamp("DTEND")[0]
        if whole:
            start, end = (
                start.replace(hour=0),
                ((close - dt.timedelta(days=1)) if close and close > start else start).replace(
                    hour=23, minute=59
                ),
            )
        else:
            end = close or start + dt.timedelta(hours=1)

        def clean(n):
            return re.sub(
                r"\\([,;nN\\])",
                lambda m: " " if m.group(1) in "nN" else m.group(1),
                got.get(n, ("", ""))[1],
            ).strip()

        title, fields = clean("SUMMARY") or "Untitled", {}
        if "RRULE" in got:
            fields = rule(got["RRULE"][1], start)
        if fields and (gone := re.findall(r"^EXDATE[^:]*:(.+)$", block, re.M)):
            fields["skip"] = [
                f"{x[:4]}-{x[4:6]}-{x[6:8]}"
                for g in gone
                for x in g.strip().split(",")
                if re.match(r"\d{8}", x)
            ][:100]
        e = {
            "title": title,
            "start": f"{start:%Y-%m-%d %H:%M}",
            "end": f"{end:%Y-%m-%d %H:%M}",
            **({"allday": True} if whole else {}),
            **fields,
        }
        if place := clean("LOCATION"):
            e["place"] = place[:200]
        if (
            not days_of(e, now.date(), now.date() + dt.timedelta(days=1500))
            or (not fields and end < now)
            or (title.lower(), e["start"]) in have
            or "RECURRENCE-ID" in got
        ):
            old += 1
            continue
        if added < 400:
            have.add((title.lower(), e["start"]))
            also = (
                list(re.findall(r"BYDAY=([A-Z,]+)", got["RRULE"][1].upper())[0].split(","))
                if fields.get("every") in ("week", "2 weeks")
                and "BYDAY=" in got["RRULE"][1].upper()
                and target == "desk"
                else []
            )
            for d in also[:7]:
                by = (
                    ([x[:2].upper() for x in say.DAYS].index(d) - start.weekday()) % 7
                    if d in [x[:2].upper() for x in say.DAYS]
                    else 0
                )
                if by:
                    world.change(
                        "create",
                        "desk:event",
                        {
                            **e,
                            "start": f"{start + dt.timedelta(days=by):%Y-%m-%d %H:%M}",
                            "end": f"{end + dt.timedelta(days=by):%Y-%m-%d %H:%M}",
                        },
                        "From the calendar file",
                    )
            world.change(
                "create",
                f"{target}:event",
                e if target == "desk" else {k: e[k] for k in ("title", "start", "end")},
                "From the calendar file",
            )
            added += 1
    if not added and not old:
        raise Refused("There are no events in that calendar file")
    return f"{added} upcoming {'event' if added == 1 else 'events'}." + (
        f" I left out {old} that are over or already there." if old else ""
    )
