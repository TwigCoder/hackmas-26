from __future__ import annotations

import datetime as dt
import re
import secrets
import time

from . import know, money, outside, say
from .ai import Away
from .world import Refused, Rehearsal

ASKS = re.compile(
    r"(?i)\b(?:let'?s|let’s|lets|wanna|want to|we should|are (?:you|u) (?:free|around|down)|r u free|how about|do (?:you|u) want|you (?:free|down|around)|fancy|up for|down for|come (?:to|over|with)|join (?:us|me)|meet ?up|hang(?:ing)?(?: ?out)?|catch ?up|(?:get|grab|have) (?:some )?(?:dinner|lunch|brunch|food|coffee|drinks|ramen|pizza|sushi)|eat out|go out)\b"
)
WITH = re.compile(
    r"(?i)\b(?P<what>dinner|lunch|brunch|breakfast|coffee|drinks?|eat(?:ing)? out|food|movie|bowling|hang(?:ing)? ?out|catch(?:ing)? ?up|meet(?:ing)? ?up|something|museum|board games|games night)\b[^.?!\n]{0,30}?\bwith (?P<who>(?-i:[A-Z][a-z]+)(?:(?:,| and) (?-i:[A-Z][a-z]+))*|my \w+)"
)
DOES = re.compile(
    r"(?i)\b(?:plan|arrange|organi[sz]e|set up|find (?:a |me a |us a )?(?:time|place|somewhere)|sort out|figure out|where (?:should|can)|suggest)\b"
)
WHAT = {
    "eat": ("Dinner", "18:30", 120),
    "lunch": ("Lunch", "12:15", 90),
    "coffee": ("Coffee", "15:00", 75),
    "drinks": ("Drinks", "20:00", 120),
    "movie": ("Movie", "19:00", 180),
    "bowling": ("Bowling", "18:30", 120),
    "games": ("Games", "18:00", 180),
    "museum": ("Museum", "13:00", 150),
    "park": ("Walk", "14:00", 90),
    "skating": ("Skating", "15:00", 120),
}
DIETS = {
    "vegan": "vegan",
    "vegetarian": "vegetarian",
    "halal": "halal",
    "kosher": "kosher",
    "gluten": "gluten",
}


def _kind(what: str) -> str:
    w = what.lower()
    return next(
        (
            k
            for k, p in (
                ("lunch", "lunch|brunch"),
                ("coffee", "coffee|cafe|tea\\b|breakfast"),
                ("drinks", "drink|bar\\b|pub|beer"),
                ("movie", "movie|film|cinema"),
                ("bowling", "bowl"),
                ("games", "game|arcade|escape"),
                ("museum", "museum|gallery|exhibit"),
                ("skating", "skat"),
                ("park", "walk|park|hike"),
                ("eat", "dinner|eat|food|ramen|pizza|sushi|restaurant"),
            )
            if re.search(p, w)
        ),
        "eat",
    )


def rows(m) -> list[dict]:
    return [x for x in m.journal.get("meets") or [] if x["at"] > time.time() - 21 * 86400]


def _put(m, x: dict) -> dict:
    m.journal.set("meets", ([r for r in rows(m) if r["id"] != x["id"]] + [x])[-6:])
    return x


def state(m) -> list[dict]:
    return [x for x in reversed(rows(m)) if not x.get("closed")]


def slots(m, first: dt.date, last: dt.date, at: str, mins: int, most: int = 4) -> list[dict]:
    now = m.clock()
    events = say.expand(
        m.apps["desk"].list("event")
        + ((getattr(m, "seen_world", None) or (0, None))[1] or {}).get("calendar", []),
        first,
        last + dt.timedelta(days=1),
    )
    out = []
    for n in range((last - first).days + 1):
        d = first + dt.timedelta(days=n)
        a = dt.datetime.combine(d, dt.time.fromisoformat(at))
        z = a + dt.timedelta(minutes=mins)
        if a < now + dt.timedelta(hours=2):
            continue
        near = [
            e
            for e in events
            if not e.get("allday")
            and e["start"] < f"{z + dt.timedelta(minutes=30):%Y-%m-%d %H:%M}"
            and e["end"] > f"{a - dt.timedelta(minutes=30):%Y-%m-%d %H:%M}"
            and not re.match(r"(?i)(?:dinner|lunch|breakfast): ", e["title"])
        ]
        whole = [
            e
            for e in events
            if e.get("allday")
            and e["start"][:10] <= str(d) <= e["end"][:10]
            and re.search(
                r"(?i)\b(trip|away|holiday|vacation|travel|flight|out of town)\b", e["title"]
            )
        ]
        if near or whole:
            continue
        early = next(
            (
                e
                for e in events
                if e["start"][:10] == str(d + dt.timedelta(days=1))
                and not e.get("allday")
                and e["start"][11:] < "08:30"
            ),
            None,
        )
        out.append(
            {
                "start": f"{a:%Y-%m-%d %H:%M}",
                "end": f"{z:%Y-%m-%d %H:%M}",
                "note": f"{early['title']} is at {say.clock(early['start'][11:])} the next morning"
                if early
                else "",
            }
        )
    out.sort(key=lambda s: (bool(s["note"]), s["start"]))
    return out[:most]


def cost(m, kind: str) -> str:
    rows_ = [r for r in money.payments(m) if r["group"] == "Eating out"][:40]
    s = money.symbol(m)
    out = ""
    if kind in ("eat", "lunch", "coffee", "drinks") and len(rows_) >= 3:
        out = f"You usually spend about {s}{sum(r['amount'] for r in rows_) / len(rows_):,.0f} eating out."
    x = money.summary(m)
    now = f"{m.clock():%Y-%m}"
    if x["budget"] and now in x["months"]:
        left = x["budget"] - x["months"][now]["total"]
        out += (
            f" You have {s}{left:,.0f} of this month’s budget left."
            if left > 0
            else f" You’re {s}{-left:,.0f} over this month’s budget."
        )
    return out.strip()


def build(
    m,
    who: list[str],
    what: str,
    words: str,
    day: dt.date | None = None,
    at: str = "",
    place: str = "",
    last: dt.date | None = None,
    source: str = "",
    spend: str = "",
    wait: bool = False,
) -> dict:
    """Find a time and place for a meetup."""
    kind = _kind(what)
    name, usual, mins = WHAT[kind]
    today = m.clock().date()
    first = day or today + dt.timedelta(days=1)
    friends = [w for w in who if w.lower() not in ("friend", "friends", "")][:4]
    fact = {
        w: [r for r in know.rows(m) if r["who"].lower().split()[0] == w.lower().split()[0]]
        for w in friends
    }
    mine = [r for r in know.rows(m) if r["who"] == know.YOU]
    if m.mind.cloud and len(know.rows(m)) > know.FEW:
        fact = {
            w: rs or [r for r in know.about(m, f"{w} food", [w]) if r["who"].lower() == w.lower()]
            for w, rs in fact.items()
        }
    all_ = [r for rs in fact.values() for r in rs] + mine
    needs = {v for k, v in DIETS.items() if any(re.search(rf"(?i)\b{k}", r["said"]) for r in all_)}
    if "vegan" in needs:
        needs -= {"vegetarian"}

    def good(rs):
        return " ".join(
            re.sub(
                r"(?i)^(?:really |only )*(?:prefers|likes|loves|enjoys|into)\s+|\b(?:food|cuisine|for dinner|for lunch)\b",
                "",
                r["said"],
            )
            for r in rs
            if re.match(r"(?i)(?:really |only )*(?:prefers|likes|loves|enjoys|into)", r["said"])
        )

    bad = " ".join(
        re.sub(
            r"(?i)^(?:hates|dislikes|avoids|doesn’t (?:like|eat)|can['’]?t (?:stand|eat|have)|allergic to)\s+",
            "",
            r["said"],
        )
        for r in all_
        if re.match(r"(?i)(?:hates|dislikes|avoids|doesn|can|allergic)", r["said"])
    )
    free = slots(
        m, first, last or (day if day else first + dt.timedelta(days=9)), at or usual, mins
    )
    why, unsure, spots = [], [], []
    if not free and day:
        clash = next(
            (e for e in say.expand(m.apps["desk"].list("event"), day, day) if not e.get("allday")),
            None,
        )
        unsure.append(
            f"You have {clash['title']} on {say.day(day, m.us)}, so these are other days."
            if clash
            else f"{say.day(day, m.us)} doesn’t work, so these are other days."
        )
        free = slots(
            m, today + dt.timedelta(days=1), today + dt.timedelta(days=12), at or usual, mins
        )
    if not free:
        raise Refused(
            "You don’t have a free evening in the next two weeks. Move something, and ask me again."
        )
    pick = free[0]
    town = m.journal.get("town")
    when = dt.datetime.strptime(pick["start"], "%Y-%m-%d %H:%M")
    if place:
        spots = [
            {
                "name": place,
                "why": ["they suggested it"],
                "unsure": [],
                "street": "",
                "hours": "",
                "phone": "",
                "site": "",
                "miles": 0,
                "cuisine": "",
            }
        ]
    elif town:
        try:
            spots = outside.choose(
                outside.places(town, {"lunch": "eat"}.get(kind, kind)),
                when,
                f"{what} {good(all_)}",
                needs if kind in ("eat", "lunch", "coffee") else set(),
                bad,
                spend,
            )
        except (OSError, ValueError, KeyError):
            unsure.append("I couldn’t look up places just now, so choose one.")
    else:
        unsure.append("I don’t know your town, so I couldn’t look for a place. Add it in Settings.")
    looked = bool(spots and not place)
    for w, rs in fact.items():
        if rs:
            why.append(f"{w}: {', '.join(r['said'][:1].lower() + r['said'][1:] for r in rs[:4])}.")
        elif kind in ("eat", "lunch"):
            unsure.append(f"I don’t know what {w} likes or can’t eat yet.")
    if tight := next(
        (
            w
            for w, rs in fact.items()
            if any(
                re.search(r"(?i)\b(?:cheap|broke|budget|expensive|afford)", r["said"]) for r in rs
            )
        ),
        "",
    ):
        unsure.insert(0, f"{tight} needs somewhere cheap, and the map doesn’t give prices.")
    if mine:
        why.append(
            "You: " + ", ".join(r["said"][:1].lower() + r["said"][1:] for r in mine[:4]) + "."
        )
    if c := cost(m, kind):
        why.append(c)
    elif kind in ("eat", "lunch") and not tight:
        unsure.append("I don’t know the prices there.")
    if pick["note"]:
        unsure.append(pick["note"] + ".")
    unsure.append(f"I only know when you’re free, not {friends[0] if friends else 'them'}.")
    x = {
        "id": "me-" + secrets.token_hex(5),
        "at": time.time(),
        "who": friends,
        "kind": kind,
        "name": name,
        "words": words[:300],
        "times": free,
        "places": spots,
        "start": pick["start"],
        "end": pick["end"],
        "place": spots[0]["name"] if spots else "",
        "why": why,
        "unsure": unsure[:4],
        "looked": looked,
        "source": source,
        "wait": wait,
    }
    return hold(m, x)


def reply(m, x: dict) -> str:
    d = dt.datetime.strptime(x["start"], "%Y-%m-%d %H:%M")
    other = next((t for t in x["times"] if t["start"] != x["start"]), None)
    spot = next((p for p in x["places"] if p["name"] == x["place"]), None)
    veg = next((w for w in (spot or {}).get("why") or [] if w.startswith("has ")), "")
    hi = f"Hey {' and '.join(x['who'])}! " if x["who"] else "Hey! "
    return (
        hi
        + f"I'd love to. How about {d:%A} at {say.clock(x['start'][11:])}"
        + (f" at {x['place']}" if x["place"] else "")
        + "?"
        + (f" It {veg}." if veg else "")
        + (
            f" {dt.datetime.strptime(other['start'], '%Y-%m-%d %H:%M'):%A} works for me too."
            if other
            else ""
        )
    )


def hold(m, x: dict) -> dict:
    if x.get("wait"):
        x["reply"] = reply(m, x)
        return _put(m, x)
    w = Rehearsal(m.apps, x["words"])
    spot = next((p for p in x["places"] if p["name"] == x["place"]), {})
    title = f"{x['name']}{' with ' + ' and '.join(x['who']) if x['who'] else ''}"
    f = {
        "title": title,
        "start": x["start"],
        "end": x["end"],
        "place": ", ".join(s for s in (x["place"], spot.get("street", "")) if s),
        "notes": "Not agreed yet.",
    }
    if x.get("ref") and m.apps["desk"].read(x["ref"]):
        m.do("update", x["ref"], f)
    else:
        w.change("create", "desk:event", f, "A hold, so nothing else goes there")
        p = m.settle(w, title, "", {"plain": True, "guess": True, "ai": True})
        d = m.commit(p["id"], None, p["seal"])
        x["ref"] = next(
            (m.journal.links()[r["link"]]["ref"] for r in d["results"] if r["status"] == "done"), ""
        )
    x["reply"] = reply(m, x)
    return _put(m, x)


def change(m, _id: str, start: str = "", place: str = "", do: str = "") -> dict:
    x = next((r for r in rows(m) if r["id"] == _id), None)
    if not x:
        raise Refused("That one’s gone.")
    if x.get("wait") and (do == "agreed" or start or place):
        x = {**x, "wait": False}
        do == "agreed" and hold(m, x)
    if do == "agreed":
        x.get("ref") and m.apps["desk"].read(x["ref"]) and m.do("update", x["ref"], {"notes": ""})
        return _put(m, {**x, "closed": True})
    if do == "drop":
        x.get("ref") and m.apps["desk"].read(x["ref"]) and m.do("remove", x["ref"], {})
        return _put(m, {**x, "closed": True})
    if start and (t := next((t for t in x["times"] if t["start"] == start), None)):
        x = {**x, "start": t["start"], "end": t["end"]}
    if place and any(p["name"] == place for p in x["places"]):
        x = {**x, "place": place}
    return hold(m, dict(x))


def consider(
    m, text: str, sender: str = "", read: list[dict] | None = None, trusted: bool = True
) -> dict | None:
    """Decide whether a message is an invitation."""
    if m.made_up or not m.brain.on or m.stopped or len(text) > 3000 or not ASKS.search(text):
        return None
    try:
        got = m.brain.invite(text, sender, know.people(m))
    except Away:
        return None
    if got.get("invite") is not True:
        return None
    from .ai import _clean, _date, _time

    who = [
        w
        for w in (_clean(x, 30) for x in got.get("who") or [])
        if w and w.lower() != (m.journal.get("name") or "").split(" ")[0].lower()
    ]
    day, last, place = _date(got.get("date")), _date(got.get("until")), _clean(got.get("place"), 80)
    if day and day < m.clock().date():
        day = None
    if place and place.lower() not in text.lower():
        place = ""
    who = [w[:1].upper() + w[1:] for w in who]
    at = _time(got.get("time"))
    for w, f in m.heard_from(got, text) if trusted else []:
        if w.split(" ")[0].lower() in {x.lower() for x in who} and not any(
            r["who"].lower() == w.lower()
            and r.get("source") != "message"
            and re.search(r"(?i)allerg|can.t eat|vegan|vegetarian", r["said"])
            and re.search(r"(?i)allerg|eat|vegan|vegetarian|not ", f)
            for r in know.rows(m)
        ):
            know.add(m, w[:1].upper() + w[1:], f, "message")
    if (
        source_ := [
            r for r in rows(m) if r.get("source") == "message" and r["at"] > time.time() - 86400
        ]
    ) and len(source_) >= 4:
        return None
    if (
        day
        and at
        and (
            place
            or re.search(
                r"(?i)\bcome (?:over|round|to)\b|\b(?:my|our) (?:place|house|flat|apartment)\b|\bat (?:mine|ours)\b",
                text,
            )
        )
    ):
        return None
    for p in read or []:
        mine_ = [c["n"] for c in p.get("changes") or [] if c["kind"] == "event"]
        done = [
            r["link"] for r in p.get("results") or [] if r["n"] in mine_ and r["status"] == "done"
        ]
        if done:
            with m.lock:
                m.live.undo(done, False, "")
        if p.get("id") and p["status"] in ("waiting", "partly"):
            m.dismiss(p["id"])
    try:
        return build(
            m,
            who,
            _clean(got.get("what"), 60) or "eat out",
            text,
            day,
            at,
            place,
            last if last and day and last >= day else None,
            "message",
            wait=not trusted,
        )
    except Refused:
        return None


CUISINE = re.compile(
    r"(?i)\b(ramen|pizza|sushi|tacos?|thai|indian|chinese|italian|korean|mexican|japanese)\b"
)


FOODS = "chicken beef pork fish tofu rice pasta eggs cheese meat vegetables veggies leftovers potatoes noodles salad shrimp salmon beans bread soup wine what whatever friends everyone people them him her us you me family kids no some a an the my our lots plenty less more".split()


def named(m, typed: str) -> str:
    known = {
        w.lower()
        for w in [r["who"].split()[0] for r in know.rows(m)]
        + [p["name"].split()[0] for p in m.apps["desk"].list("person") if p.get("name")]
    }
    ends = r"(?=\s+(?:and|this|next|on|at|tomorrow|tonight|soon|sometime|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|\s*[,.?!]|\s*$)"

    def up(x):
        return x[1] + (x[2].capitalize() if x[2] in known or x[2] not in FOODS else x[2])

    typed = re.sub(
        r"(\b(?:dinner|lunch|brunch|breakfast|coffee|drinks?|out|food|movie|bowling|up)\b[^.?!\n]{0,20}?\bwith )([a-z]{2,14})"
        + ends,
        up,
        typed,
    )
    return re.sub(r"(\bwith [A-Z][a-z]+(?:,| and) )([a-z]{2,14})" + ends, up, typed)


def _dated(m, typed: str) -> bool:
    from . import plain

    if re.search(r"(?i)\b(?:this|next) (?:week|weekend)\b", typed):
        return True
    try:
        return bool(plain.when(plain.tidy(typed), m.clock(), m.us)[1])
    except Refused:
        return False


def ask_first(m, who: list[str], what: str, typed: str) -> dict:
    """Build the questions to ask before a meetup."""
    likes = [
        re.sub(
            r"(?i)^(?:really |only )*(?:prefers|likes|loves|enjoys)\s+|\s+(?:food|cuisine)$",
            "",
            r["said"],
        )
        for r in know.rows(m)
        if r["who"].split()[0].lower() in {w.lower() for w in who} | {"you"}
        and re.match(r"(?i)(?:really |only )*(?:prefers|likes|loves|enjoys)", r["said"])
    ]
    food = _kind(what) in ("eat", "lunch")
    low = typed.lower()
    fields = (
        []
        if _dated(m, typed)
        else [
            {
                "id": "when",
                "label": "When?",
                "kind": "one",
                "options": ["This week", "This weekend", "Next week"],
                "value": "This week",
            }
        ]
    )
    if food and not CUISINE.search(typed):
        fields += (
            [
                {
                    "id": "food",
                    "label": "What kind of food?",
                    "kind": "one",
                    "options": list(
                        dict.fromkeys(
                            [*(item[:1].upper() + item[1:] for item in likes[:3]), "Anything"]
                        )
                    ),
                    "value": likes[0][:1].upper() + likes[0][1:] if likes else "Anything",
                }
            ]
            if likes
            else [
                {
                    "id": "food",
                    "label": "What kind of food?",
                    "kind": "one",
                    "options": ["Anything", "Chinese", "Italian", "Mexican", "Indian"],
                    "value": "Anything",
                }
            ]
        )
    if food and not re.search(r"cheap|budget|fancy|nice|[£$€]", low):
        fields.append(
            {
                "id": "spend",
                "label": "How much do you want to spend?",
                "kind": "one",
                "options": ["Keep it cheap", "Somewhere nice", "Doesn’t matter"],
                "value": "Doesn’t matter",
            }
        )
    if missing := [
        w
        for w in who
        if food and not any(r["who"].split()[0].lower() == w.lower() for r in know.rows(m))
    ]:
        fields.append(
            {
                "id": f"{missing[0]} can’t eat",
                "label": f"Anything {missing[0]} doesn’t eat?",
                "kind": "text",
                "hint": "Meat, nuts, nothing",
                "value": "",
            }
        )
    return {
        "id": "",
        "status": "form",
        "goal": typed,
        "changes": [],
        "said": "",
        "form": {
            "what": "meet",
            "title": f"{WHAT[_kind(what)][0]} with {' and '.join(who)}",
            "fields": fields,
        },
    }


def answered(m, goal: str, a: dict) -> dict:
    low = {k.lower(): v for k, v in a.items()}
    no = next(
        (
            v
            for k, v in low.items()
            if "eat" in k
            and "kind" not in k
            and v
            and not re.match(r"(?i)(?:no|nothing|none)\b", v)
        ),
        "",
    )
    x = WITH.search(goal)
    who = _names(x["who"])
    food = next((v for k, v in low.items() if "food" in k), "")
    learned = []
    if no:
        learned = [
            f
            for f in [
                know.add(
                    m,
                    who[0],
                    no
                    if re.match(r"(?i)(?:vegan|vegetarian|halal|kosher|gluten)", no)
                    else f"Doesn’t eat {no}",
                )
            ]
            if f
        ]
    text = f"{goal} {next((v for k, v in low.items() if 'when' in k), '')}"
    y = asked(
        m,
        f"plan {x['what']} with {' and '.join(who)} {text}",
        True,
        "" if food == "Anything" else food,
        next((v for k, v in low.items() if "spend" in k), ""),
    )
    if not y:
        raise Refused("I couldn’t work that out. Try saying it another way.")
    return {
        "id": "",
        "status": "meet",
        "goal": goal,
        "changes": [],
        "said": y["name"],
        "meet": y["id"],
        "learned": learned,
    }


def _names(s: str) -> list[str]:
    return [
        re.sub(r"(?i)^my ", "", w).strip().capitalize()
        for w in re.split(r",| and ", s)
        if w.strip()
    ]


def asked(m, typed: str, straight: bool = True, food: str = "", spend: str = "") -> dict | None:
    x = WITH.search(typed)
    if x and re.search(
        r"(?i)\b(?:at home|at my (?:place|house|apartment)|(?:i'?ll|let me|i want to|gonna) cook|cook(?:ing)? (?:for|with|dinner|lunch)|home ?cooked|homemade)\b",
        typed,
    ):
        return None
    if (
        not x
        or not (
            DOES.search(typed)
            or re.search(r"(?i)\b(?:this|next) (?:week|weekend)\b|\bsometime\b|\bsoon\b", typed)
        )
        or m.made_up
    ):
        return None
    from . import plain

    who = _names(x["who"])
    if not straight and (f := ask_first(m, who, x["what"], typed))["form"]["fields"]:
        return f
    today = m.clock().date()
    low = typed.lower()
    day = last = None
    at = ""
    if "weekend" in low:
        day = today + dt.timedelta(
            days=(5 - today.weekday()) % 7 + (7 if "next weekend" in low else 0)
        )
        last = day + dt.timedelta(days=1)
    elif "next week" in low:
        day = today + dt.timedelta(days=7 - today.weekday())
        last = day + dt.timedelta(days=6)
    elif "this week" in low:
        last = today + dt.timedelta(days=6)
    else:
        try:
            _, d, at = plain.when(plain.tidy(typed), m.clock(), m.us)
            day = dt.date.fromisoformat(d) if d else None
        except Refused:
            pass
    if food:
        return build(m, who, f"{x['what']} {food}", typed, day, at, "", last, "typed", spend)
    return build(
        m,
        who,
        x["what"]
        if not re.search(
            r"(?i)\b(ramen|pizza|sushi|tacos?|thai|indian|chinese|italian|korean|mexican|japanese)\b",
            typed,
        )
        else f"{x['what']} {re.search(r'(?i)(ramen|pizza|sushi|tacos?|thai|indian|chinese|italian|korean|mexican|japanese)', typed)[0]}",
        typed,
        day,
        at,
        "",
        last,
        "typed",
        spend,
    )
