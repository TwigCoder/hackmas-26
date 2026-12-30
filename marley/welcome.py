from __future__ import annotations

import datetime as dt
import re
import time

from . import money, papers
from .world import Refused, Rehearsal

SIMPLE = "Remind me to call Grandma tomorrow at 6pm"
TRY = "The vet is Tuesday at 3, we're out of milk, and remind me to call Grandma tomorrow"


def tries(ai: bool) -> list[str]:
    return [
        TRY if ai else SIMPLE,
        "Take the trash out every Tuesday",
        "Buy eggs, bread and paper towels",
    ]


QUESTION = "Are phones allowed on the zoo trip?"
DOG = "Can the dog be in the kitchen?"
SPENT = "Example statement"
SCHOOL = "Maple Street School"
FOOD = (
    "Vegetarian",
    "Vegan",
    "Pescatarian",
    "Nuts",
    "Dairy",
    "Gluten",
    "Eggs",
    "Fish",
    "Shellfish",
)


def service(now: dt.datetime, us: bool) -> dict:

    def say(n):
        d = now.date() + dt.timedelta(days=n)
        return f"{d:%A}, {d:%B} {d.day}" if us else f"{d:%A} {d.day} {d:%B}"

    first = next(n for n in range(10, 17) if (now.date() + dt.timedelta(days=n)).weekday() == 1)
    money = "$" if us else "£"
    heater = "furnace" if us else "boiler"
    return {
        "name": f"{heater.capitalize()} service",
        "from": "Hearth and Flue Heating",
        "parts": [
            [f"Dear customer,\n\nYour yearly {heater} service is booked for ", ""],
            [f"{say(first)} between 9am and 1pm", "Calendar"],
            [".\n\nPlease ", ""],
            [f"clear the space around the {heater} by {say(first - 1)}", "To-do"],
            [".\n\n", ""],
            [f"{money}72.00 is payable by {say(first + 14)}", "Bill"],
            [
                ".\n\nPlease keep pets out of the kitchen while our technician works.\n\nThank you,\nHearth and Flue Heating",
                "",
            ],
        ],
    }


def sample(now: dt.datetime, us: bool) -> dict:

    def say(n):
        d = now.date() + dt.timedelta(days=n)
        return f"{d:%A}, {d:%B} {d.day}" if us else f"{d:%A} {d.day} {d:%B}"

    trip = next(n for n in range(14, 21) if (now.date() + dt.timedelta(days=n)).weekday() == 3)
    return {
        "name": "Zoo trip",
        "from": SCHOOL,
        "parts": [
            ["Dear families,\n\nOur class trip to the zoo is on ", ""],
            [f"{say(trip)} from 9am to 2:30pm", "Calendar"],
            [".\n\n", ""],
            [f"{'$' if us else '£'}18.00 is payable by {say(trip - 6)}", "Money"],
            [".\n\nPlease ", ""],
            [f"return the permission slip by {say(trip - 8)}", "To-do"],
            [".\n\nChildren should ", ""],
            ["bring a packed lunch, a water bottle and sunscreen", "Shopping"],
            [f".\n\nPhones must stay at home.\n\nThank you,\n{SCHOOL}", ""],
        ],
    }


def words(letter: dict) -> str:
    return "".join(p[0] for p in letter["parts"])


def welcome(m, name: str, people: list, food: list) -> dict:
    name = " ".join(str(name).split())[:40]
    w = Rehearsal(m.apps)
    have = {p["name"].lower() for p in w.list("desk", "person")}
    for p in list(people)[:12]:
        who, day = " ".join(str(p.get("name", "")).split())[:40], str(p.get("birthday", ""))
        if not who or who.lower() in have:
            continue
        if day and not re.fullmatch(r"(\d{4}-)?\d\d-\d\d", day):
            raise Refused(f"That isn't a birthday I understand for {who}")
        try:
            day and dt.date.fromisoformat(day if len(day) > 5 else f"2028-{day}")
        except ValueError:
            raise Refused(f"{who}'s birthday isn't a real date") from None
        have.add(who.lower())
        w.change(
            "create", "desk:person", {"name": who, "birthday": day}, "You told me who's at home"
        )
    picked = [f for f in FOOD if f in food]
    diet, avoid = (
        [f.lower() for f in picked[:3] if f in FOOD[:3]],
        [f.lower() for f in picked if f not in FOOD[:3]],
    )
    if picked:
        text = " ".join([f"We're {d}." for d in diet[:1]] + [f"Allergic to {a}." for a in avoid])
        if not any(
            n["title"] == "Food at home" and n["text"] == text for n in w.list("desk", "note")
        ):
            w.change(
                "create",
                "desk:note",
                {"title": "Food at home", "text": text},
                "You told me about food",
            )
    with m.lock:
        if w.changes:
            m.live.commit(w.changes, "you", "What you told me")
        if name:
            m.journal.set("name", name)
        m.journal.set("welcomed", time.time())
        m.mind.wake.set()
        m.journal.set(
            "tour",
            {
                "from": time.time(),
                "over": bool((m.journal.get("tour") or {}).get("over")),
                "hide": (m.journal.get("tour") or {}).get("hide", []),
            },
        )
    return m.state()


def practise(m) -> dict:
    letter = sample(m.clock(), m.us)
    p = m.give(letter["name"], words(letter))
    if p["status"] == "empty":
        raise Refused("You've already added this one.")
    p["sample"] = True
    m.journal.set(f"proposal/{p['id']}", p)
    return p


def tour(m, what: str) -> dict:
    now = m.journal.get("tour") or {"from": time.time(), "over": True, "hide": []}
    if what in ("over", "clear"):
        now = {**now, "over": True}
    else:
        raise Refused("I don't know that step")
    if what == "clear":
        for r in papers.listed(m):
            text = m.journal.get(f"papers/{r['id']}")["text"]
            if (
                SCHOOL in text
                and "Phones must stay at home." in text
                or "Hearth and Flue Heating" in text
            ):
                papers.forget(m, r["id"])
        for f in money.files(m):
            if f["name"].startswith(SPENT):
                m.journal.drop(f"money/{f['id']}")
        mine = [
            p
            for p in m.proposals()
            if p.get("sample")
            or (
                p["goal"] in tries(True) + [SIMPLE]
                and p["at"] >= (m.journal.get("tour") or {}).get("from", 0)
            )
        ]
        runs = {p["id"] for p in mine}
        for p in mine:
            m.dismiss(p["id"])
        links = [link for link in m.journal.links().values() if link["run"] in runs]
        ids = [link["id"] for link in links if link["status"] == "done"]
        if ids:
            m.undo(ids, force=True)
        gone = {link["id"] for link in links}
        for r in m.mind.all("regret"):
            if r.get("link") in gone:
                m.mind.forget("regret", r["id"])
        m.journal.set(
            "lessons", [x for x in m.journal.get("lessons") or [] if x.get("link") not in gone]
        )
        now["hide"] = sorted(set(now["hide"]) | runs)
    m.journal.set("tour", now)
    m.mind.wake.set()
    return m.state()


def export(m) -> dict:
    desk = {
        k: m.apps["desk"].list(k)
        for k in ("task", "event", "note", "item", "bill", "spend", "person")
    }
    return {
        "name": m.journal.get("name", ""),
        "saved": m.clock().isoformat(timespec="seconds"),
        **desk,
        "papers": [m.journal.get(n) for n in m.journal.names("papers/")],
        "statements": money.files(m),
        "routines": m.routines(),
        "rules": m.rules(),
        "history": m.journal.events(),
    }
