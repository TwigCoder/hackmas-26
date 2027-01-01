from __future__ import annotations

import datetime as dt
import re

from . import say
from .money import MOVED, group_of
from .money import paid as record
from .reader import DATES, date_of
from .world import Refused, Rehearsal

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DATE = re.compile(
    r"\b(?:(?:on|by|this|next)\s+)?(today|tonight|tomorrow|"
    + "|".join(DAYS)
    + r"|\d{4}-\d\d-\d\d|in (\d+|an?|one|two|three|four|six) (day|week|month)s?)\b",
    re.I,
)
THE = re.compile(
    r"\b(?:(?:on|by|for|until|till|to)\s+)?the (\d{1,2})(?:st|nd|rd|th)\b(?=\s*(?:$|[,.;!?]|at\b|and\b|in the\b|from\b|\d))",
    re.I,
)
LATER = re.compile(
    r"\b(?:(?:some ?time|by|on|over)\s+)?(?:(next week|next month)|(?:the |this )?(weekend))\b",
    re.I,
)
FEASTS = re.compile(
    r"\b(?:on|by|before|until)\s+(new year'?s? eve|new year'?s? day|valentine'?s?(?: day)?|halloween|thanksgiving|christmas eve|christmas(?: day)?)(?=$|\s+(?:at|by)\b|,)",
    re.I,
)
RANGE = re.compile(
    r"\b(from |between )?(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s*(?:-|–|to|and|until|till)\s*(\d{1,2})(?::(\d\d))?\s*(am|pm)?\b",
    re.I,
)
SOONER = re.compile(
    r"\bin (?:(half an|an?|one|two|\d{1,3}) (hour|minute|min|hr)s?|(\d) and a half hours)\b", re.I
)
PART = re.compile(r"\b(?:in the |this )?(morning|afternoon|evening)\b|\btonight\b", re.I)
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "six": 6}
COMMON = set(
    "the and our his her him them their you your everyone everybody someone somebody all work friends family kids children team class school people parents neighbors neighbours colleagues coworkers boss landlord doctor dentist teacher others another both some new old lots just only milk rice cheese chips salad sauce bread chicken extra two three four cash card care this that these those".split()
)
SHORT = [
    (re.compile(p, re.I), w)
    for p, w in (
        (r"\b(?:tmrw|tmr|tmw|tomorow|tommorow|tommorrow|2moro)\b", "tomorrow"),
        (r"\b(?:tonite|2nite)\b", "tonight"),
        (r"\bmon\b(?!\w)", "monday"),
        (r"\b(?:tue|tues)\b", "tuesday"),
        (r"(?<!\bto )\bwed\b", "wednesday"),
        (r"\b(?:thu|thur|thurs)\b", "thursday"),
        (r"\bfri\b", "friday"),
        (r"(?<=[a-z] )w(?:/ ?| )(?=[a-z]{2})", "with "),
        (r"\b(on|this|next|every|by) sat\b", r"\1 saturday"),
        (r"\b(on|this|next|every|by) sun\b", r"\1 sunday"),
    )
]


def tidy(goal: str) -> str:
    g = " ".join(goal.replace("’", "'").split()) if "\n" not in goal else goal.replace("’", "'")
    g = re.sub(
        r"^(?:(?:hey|hi|ok|okay)\s+)?(?:marley[,:]?\s+)?(?:(?:please|pls|can you|could you|would you|will you|i need you to|i want you to|i'd like you to)\s+)*",
        "",
        g.strip(),
        flags=re.I,
    )
    g = re.sub(
        r"[.!?\s]+$", "", re.sub(r"[,\s]+(?:please|pls|thanks|thank you)[.!?]*$", "", g, flags=re.I)
    )
    for pattern, word in SHORT:
        g = pattern.sub(word, g)
    return re.sub(
        r"(?<=\bwith )([a-z])([a-z]{2,})(?= |$)(?!\s+(?:[a-z]+s|team|group|club|class|family)\b)",
        lambda m: m[1].upper() + m[2] if m[1] + m[2] not in COMMON else m[0],
        g,
    )


TIME = re.compile(
    r"\b(?:at\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)\b|\bat\s+(\d{1,2})(?::(\d\d))?\b|\b(\d{1,2}):(\d\d)\b|\b(?:at\s+)?(noon|midnight)\b",
    re.I,
)


def feast(name: str, today: dt.date) -> dt.date:
    n = name.lower().replace("'", "")

    def on(y):
        if "thanks" in n:
            first = dt.date(y, 11, 1)
            return first + dt.timedelta(days=(3 - first.weekday()) % 7 + 21)
        return (
            dt.date(
                y,
                *next(
                    v
                    for k, v in (
                        ("eve", (12, 31)),
                        ("new", (1, 1)),
                        ("val", (2, 14)),
                        ("hal", (10, 31)),
                        ("chr", (12, 25)),
                    )
                    if k in n
                ),
            )
            if "christmas eve" not in n
            else dt.date(y, 12, 24)
        )

    return on(today.year) if on(today.year) >= today else on(today.year + 1)


def span(text: str) -> tuple[str, str]:
    m = RANGE.search(text)
    if not m or not (m.group(1) or m.group(4) or m.group(7)):
        return text, ""
    a, b, first, last = (
        int(m.group(2)),
        int(m.group(5)),
        (m.group(4) or "").lower(),
        (m.group(7) or "").lower(),
    )
    if not (1 <= a <= 12 and 1 <= b <= 12):
        return text, ""
    if last:
        first = first or (last if a % 12 <= b % 12 else "am" if last == "pm" else "pm")
    first = first or ("am" if 8 <= a <= 11 else "pm")
    h, e = a % 12 + 12 * (first == "pm"), b % 12 + (12 * (last == "pm") if last else 0)
    if not last and e <= h:
        e += 12
    if not h < e < 24:
        return text, ""
    return (
        f"{text[: m.start()]} at {h:02d}:{m.group(3) or '00'} {text[m.end() :]}",
        f"{e:02d}:{m.group(6) or '00'}",
    )


def when(text: str, now: dt.datetime, us: bool = False) -> tuple[str, str, str]:
    """Pull the day and time out of a phrase."""
    day, clock = "", ""
    if m := SOONER.search(text):
        n = (
            m.group(3)
            and int(m.group(3)) + 0.5
            or (
                0.5
                if m.group(1).lower() == "half an"
                else WORDS.get(m.group(1).lower()) or int(m.group(1))
            )
        )
        at = now + dt.timedelta(
            minutes=n * (1 if (m.group(2) or "h").lower().startswith("m") else 60)
        )
        return (
            re.sub(r"\s+", " ", text[: m.start()] + " " + text[m.end() :]).strip(" ,.;-"),
            at.date().isoformat(),
            f"{at:%H:%M}",
        )
    m = None if (x := LATER.search(text) or FEASTS.search(text)) else DATE.search(text)
    if x:
        w, t = (x.group(1) or "").lower(), now.date()
        if x.re is FEASTS:
            d = feast(w, t)
        elif w == "next week":
            d = t + dt.timedelta(days=7 - t.weekday())
        elif w == "next month":
            d = say.following(t.replace(day=1), "month")
        else:
            d = t if t.weekday() > 4 else t + dt.timedelta(days=5 - t.weekday())
        day, text = d.isoformat(), text[: x.start()] + " " + text[x.end() :]
    if m:
        w = m.group(1).lower()
        if w in ("today", "tonight"):
            d = now.date()
        elif w == "tomorrow":
            d = now.date() + dt.timedelta(days=1)
        elif w in DAYS:
            d = now.date() + dt.timedelta(days=(DAYS.index(w) - now.weekday() - 1) % 7 + 1)
            if re.match(r"(?i)next\b", m[0]) and (d - now.date()).days < 7 - now.weekday():
                d += dt.timedelta(days=7)
        elif m.group(2):
            n, unit = WORDS.get(m.group(2).lower()) or int(m.group(2)), m.group(3).lower()
            d = (
                say.following(now.date(), f"{n} months" if n > 1 else "month")
                if unit == "month"
                else now.date() + dt.timedelta(days=n * (7 if unit == "week" else 1))
            )
        else:
            try:
                d = dt.date.fromisoformat(w)
            except ValueError:
                raise Refused(f"{w} isn't a real date") from None
        day, text = (
            d.isoformat(),
            text[: m.start()] + (" tonight " if w == "tonight" else " ") + text[m.end() :],
        )
    elif not day and (m := DATES.search(text)) and (d := date_of(m, now.date(), us)):
        day, text = (
            d.isoformat(),
            re.sub(r"\b(on|by|due|before)\s*$", "", text[: m.start()].rstrip())
            + " "
            + text[m.end() :],
        )
    elif not day and (m := THE.search(text)) and 1 <= int(m[1]) <= 31:
        t = now.date()
        d = next(x for x in (t + dt.timedelta(days=n) for n in range(63)) if x.day == int(m[1]))
        day, text = d.isoformat(), text[: m.start()] + " " + text[m.end() :]
    m = TIME.search(text)
    if m:
        if m.group(8):
            h, mi = (12 if m.group(8).lower() == "noon" else 0), 0
        else:
            h = int(m.group(1) or m.group(4) or m.group(6))
            mi = int(m.group(2) or m.group(5) or m.group(7) or 0)
            half = (m.group(3) or "").lower()
            if half:
                h = h % 12 + (12 if half == "pm" else 0)
            elif 1 <= h <= (6 if mi else 7) and not (m.group(4) or m.group(6)).startswith("0"):
                h += 12
        if h > 23 or mi > 59:
            raise Refused("That isn't a real time")
        clock, text = f"{h:02d}:{mi:02d}", text[: m.start()] + " " + text[m.end() :]
    if day and (p := PART.search(text)):
        usual = {"morning": "09:00", "afternoon": "14:00", "evening": "18:00"}.get(
            (p.group(1) or "").lower(), "19:00"
        )
        clock = clock or (usual if f"{day} {usual}" > f"{now:%Y-%m-%d %H:%M}" else "")
        text = text[: p.start()] + " " + text[p.end() :]
    text = re.sub(r"(?i)\b(for|on|at|by)\s+(?=(?:for|on|at|by|with)\b)", "", text)
    return re.sub(r"\s+", " ", text).strip(" ,.;-"), day, clock


def cap(t: str) -> str:
    return t[:1].upper() + t[1:]


def add_hour(clock: str) -> str:
    h, m = map(int, clock.split(":"))
    return f"{min(h + 1, 23):02d}:{m if h < 23 else 59:02d}"


def pick(
    world: Rehearsal, kinds: list[str], said: str, calendar: str = "desk", live=lambda r: True
) -> dict | None:
    words = [
        w.rstrip("s")
        for w in re.findall(r"[a-z0-9]{2,}|(?<= )\d\b", said.lower())
        if w
        not in (
            "the",
            "my",
            "our",
            "bill",
            "appointment",
            "for",
            "to",
            "from",
            "list",
            "on",
            "calendar",
            "reminder",
            "about",
            "of",
            "and",
        )
    ]
    rows = [
        {**x, "kind": k}
        for k in kinds
        for x in world.list(calendar if k == "event" else "desk", k)
        if live(x)
    ]

    def name(x):
        return x.get("title") or x.get("name") or ""

    hits = [
        x
        for x in rows
        if words and all(re.search(rf"\b{re.escape(w)}", name(x).lower()) for w in words)
    ]
    exact = [
        x for x in hits if name(x).lower() == re.sub(r"^(the|my|our)\s+", "", said.lower().strip())
    ]
    hits = exact or hits
    if len({name(x) for x in hits}) > 1:
        names = list(dict.fromkeys(f"“{name(x)}”" for x in hits))
        raise Refused(
            f"I found {len(names)} that match: {', '.join(names[:4])}. Say a little more of the name."
        )
    return min(hits, key=lambda x: x.get("start") or x.get("due") or "9") if hits else None


def meant(
    world: Rehearsal, kinds: list[str], said: str, calendar: str = "desk", live=lambda r: True
) -> dict | None:
    if calendar != "desk" or not getattr(world, "near", None):
        return None
    rows = {x["ref"]: {**x, "kind": k} for k in kinds for x in world.list("desk", k) if live(x)}
    close = [(s, rows[r]) for s, r in world.near(said) if r in rows]
    if (
        not close
        or close[0][0] < CLOSE
        or len(close) > 1
        and close[0][0] - close[1][0] < CLEAR
        and close[0][1].get("title") != close[1][1].get("title")
    ):
        return None
    world.meant = close[0][1].get("title") or close[0][1].get("name")
    return close[0][1]


CLOSE, CLEAR = (
    0.15,
    0.05,
)
RISES = re.compile(
    r"(?i)^(?:(?:my |the |our )?\w+(?: company)?\s+(?:just )?(?:e?mailed|says?|said|told|wrote|texted)\s*(?:me)?\s*(?:that)?[:,]?\s*)?(?:my |the |our )?(?P<what>[a-z][\w ]{1,30}?)\s+(?:is going|goes|will go|went|is|will be|changes?|increases?)\s*(?:up|down)?\s*(?:to)?\s*(?P<sym>[£$€])?\s?(?P<n>\d[\d,]*(?:\.\d\d?)?)\s*(?:a month|/month|per month)?\s+(?:starting|from|in|beginning|as of|effective)\s+(?P<when>.+)$"
)


def later(g: str, world: Rehearsal, now: dt.datetime, us: bool) -> str | None:
    m = RISES.match(g)
    bill = m and pick(world, ["bill"], m["what"], live=lambda b: not b["paid"])
    if not bill:
        return None
    x = re.fullmatch(
        r"(january|february|march|april|may|june|july|august|september|october|november|december)(?: (\d{4}))?",
        m["when"].strip().lower(),
    )
    if x:
        n = (
            "january february march april may june july august september october november december".split().index(
                x[1]
            )
            + 1
        )
        day = dt.date(int(x[2]) if x[2] else now.year + (n < now.month), n, 1)
    else:
        d = when(f"on {m['when']}", now, us)[1]
        if not d:
            return None
        day = dt.date.fromisoformat(d)
    s, v = m["sym"] or bill["currency"], float(m["n"].replace(",", ""))
    price = f"{s}{v:,.2f}"
    if day <= now.date():
        world.change("update", bill["ref"], {"amount": v}, "You gave me the new amount")
        return f"{bill['title']} is now {price}."
    world.change(
        "create",
        "desk:note",
        {
            "title": f"{bill['title']} is {price} from {day:%B} {day.day}, {day.year}",
            "text": "I’ll change the bill when that day comes.",
        },
        "You told me about it",
    )
    return f"{bill['title']} will be {price} from {say.day(day, us)}. I’ll change the bill then."


SPLIT = re.compile(
    r"(?i)^(?:(?P<a>\w+) and (?:i|me)|(?:i|we)(?:'m| am|'re| are)?|me and (?P<b>\w+)|i and (?P<c>\w+))\s+(?:are |'re |am )?(?:split(?:ting)?|shar(?:e|ing)|going halves on)\s+(?:the |our )?(?P<what>[\w' ]{3,40}?)(?:\s+with (?P<d>\w+))?(?:\s*[,;.]|\s+and|\s+but)+\s*(?P<who>i|he|she|they|\w+)\s+(?:already |just )?(?:paid|spent|put in|covered)\s+(?P<sym>[£$€])?\s?(?P<n>\d[\d,]*(?:\.\d\d?)?)\s*[.!]*$"
)


def halves(g: str, world: Rehearsal, now: dt.datetime, us: bool) -> str | None:
    m = SPLIT.match(g)
    other = m and next((x for x in (m["a"], m["b"], m["c"], m["d"]) if x), "")
    if not other:
        return None
    s = m["sym"] or ("$" if us else "£")
    half = round(float(m["n"].replace(",", "")) / 2, 2)
    who, what = other.capitalize(), m["what"].strip()
    if m["who"].lower() == "i":
        world.change(
            "create",
            "desk:task",
            {"title": f"Collect {s}{half:,.2f} from {who} for {what}"},
            f"Half of {s}{float(m['n']):,.2f}",
        )
        return f"{who} owes you {s}{half:,.2f} for {what}. I’ve put it on your to-dos."
    world.change(
        "create",
        "desk:bill",
        {"title": f"{who}, for half the {what}", "amount": half, "currency": s, "due": ""},
        f"Half of {s}{float(m['n']):,.2f}",
    )
    return f"You owe {who} {s}{half:,.2f} for {what}. I’ve put it with your bills."


def spent(g: str, world: Rehearsal, now: dt.datetime, us: bool) -> str | None:
    """Record a payment from a short message."""
    m = re.match(
        r"(?:i(?:'ve)? |we(?:'ve)? )?(?:just )?(spent|paid|bought|got)\b\s*(.+)$", g, re.I
    ) or re.match(
        r"()((?!.*\b(?:due|bill|a month|per|every|owe|pay|by)\b)[a-z' ]{2,40}(?:\s+(?:was|cost|came to))\s+[£$€]?\s?\d.*)$",
        g,
        re.I,
    )
    each = (
        re.findall(
            r"([£$€]?\s?\d[\d,]*(?:\.\d\d?)?)\s+(on|for)\s+(.+?)(?=(?:,|,?\s+and)\s+[£$€]?\s?\d[\d,.]*\s+(?:on|for)\b|$)",
            m[2],
            re.I,
        )
        if m and m[1].lower() == "spent"
        else []
    )
    if len(each) > 1:
        day = (re.search(r"\b(?:yesterday|last night)\b", g, re.I) or [""])[0]
        out = [
            spent(
                f"spent {a} {w} {x} {day if day and day not in x else ''}".strip(), world, now, us
            )
            for a, w, x in each
        ]
        return " ".join(o for o in out if o) or None
    cash = m and re.search(
        r"([£$€])\s?(\d[\d,]*(?:\.\d\d?)?)|\b(\d[\d,]*(?:\.\d\d?)?)\b(?=\s+(?:on|for|at)\b|$)",
        m.group(2),
    )
    if not cash or re.search(PER, g, re.I):
        return None
    rest, day = (m.group(2)[: cash.start()] + " " + m.group(2)[cash.end() :]), now.date()
    if y := re.search(r"\b(yesterday|today|last night|this morning)\b", rest, re.I):
        day, rest = (
            day - dt.timedelta(days=y.group(1).lower() in ("yesterday", "last night")),
            rest[: y.start()] + rest[y.end() :],
        )
    elif y := re.search(r"\b(?:on |last )?(" + "|".join(DAYS) + r")\b", rest, re.I):
        day, rest = (
            day - dt.timedelta(days=(day.weekday() - DAYS.index(y.group(1).lower())) % 7 or 7),
            rest[: y.start()] + rest[y.end() :],
        )
    elif (y := DATES.search(rest)) and (d := date_of(y, now.date(), us)):
        if d > now.date():
            d = say.following(d, "year").replace(year=d.year - 1)
        day, rest = d, re.sub(r"\bon\s*$", "", rest[: y.start()].rstrip()) + rest[y.end() :]
    what = (
        re.sub(
            r"^(?:on|for|at|in)\s+|\s+(?:was|cost|came to|for|on|at)$|^(?:the|my|our|some|a|an)\s+",
            "",
            re.sub(r"^(?:on|for|at)\s+", "", " ".join(rest.split()), flags=re.I),
            flags=re.I,
        ).strip(" ,.:-")
        or "Something"
    )
    if m.group(1).lower() == "paid" and (
        row := pick(world, ["bill"], what, live=lambda b: not b["paid"])
    ):
        return tick(world, row, now, us)
    symbol = cash.group(1) or next(
        (b["currency"] for k in ("spend", "bill") for b in world.list("desk", k) if b["currency"]),
        "$" if us else "£",
    )
    amount, group = float((cash.group(2) or cash.group(3)).replace(",", "")), group_of(what)
    group = "Other" if group == MOVED else group
    world.change(
        "create",
        "desk:spend",
        {
            "title": cap(what),
            "amount": amount,
            "currency": symbol,
            "date": day.isoformat(),
            "group": group,
        },
        "You told me about it",
    )
    return f"{symbol}{amount:,.2f} added to Money, under {group}."


def month_end(text: str, now: dt.datetime) -> str:
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", text, re.I)
    if not m:
        return ""
    n = "jan feb mar apr may jun jul aug sep oct nov dec".split().index(m.group(1).lower()) + 1
    return (
        say.following(dt.date(now.year + (n < now.month), n, 1), "month") - dt.timedelta(days=1)
    ).isoformat()


def tick(world: Rehearsal, row: dict, now: dt.datetime, us: bool) -> str:
    if row.get("every"):
        due = say.next_due(row["due"], row["every"], now.date())
        if row.get("until") and due > row["until"]:
            world.change("update", row["ref"], {"done": True}, "You said it's done")
            return "Ticked off. That was the last one."
        world.change("update", row["ref"], {"due": due}, "You said it's done")
        if row["kind"] == "bill":
            record(world, row, now.date())
        return f"Done for now. The next one is {say.day(due, us)}."
    done = {"task": {"done": True}, "bill": {"paid": True}, "item": {"got": True}}[row["kind"]]
    world.change("update", row["ref"], done, "You said it's done")
    if row["kind"] == "bill":
        record(world, row, now.date())
    return {"task": "Ticked off.", "bill": "Marked as paid.", "item": "Off the shopping list."}[
        row["kind"]
    ]


OFF = re.compile(
    rf"(?i)(?:the |my |our )?(.{{2,40}}?)\s+(?:is|are|was|has been|got|isn't|is not|'s)\s+(?:cancell?ed|called off|off|happening|not happening|not on)(?:\s+((?:this|next) week|today|tonight|tomorrow|(?:on |this |next )*(?:{'|'.join(DAYS)})))?$"
)


ALWAYS = re.compile(
    r"(?i)\b(?:every|each|always|from now on|going forward|permanent\w*|weekly|for good|all"
    r"|(?:mon|tues|wednes|thurs|fri|satur|sun)days)\b"
)


def move_once(
    world,
    row: dict,
    day: str,
    clock: str,
    now: dt.datetime,
    said: str,
    us,
    was: dt.date | None = None,
) -> str:
    """Move one time of a repeating event and leave the rest."""
    if not row.get("every") or ALWAYS.search(said):
        return ""
    to, today = dt.date.fromisoformat(day), now.date()
    near = [was] if was else say.days_of(row, today, max(today, to) + dt.timedelta(days=14))
    if not near:
        return ""
    was = min(near, key=lambda d: (abs((d - to).days), d))
    a, b = (dt.datetime.fromisoformat(row[k]) for k in ("start", "end"))
    start = dt.datetime.fromisoformat(f"{day} {clock or row['start'][11:]}")
    why = "You asked me to move it"
    world.change("update", row["ref"], {"skip": [*(row.get("skip") or []), str(was)]}, why)
    world.change(
        "create",
        "desk:event",
        {
            "title": row["title"],
            "start": f"{start:%Y-%m-%d %H:%M}",
            "end": f"{start + (b - a):%Y-%m-%d %H:%M}",
            **({"allday": True} if row.get("allday") and not clock else {}),
            **({"place": row["place"]} if row.get("place") else {}),
        },
        why,
    )
    at = "" if row.get("allday") and not clock else f" at {say.clock(f'{start:%H:%M}')}"
    return f"{row['title']} moves from {say.day(was, us)} to {say.day(to, us)}{at}. The other days stay as they were."


def skip_week(world, row: dict, a: dt.date, today: dt.date, us: bool) -> str:
    end, off = a + dt.timedelta(days=6 - a.weekday()), []
    same = [
        e
        for e in world.list("desk", "event")
        if e.get("every") and e["title"].lower() == row["title"].lower()
    ]
    for e in same:
        if days := [str(d) for d in say.days_of(e, a, end)]:
            off += days
            world.change(
                "update",
                e["ref"],
                {"skip": [*(e.get("skip") or []), *days]},
                "You asked me to skip it",
            )
    if off:
        on = [say.day(dt.date.fromisoformat(d), us) for d in sorted(off)]
        listed = ", ".join(on[:-1]) + " and " + on[-1] if len(on) > 1 else on[0]
        return f"{row['title']} is off on {listed}. The other days stay."
    nxt = min(
        (d for e in same for d in say.days_of(e, today, today + dt.timedelta(days=62))),
        default=None,
    )
    return f"{row['title']} isn’t on then." + (f" It’s next on {say.day(nxt, us)}." if nxt else "")


def shapes(g: str, world: Rehearsal, now: dt.datetime, us: bool, calendar: str) -> str | None:
    """Handle repeats, skips and moves."""
    names, today = "|".join(DAYS), now.date()
    if (
        calendar == "desk"
        and (m := OFF.match(g))
        and (
            row := pick(
                world,
                ["event"],
                m[1],
                calendar,
                lambda x: x.get("every") or x["end"][:10] >= today.isoformat(),
            )
        )
    ):
        if not row.get("every") and not m[2]:
            world.change("remove", row["ref"], None, "You said it's off")
            return f"{row['title']} is off your calendar."
        g = f"skip {m[1]} {m[2] or 'this week'}"
    elif (
        calendar == "desk"
        and (
            m := re.match(
                rf"(?i)(?:i|we|[a-z]+) (?:can't|cannot|won't|isn't going to|is not going to) (?:make|go to|be at|do)(?: it to)? (?:the |his |her |my |our )?(.+?)\s+((?:this|next) week|today|tonight|tomorrow|(?:on |this |next )*(?:{names}))$",
                g,
            )
        )
        and pick(world, ["event"], m[1], calendar)
    ) or (
        calendar == "desk"
        and (
            m := re.match(
                rf"(?i)cancel\s+(.+?)\s+((?:this|next) week|today|tonight|tomorrow|(?:on |this |next )*(?:{names}))$",
                g,
            )
        )
        and pick(world, ["event"], m[1], calendar)
    ):
        g = f"skip {m[1]} {m[2]}"
    if (
        (
            m := re.search(
                rf"\b(on|every)?\s*((?:{names})s?(?:\s*(?:,\s*and|,|and|&|/|\s)\s*(?:{names})s?)+)\b",
                g,
                re.I,
            )
        )
        and (m.group(1) or "").lower() + ("s" if re.search(r"days\b", m.group(2), re.I) else "")
        not in ("", "on")
        or m
        and len(re.findall(names, m.group(2), re.I)) >= 3
    ):
        said = [
            understand(f"{g[: m.start()]} every {d.rstrip('sS')} {g[m.end() :]}", world, now, us)
            for d in re.findall(names, m.group(2), re.I)
        ]
        if all(said):
            return " ".join(said)
    if (
        m := re.match(
            r"(?:delete|remove|cancel|get rid of|take off|clear)\s+(?:everything|anything|all(?: the)?(?: stuff| things)?)\s+(?:about|to do with|for|related to|with)\s+(?:the |my |our )?(.+)$",
            g,
            re.I,
        )
    ) and calendar == "desk":
        words = {re.sub(r"s$", "", w) for w in re.findall(r"[a-z0-9]+", m[1].lower())} - {
            "the",
            "a",
            "my",
        }
        names = []
        for k in ("event", "task", "bill", "item", "note"):
            for r in world.list("desk", k):
                if (
                    words
                    and words
                    <= {
                        re.sub(r"s$", "", w)
                        for w in re.findall(
                            r"[a-z0-9]+", f"{r['title']} {r.get('for', '')}".lower()
                        )
                    }
                    and not r.get("done")
                    and not r.get("got")
                    and not r.get("paid")
                ):
                    world.change("remove", r["ref"], None, "You asked me to")
                    names.append(r["title"])
        if names:
            return f"That’s {len(names)} thing{'s' * (len(names) != 1)}: {', '.join(names[:6])}{' and more' if len(names) > 6 else ''}."
        raise Refused(f"I couldn't find anything about “{m[1]}”.")
    if (
        (
            m := re.match(
                r"(?:skip|miss)\s+(.+?)\s+(this week|today|tomorrow|this weekend|tonight)$", g, re.I
            )
        )
        and calendar == "desk"
        and (
            one := pick(
                world,
                ["event"],
                m[1],
                calendar,
                lambda x: (
                    not x.get("every")
                    and today.isoformat()
                    <= x["start"][:10]
                    <= (today + dt.timedelta(days=6)).isoformat()
                ),
            )
        )
        and not pick(world, ["event"], m[1], calendar, lambda x: bool(x.get("every")))
    ):
        world.change("remove", one["ref"], None, "You asked me to skip it")
        return f"{one['title']} is off for {m[2].lower()}."
    if (m := re.match(r"(?:skip|miss|no|cancel)\s+(.+)$", g, re.I)) and calendar == "desk":
        what, day, _ = when(re.sub(r"\b(?:this|next) week\b", " ", m.group(1), flags=re.I), now, us)
        a = (
            dt.date.fromisoformat(day)
            if day
            else today + dt.timedelta(days=7 - today.weekday())
            if re.search("next week", g, re.I)
            else today
        )
        row = (
            pick(
                world,
                ["event"],
                re.sub(r"\s+(?:on|this|for)$", "", what),
                calendar,
                lambda x: bool(x.get("every")) and (not day or bool(say.days_of(x, a, a))),
            )
            if day or not g.lower().startswith("cancel")
            else None
        )
        if row and not day and re.search(r"(?i)\b(?:this|next) week\b", g):
            return skip_week(world, row, a, today, us)
        days = say.days_of(row, a, a if day else a + dt.timedelta(days=62)) if row else []
        if days:
            world.change(
                "update",
                row["ref"],
                {"skip": [*(row.get("skip") or []), days[0].isoformat()]},
                "You asked me to skip one",
            )
            return f"{row['title']} is off on {say.day(days[0], us)}. The other days stay."
        any_ = pick(
            world,
            ["event"],
            re.sub(r"\s+(?:on|this|next|for)$", "", what),
            calendar,
            lambda x: x.get("every") or x["end"][:10] >= today.isoformat(),
        )
        if any_ and not g.lower().startswith("cancel"):
            nxt = (
                next(iter(say.days_of(any_, today, today + dt.timedelta(days=62))), None)
                if any_.get("every")
                else dt.date.fromisoformat(any_["start"][:10])
            )
            raise Refused(
                f"{any_['title']} isn't on then."
                + (f" It's next on {say.day(nxt, us)}." if nxt else "")
            )
        if re.match(r"(?i)skip\b", g):
            raise Refused(f"I couldn't find “{what}” on your calendar.")
    if (
        calendar == "desk"
        and not VERB.match(g)
        and (
            m := re.match(
                r"(.{3,60}?)\s+(?:from )?the (\d{1,2})(?:st|nd|rd|th)\s+(?:to|until|till|through|-|–)\s+(?:the )?(\d{1,2})(?:st|nd|rd|th)$",
                g,
                re.I,
            )
        )
    ):
        a = when(f"on the {m[2]}th", now, us)[1]
        b = a and next(
            (
                str(x)
                for x in (dt.date.fromisoformat(a) + dt.timedelta(days=n) for n in range(32))
                if x.day == int(m[3])
            ),
            "",
        )
        if a and b:
            return event(
                world,
                calendar,
                re.sub(
                    r"\s+(?:is|are) (?:staying|visiting|here|with us|over)$",
                    " staying",
                    m[1],
                    flags=re.I,
                ),
                a,
                "",
                us,
                "You told me about it",
                last=b,
            )
    if calendar == "desk" and (
        m := re.match(
            r"(?:i'm|i am|we're|we are|i'll be|we'll be)\s+((?:out of town|away|on (?:vacation|holiday)|off(?: work)?|travell?ing).{0,30}?)\s+(next week|this weekend|next weekend)$",
            g,
            re.I,
        )
    ):
        a = (
            dt.date.fromisoformat(when("x next week", now, us)[1])
            if m[2].lower() != "this weekend"
            else dt.date.fromisoformat(when("x this weekend", now, us)[1])
        )
        if m[2].lower() == "next weekend":
            a += dt.timedelta(days=5)
        return event(
            world,
            calendar,
            m[1],
            str(a),
            "",
            us,
            "You told me about it",
            last=str(a + dt.timedelta(days=6 if m[2].lower() == "next week" else 6 - a.weekday())),
        )
    m = re.match(
        r"(?!remind|remember|every|call|i |we )(.{3,60}?)\s+(?:until|till|through|thru)\s+(.+)$",
        g,
        re.I,
    )
    if m and not say.repeats(g, today) and not VERB.match(g) and not re.search(r"\d", m.group(1)):
        day = when(m.group(2), now, us)[1]
        if day and day > today.isoformat():
            return event(
                world,
                calendar,
                m.group(1),
                today.isoformat(),
                "",
                us,
                "You told me about it",
                last=day,
            )
    m = re.match(
        r"(.{3,60}?)\s+(?:expires?|runs? out|is up|ends?|is due)\s+in\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(\d{4}))?$",
        g,
        re.I,
    )
    if m:
        n = [dt.date(2000, x, 1).strftime("%B").lower() for x in range(1, 13)].index(
            m.group(2).lower()
        ) + 1
        first = dt.date(int(m.group(3) or today.year + (n < today.month)), n, 1)
        due = max(today, first - dt.timedelta(days=14))
        what = re.sub(r"^(?:my|our|the)\s+", "", m.group(1), flags=re.I)
        world.change(
            "create",
            "desk:task",
            {
                "title": f"Renew {what}",
                "due": due.isoformat(),
                "notes": f"Runs out in {m.group(2).title()}",
            },
            "You told me when it runs out",
        )
        return f"I'll remind you on {say.day(due, us, year=due.year != today.year)}, two weeks before {m.group(2).title()} starts."
    return None


def alter(g: str, world: Rehearsal, now: dt.datetime, us: bool, calendar: str) -> str | None:
    """Edit, finish or remove an existing item."""

    def live(x):
        return all(not x.get(k) for k in ("done", "paid", "got"))

    if re.match(
        r"(?:i |we )?(?:just )?(?:got|bought|picked up)\s+(?:everything|it all|all of it|the lot|all the shopping)\b",
        g,
        re.I,
    ):
        rows = [{**i, "kind": "item"} for i in world.list("desk", "item") if not i["got"]]
        for row in rows:
            tick(world, row, now, us)
        return (
            "Everything's off the shopping list."
            if rows
            else "Your shopping list is already empty."
        )
    m = re.match(
        r"(?:i(?:'ve| have)?\s+)?(?:(?:just|already)\s+)*(paid|got|bought|picked up|did|done|finished|completed|mark|tick off|finish|complete|check off|cross off)(?:\s+with)?:?\s+(.+?)(?:\s+(?:as )?(?:done|paid|off|already|today))?$",
        g,
        re.I,
    )
    if m:
        if m.group(2).lower().endswith(" thing"):
            m = re.match(r"(\S+(?: up| off)?)\s+(?:the |that |my )?(.+?)\s+thing$", g, re.I) or m
        verb = m.group(1).lower()
        order = (
            ["bill", "task"]
            if verb == "paid"
            else ["item", "task"]
            if verb in ("got", "bought", "picked up")
            else ["task", "bill", "item"]
        )
        for kind in order:
            if row := pick(world, [kind], m.group(2), calendar, live):
                return tick(world, row, now, us)
        if verb in ("got", "bought", "picked up"):
            rows = [
                pick(world, ["item"], t, calendar, live)
                for t in re.split(r",|\band\b|&", m.group(2))
                if t.strip()
            ]
            if rows and all(rows):
                for row in rows:
                    tick(world, row, now, us)
                return "Off the shopping list."
        if verb not in ("got", "bought", "picked up") and (
            row := meant(world, order, m.group(2), calendar, live)
        ):
            return tick(world, row, now, us)
        if verb in ("paid", "got", "bought", "picked up", "tick off", "check off", "cross off"):
            raise Refused(f"I couldn't find “{m.group(2)}” on your lists.")
    if m := re.match(r"(\w+) (?:has |just |finally )*(?:paid|payed) (?:me|us) back\b", g, re.I):
        if owed := next(
            (
                n
                for n in world.list("desk", "note")
                if m[1].lower() in f"{n['title']} {n.get('text', '')}".lower()
                and re.search(
                    r"(?i)\bowes?\b|\blent\b|\bborrowed\b", f"{n['title']} {n.get('text', '')}"
                )
            ),
            None,
        ):
            world.change("remove", owed["ref"], None, "They paid you back")
            return f"Settled. I took off “{owed['title']}”."
        if row := next(
            (
                t
                for t in world.list("desk", "task")
                if not t["done"]
                and m[1].lower() in t["title"].lower()
                and re.search(
                    r"(?i)\b(?:collect|owes?|get back|lent|borrowed)\b|[£$€]\d", t["title"]
                )
            ),
            None,
        ):
            return tick(world, {**row, "kind": "task"}, now, us)
    if m := re.match(r"(?:rename|call)\s+(.+?)\s+(?:to|as)\s+(.+)$", g, re.I):
        if row := pick(
            world, ["item", "task", "event", "bill", "note"], m.group(1), calendar, live
        ):
            world.change(
                "update", row["ref"], {"title": cap(m.group(2))}, "You asked me to rename it"
            )
            return "I'll rename it."
        if g.lower().startswith("rename"):
            raise Refused(f"I couldn't find “{m.group(1)}”.")
    if (
        m := re.match(
            r"(?:change|update|set|make)\s+(.+?)\s+(?:to|is now)\s+[£$€]?\s?(\d[\d,]*(?:\.\d\d?)?)$",
            g,
            re.I,
        )
    ) and (row := pick(world, ["bill"], m.group(1), calendar, live)):
        world.change(
            "update",
            row["ref"],
            {"amount": float(m.group(2).replace(",", ""))},
            "You gave me the new amount",
        )
        return f"{row['title']} is now {row['currency']}{float(m.group(2).replace(',', '')):,.2f}."
    if re.match(
        r"(?:clear|empty|delete|start a new)\s+(?:my |the |our )?shopping(?: list)?$", g, re.I
    ):
        for row in world.list("desk", "item"):
            if not row["got"]:
                world.change("remove", row["ref"], None, "You asked me to")
        return (
            "I'll clear the shopping list."
            if world.changes
            else "Your shopping list is already empty."
        )
    if re.match(
        r"(?:delete|erase|clear|remove) (?:everything|all(?: my data)?|my (?:data|account))$",
        g,
        re.I,
    ):
        raise Refused(
            "To delete everything, open Settings and choose “Delete everything”. It can't be undone."
        )
    if x := re.match(
        r"(?:actually[, ]+|ok(?:ay)?[, ]+|no[, ]+)*(?:make|do|have)\s+(?:the |my |our )?(.+?)\s+(?:at\s+|for\s+)?(\d{1,2}(?::[0-5]\d)?\s*(?:am|pm)|noon)(?:\s+instead)?$",
        g,
        re.I,
    ):
        name, clock = x[1].lower().strip(), when(f"x at {x[2]}", now, us)[2]
        rows = [
            e
            for e in world.list(calendar, "event")
            if e["title"].lower() == name
            and not e.get("allday")
            and (e.get("every") or e["end"][:10] >= now.date().isoformat())
        ]
        if rows and clock:
            for e in rows:
                start = f"{e['start'][:10]} {clock}"
                world.change(
                    "update",
                    e["ref"],
                    {
                        "start": start,
                        "end": f"{dt.datetime.fromisoformat(start) + (dt.datetime.fromisoformat(e['end']) - dt.datetime.fromisoformat(e['start'])):%Y-%m-%d %H:%M}",
                    },
                    "You asked me to move it",
                )
            return f"{rows[0]['title']} is at {say.clock(clock)} now."
    if (
        m := re.match(
            r"(?:my |the |our )?(.+?)\s+(?:bill )?(?:went|has gone|is going|goes|is|was put) (?:up|down) to\s+[£$€]?\s?(\d[\d,]*(?:\.\d\d?)?)$|(?:my |the |our )?(.+?)\s+(?:bill )?is\s+[£$€]?\s?(\d[\d,]*(?:\.\d\d?)?)\s+now$",
            g,
            re.I,
        )
    ) and (row := pick(world, ["bill"], m[1] or m[3], calendar, live)):
        v = float((m[2] or m[4]).replace(",", ""))
        world.change("update", row["ref"], {"amount": v}, "You gave me the new amount")
        return f"{row['title']} is now {row['currency']}{v:,.2f}."
    if (
        m := re.match(
            r"(?:push|move|shift|put|bring)\s+(.+?)\s+(back|forward|later|earlier|up)\s*(?:by )?(an?|one|two|three|\d{1,2})\s+(day|week)s?$",
            g,
            re.I,
        )
        or re.match(
            r"(?:push|move|shift|put|bring)\s+(.+?)\s+()(?:by )?(an?|one|two|three|\d{1,2})\s+(day|week)s?\s+(?:later|back)$",
            g,
            re.I,
        )
    ) and (row := pick(world, ["event", "task"], m[1], calendar, live)):
        n = (
            (WORDS.get(m[3].lower()) or int(m[3]))
            * (7 if m[4].lower() == "week" else 1)
            * (-1 if m[2].lower() in ("forward", "earlier", "up") else 1)
        )
        step = dt.timedelta(days=n)
        if row["kind"] == "event":
            a, b = (dt.datetime.strptime(row[k], "%Y-%m-%d %H:%M") + step for k in ("start", "end"))
            world.change(
                "update",
                row["ref"],
                {"start": f"{a:%Y-%m-%d %H:%M}", "end": f"{b:%Y-%m-%d %H:%M}"},
                "You asked me to move it",
            )
            return f"{row['title']}, now {say.day(a.date(), us)}{'' if row.get('allday') else ' at ' + say.clock(a.strftime('%H:%M'))}."
        if row.get("due"):
            d = dt.date.fromisoformat(row["due"]) + step
            world.change("update", row["ref"], {"due": d.isoformat()}, "You asked me to move it")
            return f"{row['title']}, now {say.day(d, us)}."
    if (
        m := re.match(
            r"(?:my |the |our )?(.+?)\s+(?:is|starts?)\s+at\s+(\d{1,2}(?::\d\d)?\s*(?:am|pm)?),?\s+(?:and )?not\s+(?:at )?\d[\d:]*\s*(?:am|pm)?$",
            g,
            re.I,
        )
    ) and (
        row := pick(
            world,
            ["event"],
            m[1],
            calendar,
            lambda x: x.get("every") or x["end"][:10] >= now.date().isoformat(),
        )
    ):
        a, b = (dt.datetime.strptime(row[k], "%Y-%m-%d %H:%M") for k in ("start", "end"))
        clock = when(f"x at {m[2]}", now, us)[2]
        to = dt.datetime.strptime(f"{row['start'][:10]} {clock}", "%Y-%m-%d %H:%M")
        world.change(
            "update",
            row["ref"],
            {"start": f"{to:%Y-%m-%d %H:%M}", "end": f"{to + (b - a):%Y-%m-%d %H:%M}"},
            "You asked me to move it",
        )
        return f"{row['title']} is at {say.clock(clock)} now."
    if (
        m := re.match(
            r"(?:the |my )?(.{2,40}?)\s+(?:is|are)\s+(?:all )?(?:done|finished|sorted)$", g, re.I
        )
    ) and (row := pick(world, ["task", "item"], m[1], calendar, live)):
        return tick(world, row, now, us)
    if (
        (
            m := re.match(
                r"(?:my |the |our )?(.+?)\s+(?:is|starts?|(?:has |got |is |was )?(?:been )?(?:moved|changed|switched)(?: to)?)\s+(?:at )?(\d{1,2}(?::\d\d)?\s*(?:am|pm)?|noon)(?:\s+(this week|this time|today|tonight|tomorrow|from now on|every week|instead|now))?$",
                g,
                re.I,
            )
        )
        and (
            row := pick(
                world,
                ["event"],
                m[1],
                calendar,
                lambda x: (
                    not x.get("allday")
                    and (x.get("every") or x["end"][:10] >= now.date().isoformat())
                ),
            )
        )
        and (row.get("every") or not m[3] or m[3].lower() in ("instead", "now", "this time"))
    ):
        clock = when(f"x at {m[2]}", now, us)[2]
        long = dt.datetime.fromisoformat(row["end"]) - dt.datetime.fromisoformat(row["start"])
        once = (m[3] or "").lower() in ("this week", "this time", "today", "tonight", "tomorrow")
        days = (
            say.days_of(row, now.date(), now.date() + dt.timedelta(days=62))
            if row.get("every")
            else []
        )
        if once and days and calendar == "desk":
            d = days[0]
            to = dt.datetime.fromisoformat(f"{d} {clock}")
            world.change(
                "update",
                row["ref"],
                {"skip": [*(row.get("skip") or []), str(d)]},
                "You told me it moved",
            )
            world.change(
                "create",
                "desk:event",
                {
                    "title": row["title"],
                    "start": f"{to:%Y-%m-%d %H:%M}",
                    "end": f"{to + long:%Y-%m-%d %H:%M}",
                    **({"place": row["place"]} if row.get("place") else {}),
                },
                "You told me it moved",
            )
            return f"{row['title']} is at {say.clock(clock)} on {say.day(d, us)}. The other days stay as they were."
        to = dt.datetime.fromisoformat(f"{row['start'][:10]} {clock}")
        world.change(
            "update",
            row["ref"],
            {"start": f"{to:%Y-%m-%d %H:%M}", "end": f"{to + long:%Y-%m-%d %H:%M}"},
            "You told me it moved",
        )
        return f"{row['title']} is at {say.clock(clock)} now{', every time' if row.get('every') else ''}."
    if (
        m := re.match(
            r"(?:my |the |our )?(.+?)\s+(?:bill )?(?:is|has been|was)\s+(?:all )?paid(?: off)?$",
            g,
            re.I,
        )
    ) and (row := pick(world, ["bill"], m[1], calendar, live)):
        return tick(world, row, now, us)
    if (
        m := re.match(
            r"(?:my |the |our )?(.+?)\s+(?:bill )?(?:just )?(?:went|has gone|is going) (up|down)$",
            g,
            re.I,
        )
    ) and (row := pick(world, ["bill"], m[1], calendar, live)):
        raise Refused(
            f"What’s the new amount? Say something like “{row['title'].lower()} is {row['currency']}{row['amount'] * (1.1 if m[2].lower() == 'up' else 0.9):,.0f} now”."
        )
    m = re.match(
        r"(?:move|reschedule|push(?: back)?|change|shift|postpone|switch)\s+(.+?)\s+(?:to|till|until|for)\s+(.+)$",
        g,
        re.I,
    )
    if (
        not m
        and (
            x := re.match(
                r"(?:my |the |our )?(.+?)\s+(?:got|was|has been|is|has)\s+(?:pushed|moved|changed|rescheduled|postponed)(?: back)?\s+to\s+(.+)$",
                g,
                re.I,
            )
        )
        and pick(world, ["event", "task", "bill"], x[1], calendar, live)
    ):
        m = x
    if m:
        _, day, clock = when(m.group(2), now, us)
        row = (
            pick(world, ["event", "task", "bill"], m.group(1), calendar, live)
            or meant(world, ["event", "task", "bill"], m.group(1), calendar, live)
            if day or clock
            else None
        )
        if row and row["kind"] == "event" and calendar == "desk" and day:
            if said := move_once(world, row, day, clock, now, g, us):
                return said
        if not (day or clock):
            return None
        if not row:
            raise Refused(f"I couldn't find “{m.group(1)}” in your calendar or lists.")
        if row["kind"] == "event":
            a, b = (dt.datetime.strptime(row[k], "%Y-%m-%d %H:%M") for k in ("start", "end"))
            to = dt.datetime.strptime(
                f"{day or row['start'][:10]} {clock or row['start'][11:]}", "%Y-%m-%d %H:%M"
            )
            world.change(
                "update",
                row["ref"],
                {"start": f"{to:%Y-%m-%d %H:%M}", "end": f"{to + (b - a):%Y-%m-%d %H:%M}"},
                "You asked me to move it",
            )
            return f"{row['title']}, now {say.how_often(row['every']) + ' from ' if row.get('every') else ''}{say.day(to.date(), us)}{'' if row.get('allday') and not clock else ' at ' + say.clock(f'{to:%H:%M}')}."
        world.change(
            "update",
            row["ref"],
            {
                **({"due": day} if day else {}),
                **({"time": clock} if clock and row["kind"] == "task" else {}),
            },
            "You asked me to move it",
        )
        return f"{row['title']}, now {say.day(day, us) if day else say.clock(clock)}."
    m = re.match(
        r"(delete|remove|cancel|get rid of|take off|forget(?: about)?|scrap)\s+(.+?)(?:\s+(?:from|off)\s+(?:the |my |our )?(?:calendar|list|shopping list|shopping|lists?))?$",
        g,
        re.I,
    )
    if m:
        cancel = m.group(1).lower() == "cancel"
        row = pick(
            world,
            ["event"] if cancel else ["event", "task", "item", "bill", "note", "person"],
            m.group(2),
            calendar,
            live,
        ) or meant(
            world,
            ["event"] if cancel else ["event", "task", "item", "bill", "note"],
            m.group(2),
            calendar,
            live,
        )
        if row:
            world.change("remove", row["ref"], None, "You asked me to")
            return (
                "I'll take it off your calendar. I won't tell anyone else, so let them know."
                if cancel
                else "I'll delete it. You can undo this."
            )
        if not cancel:
            raise Refused(f"I couldn't find “{m.group(2)}”.")
    return None


PER = (
    r"(?:a|per|every|each|/)\s*(week|month|quarter|year)|(weekly|monthly|quarterly|yearly|annually)"
)
MEET = re.compile(
    r"\b(practice|lesson|class|club|training|rehearsal|game|match|session|meeting|appointment|therapy|yoga|pilates|gym|swim(?:ming)?|soccer|football|basketball|baseball|tennis|ballet|dance|gymnastics|piano|violin|guitar|choir|band|scouts|church|service|mass|tutoring|book club|poker|bowling|brunch|lunch|dinner|date night|standup|shift|school|daycare|party)\b",
    re.I,
)
VERB = re.compile(
    r"(?:call|ring|phone|text|email|message|book|order|clean|wash|fix|repair|mow|feed|walk|water|check|return|renew|sign|send|post|mail|pay|print|pack|cook|bake|make|find|get|take|bring|drop|pick|collect|fill|finish|start|read|write|update|replace|change|charge|vacuum|iron|fold|empty|unload|load|sort|tidy|organi[sz]e|paint|hang|build|install|set up|sell|donate|visit|ask|tell|look|research|review|submit|register|sign up|schedule|arrange|plan|buy|remember|decorate|wrap|thank|invite|help|study|practi[cs]e|do|go)\b",
    re.I,
)
SHOP = re.compile(
    r"\b(milk|bread|eggs?|butter|cheese|yogh?urt|cream|flour|sugar|salt|pepper|rice|pasta|noodles|cereal|oats|oatmeal|coffee|tea|juice|water|soda|beer|wine|apples?|bananas?|oranges?|lemons?|limes?|grapes|berries|strawberries|blueberries|avocados?|tomato(?:es)?|potato(?:es)?|onions?|garlic|carrots?|lettuce|spinach|broccoli|cucumbers?|peppers|mushrooms?|corn|beans|lentils|tofu|chicken|beef|pork|ham|bacon|sausages?|fish|salmon|tuna|shrimp|soup|sauce|ketchup|mayo|mustard|oil|vinegar|honey|jam|peanut butter|chips|crisps|crackers|cookies|biscuits|chocolate|candy|snacks|ice cream|pizza|diapers|nappies|wipes|toilet paper|paper towels|tissues|napkins|soap|shampoo|conditioner|toothpaste|toothbrush(?:es)?|deodorant|razors?|detergent|bleach|sponges?|foil|trash bags|bin bags|batteries|light ?bulbs?|dog food|cat food|cat litter|stamps|candles|loaf|loaves|dozen|bagels?|rolls|tortillas?|salad|fruit|vegetables|veggies|cake|medicine|ibuprofen|bandages|sunscreen)\b",
    re.I,
)


CHAT = [
    (
        r"(?:thanks?|thank you|ta|cheers|great|perfect|nice|ok|okay|cool)\b(?:[\s,!.]+(?:marley|so much|very much|a lot|job|work|you|that works))*[\s!.]*$",
        "You’re welcome.",
    ),
    (
        r"(?:hi|hello|hey|good (?:morning|afternoon|evening))(?:[\s,]+(?:marley|there))?[\s!.?]*$",
        "Hello. What do you need?",
    ),
    (
        r".*\b(?:alarm|wake me)\b",
        "I can’t set an alarm. Your phone’s clock app can. I can put it in your calendar if you say what it’s for.",
    ),
]


def chat(goal: str) -> str:
    return next((reply for p, reply in CHAT if re.match(p, goal.strip(), re.I)), "")


def guess(goal: str, world: Rehearsal, now: dt.datetime, us: bool = False) -> str | None:
    """Make a best guess when no rule matches."""
    g, calendar = tidy(goal), "calendar" if "calendar" in world.apps else "desk"
    if "\n" in g or not 2 < len(g) < 200:
        return None
    if re.match(r"(what|who|where|which|how|why)\b", g, re.I):
        return None
    if m := re.match(r"(?:i |we )?owe\s+(.+?)\s+([£$€]\s?\d[\d,.]*)(.*)$", g, re.I):
        g = f"Pay {m.group(1)} {m.group(2)}{m.group(3)}"
    if m := re.match(
        r"(?:we |i )?((?!(?:i |we )?owe\b)(?:ate out|had takeout|got takeout|went out for \w+|[a-z][a-z' ]{2,30}?)),?\s+(?:for |was )?(?:([£$€])\s?(\d+(?:\.\d\d)?)|(\d+\.\d\d)|(\d+(?:\.\d\d)?)\s+(?:dollars|bucks|pounds|euros))$",
        g,
        re.I,
    ):
        if not VERB.match(g) and not re.search(r"(?i)\b(?:bill|rent|owe|budget|due)\b", m[1]):
            return spent(
                f"spent {m[2] or ''}{m[3] or m[4] or m[5]} on {re.sub(r'(?i)^(?:ate out|had takeout|got takeout|went out for )', 'eating out ', m[1]).strip()}",
                world,
                now,
                us,
            )
    if m := re.match(
        r"((?:[A-Z][a-z]+|the (?:dog|cat|baby|car|house)))\s+needs\s+(?!to\b)(.{3,40})$", g
    ):
        world.change(
            "create",
            "desk:task",
            {"title": f"{cap(re.sub(r'^(?:an?|some)[ ]', '', m[2]))} for {m[1]}", "due": ""},
            "It sounds like something to do",
        )
        return "I've made this a to-do."
    g = re.sub(
        rf"\b({'|'.join(DAYS)}|tomorrow|tonight|today)\s+(1[0-2]|[1-9])$",
        r"\1 at \2",
        g,
        flags=re.I,
    )
    g, until = span(g)
    what, day, clock = when(g, now, us)
    if VERB.match(g) and len(what.split()) > 1:
        world.change(
            "create",
            "desk:task",
            {"title": cap(what), "due": day, "time": clock},
            "It sounds like something to do",
        )
        return (
            "I've made this a to-do"
            + (f" for {say.day(day, us)}" if day else "")
            + (f" at {say.clock(clock)}" if clock else "")
            + "."
        )
    if day and (m := re.match(r"(.+?)\s+(?:is |are )?(?:due|by|before)\b", g, re.I)):
        world.change(
            "create",
            "desk:task",
            {"title": cap(m.group(1)), "due": day, "time": clock},
            "It has a date to be done by",
        )
        return f"I'll remind you on {say.day(day, us)}."
    parts = [
        t.strip()
        for t in re.split(
            r",|\band\b|&", re.sub(r"(?i)^(?:please )?(?:also )?(?:add|buy|get)\s+", "", g)
        )
        if t.strip()
    ]
    if (
        not day
        and not clock
        and parts
        and all(len(t.split()) <= 5 for t in parts)
        and (
            all(SHOP.search(t) for t in parts)
            or len(parts) > 1
            and sum(bool(SHOP.search(t)) for t in parts) * 2 >= len(parts)
        )
    ):
        return shopping(world, parts)
    if clock and not day:
        day = (
            now.date() if clock > f"{now:%H:%M}" else now.date() + dt.timedelta(days=1)
        ).isoformat()
    if day and what and len(what.split()) <= 8 and re.search(r"[a-z]{3}", what, re.I):
        weekend = (
            re.search(r"\b(?:this|the) weekend\b", g, re.I)
            and not clock
            and dt.date.fromisoformat(day).weekday() == 5
        )
        return event(
            world,
            calendar,
            what,
            day,
            clock,
            us,
            "You told me about it",
            until=until,
            last=(dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat() if weekend else "",
        )
    if (
        re.match(
            r"(?!(?:i|you|he|she|it|this|that|there|what|who|how|why)\b).{3,60}?\s(?:is|are|=)\s.{2,}",
            g,
            re.I,
        )
        and len(g.split()) > 3
    ):
        world.change(
            "create", "desk:note", {"title": cap(g[:70]), "text": cap(g)}, "So you can ask me later"
        )
        return "I'll keep this as a note, so you can ask me about it later."
    return None


def shopping(world: Rehearsal, parts: list[str]) -> str:
    have = {i["title"].lower() for i in world.list("desk", "item") if not i["got"]}
    for t in (
        cap(re.sub(r"^(a|an|the|some|more)\s+", "", t.strip(), flags=re.I))
        for t in parts
        if t.strip()
    ):
        if t.lower() not in have:
            world.change("create", "desk:item", {"title": t}, "You asked for it")
    return "On your shopping list." if world.changes else "That's already on the list."


def event(
    world: Rehearsal,
    calendar: str,
    what: str,
    day: str,
    clock: str,
    us: bool,
    why: str,
    last: str = "",
    until: str = "",
    every: str = "",
    stop: str = "",
) -> str:
    """Add an event and mention any clash."""
    at = clock or "00:00"
    end = until if until > at else add_hour(at) if clock else "23:59"
    what = re.sub(r"(?:\s+(?:is|at))*\s+not (?:at )?\d[\d:]*\s*(?:am|pm)?$", "", what, flags=re.I)
    what = re.sub(
        r"^((?!who|what|it|he|she|i\b)[\w-]+) has (?:an? |the |his |her )?",
        r"\1's ",
        what,
        flags=re.I,
    )
    what = re.sub(
        r"\s+(?:is|are) (?:coming|arriving|here|happening)(?: round| over)?$", "", what, flags=re.I
    )
    what = re.sub(
        r"\s+(?:on|at|from|for|this|next|is|are)$|^(?:the|my|our|a|an)\s+|^(?:i|we) have (?:an? |the )?",
        "",
        what,
        flags=re.I,
    ).strip(" ,-")
    what = re.sub(
        r"^(?:i|we) have (?:an? |the )?|^(?:i'm|i am|we're|we are) (?=(?:out|away|off|on|at)\b)",
        "",
        what,
        flags=re.I,
    )
    notes = ""
    if x := re.search(r"\s*,\s*((?:bring|wear|take|don't forget|remember)\b.+)$", what, re.I):
        what, notes = what[: x.start()], cap(x[1])
    d = dt.date.fromisoformat(day)
    busy = (
        [
            e
            for e in say.expand(world.list(calendar, "event"), d, d)
            if not e.get("allday") and e["start"] < f"{day} {end}" and e["end"] > f"{day} {at}"
        ]
        if clock and not last
        else []
    )
    more = (
        {
            **({} if clock else {"allday": True}),
            **({"every": every} if every else {}),
            **({"until": stop} if stop else {}),
        }
        if calendar == "desk"
        else {}
    )
    if calendar != "desk" and not clock:
        at, end = "09:00", "10:00"
    world.change(
        "create",
        f"{calendar}:event",
        {
            "title": cap(what),
            "start": f"{day} {at}",
            "end": f"{last or day} {end}",
            **({"notes": notes} if notes else {}),
            **more,
        },
        why,
    )
    said = f"{cap(what)}, {say.how_often(every) + ' from ' if every else ''}{say.day(day, us)}{f' to {say.day(last, us)}' if last else f' from {say.clock(clock)} to {say.clock(end)}' if until and clock else f' at {say.clock(clock)}' if clock else ''}{f', until {say.day(stop, us)}' if stop else ''}."
    return said + (
        f" It overlaps with {busy[0]['title']}."
        if busy
        else " You're free then."
        if clock and not last and not every and why == "You asked for it"
        else ""
    )


TIDY = re.compile(
    r"(?i)^(?:please |can you |help me )*(?:clean(?: ?up)?|tidy(?: ?up)?|clear ?up|sort(?: ?out)?|declutter)\s+(?:up\s+)?(?:my|the|our)\s+(?:(shopping|grocery)\s+)?(?:(to[- ]?do)s?\s*)?(?:lists?)?\s*[.!]*$"
)


def cleaned(typed: str, world: Rehearsal, today: dt.date) -> str | None:
    m = TIDY.match(typed.strip())
    if not m or not (m[1] or m[2] or re.search(r"(?i)\blists?\b", typed)):
        return None
    kind = "item" if m[1] else "task"
    rows = world.list("desk", kind)
    flag = "got" if kind == "item" else "done"
    seen, off, twice, late = set(), 0, 0, []
    for r in rows:
        key = (" ".join(r["title"].lower().split()), r.get("due", ""))
        if r.get(flag):
            world.change("remove", r["ref"], {}, "You’ve finished with it")
            off += 1
        elif key in seen:
            world.change("remove", r["ref"], {}, "It’s on there twice")
            twice += 1
        else:
            seen.add(key)
            if r.get("due") and r["due"] < today.isoformat() and not r.get("every"):
                world.change("update", r["ref"], {"due": today.isoformat()}, "Its day has passed")
                late.append(r["title"])
    left = len(rows) - off - twice
    name = "thing to buy" if kind == "item" else "to-do"
    count = f"{left} {name if left == 1 else 'things to buy' if kind == 'item' else 'to-dos'} left."
    did = [
        f"took off {off} you’ve {'got' if kind == 'item' else 'finished'}" if off else "",
        f"took off {twice} that {'was' if twice == 1 else 'were'} there twice" if twice else "",
        f"moved {late[0] if len(late) == 1 else f'{len(late)} late ones'} to today" if late else "",
    ]
    did = [d for d in did if d]
    return (
        f"I {' and '.join([', '.join(did[:-1]), did[-1]] if len(did) > 1 else did)}. {count}"
        if did
        else f"Nothing to clean up. {count}"
    )


CLEARS = re.compile(
    r"(?i)\b(?:clear|cancel|free up|wipe|drop|delete|remove|empty)\s+(?:out\s+)?(?:(?:my|the)\s+(?:whole\s+)?(?:day|schedule|calendar|plans|afternoon|morning|evening)|everything|all (?:my|the) (?:plans|events|appointments)|all of (?:it|my plans))\b(?P<when>.*)$"
)


MOVES = re.compile(
    r"(?i)^(?:please |can you )?(?:move|push|shift|switch|reschedule)\s+(?:everything|all (?:my |the )?(?:plans|events|appointments|stuff)|my (?:whole )?(?:day|schedule))\s*(?:on |for |from )?(?P<a>.*?)\s+(?:to|onto|until|till)\s+(?P<b>.+?)[.!]*$"
)


def moved(typed: str, world: Rehearsal, now: dt.datetime, us: bool) -> str | None:
    m = MOVES.match(typed.strip()) if len(typed) < 160 else None
    if not m:
        return None
    try:
        left, a, at = when(tidy(m["a"] or "today"), now, us)
        rest, b, to = when(tidy(m["b"]), now, us)
    except Refused:
        return None
    if left.strip(" ,.") or rest.strip(" ,.") or at or to or not a or not b or a == b:
        return None
    gap, names = dt.date.fromisoformat(b) - dt.date.fromisoformat(a), []
    for e in world.list("desk", "event"):
        day = dt.date.fromisoformat(a)
        if day not in say.days_of(e, day, day):
            continue
        if e.get("every"):
            move_once(world, e, b, "", now, "", us, was=day)
        else:
            s, t = (dt.datetime.fromisoformat(e[k]) + gap for k in ("start", "end"))
            world.change(
                "update",
                e["ref"],
                {"start": f"{s:%Y-%m-%d %H:%M}", "end": f"{t:%Y-%m-%d %H:%M}"},
                "You moved that day",
            )
        names.append(e["title"])
    for t in world.list("desk", "task"):
        if t["due"] == a and not t["done"] and not t.get("every"):
            world.change("update", t["ref"], {"due": b}, "You moved that day")
            names.append(t["title"])
    if not names:
        return f"There’s nothing on {say.day(a, us)} to move."
    listed = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    return f"Moved to {say.day(b, us)}: {listed}."


def cleared(typed: str, world: Rehearsal, now: dt.datetime, us: bool) -> str | None:
    m = CLEARS.search(typed.strip()) if len(typed) < 160 else None
    if (
        not m
        or "everything" in m[0].lower()
        and not re.search(r"(?i)\b(?:on|for|today|tonight|tomorrow|this|next)\b", m["when"])
    ):
        return None
    try:
        _, day, _ = when(tidy(m["when"]) or "", now, us) if m["when"].strip(" .!") else ("", "", "")
        if not day:
            _, day, _ = when(tidy(typed[: m.start()]) or "", now, us)
    except Refused:
        return None
    if not day and re.match(r"(?i)[\s,.!]*(?:please|thanks|today)?[\s.!]*$", m["when"]):
        day = now.date().isoformat()
    if not day:
        return None
    part = re.search(r"(?i)\b(morning|afternoon|evening)\b", typed)
    lo, hi = {
        "morning": ("00:00", "12:00"),
        "afternoon": ("12:00", "17:30"),
        "evening": ("17:00", "24:00"),
    }.get(part[1].lower() if part else "", ("00:00", "24:00"))
    d = dt.date.fromisoformat(day)
    names = []
    for e in world.list("desk", "event"):
        if (
            d not in say.days_of(e, d, d)
            or not e.get("allday")
            and not (e["start"][11:] < hi and e["end"][11:] > lo)
            or part
            and e.get("allday")
        ):
            continue
        if e.get("every"):
            world.change(
                "update", e["ref"], {"skip": [*(e.get("skip") or []), day]}, "You cleared that day"
            )
        else:
            world.change("remove", e["ref"], None, "You cleared that day")
        names.append(e["title"])
    where = f"{say.day(day, us)}" + (f" {part[1].lower()}" if part else "")
    return (
        f"{where} is clear. I took off {', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]}."
        if names
        else f"There’s nothing on {where} to clear."
    )


NEXT = re.compile(
    r"(?:\s*[,;.]\s*(?:and |also |then )*|\s+(?:and|also|then) (?:also )?)(?=(?:we're|we are|i'm|i am) (?:(?:all |almost |nearly )?out of|(?:running )?low on)\b|we need (?!to)|remind me\b|remember to\b|(?:i|we) (?:need|have) to\b|(?:buy|add|move|cancel|skip|call|book|delete|remove)\s)",
    re.I,
)


def several(goal: str, world: Rehearsal, now: dt.datetime, us: bool) -> str | None:
    parts = (
        [p.strip(" ,;.") for p in NEXT.split(goal)] if len(goal) < 300 and "\n" not in goal else []
    )
    if len(parts) < 2 or any(len(p) < 4 for p in parts):
        return None

    def one(p, w):
        return understand(p, w, now, us) or guess(p, w, now, us)

    try:
        for p in parts:
            trial = Rehearsal(world.apps, p)
            if (
                not one(p, trial)
                or not trial.changes
                or any(c["kind"] == "note" for c in trial.changes)
            ):
                return None
        return " ".join(one(p, world) for p in parts)
    except Refused:
        return None


PAPERS = re.compile(
    r"(?i)^(?:my|our|the|\w+['’]s)?\s*(?:\w+ ){0,2}(?:passport|visa|licen[cs]e|registration|insurance|warranty|membership|permit|green card|certificat\w+|id|lease)\s+(?:expires?|runs? out|(?:is|are) (?:up|due) for renewal|needs? renewing)\b(?!.*\b(?:and|also|then|remind)\b)"
)


def renewal(g: str, world: Rehearsal, now: dt.datetime, us: bool) -> str:
    m = re.match(
        r"(?:my|our|the)?\s*(.+?)\s+(?:expires?|runs? out|renews?|(?:is|are) (?:up|due) for renewal|needs? renewing|ends?)\s+(?:on\s+|in\s+)?(.+)$",
        g,
        re.I,
    )
    if (
        m
        and (d := DATES.search(m.group(2)))
        and (day := date_of(d, now.date(), us))
        and day > now.date()
    ):
        what = m.group(1)
        early = 180 if re.search(r"passport|visa", what, re.I) else 30
        start = max(now.date(), day - dt.timedelta(days=early))
        world.change(
            "create",
            "desk:task",
            {
                "title": f"Renew {what}",
                "due": start.isoformat(),
                "notes": f"Runs out on {say.day(day, us, year=True)}",
            },
            "You told me when it runs out",
        )
        return (
            f"I'll remind you on {say.day(start, us, year=start.year != now.year)}, which leaves {'six months' if early == 180 else 'a month'} to sort it out."
            if start > now.date()
            else "That's close, so I've made it due today."
        )
    return ""


def understand(
    goal: str, world: Rehearsal, now: dt.datetime | None = None, us: bool = False
) -> str | None:
    """Match a request against the built-in rules."""
    if (
        NEXT.search(goal)
        and not world.changes
        and (all_ := several(goal, world, now or dt.datetime.now(), us))
    ):
        return all_
    now, g = now or dt.datetime.now(), tidy(goal)
    calendar = "calendar" if "calendar" in world.apps else "desk"
    g = (
        re.sub(
            r"^(?:pay )?(?:the |my |our )?(rent|mortgage|[a-z' ]{2,30}?\b(?:bill|rent|insurance|fees?|membership|subscription))\s+(?:is\s+)?(\d[\d,]*(?:\.\d\d)?)\b(?!\s*(?:am|pm|:|st|nd|rd|th|days|weeks|/))(?=.*\b(?:due|by|on|month|week|year)\b)",
            lambda m: (
                f"{m[1] if re.search('bill$', m[1], re.I) else m[1]} {next((b['currency'] for b in world.list('desk', 'bill') if b['currency']), '$' if us else '£')}{m[2]}"
            ),
            g,
            flags=re.I,
        )
        if len(g) < 120
        else g
    )
    if (
        re.match(r"(?i)(?:rent|mortgage)\b.*[£$€]\d.*\bon the \d", g)
        and len(g) < 120
        and not re.search(PER, g, re.I)
    ):
        g += " every month"
    if (
        len(g) < 200
        and "\n" not in g
        and (done := halves(g, world, now, us) or spent(g, world, now, us))
    ):
        return done
    if len(g) < 200 and "\n" not in g and (done := shapes(g, world, now, us, calendar)):
        return done
    if len(g) < 200 and "\n" not in g and (done := alter(g, world, now, us, calendar)):
        return done
    if (
        (m := re.match(r"(?:buy|get|pick up)\s+(.+)\s+(?:by|before|for)\s+(.+)$", g, re.I))
        and (day := when(f"x by {m[2]}", now, us))
        and day[1]
        and day[0] in ("x", "x by", "x before")
    ):
        world.change(
            "create",
            "desk:task",
            {"title": cap(re.sub(r"\s+(?:by|before)\s+.*$", "", g[: m.end(1)])), "due": day[1]},
            "It has a date to be done by",
        )
        return f"I'll remind you on {say.day(day[1], us)}."
    if m := re.match(
        r"(?:add|put)\s+(.+?)\s+(?:to|on|in)\s+(?:the |my |our )?calendar\b,?\s*(.*)$", g, re.I
    ):
        g = f"{m[1]} {m[2]}".strip()
    if m := re.match(
        r"(.+?)\s+at\s+(\d{1,2}(?::\d\d)?\s*(?:am|pm))\s+and\s+(?:at\s+)?(\d{1,2}(?::\d\d)?\s*(?:am|pm))\s+(?:every ?day|daily|each day)$",
        re.sub(r"^remind me to\s+", "", g, flags=re.I),
        re.I,
    ):
        for t in (m[2], m[3]):
            c = when(f"x at {t}", now, us)[2]
            world.change(
                "create",
                "desk:task",
                {
                    "title": cap(m[1]),
                    "due": str(now.date() + dt.timedelta(days=c <= f"{now:%H:%M}")),
                    "time": c,
                    "every": "day",
                },
                "You asked for a reminder",
            )
        return f"I'll remind you at {say.clock(world.changes[-2]['fields']['time'])} and {say.clock(world.changes[-1]['fields']['time'])} every day."
    if (
        m := re.match(
            r"(?:add|put)\s+(.+?)(?:\s+(?:to|on)\s+(?:the |my |our )?(?:shopping |grocery )?list)?$",
            g,
            re.I,
        )
    ) and (
        re.search(r"\blist$", g, re.I)
        or all(SHOP.search(t) for t in re.split(r",|\band\b|&", m.group(1)) if t.strip())
    ):
        return shopping(world, re.split(r",|\band\b|&", m.group(1)))
    if m := re.match(
        r"(?:remember|note|keep in mind)(?: that)?\s+(.+?\s(?:is|are|isn't|aren't|can't|likes?|hates?|loves?|needs?)\s.+)$",
        g,
        re.I,
    ):
        world.change(
            "create",
            "desk:note",
            {"title": cap(m.group(1)[:70]), "text": cap(m.group(1))},
            "You asked me to remember it",
        )
        return "I'll remember that."
    if m := re.match(
        r"(?:we're |we are |i'm |i am |we've |i've )?(?:(?:running |getting |nearly |almost |very )*low on|(?:nearly|almost|just about) out of|(?:just )?run out of|need (?:some )?more)\s+(.{2,60})$",
        g,
        re.I,
    ) or re.match(
        r"(?:the |our )?(.{2,30}?)\s+(?:is|are)\s+(?:running|nearly|almost|getting)\s+(?:low|out|gone)$",
        g,
        re.I,
    ):
        return shopping(world, re.split(r",|\band\b|&", m[1]))
    if m := re.match(
        r"(?:my |the |our )?(.{2,40}?)\s+(?:is |costs? |will be )?([£$€])\s?([\d,]+(?:\.\d\d)?),?\s+(?:is )?due\s+(.+)$",
        g,
        re.I,
    ):
        if day := when(m[4], now, us)[1]:
            world.change(
                "create",
                "desk:bill",
                {
                    "title": cap(m[1]),
                    "amount": float(m[3].replace(",", "")),
                    "currency": m[2],
                    "due": day,
                },
                "You told me about it",
            )
            return f"{cap(m[1])}, {m[2]}{float(m[3].replace(',', '')):,.2f}, due {say.day(day, us)}. I never pay anything myself."
    if m := re.match(r"i need\s+(?!to\b)(?:an? |some )?(.+)$", g, re.I):
        if SHOP.search(m.group(1)):
            return shopping(world, re.split(r",|\band\b|&", m.group(1)))
        g = "remember to find " + re.sub(r"^i need\s+", "", g, flags=re.I)
    if m := re.match(r"(.+?)\s+twice a day$", re.sub(r"^remind me to\s+", "", g, flags=re.I), re.I):
        for t in ("09:00", "21:00"):
            world.change(
                "create",
                "desk:task",
                {
                    "title": cap(m.group(1)),
                    "due": say.next_due("", "day", now.date()),
                    "time": t,
                    "every": "day",
                },
                "You asked for a reminder",
            )
        return "I'll remind you at 9am and 9pm every day, starting tomorrow."
    m = re.match(
        r"(?:please\s+)?(?:buy|get some|pick up|we need|we're out of|we are out of|shopping:?)\s+(.+)$|(?:please\s+)?(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:the\s+|my\s+|our\s+)?(?:shopping|grocery)(?: list)?$",
        g,
        re.I,
    )
    if m and not (
        g.lower().startswith("pick up")
        and (
            re.search(
                r"dry.?cleaning|laundry|kids?|child|parcel|package|prescription|from|son|daughter|car\b",
                g,
                re.I,
            )
            or when(g, now, us)[1]
        )
    ):
        return shopping(world, re.split(r",|\band\b|&", m.group(1) or m.group(2)))
    m = re.search(r"([£$€])\s?([\d,]+(?:\.\d\d?)?)", g) or re.search(r"()\b(\d+\.\d\d)\b", g)
    if (
        m
        and (per := re.search(PER, g, re.I))
        and not re.search(r"\b(remind|note|refund)\b", g, re.I)
    ):
        every = (
            per.group(1)
            or {"weekly": "week", "monthly": "month", "quarterly": "quarter"}.get(
                (per.group(2) or "").lower(), "year"
            )
        ).lower()
        left = re.sub(PER, " ", g.replace(m.group(0), " "), flags=re.I)
        n = re.search(r"\bon the (\d{1,2})(?:st|nd|rd|th)?\b(?:\s+of)?", left, re.I)
        due = ""
        if n and 1 <= int(n.group(1)) <= 31:
            left, d = (
                left.replace(n.group(0), " "),
                say.following(
                    now.date().replace(day=1) - dt.timedelta(days=1), "month", int(n.group(1))
                ),
            )
            due = (d if d >= now.date() else say.following(d, "month", int(n.group(1)))).isoformat()
        what, day, _ = when(left, now, us)
        what = re.sub(
            r"^(?:i |we )?(?:pay|spend)?\s*(?:for )?(?:my|our|the)?\s*|\s*\b(?:is|are|costs?|for|on|at|due|of|now|:)\s*$",
            "",
            " ".join(what.split()),
            flags=re.I,
        )
        what = re.sub(
            r"\s*\b(?:is|costs?|due|for)$",
            "",
            re.sub(r"^for (?:my |the )?", "", what, flags=re.I),
            flags=re.I,
        ).strip(" ,:-")
        if len(what) > 1:
            v = float(m.group(2).replace(",", ""))
            had = [
                b
                for b in world.list("desk", "bill")
                if not b["paid"] and b["title"].lower() == what.lower()
            ]
            if len(had) == 1:
                new = {
                    k: x
                    for k, x in (("amount", v), ("due", due or day), ("every", every))
                    if x and x != had[0][k]
                }
                if not new:
                    return f"You already have {had[0]['title']} in your bills."
                world.change("update", had[0]["ref"], new, "You told me about it")
                return (
                    f"{had[0]['title']} is {had[0]['currency']}{v:,.2f}"
                    + (f", due {say.day(new['due'], us)}" if "due" in new else "")
                    + " now."
                )
            world.change(
                "create",
                "desk:bill",
                {
                    "title": cap(what),
                    "amount": float(m.group(2).replace(",", "")),
                    "currency": m.group(1)
                    or next(
                        (b["currency"] for b in world.list("desk", "bill") if b["currency"]),
                        "$" if us else "£",
                    ),
                    "due": due or day,
                    "every": every,
                },
                "You told me about it",
            )
            return "I'll keep it with your bills. I never pay anything myself."
    if did := renewal(g, world, now, us):
        return did
    if (again := say.repeats(g, now.date())) and not re.search(
        r"\bbill\b.*[£$€]|birthday", g, re.I
    ):
        left, every, first, hint = again
        stop = ""
        if e := re.search(
            r"\s*,?\s*\b(?:until|till|through|ending(?: on)?|ends(?: on)?)\s+(.+)$", left, re.I
        ):
            stop, left = (
                when(e.group(1), now, us)[1] or month_end(e.group(1), now),
                left[: e.start()],
            )
        what, day, clock = when(
            re.sub(
                r"^(?:please\s+)?(?:remind me (?:to|about)|remember to|i need to)\s+",
                "",
                left,
                flags=re.I,
            ),
            now,
            us,
        )
        if m := re.search(r"\bon the (\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?\b", what, re.I):
            n = int(m.group(1))
            what = (what[: m.start()] + what[m.end() :]).strip()
            first = (
                say.following(now.date().replace(day=1) - dt.timedelta(days=1), "month", n)
                if 1 <= n <= 31
                else None
            )
            if first and first < now.date():
                first = say.following(first, "month", n)
        what = re.sub(
            r"^(?:please\s+)?(?:remind me\s+(?:to|about)|remember to|to|add(?:\s+an?)?(?=\s+\S+\s+\S))\s+",
            "",
            what,
            flags=re.I,
        ).strip(" ,")
        what = re.sub(r"(?i)\s+(?:at |in the )?(?:night|morning|afternoon|evening)$", "", what)
        if len(what) > 2:
            clock = clock or hint
            first = first or now.date()
            if clock and first == now.date() and clock <= f"{now:%H:%M}":
                first = say.following(first, every)
            due = day or first.isoformat()
            if (
                MEET.search(what)
                and (not VERB.match(what) or re.match(r"book club", what, re.I))
                and not re.match(r"(?:please\s+)?(?:remind|remember|don't forget)", g, re.I)
            ):
                return event(
                    world,
                    calendar,
                    what,
                    due,
                    clock,
                    us,
                    "You told me about it",
                    every=every,
                    stop=stop,
                )
            world.change(
                "create",
                "desk:task",
                {"title": cap(what), "due": due, "time": clock, "every": every},
                "You asked for a reminder",
            )
            return f"I'll remind you {say.how_often(every)}{' at ' + say.clock(clock) if clock else ''}, starting {'today' if due == now.date().isoformat() else 'tomorrow' if due == (now.date() + dt.timedelta(days=1)).isoformat() else say.day(due, us)}."
    m = re.match(r"(.+?)(?:'s|s'|s’|’s)?\s+birthday\s*(?:is|:)?\s*(?:on\s+)?(.+)$", g, re.I)
    if m and re.match(
        r"(?i)(?:order|buy|get|book|plan|bake|make|send|call|text|pick|find|bring|wrap|organi[sz]e|remind|pay)\b.* ",
        m[1],
    ):
        m = None
    if m and (d := DATES.search(m.group(2))) and (day := date_of(d, now.date(), us)):
        who = cap(re.sub(r"^(my|our)\s+", "", m.group(1), flags=re.I))
        born = (
            day.isoformat()
            if re.search(r"\b(19|20)\d\d\b", d.group(0)) and day.year < now.year
            else day.isoformat()[5:]
        )
        world.change(
            "create",
            "desk:person",
            {"name": who, "birthday": born},
            "So I can remind you in good time",
        )
        return f"I'll remember {who}'s birthday."
    m = re.match(r"(.+?\bbill)\b.*?([£$€])\s?([\d,]+(?:\.\d\d)?)(.*)$", g, re.I)
    if m:
        day = when(m.group(4), now, us)[1]
        world.change(
            "create",
            "desk:bill",
            {
                "title": cap(m.group(1)),
                "amount": float(m.group(3).replace(",", "")),
                "currency": m.group(2),
                "due": day,
            },
            "You told me about it",
        )
        return "I'll keep an eye on it. I never pay anything myself."
    m = re.match(
        r"(?:(?:my|our|a|the)\s+)?((?:holiday|vacation|trip|flight|dentist|doctor|hospital|vet|haircut|party|wedding|parents'? evening|appointment|interview|gym|class|match|game|concert)\b.*)$",
        g,
        re.I,
    )
    if m and (DATE.search(g) or DATES.search(g)):
        dates = [x for x in (date_of(d, now.date(), us) for d in DATES.finditer(g)) if x]
        own, until = span(m.group(1))
        what, day, clock = when(own, now, us)
        last = dates[1].isoformat() if len(dates) > 1 and dates[1] > dates[0] else ""
        if last:
            what = re.sub(r"\s*\b(from|to|until|till)\b.*$", "", what, flags=re.I)
        return event(world, calendar, what, day, clock, us, "You told me about it", last, until)
    m = re.match(
        r"(?:remind me|remember to|don't (?:let me )?forget|i (?:need|have|must|should|gotta|got to|ought) ?(?:to)?|to-?do:?|task:?|add (?:a )?(?:task|to-?do|reminder)(?: to)?:?|set (?:a )?reminder)\b:?\s*(.+)",
        g,
        re.I | re.S,
    )
    if m:
        what, day, clock = when(m.group(1), now, us)
        what = re.sub(r"^(?:(?:to|about|that|for|the)(?:\s+|$))+", "", what, flags=re.I)
        if not what:
            return None
        if clock and not day:
            day = (now.date() + dt.timedelta(days=clock <= f"{now:%H:%M}")).isoformat()
        world.change(
            "create",
            "desk:task",
            {"title": cap(what), "due": day, "time": clock},
            "You asked for a reminder",
        )
        if clock and day == now.date().isoformat() and clock <= f"{now:%H:%M}":
            raise Refused(f"{say.clock(clock)} has already gone today. Which day did you mean?")
        return f"I'll remind you{(' today' if day == now.date().isoformat() else f' on {say.day(day, us)}') if day else ''}{f' at {say.clock(clock)}' if clock else ''}."
    m = re.match(
        r"(?:please\s+)?(?:note(?: down)?:?|write down:?|jot down:?)\s+(.+)", g, re.I | re.S
    )
    if m:
        text = m.group(1).strip()
        world.change(
            "create",
            "desk:note",
            {"title": cap(text.splitlines()[0][:70]), "text": text},
            "You asked for a note",
        )
        return "I'll keep a note."
    m = re.match(
        r"(?:please\s+)?(?:schedule|book|meet(?:ing)?(?: with)?|block(?: out)?|call with|lunch with|dinner with|coffee with)\s+(.+)",
        g,
        re.I | re.S,
    )
    if m:
        own = g if re.match(r"(meet|call|lunch|dinner|coffee)", g, re.I) else m.group(1)
        own, until = span(own)
        what, day, clock = when(own, now, us)
        if not clock:
            return None
        day = (
            day
            or (
                now.date() if clock > f"{now:%H:%M}" else now.date() + dt.timedelta(days=1)
            ).isoformat()
        )
        return event(world, calendar, what, day, clock, us, "You asked for it", until=until)
    m = re.match(
        r"(close|reopen|label|unlabel|assign)\s+(?:issue\s+)?#?(\d+)(?:\s+(?:as|to|with)?\s*(.+))?$",
        g,
        re.I,
    )
    if m and "github" in world.apps:
        verb, number, rest = m.group(1).lower(), m.group(2), (m.group(3) or "").strip()
        rows = [
            i for i in world.list("github", "issue", state="all") if i["ref"].endswith("/" + number)
        ]
        if len(rows) != 1:
            raise Refused(f"I found {len(rows) or 'no'} GitHub issues numbered {number}")
        issue = rows[0]
        if verb in ("close", "reopen"):
            fields = {"state": "closed" if verb == "close" else "open"}
        elif not rest:
            return None
        elif verb == "assign":
            fields = {"assignees": sorted({*issue["assignees"], rest.lstrip("@")})}
        else:
            tags = {t.strip() for t in re.split(r",| and ", rest) if t.strip()}
            fields = {
                "labels": sorted(
                    set(issue["labels"]) | tags if verb == "label" else set(issue["labels"]) - tags
                )
            }
        world.change("update", issue["ref"], fields, "You asked for it")
        return f"“{issue['title']}”."
    return None
