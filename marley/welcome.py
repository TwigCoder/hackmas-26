"""A new person's first few minutes: who they are, a letter to practise on, and tidying up after."""
from __future__ import annotations

import datetime as dt
import re
import time

from . import money, papers
from .world import Refused, Rehearsal

SIMPLE = "Remind me to call Grandma tomorrow at 6pm"
TRY = "The vet is Tuesday at 3, we're out of milk, and remind me to call Grandma tomorrow"  # needs the AI
def tries(ai: bool) -> list[str]: return [TRY if ai else SIMPLE, "Take the trash out every Tuesday", "Buy eggs, bread and paper towels"]


QUESTION = "Are phones allowed on the zoo trip?"
DOG = "Can the dog be in the kitchen?"
SPENT = "Example statement"
SCHOOL = "Maple Street School"
FOOD = ("Vegetarian", "Vegan", "Pescatarian", "Nuts", "Dairy", "Gluten", "Eggs", "Fish", "Shellfish")


def service(now: dt.datetime, us: bool) -> dict:
    """A made-up letter, dated from today, with the parts worth noticing marked."""
    def say(n):
        d = now.date() + dt.timedelta(days=n)
        return f"{d:%A}, {d:%B} {d.day}" if us else f"{d:%A} {d.day} {d:%B}"
    first = next(n for n in range(10, 17) if (now.date() + dt.timedelta(days=n)).weekday() == 1)
    money = "$" if us else "£"
    heater = "furnace" if us else "boiler"
    return {"name": f"{heater.capitalize()} service", "from": "Hearth and Flue Heating", "parts": [
        [f"Dear customer,\n\nYour yearly {heater} service is booked for ", ""],
        [f"{say(first)} between 9am and 1pm", "Calendar"], [".\n\nPlease ", ""],
        [f"clear the space around the {heater} by {say(first - 1)}", "To-do"], [".\n\n", ""],
        [f"{money}72.00 is payable by {say(first + 14)}", "Bill"], [".\n\nPlease keep pets out of the kitchen while our technician works.\n\nThank you,\nHearth and Flue Heating", ""]]}


def sample(now: dt.datetime, us: bool) -> dict:
    """The letter you practise on. One of everything: a date, a bill, a to-do and things to buy."""
    def say(n):
        d = now.date() + dt.timedelta(days=n)
        return f"{d:%A}, {d:%B} {d.day}" if us else f"{d:%A} {d.day} {d:%B}"
    trip = next(n for n in range(14, 21) if (now.date() + dt.timedelta(days=n)).weekday() == 3)
    return {"name": "Zoo trip", "from": SCHOOL, "parts": [
        ["Dear families,\n\nOur class trip to the zoo is on ", ""], [f"{say(trip)} from 9am to 2:30pm", "Calendar"],
        [".\n\n", ""], [f"{'$' if us else '£'}18.00 is payable by {say(trip - 6)}", "Money"],
        [".\n\nPlease ", ""], [f"return the permission slip by {say(trip - 8)}", "To-do"],
        [".\n\nChildren should ", ""], ["bring a packed lunch, a water bottle and sunscreen", "Shopping"],
        [f".\n\nPhones must stay at home.\n\nThank you,\n{SCHOOL}", ""]]}


def statement(now: dt.datetime, us: bool) -> str:
    """Three made-up months of ordinary spending, as a bank would export it."""
    today, rows = now.date(), []
    for n in range(92):
        d = today - dt.timedelta(days=n)
        if d.day == 1: rows.append((d, "OAKWOOD RENT", 1450))
        if d.day == 4: rows.append((d, "BRIGHTSIDE ELECTRIC BILL", 82 + d.month % 5 * 6))
        if d.day == 9: rows.append((d, "FILMBOX STREAMING", 15.49))
        if d.weekday() == 5: rows.append((d, "GREENLEAF GROCERY", 96 + d.day * 7 % 40 + .35))
        if d.weekday() == 2: rows.append((d, "CORNER MARKET", 18 + d.day % 9 + .8))
        if d.weekday() == 4: rows.append((d, "PIZZA PLACE", 24 + d.day % 11 + .5))
        if n % 11 == 3: rows.append((d, "HILLTOP GAS STATION" if us else "HILLTOP PETROL STATION", 38 + d.day % 8 + .1))
        if d.day == 17: rows.append((d, "CITY PHARMACY", 21.6))
    return "Date,Description,Amount\n" + "".join(f"{d.isoformat()},{w},{'-$' if us else '-£'}{v:.2f}\n" for d, w, v in sorted(rows))


def words(letter: dict) -> str:
    return "".join(p[0] for p in letter["parts"])


def welcome(m, name: str, people: list, food: list) -> dict:
    """What you tell him on the first page. Kept like anything else, so it can be undone."""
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
            raise Refused(f"{who}'s birthday isn't a real date")
        have.add(who.lower())
        w.change("create", "desk:person", {"name": who, "birthday": day}, "You told me who's at home")
    picked = [f for f in FOOD if f in food]
    diet, avoid = [f.lower() for f in picked[:3] if f in FOOD[:3]], [f.lower() for f in picked if f not in FOOD[:3]]
    if picked:
        text = " ".join([f"We're {d}." for d in diet[:1]] + [f"Allergic to {a}." for a in avoid])
        if not any(n["title"] == "Food at home" and n["text"] == text for n in w.list("desk", "note")):
            w.change("create", "desk:note", {"title": "Food at home", "text": text}, "You told me about food")
    with m.lock:
        if w.changes:
            m.live.commit(w.changes, "you", "What you told me")
        if name:
            m.journal.set("name", name)
        m.journal.set("welcomed", time.time())
        m.mind.wake.set()
        m.journal.set("tour", {"from": time.time(), "over": False, "hide": m.journal.get("tour", {}).get("hide", [])})
    return m.state()


def practise(m) -> dict:
    """Read the made-up letter, for real."""
    letter = sample(m.clock(), m.us)
    p = m.give(letter["name"], words(letter))
    if p["status"] == "empty":
        raise Refused("You've already added this one.")
    p["sample"] = True
    m.journal.set(f"proposal/{p['id']}", p)
    return p


def tour(m, what: str) -> dict:
    """again: start over. over: finished or skipped. clear: finished, and take the examples back."""
    now = m.journal.get("tour") or {"from": time.time(), "over": True, "hide": []}
    if what == "letter":  # so the question at the end always has its letter
        l = sample(m.clock(), m.us); papers.keep(m, l["name"], words(l))
        return m.state()
    if what == "statement":
        if not any(f["name"].startswith(SPENT) for f in money.files(m)):
            p = m.give(f"{SPENT}.csv", statement(m.clock(), m.us)); p["sample"] = True
            m.journal.set(f"proposal/{p['id']}", p)
        return m.state()
    if what == "again":
        now = {**now, "from": time.time(), "over": False}
    elif what in ("over", "clear"):
        now = {**now, "over": True}
    else:
        raise Refused("I don't know that step")
    if what in ("again", "clear"):
        for r in papers.listed(m):
            text = m.journal.get(f"papers/{r['id']}")["text"]
            if SCHOOL in text and "Phones must stay at home." in text or "Hearth and Flue Heating" in text: papers.forget(m, r["id"])
        for f in money.files(m):
            if f["name"].startswith(SPENT): m.journal.drop(f"money/{f['id']}")
        mine = [p for p in m.proposals() if p.get("sample") or (p["goal"] in tries(True) + [SIMPLE] and p["at"] >= (m.journal.get("tour") or {}).get("from", 0))]
        runs = {p["id"] for p in mine}
        for p in mine:
            m.dismiss(p["id"])
        links = [l for l in m.journal.links().values() if l["run"] in runs]
        ids = [l["id"] for l in links if l["status"] == "done"]
        if ids:
            m.undo(ids, force=True)
        # Practising isn't a lesson, so nothing here should colour what he suggests later.
        gone = {l["id"] for l in links}
        for r in m.mind.all("regret"):
            if r.get("link") in gone:
                m.mind.forget("regret", r["id"])
        m.journal.set("lessons", [x for x in m.journal.get("lessons") or [] if x.get("link") not in gone])
        now["hide"] = sorted(set(now["hide"]) | runs)
    m.journal.set("tour", now)
    m.mind.wake.set()
    return m.state()


def export(m) -> dict:
    """Everything he holds about you, in a file you can read."""
    desk = {k: m.apps["desk"].list(k) for k in ("task", "event", "note", "item", "bill", "spend", "person")}
    return {"name": m.journal.get("name", ""), "saved": m.clock().isoformat(timespec="seconds"), **desk,
            "papers": [m.journal.get(n) for n in m.journal.names("papers/")], "statements": money.files(m), "routines": m.routines(), "rules": m.rules(), "history": m.journal.events()}
