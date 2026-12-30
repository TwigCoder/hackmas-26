from __future__ import annotations

import datetime as dt
import re

from . import know, money, say
from .world import Rehearsal


def _d(s):
    return dt.date.fromisoformat(s[:10])


def _flat(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def goes_with(m) -> dict[str, list[str]]:
    runs: dict[str, dict] = {}
    joined = m.journal.get("joined") or {}
    for link in m.journal.links().values():
        if (
            link["op"] == "create"
            and link["status"] == "done"
            and link["app"] == "desk"
            and link["run"] != "you"
            and link["kind"] in ("event", "task", "item")
        ):
            runs.setdefault(joined.get(link["run"], link["run"]), {}).setdefault(
                link["kind"], []
            ).append(link)
    desk, out = m.apps["desk"], {}
    for kinds in runs.values():
        events, rest = (
            [link for link in kinds.get("event", []) if desk.read(link["ref"])],
            [
                link
                for link in kinds.get("task", []) + kinds.get("item", [])
                if desk.read(link["ref"])
            ],
        )
        if not events or not rest:
            continue
        for link in rest:
            row = desk.read(link["ref"])
            about = _flat(f"{row.get('for', '')} {row.get('title', '')}")
            mine = (
                [events[0]]
                if len(kinds["event"]) == 1
                else [
                    e
                    for e in events
                    if (t := _flat(re.sub(r"^\w+: ", "", desk.read(e["ref"])["title"])))
                    and len(t) > 3
                    and t in about
                ]
            )
            if len(mine) == 1:
                out.setdefault(mine[0]["ref"], []).append(link["ref"])
    return out


def anchors(m) -> dict[str, list[str]]:
    desk, out = m.apps["desk"], {}
    events = [
        e
        for e in desk.list("event")
        if not e.get("every") and e["end"][:10] >= str(m.clock().date())
    ]
    for link in m.journal.links().values():
        if (
            link["op"] != "create"
            or link["status"] != "done"
            or link["kind"] != "task"
            or link["run"] == "you"
            or not (
                x := re.search(
                    r"(?i)\b(?:before|after)\s+(?:my|the|our)\s+([\w' ]{3,40})",
                    link.get("goal") or "",
                )
            )
            or not desk.read(link["ref"])
        ):
            continue
        words = set(_flat(x[1]).split())
        hits = [
            e
            for e in events
            if words & set(_flat(e["title"]).split()) - {"the", "to", "with", "a", "my"}
        ]
        if len(hits) == 1:
            out.setdefault(hits[0]["ref"], []).append(link["ref"])
    return out


def _n(items: int, tasks: int) -> str:
    return " and ".join(
        x
        for x in (
            f"{tasks} to-do{'s' * (tasks != 1)}" if tasks else "",
            f"{items} thing{'s' * (items != 1)} to buy" if items else "",
        )
        if x
    )


def follow(m, world: Rehearsal) -> str:
    moved = [
        c
        for c in world.changes
        if c["app"] == "desk"
        and c["kind"] == "event"
        and c["before"]
        and not c["before"].get("every")
        and (
            c["op"] == "remove"
            or c["op"] == "update"
            and c["fields"].get("start", c["before"]["start"])[:10] != c["before"]["start"][:10]
        )
    ]
    if not moved:
        return ""
    near = anchors(m)
    read = {
        link["ref"]
        for link in m.journal.links().values()
        if link["op"] == "create"
        and link["kind"] == "task"
        and link["run"] != "you"
        and (m.journal.get(f"proposal/{link['run']}") or {}).get("given")
    }
    ties, desk, today, out = goes_with(m), m.apps["desk"], m.clock().date(), []
    touched = {c["ref"] for c in world.changes}
    for c in moved:
        was, name = c["before"], c["before"]["title"]
        rows = [
            (r, desk.read(r))
            for r in [
                *ties.get(c["ref"], []),
                *([] if c["op"] == "remove" else near.get(c["ref"], [])),
            ]
            if r not in touched
        ]
        tasks = items = 0
        if c["op"] == "remove" and was["end"][:10] < str(today):
            continue
        for ref, row in rows:
            task = ref.startswith("desk:task/")
            if row.get("done") or row.get("got") or row.get("every"):
                continue
            if c["op"] == "remove":
                world.change("remove", ref, {}, f"It was for {name}")
            elif not task or not row.get("due") or ref in read:
                continue
            else:
                due = max(today, _d(row["due"]) + (_d(c["fields"]["start"]) - _d(was["start"])))
                if str(due) == row["due"]:
                    continue
                world.change("update", ref, {"due": str(due)}, f"It goes with {name}")
            tasks, items = tasks + task, items + (not task)
        if tasks or items:
            one = tasks + items == 1
            out.append(
                f"{_n(items, tasks)} for it {('goes' if one else 'go') if c['op'] == 'remove' else 'moves' if one else 'move'} too."
            )
    return " ".join(out)


WRAP = set(
    "loaf bag pack packet package bottle carton jar box bunch can tin tub head bulb lb oz kg g pound dozen each large small medium organic fresh whole sliced of the and a some large ct pk gal gallon great value brand store count percent reduced fat low skim dz".split()
)


def _core(s: str) -> list[str]:
    return [
        re.sub(r"(?:(?<=[^aeiou]o)es|(?<=ch)es|(?<=s)es|(?<=[^s])s)$", "", w)
        for w in re.findall(r"[a-z]{2,}", re.split(r"[,(]", s.lower())[0])
        if w not in WRAP
    ]


def bought(m, names: list[str]) -> list[dict]:
    got = [c for n in names if (c := _core(n))]
    out = []
    for i in m.apps["desk"].list("item"):
        want = _core(i["title"])
        if (
            not i["got"]
            and want
            and any(g[-1] == want[-1] and (set(g) <= set(want) or set(want) <= set(g)) for g in got)
        ):
            out.append(i)
    return out


def _batch(m, changes: list[tuple], goal: str) -> list[dict]:
    with m.lock:
        w = Rehearsal(m.apps)
        for op, ref, fields, why in changes:
            w.change(op, ref, fields, why)
        return m.live.commit(w.changes, "you", goal) if w.changes else []


def tick_off(m, r: dict) -> str:
    rows = bought(m, [i["name"] for i in r["items"]])
    if not rows:
        return ""
    _batch(
        m,
        [("update", i["ref"], {"got": True}, f"It’s on your {r['shop']} receipt") for i in rows],
        f"{r['shop']} receipt",
    )
    names = [re.split(r"[,(]", i["title"])[0] for i in rows]
    return (
        f" I ticked {', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]} off your shopping list."
        if len(names) < 5
        else f" I ticked {len(names)} things off your shopping list."
    )


def settle_bills(m) -> str:
    bank, used, done = money.banked(m), set(), []

    def words(s):
        return set(re.findall(r"[a-z]{3,}", s.lower())) - {
            "bill",
            "payment",
            "the",
            "monthly",
            "inc",
            "llc",
            "com",
        }

    for b in m.apps["desk"].list("bill"):
        if b["paid"] or not b["due"] or not b["amount"]:
            continue
        for n, p in enumerate(bank):
            gap = (_d(p["date"]) - _d(b["due"])).days
            if (
                n in used
                or not -12 <= gap <= 12
                or abs(p["amount"] - b["amount"]) > 0.01
                or not words(b["title"]) & words(f"{p['title']} {p['shop']}")
            ):
                continue
            used.add(n)
            done.append((b, p))
            break
    if not done:
        return ""
    _batch(
        m,
        [
            (
                "update",
                b["ref"],
                {"due": say.next_due(b["due"], b["every"], _d(b["due"]))}
                if b.get("every")
                else {"paid": True},
                f"It’s on your statement, {say.day(p['date'], m.us)}",
            )
            for b, p in done
        ],
        "Bank statement",
    )
    names = [b["title"] for b, _ in done]
    return f" {', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]} {'are' if len(names) > 1 else 'is'} paid, so I ticked {'them' if len(names) > 1 else 'it'} off."


def drier(m, e: dict, days: list[dict]) -> dict | None:
    from . import fit

    if e.get("every") or not e["ref"].startswith("desk:"):
        return None
    ev, today = m.apps["desk"].list("event"), str(m.clock().date())
    for d in days:
        if (
            d["day"] <= max(today, e["start"][:10])
            or d["kind"] in ("rain", "storm", "ice", "snow")
            or d["odds"] >= 30
        ):
            continue
        if fit.on(ev, d["day"], e["start"][11:], e["end"][11:], e["ref"]):
            continue
        return {
            "label": f"Move it to {_d(d['day']):%A}, it looks dry",
            "set": e["ref"],
            "fields": {
                "start": d["day"] + e["start"][10:],
                "end": str(_d(d["day"]) + (_d(e["end"]) - _d(e["start"]))) + e["end"][10:],
            },
        }
    return None


EATS = re.compile(
    r"(?i)\b(?:(?P<diet>vegan|vegetarian)|(?:allergic to|can['’]t eat|doesn['’]t eat|does not eat) (?P<no>[a-z ,]{3,40}))"
)


def wont_eat(m, e: dict, ties: dict | None = None) -> tuple[str, str, str] | None:
    from . import meals

    text = f" {_flat(e['title'])} {_flat(e.get('notes', ''))} "
    menu = _flat(
        e.get("notes", "")
        + " . "
        + " . ".join(
            r["title"]
            for ref in (goes_with(m) if ties is None else ties).get(e["ref"], [])
            if (r := m.apps["desk"].read(ref)) and not r.get("done")
        )
    )
    for r in know.rows(m):
        first = r["who"].split()[0].lower()
        x = EATS.search(r["said"])
        if r["who"] == know.YOU or not x or f" {first} " not in text and f" {first} s " not in text:
            continue
        for w in sorted(meals._bad(x["diet"] or x["no"])):
            if (
                len(w) > 2
                and re.search(rf"\b{re.escape(w)}(?:e?s)?\b(?! free)", menu)
                and not re.search(
                    rf"\b(?:no|without|vegan|vegetarian|veggie|plant based) {re.escape(w)}", menu
                )
                and w not in ("vegan", "vegetarian")
            ):
                return r["who"], r["said"], w
    return None


OFF = re.compile(
    r"(?i)\b(?:can['’]?t|cannot|can not|won['’]?t be able to|not (?:going to|gonna) be able to|unable to) (?:make|do|come|attend|join)\b|\b(?:have|need|got) to (?:cancel|bail|skip|drop out|postpone)\b|\bcancel(?:l?ing|led)?\b|\bcall(?:ing)? (?:it )?off\b|\brain ?check\b|\bnot coming\b"
)
SHIFT = re.compile(
    r"(?i)\b(?:instead|resched\w+|postpone|push (?:it|this|that)|move (?:it|this|that|the|our)|make it|(?:can|could|shall|should) (?:we|you) (?:do|make|move|meet|push|say)|how about|what about|works better|would .{0,20}work)\b"
)
SAYS = re.compile(
    r"^\s*(?:from:?\s+)?((?!(?:subject|from|re|fwd?|note|todo|hi|hey|ps|date|to)\b)(?:[A-Z][a-zà-ÿ'’-]+|[a-z]{2,14}(?=:)))(?: [A-Z][\w'’-]+)?\s*(?::|(?:just )?(?:said|says|texted|messaged|wrote|asked)\b)"
)
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def changed_by(m, text: str, sender: str = "") -> dict | None:
    """Match a message to the event it changes."""
    from . import plain

    if len(text) > 1500 or not (off := OFF.search(text)) and not SHIFT.search(text):
        return None
    x = SAYS.search(text)
    who = (re.sub(r"[\"<].*", "", sender).split() or [""])[0] or (x[1] if x else "")
    if len(who) < 2:
        return None
    who = who[:1].upper() + who[1:]
    now, low = m.clock(), text.lower()
    today = now.date()
    rows = [
        e
        for e in m.apps["desk"].list("event")
        if not e.get("every")
        and e["end"][:10] >= str(today)
        and re.search(rf"\b{re.escape(who.lower())}\b", _flat(e["title"]))
    ]
    if len(rows) > 1:
        said = set(_flat(text).split()) - {who.lower(), "with", "the"}

        def score(e):
            return len(said & set(_flat(e["title"]).split())) + (
                f"{_d(e['start']):%A}".lower() in low
            )

        best = max(map(score, rows))
        rows = [e for e in rows if score(e) == best and best]
    if len(rows) != 1:
        return None
    e, day, at = rows[0], "", ""
    held = _d(e["start"])
    for part in re.split(
        r"[.?!;,\n]|\bbut\b|\b(?=(?:can|could|shall|should) (?:we|you)\b)|\b(?=(?:how|what) about\b)|\b(?=let['’]?s\b)",
        re.sub(SAYS, "", text, count=1),
    ):
        if OFF.search(part) and not SHIFT.search(part):
            continue
        w = next(
            (n for n, d in enumerate(DAYS) if re.search(rf"\b{d[:3]}(?:{d[3:]}|\b)", part.lower())),
            None,
        )
        try:
            _, d, t = plain.when(plain.tidy(part), now, m.us)
        except Exception:
            d = t = ""
        nth = re.search(r"(?i)\b(?:the )?(\d{1,2})(?:st|nd|rd|th)\b", part)
        if nth and not re.search(
            r"(?i)\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", part
        ):
            d = (
                str(
                    min(
                        (
                            x
                            for x in (held + dt.timedelta(days=n) for n in range(-20, 32))
                            if x.day == int(nth[1]) and x >= today
                        ),
                        key=lambda x: abs((x - held).days),
                        default="",
                    )
                )
                or d
            )
        elif w is not None and not (
            d and re.search(r"\d", re.sub(r"(?i)\d{1,2}(?::\d\d)?\s*(?:am|pm)|\bat \d+", "", part))
        ):
            near = [held + dt.timedelta(days=n) for n in range(-6, 8)]
            d = str(
                min(
                    (x for x in near if x.weekday() == w and x >= today),
                    key=lambda x: abs((x - held).days),
                    default=held,
                )
            )
        if d and d != str(held):
            day = day or d
        if (
            not t
            and e["start"][11:]
            and (
                h := re.search(
                    r"(?i)\b(?:do|at|make it|say|till|until|to|about|around|for)\s+(\d{1,2})(?::([0-5]\d))?\b(?!\s*(?:th|st|nd|rd|people|of us|days?|weeks?|hours?|min))",
                    part,
                )
            )
            and 1 <= int(h[1]) <= 12
        ):
            n = int(h[1]) % 12 + 12 * (e["start"][11:13] >= "12" or int(h[1]) < 8)
            t = f"{n:02d}:{h[2] or '00'}"
        if t and t != e["start"][11:]:
            at = at or t
    if not day and not at and not off:
        return None
    return {"who": who, "event": e, "day": day or (str(held) if at else ""), "time": at}


def rearrange(m, x: dict, world: Rehearsal) -> str:
    from . import fit

    e, who = x["event"], x["who"]
    if not x["day"]:
        world.change("remove", e["ref"], {}, f"{who} called it off")
        x["back"] = f"No worries, {who}! Let’s find another day soon."
        return f"{who} can’t make it, so {e['title']} comes off your calendar."
    whole, long = (
        e.get("allday"),
        dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"]),
    )
    start = dt.datetime.fromisoformat(f"{x['day']} {x['time'] or e['start'][11:]}")
    f = {
        "start": f"{start:%Y-%m-%d %H:%M}",
        "end": f"{start + long:%Y-%m-%d %H:%M}",
        **({"allday": False} if whole and x["time"] else {}),
    }
    world.change("update", e["ref"], f, f"{who} asked for {say.day(x['day'], m.us)}")
    hits = (
        []
        if whole
        else fit.on(
            m.apps["desk"].list("event"), x["day"], f["start"][11:], f["end"][11:], e["ref"]
        )
    )
    when = say.day(x["day"], m.us) + ("" if whole else f" at {say.clock(f['start'][11:])}")
    other = (
        fit.free(
            m.apps["desk"].list("event"),
            x["day"],
            f["start"][11:],
            int(long.total_seconds() // 60),
            m.clock(),
            e["ref"],
        )
        if hits
        else ""
    )
    x["back"] = (
        f"I’ve got something on at {say.clock(f['start'][11:])}. How about {say.clock(other)}?"
        if other
        else f"I can’t do {_d(x['day']):%A}, sorry. Is there another day that works?"
        if hits
        else f"{_d(x['day']):%A}{'' if whole else ' at ' + say.clock(f['start'][11:])} works for me. See you then!"
    )
    return f"{who} asked to move {e['title']} to {when}. " + (
        f"You have {hits[0]['title']} then"
        + (f", but you’re free at {say.clock(other)}." if other else ".")
        if hits
        else "You’re free then."
    )


def same_bill(m, world: Rehearsal, text: str = "") -> str:
    out, words = (
        [],
        lambda s: (
            set(_flat(s).split())
            - {"bill", "payment", "the", "your", "my", "monthly", "invoice", "statement", "account"}
        ),
    )
    for c in [c for c in world.changes if c["op"] == "create" and c["kind"] == "bill"]:
        f = c["fields"]
        had = [
            b
            for b in m.apps["desk"].list("bill")
            if not b["paid"]
            and f.get("due")
            and (not b["due"] or abs((_d(b["due"]) - _d(f["due"])).days) <= 5)
            and (
                words(b["title"]) & words(f["title"])
                or words(b["title"])
                and words(b["title"]) <= set(_flat(text).split())
            )
        ]
        if len(had) != 1 or any(c["n"] in x["needs"] for x in world.changes):
            continue
        b, n = had[0], c["n"]
        world.changes.remove(c)
        for x in world.changes:
            x["n"] -= x["n"] > n
            x["needs"] = [k - (k > n) for k in x["needs"]]
        new = {k: v for k, v in (("amount", f.get("amount")), ("due", f["due"])) if v and v != b[k]}
        if new:
            world.change("update", b["ref"], new, c["why"])
        out.append(
            f"It’s your {b['title']}: "
            + (
                f"{b['currency']}{f['amount']:,.2f} this time, not {b['currency']}{b['amount']:,.2f}, so I’ve changed it."
                if "amount" in new
                else f"due {say.day(f['due'], m.us)} now, so I’ve changed it."
                if new
                else "you already have it."
            )
        )
    return " ".join(out)


MOVED = re.compile(
    r"(?i)\b(?:moved|moves|moving|changed to|now (?:on|at)|rescheduled|new (?:date|time)|postponed|brought forward|instead of|has changed|time change|date change)\b"
)
PLAIN = set(
    "the a an and of for at to with on in my our your meeting event day class practice appointment time new date".split()
)


def same_event(m, world: Rehearsal, text: str) -> str:
    """Update an existing event instead of adding a duplicate."""
    if not MOVED.search(text):
        return ""
    held = [
        f"{c['before']['title']} moves to {say.day(c['fields']['start'][:10], m.us)}"
        + (
            ""
            if (c.get("after") or {}).get("allday")
            else f" at {say.clock(c['fields']['start'][11:])}"
        )
        + "."
        for c in world.changes
        if c["op"] == "update" and c["kind"] == "event" and c["before"] and c["fields"].get("start")
    ]
    out, words = held, lambda s: {re.sub(r"s$", "", w) for w in _flat(s).split()} - PLAIN - {"s"}
    for c in [
        c
        for c in world.changes
        if c["op"] == "create"
        and c["kind"] == "event"
        and c["app"] == "desk"
        and not c["fields"].get("every")
    ]:
        f, d = c["fields"], _d(c["fields"]["start"])
        near = []
        for e in m.apps["desk"].list("event"):
            if (
                not (
                    words(e["title"]) & words(f["title"])
                    or words(e["title"])
                    and words(e["title"]) <= words(text)
                )
                or e["start"][:16] == f["start"][:16]
            ):
                continue
            days = [
                x
                for x in say.days_of(e, d - dt.timedelta(days=21), d + dt.timedelta(days=21))
                if x >= m.clock().date()
            ]
            if e.get("every"):
                days = [x for x in days if abs((x - d).days) <= 3]
            if days:
                near.append((e, min(days, key=lambda x: abs((x - d).days))))
        if len(near) != 1 or any(c["n"] in x["needs"] for x in world.changes):
            continue
        e, was = near[0]
        whole = f.get("allday")
        when = say.day(str(d), m.us) + ("" if whole else f" at {say.clock(f['start'][11:])}")
        if e.get("every"):
            world.change("update", e["ref"], {"skip": [*(e.get("skip") or []), str(was)]}, c["why"])
            c["fields"]["title"] = e["title"]
            c["after"] = {**(c.get("after") or {}), "title": e["title"]}
            out.append(f"{e['title']} is {when} this time, so I’ve changed that one.")
            continue
        n = c["n"]
        world.changes.remove(c)
        for x in world.changes:
            x["n"] -= x["n"] > n
            x["needs"] = [k - (k > n) for k in x["needs"]]
        long = dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"])
        start = f"{d} {e['start'][11:]}" if whole and not e.get("allday") else f["start"]
        world.change(
            "update",
            e["ref"],
            {
                "start": start,
                "end": f"{dt.datetime.fromisoformat(start) + long:%Y-%m-%d %H:%M}",
                **(
                    {"place": f["place"]} if f.get("place") and f["place"] != e.get("place") else {}
                ),
            },
            c["why"],
        )
        out.append(f"{e['title']} moves to {when}, so I’ve changed it.")
    return " ".join(out)


def same_task(m, world: Rehearsal) -> None:
    def core(s):
        return frozenset(re.sub(r"s$", "", w) for w in _flat(s).split()) - {
            "the",
            "my",
            "your",
            "a",
            "from",
            "up",
            "for",
        }

    had = {core(t["title"]) for t in m.apps["desk"].list("task") if not t["done"]}
    for c in [
        c
        for c in world.changes
        if c["op"] == "create" and c["kind"] == "task" and core(c["fields"]["title"]) in had
    ]:
        n = c["n"]
        if any(n in x["needs"] for x in world.changes):
            continue
        world.changes.remove(c)
        for x in world.changes:
            x["n"] -= x["n"] > n
            x["needs"] = [k - (k > n) for k in x["needs"]]


def new_prices(m) -> None:
    notes = [
        (n, x)
        for n in m.apps["desk"].list("note")
        if (
            x := re.fullmatch(
                r"(.+) is ([£$€])([\d,]+\.\d\d) from ([A-Z][a-z]+ \d{1,2}, \d{4})", n["title"]
            )
        )
    ]
    for n, x in notes:
        day = dt.datetime.strptime(x[4], "%B %d, %Y").date()
        for b in m.apps["desk"].list("bill"):
            if b["title"] == x[1] and not b["paid"] and b["due"] and _d(b["due"]) >= day:
                _batch(
                    m,
                    [
                        (
                            "update",
                            b["ref"],
                            {"amount": float(x[3].replace(",", ""))},
                            "The new price starts",
                        ),
                        ("remove", n["ref"], {}, "It’s on the bill now"),
                    ],
                    f"{b['title']} has a new price",
                )
                break


GONE = re.compile(
    r"(?i)\b(?:not coming|n['’]?t coming|not visiting|can['’]?t (?:come|make it)|cancel+ed on (?:me|us)|bailed|had to cancel|isn['’]?t coming|won['’]?t be coming|called it off|flaked)\b"
)


def called_off(m, typed: str, world: Rehearsal) -> str | None:
    if len(typed) > 200 or not GONE.search(typed):
        return None
    names = list(re.findall(r"[A-Za-z]{3,}", typed))[:6]
    today = str(m.clock().date())
    desk = m.apps["desk"]
    goals = {
        link["ref"]: link.get("goal") or ""
        for link in m.journal.links().values()
        if link["op"] == "create" and link["kind"] == "event" and link["run"] != "you"
    }
    known = (
        {r["who"].split()[0].lower() for r in know.rows(m)}
        | {p["name"].split()[0].lower() for p in desk.list("person")}
        | {
            w.lower()
            for e in desk.list("event")
            for w in re.findall(r"\b[A-Z][a-z]{2,}\b", re.sub(r"^\w+", "", e["title"]))
        }
        | {"grandma", "grandpa", "mom", "mum", "dad"}
    )
    who = next((n for n in names if n.lower() in known), "")
    if not who:
        return None
    rows = [
        e
        for e in desk.list("event")
        if not e.get("every")
        and e["end"][:10] >= today
        and re.search(rf"(?i)\b{re.escape(who)}\b", f"{e['title']} {goals.get(e['ref'], '')}")
    ]
    if not rows:
        return None
    for e in rows[:6]:
        world.change("remove", e["ref"], {}, f"{who.capitalize()} isn’t coming")
    t = [e["title"] for e in rows[:6]]
    return f"Sorry to hear it. I’d take off {', '.join(t[:-1]) + ' and ' + t[-1] if len(t) > 1 else t[0]}."
