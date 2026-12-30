from __future__ import annotations

import datetime as dt
import re

from . import say
from .world import Refused, Rehearsal

MEALS = [
    ("Lentil soup and bread", 35, "vegan", "red lentils, carrots, onions, bread"),
    ("Vegetable chilli", 45, "vegan", "kidney beans, chopped tomatoes, peppers, rice"),
    ("Chickpea curry", 30, "vegan", "chickpeas, coconut milk, spinach, rice"),
    ("Baked potatoes and beans", 60, "vegan", "baking potatoes, baked beans, salad"),
    ("Pasta with tomato sauce", 20, "vegan", "pasta, chopped tomatoes, garlic, basil"),
    ("Vegetable stir-fry", 20, "vegan", "noodles, broccoli, peppers, soy sauce"),
    ("Omelettes and salad", 15, "vegetarian", "eggs, cheese, salad"),
    ("Halloumi wraps", 20, "vegetarian", "halloumi, tortilla wraps, salad, yoghurt"),
    ("Macaroni cheese", 35, "vegetarian", "macaroni, cheese, milk, peas"),
    ("Fish fingers, chips and peas", 25, "fish", "fish fingers, oven chips, peas"),
    ("Salmon, rice and greens", 25, "fish", "salmon, rice, green beans"),
    ("Tuna pasta bake", 40, "fish", "tuna, pasta, sweetcorn, cheese"),
    ("Chicken fajitas", 30, "meat", "chicken, tortilla wraps, peppers, onions"),
    ("Roast chicken and vegetables", 95, "meat", "whole chicken, potatoes, carrots, broccoli"),
    ("Spaghetti bolognese", 45, "meat", "minced beef, spaghetti, chopped tomatoes, onions"),
    ("Sausages and mash", 35, "meat", "sausages, potatoes, onions, peas"),
]
DIETS = {
    "vegan": {"vegan"},
    "vegetarian": {"vegan", "vegetarian"},
    "pescatarian": {"vegan", "vegetarian", "fish"},
}

HAS = {
    "dairy": "milk cheese yoghurt halloumi butter cream mash macaroni",
    "milk": "cheese yoghurt halloumi butter cream mash macaroni",
    "lactose": "milk cheese yoghurt halloumi butter cream mash macaroni",
    "gluten": "pasta bread noodle spaghetti macaroni wrap sausage finger soy",
    "wheat": "pasta bread noodle spaghetti macaroni wrap sausage finger soy",
    "egg": "omelette noodle",
    "fish": "salmon tuna",
    "nut": "coconut",
    "soy": "noodle sausage bread",
    "seafood": "fish salmon tuna",
    "shellfish": "seafood",
}


def cal(world: Rehearsal) -> str:
    return "calendar" if "calendar" in world.apps else "desk"


def dinners(
    world: Rehearsal, now: dt.datetime, days: int = 5, diet: str = "", avoid: str = "", **_
) -> str:
    """Plan a week of dinners."""
    notes = " ".join(n["title"] + " " + n["text"] for n in world.list("desk", "note")).lower()
    diet = diet or next(
        (
            d
            for d in DIETS
            if re.search(
                rf"\b(we|i|i'm|we're|family) .{{0,20}}{d}\b|{d} (?:family|household|only)", notes
            )
        ),
        "",
    )
    bad = {w.strip().rstrip("s") for w in re.split(r",| and ", avoid.lower()) if w.strip()}
    bad |= {m.rstrip("s") for m in re.findall(r"allerg(?:ic|y) to (?:a |the )?(\w+)", notes)}
    found = bad | {w for b in bad for w in HAS.get(b, "").split()}
    pool = [
        m
        for m in MEALS
        if (not diet or m[2] in DIETS[diet])
        and not any(b in (m[0] + " " + m[3]).lower() for b in found)
    ]
    if len(pool) < days:
        raise Refused("Not enough of the dinners I know fit that. Try fewer days.")
    events = say.expand(
        world.list(cal(world), "event"), now.date(), now.date() + dt.timedelta(days=days + 1)
    )
    first = now.date() + dt.timedelta(days=now.hour >= 17)
    busy_days, bought = [], {i["title"].lower() for i in world.list("desk", "item") if not i["got"]}
    turn = first.toordinal() // 7
    pool = pool[turn % len(pool) :] + pool[: turn % len(pool)]
    last_kind = ""
    for n in range(days):
        day = first + dt.timedelta(days=n)
        busy = next(
            (
                e
                for e in events
                if not e.get("allday")
                and e["start"][:10] == day.isoformat()
                and e["start"][11:] < "21:00"
                and e["end"][11:] > "16:30"
                and not e["title"].startswith("Dinner:")
            ),
            None,
        )
        if any(
            e["title"].startswith("Dinner:") and e["start"][:10] == day.isoformat()
            for e in events + world.list("desk", "event")
        ):
            continue
        fits = [m for m in pool if (m[1] <= 25 if busy else m[1] > 20)] or pool
        meal = next((m for m in fits if m[2] != last_kind), fits[0])
        pool.remove(meal)
        last_kind = meal[2]
        if busy:
            busy_days.append(f"{day:%A}")
        start = f"{dt.datetime.combine(day, dt.time(18, 30)) - dt.timedelta(minutes=meal[1]):%H:%M}"
        got = world.change(
            "create",
            "desk:event",
            {"title": f"Dinner: {meal[0]}", "start": f"{day} {start}", "end": f"{day} 19:15"},
            f"{meal[1]} minutes to make" + (f", because of {busy['title']}" if busy else ""),
        )
        for item in meal[3].split(", "):
            if item not in bought:
                bought.add(item)
                world.change(
                    "create",
                    "desk:item",
                    {"title": item[:1].upper() + item[1:], "for": meal[0]},
                    "",
                    [got["ref"]],
                )
    if not world.changes:
        return "Those days already have dinners planned."
    return (
        (
            "Quick meals on "
            + (
                ", ".join(busy_days[:3][:-1]) + " and " + busy_days[:3][-1]
                if len(busy_days) > 1
                else busy_days[0]
            )
            + ", when you're out. "
            if busy_days
            else ""
        )
        + ("All " + diet + ". " if diet else "")
        + (
            f"No {' or '.join(sorted(bad))}, as far as I can tell from the ingredients. Always check the labels."
            if bad
            else ""
        )
    )


def birthdays(world: Rehearsal, now: dt.datetime, within: int = 21, **_) -> str:
    n, have = 0, {t["title"].lower() for t in world.list("desk", "task")}
    for p in world.list("desk", "person"):
        m = re.fullmatch(r"(?:(\d{4})-)?(\d\d)-(\d\d)", p["birthday"] or "")
        if not m:
            continue
        for y in (now.year, now.year + 1):
            try:
                day = dt.date(y, int(m.group(2)), int(m.group(3)))
            except ValueError:
                day = dt.date(y, 2, 28)
            if day >= now.date():
                break
        left = (day - now.date()).days
        if left > int(within) or f"get a present for {p['name']}".lower() in have:
            continue
        n += 1
        age = f" turns {day.year - int(m.group(1))}" if m.group(1) else "'s birthday is"
        why = f"{p['name']}{age} on {day.day} {day:%B}"
        world.change(
            "create",
            "desk:task",
            {
                "title": f"Get a present for {p['name']}",
                "due": max(now.date(), day - dt.timedelta(days=5)).isoformat(),
                "notes": p["notes"],
            },
            why + (f". You noted: {p['notes']}" if p["notes"] else ""),
        )
        world.change(
            "create",
            "desk:task",
            {
                "title": f"Send a card to {p['name']}",
                "due": max(now.date(), day - dt.timedelta(days=4)).isoformat(),
            },
            why,
        )
        world.change(
            "create",
            "desk:event",
            {
                "title": f"{p['name']}'s birthday, give them a call",
                "start": f"{day} 18:00",
                "end": f"{day} 18:15",
            },
            why,
        )
    return (
        f"{n} {'birthday' if n == 1 else 'birthdays'} in the next {within} days."
        if n
        else "No birthdays in the next three weeks."
    )


def bills(world: Rehearsal, now: dt.datetime, within: int = 10, **_) -> str:
    rows = [
        b
        for b in world.list("desk", "bill")
        if not b["paid"]
        and b["due"]
        and b["due"] <= (now.date() + dt.timedelta(days=int(within))).isoformat()
    ]
    have = {t["title"] for t in world.list("desk", "task")}
    for b in rows:
        title = f"Pay {b['title']}: {b['currency']}{b['amount']:.2f}"
        if title not in have:
            world.change(
                "create",
                "desk:task",
                {"title": title, "due": b["due"]},
                "I never pay anything myself",
            )
    return (
        f"{b0(rows)} due in the next {within} days, {total(rows)} in all."
        if rows
        else "No bills due soon."
    )


def b0(rows):
    return f"{len(rows)} {'bill' if len(rows) == 1 else 'bills'}"


def total(rows):
    return (rows[0]["currency"] if rows else "") + f"{sum(b['amount'] for b in rows):,.2f}"


TRIP = re.compile(
    r"\b(away|cabin|trip|flight|fly to|holiday|vacation|airbnb|hotel|cottage|camping|weekend (?:in|at)|travel)\b",
    re.I,
)


def packing(world: Rehearsal, now: dt.datetime, **_) -> str:
    trips = sorted(
        (
            e
            for e in world.list(cal(world), "event")
            if TRIP.search(e["title"]) and e["start"][:10] >= now.date().isoformat()
        ),
        key=lambda e: e["start"],
    )
    if not trips:
        raise Refused(
            "I can't see a trip in your calendar. Add one first, like “trip to Chicago from 4 June to 8 June”."
        )
    e = trips[0]
    start = dt.date.fromisoformat(e["start"][:10])
    nights = max(1, (dt.date.fromisoformat(e["end"][:10]) - start).days)
    t = e["title"].lower()
    kit = [
        "Phone chargers",
        "Toothbrushes and toothpaste",
        "Medicines",
        f"Underwear and socks for {nights + 1} days",
        "Something warm",
        "Keys and wallet",
    ]
    if re.search(r"flight|fly|airport", t):
        kit += ["Passports", "Boarding passes", "Liquids in a clear bag"]
    if re.search(r"beach|spain|greece|sun|pool", t):
        kit += ["Swimwear", "Sunscreen"]
    if re.search(r"camp", t):
        kit += ["Tent and pegs", "Sleeping bags", "Flashlight"]
    if start.month in (11, 12, 1, 2, 3):
        kit += ["Coats, hats and gloves"]
    eve = start - dt.timedelta(days=1)
    note = world.change(
        "create",
        "desk:note",
        {"title": f"Packing for {e['title']}", "text": "\n".join("- " + k for k in kit)},
        f"You leave on {start:%A} for {nights} {'night' if nights == 1 else 'nights'}",
    )
    for title, day in (
        ("Pack, using the list", eve),
        ("Take out the trash and check the fridge", eve),
        ("Turn the heating down and lock up", start),
    ):
        world.change(
            "create",
            "desk:task",
            {
                "title": title,
                "due": max(day, now.date()).isoformat(),
                "notes": f"For: {e['title']}",
            },
            "Before you go",
            [note["ref"]],
        )
    return f"For {e['title']}, leaving {start:%A}."


def post(world: Rehearsal, now: dt.datetime, us: bool = False, **_) -> str:
    from . import doorstep, reader

    app = "mail" if "mail" in world.apps else "letterbox" if "letterbox" in world.apps else ""
    if not app:
        raise Refused(
            "No mailbox is connected. You can still paste an email or drop a letter here."
        )
    found, ads, kept = 0, [], 0
    kind = "thread" if app == "mail" else "letter"
    for t in world.list(app, kind):
        if not t.get("unread", True):
            continue
        full = world.read(t["ref"])
        if tell := doorstep.tell(full["from"], full["text"]):
            if app == "mail":
                world.change("update", t["ref"], {"inbox": False}, f"It looks like a scam. {tell}")
            continue
        if reader.is_junk(full["from"], full["title"], full["text"]):
            if app == "mail":
                ads.append((t["ref"], full))
            continue
        got = reader.letter(world, full["title"], full["text"], now, us=us, calendar=cal(world))
        found += any(v for k, v in got.items() if k not in ("past", "already"))
    told = (
        world.heed(
            [
                (
                    "mail/thread/update",
                    f"Archive the email “{f['title']}” from {f['from']}\n{f['text'][:300]}",
                )
                for _, f in ads
            ]
        )
        if ads and hasattr(world, "heed")
        else {}
    )
    for n, (ref, f) in enumerate(ads):
        if n in told:
            kept += 1
        else:
            world.change(
                "update",
                ref,
                {"inbox": False},
                f"It was an advertisement: “{reader.selling(f['title'], f['text'])}”",
            )
    junk = len(ads) - kept
    return (
        f"{found} {'message needs' if found == 1 else 'messages need'} something from you."
        + (f" {junk} {'is' if junk == 1 else 'are'} only advertising." if junk else "")
        + (f" I left {kept} in your inbox, as you asked." if kept else "")
    )


JOBS = {
    "dinners": dinners,
    "birthdays": birthdays,
    "bills": bills,
    "packing": packing,
    "post": post,
}
RECIPES = [
    {
        "id": "post",
        "name": "Go through my mail",
        "say": "Pull out dates, bills and things to do, and archive the ads",
        "job": "post",
        "needs": ["mail", "letterbox"],
    },
    {
        "id": "dinners",
        "name": "Plan this week's dinners",
        "say": "Quick meals on busy evenings, with one shopping list",
        "job": "dinners",
        "ask": {"days": 5},
    },
    {
        "id": "bills",
        "name": "Remind me about bills",
        "say": "One reminder for each bill due in the next 10 days",
        "job": "bills",
    },
    {
        "id": "birthdays",
        "name": "Get ready for birthdays",
        "say": "A present, a card and a reminder to call",
        "job": "birthdays",
    },
    {
        "id": "packing",
        "name": "Get ready for a trip",
        "say": "A packing list and the jobs before you leave",
        "job": "packing",
    },
]
