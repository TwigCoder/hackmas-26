from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import re
import time

from . import ahead, money, plain, reader, receipts, say
from .ai import Away
from .mind import similar
from .world import Refused

ANSWERS = 0.004
A_DAY = 40
EMPTY = set(
    "what when where who which how why did does do is are was were has have can could will would should we i my our me you the a an of for to in on at it there any much many need get got".split()
)


def _bare(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def passages(title: str, text: str) -> list[str]:
    out: list[str] = []
    top = next((line.strip() for line in text.split("\n") if line.strip()), "")
    heads = {_bare(title)} | (
        {_bare(top)} if len(top.split()) < 7 and not re.search(r"[.!?:,\d]$|\d", top) else set()
    )
    for s in reader.sentences(text):
        if len(s) < 4 or _bare(s) in heads:
            continue
        if out and (len(out[-1]) < 60 or len(s) < 25) and len(out[-1]) + len(s) < 240:
            out[-1] += (" " if re.search(r"[.!?:]$", out[-1]) else ". ") + s
        else:
            out.append(s[:600])
    return out[:80]


def keep(m, title: str, text: str) -> str:
    _id = (
        "pp-" + hashlib.sha256(re.sub(r"\s+", " ", text).strip().lower().encode()).hexdigest()[:12]
    )
    if not text.strip() or m.journal.get(f"papers/{_id}"):
        return _id
    m.journal.set(
        f"papers/{_id}", {"id": _id, "title": title, "text": text[:60_000], "at": time.time()}
    )
    for n, p in enumerate(passages(title, text)):
        m.mind.remember("paper", f"{title}: {p}", said=p, title=title, paper=_id, n=n)
    return _id


def listed(m) -> list[dict]:
    rows = [m.journal.get(n) for n in m.journal.names("papers/")]
    return sorted(
        ({**{k: r[k] for k in ("id", "title", "at")}, "gist": r.get("gist", "")} for r in rows),
        key=lambda r: -r["at"],
    )


def forget(m, _id: str) -> None:
    m.mind.forget_paper(_id)
    m.journal.drop(f"papers/{_id}")


WHEN = re.compile(
    r"\b(today|tonight|tomorrow|this week|next week|this weekend|this month|next month|coming up|(?:on )?(?:this |next )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
    re.I,
)
WHAT = re.compile(
    r"^(?:so )?(?:what(?:'?s|’s| is| do i have| do we have| have (?:i|we) got| are we doing| am i doing)?|anything|do (?:i|we) have anything|am i|are we)\b.{0,30}?\b(on|due|happening|planned|coming up|doing|have|got|to do|to pay|owe|bills?|tasks?|free|busy)\b",
    re.I,
)


PARTS = {
    "morning": ("00:00", "12:00"),
    "afternoon": ("12:00", "17:30"),
    "evening": ("17:00", "24:00"),
    "night": ("17:00", "24:00"),
    "tonight": ("17:00", "24:00"),
}
SHOW = re.compile(
    r"^(?:show|list|tell|give)(?: me| us)?\s+(?:all |about )?(?:my|our|the)\s+(bills?|to-?dos?|tasks?|calendar|agenda|schedule|day|week|weekend)\b(.*)$|^how(?:'s|’s|s| is| does)\s+(?:my\s+|our\s+)?(day|week|weekend|schedule|calendar|month|today|tomorrow|(?:this|next) (?:week|weekend|month)|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b(.*)$|^any\s+(bills|plans|to-?dos|tasks)\b(.*)$",
    re.I,
)


def agenda(m, q: str) -> dict | None:
    """Answer a question about a day or week."""
    todo = None
    if s := SHOW.match(q):
        what, more = next((s[n].lower(), s[n + 1]) for n in (1, 3, 5) if s[n])
        day = WHEN.search(more)
        q = (
            f"what bills are due {day[0] if day else ''}".strip()
            if "bill" in what
            else "what's on "
            + (
                day[0]
                if day
                else {
                    "day": "today",
                    "week": "this week",
                    "weekend": "this weekend",
                    "month": "this month",
                }.get(what, what if WHEN.fullmatch(what) else "coming up")
            )
        )
        todo = re.match("to-?do|task", what)
    if x := re.search(
        r"(?i)\b(?:before|by|until|till)\s+(?:the\s+)?end of (?:the |this )?(week|month|year)\b", q
    ):
        today = m.clock().date()
        last = {
            "week": today + dt.timedelta(days=6 - today.weekday()),
            "month": say.following(today.replace(day=1), "month") - dt.timedelta(days=1),
            "year": dt.date(today.year, 12, 31),
        }[x[1].lower()]
        if (last - today).days <= 62 and re.match(r"(?i)what|anything|show|list", q):
            desk, a, b = m.apps["desk"], str(today), str(last)
            rows = (
                [
                    {
                        "when": e["start"][:10],
                        "time": "" if e.get("allday") else e["start"][11:],
                        "kind": "event",
                        "title": e["title"],
                        "note": e.get("place", ""),
                    }
                    for e in say.expand(desk.list("event"), today, last)
                    if e["start"][:10] >= a
                ]
                + [
                    {
                        "when": t["due"],
                        "time": t.get("time", ""),
                        "kind": "task",
                        "title": t["title"],
                        "note": "",
                    }
                    for t in desk.list("task")
                    if not t["done"] and t["due"] and t["due"] <= b
                ]
                + [
                    {
                        "when": t["due"],
                        "time": "",
                        "kind": "bill",
                        "title": t["title"],
                        "note": f"{t['currency']}{t['amount']:,.2f}",
                    }
                    for t in desk.list("bill")
                    if not t["paid"] and t["due"] and t["due"] <= b
                ]
            )
            return {
                "question": q,
                "answers": [],
                "how": "yours",
                "papers": 1,
                "say": "",
                "agenda": sorted(rows, key=lambda r: (r["when"], r["time"] or "~")),
                "name": f"before the end of the {x[1].lower()}",
                "money": False,
            }
    if (
        not WHAT.search(q)
        or len(q) > 70
        or re.search(r"\b(list|shopping|menu|bring|wear|for|about)\b", q, re.I)
    ):
        return None
    today, hit = m.clock().date(), WHEN.search(q)
    if not hit and re.search(
        r"(?i)\b(?:left|on|of|with|do) (?:on |for |in )?(?:the|my|our) (?!calendar|schedule|diary|list|agenda|cards|day|week|horizon|books|plate|to-?do)\w+",
        q,
    ):
        return None
    span, name = (today, today + dt.timedelta(days=13)), "in the next two weeks"
    if hit:
        w = hit.group(1).lower()
        monday = today - dt.timedelta(days=today.weekday())
        if w in ("today", "tonight"):
            span, name = (today, today), "today"
        elif w == "tomorrow":
            span, name = (today + dt.timedelta(days=1),) * 2, "tomorrow"
        elif w == "this week":
            span, name = (
                (today, today + dt.timedelta(days=6)),
                "in the next seven days",
            )
        elif w == "next week":
            span, name = (
                (monday + dt.timedelta(days=7), monday + dt.timedelta(days=13)),
                "next week",
            )
        elif w == "this weekend":
            span, name = (
                (max(today, monday + dt.timedelta(days=5)), monday + dt.timedelta(days=6)),
                "this weekend",
            )
        elif w == "this month":
            span, name = (
                (today, say.following(today.replace(day=1), "month") - dt.timedelta(days=1)),
                "this month",
            )
        elif w == "next month":
            first = say.following(today.replace(day=1), "month")
            span, name = (first, say.following(first, "month") - dt.timedelta(days=1)), "next month"
        elif hit.group(2):
            d = today + dt.timedelta(
                days=(say.DAYS.index(hit.group(2).lower()) - today.weekday()) % 7
            )
            if re.match(r"(?i)(?:on )?next ", hit[0]) and (d - today).days < 7 - today.weekday():
                d += dt.timedelta(days=7)
            span, name = (d, d), f"on {say.day(d, m.us)}"
    part = re.search(r"\b(morning|afternoon|evening|night|tonight)\b", q, re.I)
    free = re.search(r"\b(?:free|busy|available)\b", q, re.I)
    a, b, rows, desk = span[0].isoformat(), span[1].isoformat(), [], m.apps["desk"]
    bills = re.search(r"\b(bills?|pay|owe)\b", q, re.I)
    if not bills:
        events = say.expand(
            desk.list("event") + (m.apps["calendar"].list("event") if "calendar" in m.apps else []),
            *span,
        )
        rows += [
            {
                "when": e["start"][:10],
                "time": "" if e.get("allday") else e["start"][11:],
                "kind": "event",
                "title": e["title"],
                "note": e.get("place", ""),
            }
            for e in events
            if e["start"][:10] <= b and e["end"][:10] >= a
        ]
        rows += [
            {
                "when": t["due"],
                "time": t.get("time", ""),
                "kind": "task",
                "title": t["title"],
                "note": "",
            }
            for t in desk.list("task")
            if not t["done"]
            and t["due"]
            and (a <= t["due"] <= b or t["due"] < a == today.isoformat())
        ]
        for p in desk.list("person"):
            for y in {span[0].year, span[1].year}:
                try:
                    d = dt.date(y, int(p["birthday"][-5:-3]), int(p["birthday"][-2:])).isoformat()
                except ValueError:
                    continue
                if a <= d <= b:
                    rows.append(
                        {
                            "when": d,
                            "time": "",
                            "kind": "person",
                            "title": f"{p['name']}'s birthday",
                            "note": "",
                        }
                    )
    rows += [
        {
            "when": x["due"],
            "time": "",
            "kind": "bill",
            "title": x["title"],
            "note": f"{x['currency']}{x['amount']:,.2f}",
        }
        for x in desk.list("bill")
        if not x["paid"] and x["due"] and (a <= x["due"] <= b or x["due"] < a == today.isoformat())
    ]
    say_ = ""
    if todo:
        rows = [r for r in rows if r["kind"] == "task"]
    if part and span[0] == span[1] and not bills:
        if name.startswith("on "):
            name = f"on {span[0]:%A}"
        lo, hi = PARTS[part[1].lower()]
        name += "" if part[1].lower() == "tonight" else f" {part[1].lower()}"
        name = (
            "tonight"
            if name in ("today night", "today") and part[1].lower() in ("night", "tonight")
            else f"this {part[1].lower()}"
            if name.startswith("today ")
            else name
        )
        ends = {
            (e["start"][:10], e["title"]): e["end"][11:]
            if e["end"][:10] == e["start"][:10]
            else "24:00"
            for e in events
        }
        rows = [
            r
            for r in rows
            if r["kind"] == "event"
            and (
                not r["time"] or r["time"] < hi and ends.get((r["when"], r["title"]), "24:00") > lo
            )
            or r["kind"] == "task"
            and lo <= (r["time"] or "") < hi
        ]
    if free and span[0] == span[1]:
        rows = [r for r in rows if r["kind"] == "event"]
        busy = re.search(r"\bbusy\b", q, re.I)
        say_ = (
            f"{'No' if busy else 'Yes'}, nothing’s on {name}."
            if not rows
            else f"{'Yes' if busy else 'Not all of it' if not part else 'No'}, there’s {'something' if len(rows) == 1 else f'{len(rows)} things'} on {name}."
        )
        say_ = say_.replace("on on ", "on ")
    return {
        "question": q,
        "answers": [],
        "how": "yours",
        "papers": 1,
        "say": say_,
        "agenda": sorted(rows, key=lambda r: (r["when"], r["time"] or "~")),
        "name": name,
        "money": bool(bills),
    }


def yours(m) -> list[dict]:
    """Describe the calendar, tasks and people as searchable lines."""
    out, desk = [], m.apps["desk"]

    def day(iso):
        return say.day(iso, m.us)

    def add(text, kind, title, ref=""):
        out.append({"text": text, "said": text, "kind": kind, "title": title, "ref": ref})

    events = desk.list("event")
    if "calendar" in m.apps:
        with contextlib.suppress(Exception):
            events = events + m.apps["calendar"].list("event")
    now = m.clock().date()
    for e in sorted(events, key=lambda e: e["start"]):
        soon = say.expand([e], now, now + dt.timedelta(days=400 if e.get("every") else 4000))
        if not soon:
            continue
        x, where = soon[0], f" at {e['place']}" if e.get("place") else ""
        same, at = x["start"][:10] == x["end"][:10], f", {say.times(x)}" if say.times(x) else ""
        if e.get("every"):
            add(
                f"{e['title']} is {say.how_often(e['every'])}{at}{where}, next on {day(x['start'])}"
                + (f", until {day(e['until'])}" if e.get("until") else "")
                + ".",
                "date",
                e["title"],
                e["ref"],
            )
        else:
            add(
                f"{e['title']} is on {day(x['start'])}{at}{where}."
                if same
                else f"{e['title']} is from {day(x['start'])} to {day(x['end'])}{where}.",
                "date",
                e["title"],
                e["ref"],
            )
    for t in desk.list("task"):
        if not t["done"]:
            add(
                f"To do: {t['title']}"
                + (f", by {day(t['due'])}" if t["due"] else "")
                + (f", every {t['every']}" if t.get("every") else "")
                + ".",
                "task",
                t["title"],
                t["ref"],
            )
    for b in desk.list("bill"):
        if not b["paid"]:
            add(
                say.costs(b["title"], b["currency"], b["amount"])
                + (f" every {b['every']}" if b["every"] else "")
                + (f", due {day(b['due'])}" if b["due"] else "")
                + ".",
                "bill",
                b["title"],
                b["ref"],
            )
    for p in desk.list("person"):
        if p["birthday"]:
            d = dt.date.fromisoformat("2028-" + p["birthday"][-5:])
            add(
                f"{p['name']}'s birthday is "
                + (f"{d:%B} {d.day}" if m.us else f"{d.day} {d:%B}")
                + (f"{',' * m.us} {p['birthday'][:4]}" if len(p["birthday"]) > 5 else "")
                + ".",
                "birthday",
                p["name"],
                p["ref"],
            )
    for n in desk.list("note"):
        add(
            (
                n["text"]
                if n["text"].lower().startswith(n["title"].lower())
                else f"{n['title']}: {n['text']}"
            )[:600],
            "note",
            n["title"],
            n["ref"],
        )
    items = [i["title"] for i in desk.list("item") if not i["got"]]
    if items:
        add("On the shopping list: " + ", ".join(items[:60]) + ".", "list", "Shopping")
    return out


SAME = {
    w: rows[0]
    for rows in (
        "pet dog dogs puppy cat cats kitten pets animal animals".split(),
        "furnace boiler heater heating".split(),
        "car vehicle parking park".split(),
        "technician engineer plumber workman repairman".split(),
        "child children kid kids son daughter".split(),
        "bring pack take".split(),
        "late lateness tardy".split(),
        "phone call ring telephone".split(),
        "cost price fee charge".split(),
        "gym fitness".split(),
        "lunch food meal eat".split(),
    )
    for w in rows
}


def _same(t: str) -> str:
    return re.sub(r"[a-z]+", lambda m: SAME.get(m.group(0), m.group(0)), t.lower())


def _plain(q: str, texts: list[str]) -> list[float]:
    dated = re.sub(r"\b(?:on|by|at)\s*$|\b(?:on|by)\s+(?=$)", "", reader.DATES.sub(" ", q))
    words = " ".join(
        w
        for w in re.findall(r"[\w'’]+", (dated if len(dated.split()) > 2 else q).lower())
        if w not in EMPTY
    )
    return similar(_same(words), [_same(t) for t in texts]) if words else [0.0] * len(texts)


def near(q: str, rows: list[dict]) -> list[dict]:
    words = [
        w
        for w in re.findall(r"[a-z]{4,}", reader.DATES.sub(" ", q.lower()))
        if w not in EMPTY
        and w not in ("near", "with", "about", "around", "that", "this", "from", "service")
    ]
    return [
        {k: v for k, v in r.items() if k != "text"}
        for r in rows
        if any(re.search(rf"\b{w}", r["text"].lower()) for w in words)
    ][:3]


def suits(q: str) -> set[str]:
    q = re.sub(r"^(?:so|and|ok|hey|marley|please)[, ]+", "", q.strip(), flags=re.I)
    if re.search(r"\bhow much\b|\bcosts?\b|\bprice\b|\bowe\b|\bpay(?:ing)?\b", q, re.I):
        return {"paper", "note", "bill"}
    if re.search(r"\b(?:bring|pack|need|buy|get)\b", q, re.I):
        return {"paper", "note", "task", "list"}
    if re.match(r"(?:when|what (?:day|date|time)|how long)\b", q, re.I):
        return {"paper", "note", "date", "task", "bill", "birthday"}
    if re.match(
        r"(?:can|could|may|should|must|am i|are we|do i|do we|does|will|would|where|who|why|how)\b|(?:is|are) (?:it|there|\w+(?: \w+)?) (?:ok|okay|allowed|safe|any)\b",
        q,
        re.I,
    ):
        return {"paper", "note"}
    return {"paper", "note", "date", "task", "bill", "birthday", "list"}


def _who(s: str) -> str:
    return re.sub(r"[’']s$", "", s.lower().strip())


def exact(m, q: str) -> dict | None:
    """Answer questions that need no search."""
    desk, today, out = m.apps["desk"], m.clock().date(), None
    if x := re.match(r"(?i)(?:when(?:['’]?s| is)|what (?:day|date) is) (.{3,30}?)\??$", q.strip()):
        left, day, _ = (
            plain.when(f"on {x[1]}", m.clock(), m.us)
            if plain.FEASTS.search(f"on {x[1]}")
            else ("x", "", "")
        )
        if day and not left:
            return {
                "question": q,
                "answers": [
                    {
                        "said": f"{x[1][:1].upper() + x[1][1:]} is {say.day(day, m.us)}.",
                        "kind": "",
                        "title": "",
                        "ref": "",
                    }
                ],
                "related": [],
                "how": "yours",
                "papers": 0,
            }
    if x := re.match(r"how old (?:is|will|does) (.+?)(?: (?:be|turn|now).*)?\??$", q, re.I):
        who = next(
            (
                p
                for p in desk.list("person")
                if p["name"].lower() == re.sub(r"^(?:my|our)\s+", "", x[1].lower())
                and len(p["birthday"]) == 10
            ),
            None,
        )
        if who:
            b = dt.date.fromisoformat(who["birthday"])
            age = today.year - b.year - ((today.month, today.day) < (b.month, b.day))
            out = (
                f"{who['name']} is {age}, and turns {age + 1} on {b.strftime('%B')} {b.day}."
                if m.us
                else f"{who['name']} is {age}, and turns {age + 1} on {b.day} {b.strftime('%B')}.",
                "birthday",
                who["name"],
            )
    elif re.match(
        r"what(?:'s|’s| is| do (?:i|we)| should (?:i|we))?\s+(?:(?:still )?(?:need|have) (?:to (?:buy|get|pick up)\b(?: (?:at|from) (?:the )?(?:store|shops?|supermarket|market))?|(?:at|from) (?:the )?(?:store|shops?|supermarket|market))|(?:left )?(?:on|in) (?:the |my |our )?(?:shopping|grocery)(?: list)?)\W*$",
        q,
        re.I,
    ):
        items = [i["title"] for i in desk.list("item") if not i["got"]]
        out = (
            (
                "On the shopping list: " + ", ".join(items[:60]) + "."
                if items
                else "Your shopping list is empty."
            ),
            "list" if items else "none",
            "Shopping",
        )
    elif re.match(
        r"who(?:se|'s|’s|s) (?:birthday|bday) is (?:it )?(?:next|coming up|soon)|when(?:'s| is) the next birthday",
        q,
        re.I,
    ):
        rows = sorted(
            (
                min(
                    d
                    for y in (today.year, today.year + 1)
                    if (d := f"{y}-{p['birthday'][-5:]}") >= today.isoformat()
                ),
                p["name"],
            )
            for p in desk.list("person")
            if p.get("birthday")
        )
        out = (
            (
                f"{rows[0][1]}, on {say.day(rows[0][0], m.us)}."
                if rows
                else "I don’t have anyone’s birthday yet."
            ),
            "birthday" if rows else "none",
            rows[0][1] if rows else "Birthdays",
        )
    elif re.match(
        r"what(?:'s|’s| is| are we having) for (?:dinner|tea|supper)(?: tonight| today| (?P<t>tomorrow))?\??$",
        q,
        re.I,
    ):
        d = today + dt.timedelta(days="tomorrow" in q.lower())
        word = "tomorrow" if d > today else "tonight"
        e = next(
            (
                e
                for e in say.expand(desk.list("event"), d, d)
                if e["title"].lower().startswith("dinner")
            ),
            None,
        )
        out = (
            (
                f"{e['title'].split(': ', 1)[-1]}, {word}."
                if e
                else f"Nothing’s planned for {word}. Type “plan the dinners” and I’ll plan the week."
            ),
            "date" if e else "none",
            "Dinner",
        )
    elif x := re.match(
        r"(?:when(?:'s|’s|s| is)|what day is) (?:my |our )?(.+?)(?:'s|’s|s)? (?:birthday|bday)\b.*$",
        q,
        re.I,
    ):
        if not any(
            _who(x[1]) == _who(p["name"]) or _who(x[1]) in p["name"].lower().split()
            for p in desk.list("person")
        ) and not any(
            "birthday" in r["said"].lower() and x[1].lower() in r["said"].lower()
            for r in m.mind.all("paper")
        ):
            n = x[1][:1].upper() + x[1][1:]
            out = (
                f"I don’t have {n}’s birthday yet. Type “{n}’s birthday is” and the date, and I’ll remember it.",
                "none",
                "",
            )
    elif x := re.match(
        r"how (?:many (days|weeks|sleeps)|long)(?: is it| are there| do i have| have i got| left)? (?:until|till|til|to|before) (?:my |our |the )?(.+?)\??$",
        q,
        re.I,
    ):
        words = set(re.findall(r"[a-z0-9]{3,}", x[2].lower())) - {"the", "and", "next", "our"}
        rows = [
            (e["start"][:10], e["title"], "date")
            for e in say.expand(desk.list("event"), today, today + dt.timedelta(days=400))
            if e["start"][:10] >= today.isoformat()
        ] + [
            (t["due"], t["title"], "task")
            for k in ("task", "bill")
            for t in desk.list(k)
            if t["due"] >= today.isoformat() and not t.get("done") and not t.get("paid")
        ]
        for p in desk.list("person"):
            rows.append(
                (
                    min(
                        d
                        for y in (today.year, today.year + 1)
                        if (d := f"{y}-{p['birthday'][-5:]}") >= today.isoformat()
                    ),
                    f"{p['name']}’s birthday",
                    "birthday",
                )
            )
        hit = min(
            (
                r
                for r in rows
                if words
                and words
                <= set(
                    re.findall(r"[a-z0-9]{3,}", r[1].lower().replace("’s", "").replace("'s", ""))
                )
                | {"birthday"} & set(r[1].lower().split())
            ),
            default=None,
        )
        if not hit:
            from .plain import when

            try:
                rest, d, _ = when(f"on {x[2]}", m.clock(), m.us)
            except Refused:
                rest, d = x[2], ""
            if d and len(rest) < 4:
                hit = (d, x[2][:1].upper() + x[2][1:], "none")
        if hit:
            n = (dt.date.fromisoformat(hit[0]) - today).days
            weeks = f"{n // 7} week{'s' * (n // 7 != 1)}" + (
                f" and {n % 7} day{'s' * (n % 7 != 1)}" if n % 7 else ""
            )
            out = (
                (
                    f"{hit[1]} is today."
                    if not n
                    else f"{hit[1]} is tomorrow."
                    if n == 1
                    else f"{weeks if (x[1] or '').lower() == 'weeks' and n > 6 else f'{n} days'}. {hit[1] + ' is on ' if hit[2] != 'none' else 'That’s '}{say.day(hit[0], m.us)}."
                ).replace("\n", " "),
                hit[2],
                hit[1],
            )
    elif re.search(r"\bsubscriptions?\b|\bregular (?:bills|payments)\b", q, re.I) and re.match(
        r"(?:how much|what)\b", q, re.I
    ):
        per = {"week": 52 / 12, "month": 1, "quarter": 1 / 3, "year": 1 / 12}
        subs = re.search("subscription", q, re.I)
        HOME = re.compile(
            r"(?i)\b(rent|mortgage|electric\w*|water|gas|internet|council tax|insurance|heating|sewer|trash|loan|phone|utilities|energy|power|daycare|tuition|hoa|dues)\b"
        )
        rows = [
            b
            for b in desk.list("bill")
            if b["every"] in per and not b["paid"] and not (subs and HOME.search(b["title"]))
        ]
        if rows:
            out = (
                f"{rows[0]['currency']}{sum(b['amount'] * per[b['every']] for b in rows):,.2f} a month: "
                + ", ".join(
                    f"{b['title']} {b['currency']}{b['amount']:,.2f}{'' if b['every'] == 'month' else ' a ' + b['every']}"
                    for b in sorted(rows, key=lambda b: -b["amount"])
                )
                + ".",
                "bill",
                "",
            )
    elif x := re.match(
        r"(?:do (?:we|i) (?:have|need)|are we out of|is there|(?:is|are) (?:the )?)\s*(?:any |some |more |the )?([\w ]{3,30}?)(?: on (?:the|my|our)(?: shopping)? list)?\??$",
        q,
        re.I,
    ):
        w = x[1].lower().strip()
        i = next(
            (
                i
                for i in desk.list("item")
                if not i["got"] and w.rstrip("s") == i["title"].lower().rstrip("s")
            ),
            None,
        )
        if i:
            out = f"{i['title']}: on the shopping list, so not bought yet.", "list", "Shopping"
    return out and {
        "question": q,
        "answers": [{"said": out[0], "kind": out[1], "title": out[2], "ref": ""}],
        "related": [],
        "how": "yours",
        "papers": 1,
    }


def ask(m, question: str) -> dict:
    typed = " ".join(question.split())[:300]
    q = _long(typed)
    got = _ask(m, q)
    got["question"] = typed
    return got


def _long(q: str) -> str:
    from .plain import SHORT

    for p, w in SHORT:
        q = p.sub(w, q)
    for a, w in (("sat", "saturday"), ("sun", "sunday")):
        q = re.sub(
            rf"(?i)\b(weather|forecast|rain|snow|free|busy|due|plans|coat|jacket|umbrella|outside|open)\s+{a}\b|\b{a}(?=\s+(?:night|morning|afternoon|evening)\b)",
            lambda m: f"{m[1]} {w}" if m[1] else w,
            q,
        )
    return q


def _ask(m, q: str) -> dict:
    """Search saved letters for an answer."""
    if one := exact(m, q):
        return one
    if sky := ahead.answer(m, q):
        return sky
    if bought := receipts.answer(m, q):
        return bought
    if sums := money.answer(m, q):
        return sums
    if plan := agenda(m, q):
        return plan
    papers = {
        r["id"]: {
            "text": r["text"],
            "said": r["said"],
            "kind": "paper",
            "title": r["title"],
            "paper": r["paper"],
            "at": r["at"],
            "id": r["id"],
        }
        for r in m.mind.all("paper")
    }
    picked = {
        i
        for s, i in sorted(
            zip(_plain(q, [p["text"] for p in papers.values()]), papers, strict=False), reverse=True
        )[:10]
        if s > 0
    }
    how, cloud = "words", m.mind.cloud if m.mind.online else None
    found = {d["_id"]: d.get("by", "") for d in m.mind.find("paper", q)} if cloud and papers else {}
    picked |= set(found) & set(papers)
    mine = yours(m)
    close = (
        {d["ref"].replace("/", ":", 1) for d in m.mind.find("thing", q, 12) if d.get("ref")}
        if cloud and len(mine) > 60
        else set()
    )
    for i, by in found.items():
        if i in papers and by == "meaning" and not _plain(q, [papers[i]["text"]])[0]:
            papers[i]["by"] = "meaning"
    rows = sorted(mine, key=lambda r: r.get("ref") not in close)[:60] + [papers[i] for i in picked]
    scores, today = None, m.clock().date().isoformat()
    spent = m.journal.get("asked") or {}
    if cloud and len(rows) > 1 and spent.get(today, 0) < A_DAY:
        scores = cloud.rerank(q, [{"error": r["text"]} for r in rows])
        if scores is not None:
            how = "meaning"
            m.journal.set("asked", {today: spent.get(today, 0) + 1})
    if m.brain.on and rows:
        marks = scores or _plain(q, [r["text"] for r in rows])
        order = [n for n in sorted(range(len(rows)), key=lambda n: -marks[n]) if marks[n] > 0]
        likely = list(dict.fromkeys(rows[n]["paper"] for n in order if rows[n]["kind"] == "paper"))[
            :3
        ]
        order = [n for n in order if rows[n]["kind"] != "paper"][:12] + [
            n for n in order if rows[n]["kind"] == "paper"
        ][:12]
        have = {rows[n]["said"] for n in order}
        for p in likely:
            more = [r for r in papers.values() if r["paper"] == p and r["said"] not in have][:16]
            rows, order = rows + more, order + list(range(len(rows), len(rows) + len(more)))
        try:
            told = m.brain.answer(q, [rows[n] for n in order])
        except Away:
            told = None
        if told:
            used = [{k: v for k, v in rows[order[n]].items() if k != "text"} for n in told["used"]]
            return {
                "question": q,
                "told": told["said"],
                "answers": used,
                "related": [] if used else near(q, rows),
                "how": "ai",
                "papers": len(listed(m)),
            }

    def hits(r: dict, said: str) -> bool:
        rest = [
            w
            for w in re.findall(r"[a-z]{3,}", reader.DATES.sub(" ", q).lower())
            if w not in EMPTY and w not in r["title"].lower()
        ]
        return not rest or _plain(" ".join(rest), [said])[0] > 0

    least = ANSWERS
    if scores is None:
        scores, least = _plain(q, [r["text"] for r in rows]), 0.09
        scores = [
            x * 0.4 if r["kind"] == "paper" and not hits(r, r["said"]) else x
            for x, r in zip(scores, rows, strict=False)
        ]
    best = max(scores, default=0)
    good = sorted(
        (
            r
            for r in ({**r, "score": round(s, 4)} for r, s in zip(rows, scores, strict=False))
            if r["score"] >= max(least, best * 0.1)
        ),
        key=lambda r: -r["score"],
    )
    out, seen = [], set()
    for r in good:
        if r["said"] not in seen:
            seen.add(r["said"])
            out.append({k: v for k, v in r.items() if k != "text"})
    for r in out:
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z£$€])", r["said"]) if r["kind"] == "paper" else []
        parts = [p for p in parts if _bare(p) != _bare(r["title"])]
        parts = [p for p in parts if hits(r, p)] or parts
        if len(parts) == 1:
            r["said"] = parts[0]
        if len(parts) > 1:
            marks = sorted(zip(_plain(q, parts), parts, strict=False), reverse=True)
            if marks[0][0] > 0.05 and marks[0][0] > 1.5 * marks[1][0]:
                r["said"] = marks[0][1]
    fits = suits(q)
    if re.match(r"(?:where|who)\b", q, re.I):
        fits |= {"date"} if any(e.get("place") for e in m.apps["desk"].list("event")) else set()
    good = [r for r in out if r["kind"] in fits]
    good = [r for r in good if r["score"] >= good[0]["score"] * 0.3]
    return {
        "question": q,
        "answers": good[:3],
        "related": [] if good else out[:3] or near(q, rows),
        "how": how,
        "papers": len(listed(m)),
    }
