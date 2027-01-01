from __future__ import annotations

import datetime as dt
import re

from . import know, say
from .ai import Away
from .home import HAS
from .world import Refused, Rehearsal

WANTS = re.compile(
    r"(?i)\b(?:(?=meal[- ]?prep)|plan|make|suggest|sort(?: out)?|do|decide|help (?:me )?(?:with|plan)|need|give me)\b[^.?!]{0,40}?\b(?P<meal>breakfast|lunch|dinner|supper|meal|food)(?:e?s)?\b(?! (?:with|at|for) (?:(?-i:[A-Z])|my (?:friend|boss|mom|dad)))"
)
SPAN = re.compile(
    r"(?i)\b(?:week|weekly|(?P<n>\d|two|three|four|five|six|seven) days?|weekdays?|weekend|today|tonight|tomorrow|meal[- ]?prep|each day|every day)\b"
)
SOME = re.compile(r"(?i)(?:one|two|three|some|a few|a couple)\b")
COOK = r"chinese|italian|indian|mexican|thai|japanese|korean|vietnamese|greek|mediterranean|french|spanish|american|middle eastern|turkish|lebanese|ethiopian|caribbean|southern|vegan|vegetarian|keto|high[- ]protein|healthy|cheap|quick"
AT = {"breakfast": ("08:00", "08:30"), "lunch": ("12:30", "13:00"), "dinner": ("18:30", "19:15")}
MORE = {
    "pork": "bacon ham sausage char siu",
    "beef": "steak mince",
    "meat": "chicken beef pork lamb turkey bacon ham sausage duck fish shrimp prawn",
    "nut": "peanut cashew almond walnut satay",
    "peanut": "satay",
    "shellfish": "shrimp prawn crab oyster",
    "spicy": "chili chilli sichuan mapo",
    "vegetarian": "chicken beef pork lamb turkey bacon ham sausage duck fish shrimp prawn tuna salmon oyster",
    "vegan": "chicken beef pork lamb turkey bacon ham sausage duck fish shrimp prawn tuna salmon oyster egg cheese milk butter yogurt honey",
}


def added(amounts: list[str]) -> list[str]:
    out: dict[str, float] = {}
    odd = []
    for a in amounts:
        x = re.fullmatch(r"(\d+/\d+|\d+(?:\.\d+)?)\s*(.*)", a.strip())
        v = x and (
            int(x[1].split("/")[0]) / (int(x[1].split("/")[1]) or 1) if "/" in x[1] else float(x[1])
        )
        if not x:
            odd.append(a)
            continue
        unit = re.sub(
            r"^(lb|cup|bag|pack|bottle|bulb|head|clove|can|jar|box|bunch|carton|block|package|tablespoon|teaspoon|slice|piece)(?:e?s)$",
            r"\1",
            x[2].strip().lower(),
        )
        out[unit] = out.get(unit, 0) + v

    def many(v, u):
        return (
            u + ("es" if u.endswith(("ch", "x")) else "s")
            if v > 1
            and u
            in "cup bag pack bottle bulb head clove can jar box bunch carton block package tablespoon teaspoon slice piece".split()
            else u
        )

    return [
        f"{v:.2f}".rstrip("0").rstrip(".") + (f" {many(v, u)}" if u else "") for u, v in out.items()
    ] + list(dict.fromkeys(odd))


def wants(typed: str) -> dict | None:
    m = WANTS.search(typed)
    if not m or not (
        SPAN.search(typed) or re.search(r"(?i)\b(?:lunches|dinners|breakfasts|meals)\b", typed)
    ):
        return None
    s = SPAN.search(typed)
    w = (s[0] if s else "week").lower()
    meal = {"supper": "dinner", "meal": "dinner", "food": "dinner"}.get(
        m["meal"].lower(), m["meal"].lower()
    )
    n = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}.get(
        (s["n"] or "").lower() if s and s["n"] else "",
        int(s["n"]) if s and s["n"] and s["n"].isdigit() else 0,
    )
    out = {
        "meal": meal,
        "days": "1"
        if re.search("today|tonight|tomorrow", w)
        else str(n)
        if n
        else "weekend"
        if "weekend" in w
        else "weekdays"
        if "weekday" in w
        else "",
    }
    if re.search("tomorrow", w):
        out["from"] = 1
    if (
        x := re.search(
            rf"(?i)\b(?:one|two|three|some|a few|a couple)(?: of them| meals?)? (?:{COOK})\b", typed
        )
    ) or (x := re.search(rf"(?i)\b(?:{COOK})\b(?:(?:,| and| or)? (?:{COOK})\b)*", typed)):
        out["like"] = x[0][:1].upper() + x[0][1:]
    if x := re.search(r"(?i)\bfor (\d{1,2}|two|three|four|five|six|just me|me)\b(?! days)", typed):
        out["people"] = {
            "two": "2",
            "three": "3",
            "four": "4",
            "five": "5",
            "six": "6",
            "just me": "1",
            "me": "1",
        }.get(x[1].lower(), x[1])
    if re.search(r"(?i)meal[- ]?prep|cook once|batch", typed):
        out["mins"] = "batch"
        out["meal"] = (
            "lunch" if out["meal"] == "dinner" and "dinner" not in typed.lower() else out["meal"]
        )
    if x := re.search(r"[£$€]\s?(\d+)", typed):
        out["spend"] = x[0].replace(" ", "")
    return out


COMING = re.compile(r"^(?:Dinner|Lunch|Breakfast) with (.+?)(?: \(.*\))?$")


def guests(m, meal: str, day: dt.date | None = None) -> dict | None:
    now = m.clock()
    first = day or now.date()
    for e in say.expand(
        m.apps["desk"].list("event"), first, first if day else first + dt.timedelta(days=3)
    ):
        x = COMING.match(e["title"])
        if (
            x
            and e["title"].lower().startswith(meal)
            and not e.get("place")
            and not e.get("every")
            and e["end"] > f"{now:%Y-%m-%d %H:%M}"
        ):
            return {**e, "names": [n.strip() for n in re.split(r",| and |&", x[1]) if n.strip()]}
    return None


def form(m, typed: str, had: dict) -> dict:
    """Build the questions to ask before planning meals."""
    host = guests(m, had["meal"]) if had.get("days") == "1" and not had.get("from") else None
    if host:
        cant = [
            r["said"]
            for r in know.rows(m)
            if r["who"].split()[0].lower() in {n.split()[0].lower() for n in host["names"]}
            and re.match(
                r"(?i)(?:allergic|doesn[’']t eat|can[’']?t|vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy|avoids|hates)",
                r["said"],
            )
        ]
        had = {
            **had,
            "people": had.get("people") or str(min(6, 1 + len(host["names"]))),
            "from": (dt.date.fromisoformat(host["start"][:10]) - m.clock().date()).days or 0,
            "avoid": had.get("avoid")
            or ", ".join(
                re.sub(
                    r"(?i)^(?:allergic to|doesn[’']t eat|can[’']?t (?:eat|have|stand)|avoids|hates)\s+",
                    "",
                    c,
                )
                for c in cant
            ),
        }
    meal, prefs, s = had["meal"], m.journal.get(f"prefs/{had['meal']}") or {}, "$" if m.us else "£"

    def v(k, d=""):
        return str(had.get(k) or prefs.get(k) or d)

    facts = [r["said"] for r in know.about(m, "food diet allergy", [])]
    avoid = ", ".join(
        re.sub(
            r"(?i)^(?:allergic to|doesn’t (?:eat|like)|hates|avoids|dislikes|can['’]?t (?:eat|stand|have))\s+",
            "",
            f,
        )
        for f in facts
        if re.match(
            r"(?i)(?:allergic|doesn’t (?:eat|like)|hates|avoids|dislikes|can['’]?t (?:eat|stand|have))",
            f,
        )
    )
    diet = next(
        (
            f
            for f in facts
            if re.match(r"(?i)(?:vegan|vegetarian|pescatarian|halal|kosher|gluten|dairy)", f)
        ),
        "",
    )
    likes = ", ".join(
        re.sub(r"(?i)^(?:prefers|likes|loves|enjoys)\s+|\s+(?:food|cuisine|dishes)$", "", f)
        for f in facts
        if re.match(r"(?i)(?:prefers|likes|loves|enjoys)\s", f)
        and re.search(
            rf"(?i)\b(?:{COOK}|food|cuisine|noodles?|rice|chicken|tofu|curry|pasta|soup)\b", f
        )
    )
    return {
        "what": "meals",
        "meal": meal,
        "from": had.get("from", 0),
        "title": f"A few quick questions about {meal}",
        "remembers": True,
        "fields": [
            {
                "id": "people",
                "label": "How many people?",
                "kind": "one",
                "options": ["1", "2", "3", "4", "5", "6"],
                "value": v("people", "1"),
            },
            {
                "id": "days",
                "label": "Which days?",
                "kind": "one",
                "options": [
                    ["weekdays", "Weekdays"],
                    ["7", "All week"],
                    ["3", "3 days"],
                    ["weekend", "The weekend"],
                    ["1", "Just one day"],
                ],
                "value": v("days", "weekdays"),
            },
            {
                "id": "like",
                "label": "What do you feel like?",
                "kind": "text",
                "hint": "Chinese, noodles, something light",
                "value": v("like", likes),
            },
            {
                "id": "avoid",
                "label": "Anything to leave out?",
                "kind": "text",
                "hint": "Peanuts, pork, very spicy food",
                "value": v("avoid", ", ".join(x for x in (diet, avoid) if x)),
            },
            {
                "id": "mins",
                "label": "How long can you cook for?",
                "kind": "one",
                "options": [
                    ["15", "15 minutes"],
                    ["30", "30 minutes"],
                    ["60", "An hour"],
                    ["batch", "Cook once, eat all week"],
                ],
                "value": v("mins", "30"),
            },
            {
                "id": "spend",
                "label": "Budget for all of it",
                "kind": "one",
                "options": [
                    [f"{s}25", f"Under {s}25"],
                    [f"{s}50", f"Up to {s}50"],
                    [f"{s}100", f"Up to {s}100"],
                    ["any", "Doesn’t matter"],
                ],
                "value": v("spend", f"{s}50"),
            },
        ],
    }


def days(m, a: dict) -> list[dt.date]:
    now = m.clock()
    first = now.date() + dt.timedelta(
        days=int(a.get("from") or 0) or now.strftime("%H:%M") >= AT[a["meal"]][0]
    )
    d = str(a.get("days") or "weekdays")
    span = [first + dt.timedelta(days=n) for n in range(9)]
    if d == "weekdays":
        got = [x for x in span if x.weekday() < 5]
        return got[
            : next((n for n, x in enumerate(got) if n and x.weekday() < got[n - 1].weekday()), 5)
        ]
    if d == "weekend":
        return [x for x in span if x.weekday() > 4][:2]
    return span[: max(1, min(7, int(d) if d.isdigit() else 5))]


def _bad(avoid: str) -> set[str]:
    words = {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", avoid.lower())} - {
        "and",
        "the",
        "very",
        "food",
        "anything",
        "not",
        "too",
        "allergic",
        "prefer",
        "other",
        "thing",
        "none",
        "nothing",
        "free",
        "that",
    }
    return words | {x for w in words for x in f"{HAS.get(w, '')} {MORE.get(w, '')}".split()}


def plan(m, a: dict, typed: str = "") -> dict:
    """Plan meals and add their ingredients to the shopping list."""
    meal = a.get("meal") if a.get("meal") in AT else "dinner"
    a = {**a, "meal": meal}
    when = days(m, a)
    desk = m.apps["desk"]
    had = {e["start"][:10] for e in desk.list("event") if e["title"].lower().startswith(f"{meal}:")}
    when = [d for d in when if str(d) not in had]
    if not when:
        return {
            "id": "",
            "status": "empty",
            "goal": typed,
            "changes": [],
            "said": f"Those days already have {meal} planned.",
        }
    busy = say.expand(desk.list("event"), when[0], when[-1])
    lo, hi = AT[meal]
    out = [
        e
        for e in busy
        if not e.get("allday")
        and e["start"][11:] < hi
        and e["end"][11:] > lo
        and e["start"][:10] == e["end"][:10]
    ]
    note = {
        str(d): ", ".join(
            f"{e['title']} {say.times(e)}"
            for e in busy
            if e["start"][:10] == str(d) and not e.get("allday")
        )
        for d in when
    }

    def ask():
        return m.brain.meals(
            meal,
            [(str(d), f"{d:%A}", note[str(d)]) for d in when],
            a,
            know.lines(m, f"{meal} food {a.get('like', '')}"),
            [i["title"] for i in desk.list("item") if not i["got"]],
        )

    got = ask()
    if got.get("meals") and not any(isinstance(x, dict) and x.get("buy") for x in got["meals"]):
        got = ask()
    bad, seen, dropped = _bad(str(a.get("avoid") or "")), set(), []
    world = Rehearsal(m.apps, typed)
    buy, first = {}, {}
    for x in got.get("meals") or []:
        if (
            not isinstance(x, dict)
            or x.get("date") not in {str(d) for d in when}
            or x["date"] in seen
            or not (dish := " ".join(str(x.get("dish") or "").split())[:70])
        ):
            continue
        needs = [
            (
                " ".join(str(b.get("name") or "").split())[:50],
                " ".join(str(b.get("amount") or "").split())[:24],
            )
            for b in x.get("buy") or []
            if isinstance(b, dict)
        ]
        whole = f"{dish} {' '.join(n for n, _ in needs)}".lower()
        if hit := next(
            (
                w
                for w in bad
                if re.search(rf"\b{re.escape(w)}(?:e?s)?\b", whole)
                and not re.search(rf"\b{re.escape(w)}[- ]free\b|\bno {re.escape(w)}", whole)
            ),
            None,
        ):
            dropped.append((dish, hit))
            continue
        seen.add(x["date"])
        mins = x.get("minutes") if isinstance(x.get("minutes"), int) else 0
        how = [" ".join(str(s).split())[:160] for s in x.get("steps") or [] if str(s).strip()][:5]
        clash = next((e for e in out if e["start"][:10] == x["date"]), None)
        host = guests(m, meal, dt.date.fromisoformat(x["date"]))
        got_ = (
            world.change(
                "update",
                host["ref"],
                {
                    "notes": "\n".join(
                        [
                            dish,
                            *([f"{mins} minutes to make"] if mins else []),
                            *(f"{n}. {s}" for n, s in enumerate(how, 1)),
                        ]
                    )
                },
                f"For dinner with {' and '.join(host['names'])}",
            )
            if host
            else world.change(
                "create",
                "desk:event",
                {
                    "title": f"{meal.capitalize()}: {dish}",
                    "start": f"{x['date']} {lo}",
                    "end": f"{x['date']} {hi}",
                    "notes": "\n".join(
                        ([f"{mins} minutes"] if mins else [])
                        + [f"{n}. {s}" for n, s in enumerate(how, 1)]
                    ),
                },
                (f"{mins} minutes to make" if mins else "")
                + (
                    f". You have {clash['title']} then, so it’s one to take with you"
                    if clash
                    else ""
                ),
            )
        )
        for name, amount in needs:
            if name:
                buy.setdefault(name.lower(), [name, [], []])
                buy[name.lower()][1].append(amount)
                buy[name.lower()][2].append(dish)
                first.setdefault(name.lower(), got_["ref"])
    if not seen:
        raise Away("nothing usable")
    have = {
        re.split(r",|\(", i["title"])[0].strip().lower() for i in desk.list("item") if not i["got"]
    }
    for k, (name, amounts, dishes) in buy.items():
        if k in have:
            continue
        n = [x for x in amounts if x]
        much = n[0] if len(set(n)) == 1 and len(n) == 1 else " + ".join(added(n)[:4])
        world.change(
            "create",
            "desk:item",
            {
                "title": f"{name[:1].upper() + name[1:]}" + (f", {much}" if much else ""),
                "for": dishes[0] if len(set(dishes)) == 1 else f"{len(set(dishes))} {meal}s",
            },
            "",
            [first[k]],
        )
    left = [d for d in when if str(d) not in seen]
    s = "$" if m.us else "£"
    cost = got.get("cost") if isinstance(got.get("cost"), (int, float)) else 0
    cap = re.sub(r"\D", "", str(a.get("spend") or ""))
    word = "no one two three four five six seven".split()[len(seen)]
    said = f"{word.capitalize()} {a['like'].lower() + ' ' if a.get('like') and not SOME.match(a['like']) and len(str(a['like'])) < 24 and ',' not in a['like'] else ''}{meal if len(seen) == 1 else 'breakfasts' if meal == 'breakfast' else 'lunches' if meal == 'lunch' else 'dinners'}, for {a.get('people') or 1}."
    said = re.sub(
        r"\b(chinese|italian|indian|mexican|thai|japanese|korean|vietnamese|greek|french|spanish|american|turkish|lebanese|ethiopian|caribbean|mediterranean)\b",
        lambda x: x[0].capitalize(),
        said,
    )
    unsure = []
    if cost:
        unsure.append(
            f"I’d guess about {s}{cost:.0f} for the shopping"
            + (f", which is over your {s}{cap}" if cap and cost > float(cap) else "")
            + ". That’s an estimate, not shop prices."
        )
    if left:
        unsure.append(
            f"I haven’t got anything for {' or '.join(f'{d:%A}' for d in left)}"
            + (f", because {dropped[0][0]} has {dropped[0][1]} in it" if dropped else "")
            + "."
        )
    if note and any(str(e["start"][:10]) in seen for e in out):
        unsure.append(
            "Some are at a time when you have something on, so those are easy to take with you."
        )
    return m.settle(
        world,
        typed or f"Plan {meal}",
        said,
        {"form": {**form(m, typed, {**a, "meal": meal})}, "unsure": unsure, "ai": True},
    )


def start(m, typed: str, had: dict, straight: bool = False) -> dict:
    prefs = m.journal.get(f"prefs/{had['meal']}")
    if (
        prefs
        or straight
        or re.search(r"(?i)\bjust (?:plan|pick|do) (?:it|something)\b|\bsurprise me\b", typed)
    ):
        try:
            f = form(m, typed, had)
            p = plan(
                m,
                {
                    **{x["id"]: x["value"] for x in f["fields"]},
                    "meal": had["meal"],
                    "from": had.get("from", 0),
                },
                typed,
            )
            return {**p, "assumed": _assumed(p["form"])} if p.get("form") else p
        except Away:
            raise Refused("I couldn’t plan that just now. Try again in a minute.") from None
    return {
        "id": "",
        "status": "form",
        "goal": typed,
        "changes": [],
        "said": "",
        "form": form(m, typed, had),
    }


def _assumed(f: dict) -> str:
    v = {
        x["id"]: next(
            (o[1] for o in x.get("options") or [] if isinstance(o, list) and o[0] == x["value"]),
            x["value"],
        )
        for x in f["fields"]
    }
    return (
        f"Same as last time: for {v['people']}, {v['mins'].lower()}, {v['spend'].lower() if not v['spend'].startswith('Doesn') else 'any budget'}"
        + (f", no {v['avoid'].lower()}" if v["avoid"] else "")
        + "."
    )


def answered(m, goal: str, a: dict, remember: bool) -> dict:
    meal = a.get("meal") if a.get("meal") in AT else "dinner"
    a = {
        k: " ".join(str(v).split())[:120]
        for k, v in a.items()
        if k in ("people", "days", "like", "avoid", "mins", "spend", "from")
    } | {"meal": meal}
    learned = []
    if remember:
        m.journal.set(
            f"prefs/{meal}",
            {
                k: a[k]
                for k in ("people", "days", "like", "avoid", "mins", "spend")
                if a.get(k) and not (k == "like" and SOME.match(a[k]))
            },
        )
        if a.get("like") and not SOME.match(a["like"]):
            learned.append(know.add(m, know.YOU, f"Likes {a['like']} for {meal}"))
        if a.get("avoid"):
            learned.append(know.add(m, know.YOU, f"Leaves out {a['avoid']} when eating"))
    try:
        p = plan(m, a, goal)
    except Away:
        raise Refused("I couldn’t plan that just now. Try again in a minute.") from None
    return m.carry_out({**p, "learned": [x for x in learned if x]})
