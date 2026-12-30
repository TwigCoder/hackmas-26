from __future__ import annotations

import datetime as dt
import time

from . import money, papers, welcome
from .journal import new_id
from .world import Refused

STEPS = (
    "move",
    "today",
    "rain",
    "clash",
    "letter",
    "fix",
    "cal",
    "bill",
    "mail",
    "say",
    "ask",
    "money",
    "pay",
    "price",
    "dinners",
    "write",
    "undo",
    "auto",
)
ASK = (
    "What time does the school gate close?",
    "Can Biscuit eat before the vet?",
    "Are phones allowed on the zoo trip?",
)
SAY = "Mia's recital is on Friday at 5, we're out of eggs, and remind me to call Grandma Rose tomorrow"
CANCEL = "Cancel my gym membership"


def _day(m, n: int) -> dt.date:
    return m.clock().date() + dt.timedelta(days=n)


def _say(m, n: int) -> str:
    d = _day(m, n)
    return f"{d:%A}, {d:%B} {d.day}" if m.us else f"{d:%A} {d.day} {d:%B}"


def _people(m, add):
    for name, n, age, note in (
        ("Grandma Rose", 6, 80, "likes crosswords and good tea"),
        ("Mia", 41, 6, "wants a scooter"),
        ("Leo", 118, 9, "anything about space"),
        ("Jo", 203, 41, ""),
    ):
        d = _day(m, n)
        if (d.month, d.day) == (2, 29):
            d += dt.timedelta(days=1)
        add("person", name=name, birthday=f"{d.year - age}-{d:%m-%d}", notes=note)
    for title, text in (
        ("Food at home", "Leo is allergic to nuts."),
        ("Grandma Rose's door code", "4417, then press the green key."),
        ("Shoe sizes", "Leo 2, Mia 11."),
        ("Biscuit", "Brown spaniel. Scared of fireworks. Vet is Riverside Vets."),
    ):
        add("note", title=title, text=text)


def _week(m, add):
    def event(title, n, a, b, place="", every=""):
        add(
            "event",
            title=title,
            start=f"{_day(m, n)} {a}",
            end=f"{_day(m, n)} {b}",
            place=place,
            every=every,
        )

    event("Scout bake sale", 1, "09:00", "11:00", "Scout hall")
    event("Leo's soccer in the park", 2, "16:00", "17:30", "Alder Park")
    event("Mia's dentist", 3, "15:30", "16:15", "Bright Smiles")
    event("Parent-teacher meeting", 3, "16:00", "16:45", "Maple Street School")
    event("Leo's swimming club", 1, "18:00", "18:45", "City pool", "week")
    event("Mia's ballet", 4, "17:00", "17:45", "Studio 5", "week")
    event("Lunch at Grandma Rose's", 5, "12:00", "14:00")
    event("Biscuit at the vet", 8, "10:00", "10:30", "Riverside Vets")
    event("Book club", 9, "19:30", "21:00", "Jo's turn to host", "month")
    add(
        "event",
        title="Cabin weekend",
        start=f"{_day(m, 18)} 00:00",
        end=f"{_day(m, 20)} 23:59",
        allday=True,
    )


def _lists(m, add):
    for title, n, every in (
        ("Return the library books", -1, ""),
        ("Take the trash out", 2, "week"),
        ("Renew the car registration", 12, ""),
        ("Book summer camp", 24, ""),
        ("Water the plants", 1, "week"),
    ):
        add("task", title=title, due=_day(m, n).isoformat(), every=every)
    for title, what in (
        ("Milk", ""),
        ("Dog food", ""),
        ("Dish soap", ""),
        ("Bananas", ""),
        ("Flour", "Scout bake sale"),
        ("Cupcake cases", "Scout bake sale"),
    ):
        add("item", title=title, **{"for": what})


def _bills(m, add):
    c = "$" if m.us else "£"
    for title, v, n in (
        ("Rent", 1450, 9),
        ("Brightside Electric", 84, 6),
        ("Internet", 59.99, 13),
        ("Filmbox", 15.49, 16),
        ("Gym membership", 38, 19),
        ("Car insurance", 112, 23),
    ):
        add("bill", title=title, amount=v, currency=c, due=_day(m, n).isoformat(), every="month")


def _letters(m, add):
    c = "$" if m.us else "£"
    for title, text in (
        (
            "School handbook",
            "Maple Street School handbook\n\nThe school gate opens at 8:30am and closes at 8:50am. Late children should sign in at the office.\n\nWe are a nut free school. Please don't send peanut butter.\n\nThe library is open on Tuesdays and Thursdays.",
        ),
        (
            "Biscuit's check-up",
            f"Riverside Vets\n\nBiscuit is booked in on {_say(m, 8)} at 10am.\n\nPlease don't give Biscuit any food after 10pm the night before. Water is fine.\n\nBring the blue vaccination card.",
        ),
        (
            "Your tenancy",
            "Oakwood Lettings\n\nPlease ask us before painting or putting up shelves.\n\nQuiet hours are from 10pm to 7am.\n\nReport leaks straight away by calling the office.",
        ),
        (
            "Gym membership",
            f"Northside Gym\n\nYour membership is {c}38.00 a month.\n\nTo cancel, write to membership@northsidegym.example at least 30 days before your next payment.\n\nLockers are cleared every Sunday.",
        ),
        (
            "Swimming club",
            "City Pool\n\nChildren need goggles and a swim cap.\n\nParents can watch from the balcony. There is no lesson in half term week.",
        ),
    ):
        papers.keep(m, title, text)


def _spending(m, add):
    money.keep(
        m,
        "Family account.csv",
        [(d, w, v) for d, w, v in _payments(m) if d < _day(m, -7)],
        "$" if m.us else "£",
    )
    m.journal.set("budget", 2800)


PARTS = {
    "people": _people,
    "week": _week,
    "lists": _lists,
    "bills": _bills,
    "letters": _letters,
    "spending": _spending,
}


def _payments(m) -> list[tuple]:
    today, rows = m.clock().date(), []
    for n in range(1, 95):
        d = today - dt.timedelta(days=n)

        def pay(what, v):
            rows.append((d, what, round(v, 2)))

        if d.day == 1:
            pay("OAKWOOD LETTINGS RENT", 1450)
        if d.day == 5:
            pay("BRIGHTSIDE ELECTRIC", 84)
        if d.day == 19:
            pay("NORTHSIDE GYM", 38)
        if d.weekday() == 5:
            pay("GREENLEAF GROCERY", 96 + d.day * 7 % 40 + 0.35)
        if d.weekday() == 2:
            pay("CORNER MARKET", 18 + d.day % 9 + 0.8)
        if n % 6 == 1:
            pay("MORNING STAR COFFEE", 4 + d.day % 5 + 0.25)
        if n % 13 == 5:
            pay("HILLTOP GAS STATION" if m.us else "HILLTOP PETROL STATION", 38 + d.day % 8 + 0.1)
        if n % 30 == 4:
            pay("FILMBOX", 17.99 if n < 30 else 15.49)
        if n % 21 == 11:
            pay("MAPLE SHOES", 42)
        if n == 3:
            pay("PIZZA PLACE", 34.5)
            pay("PIZZA PLACE", 34.5)
        elif n % 9 == 0:
            pay("PIZZA PLACE", 24 + d.day % 11 + 0.5)
    return rows


def statement(m) -> str:
    c = "-$" if m.us else "-£"
    return "Date,Description,Amount\n" + "".join(
        f"{d.isoformat()},{w},{c}{v:.2f}\n" for d, w, v in sorted(_payments(m)) if d >= _day(m, -7)
    )


def electric(m) -> dict:
    c = "$" if m.us else "£"
    return {
        "name": "Electric bill",
        "from": "Brightside Electric",
        "parts": [
            ["Brightside Electric\n\nYour electric bill of ", ""],
            [f"{c}312.40 is due by {_say(m, 12)}", "Bill"],
            [".\n\nPlease ", ""],
            [f"send us a meter reading by {_say(m, 7)}", "To-do"],
            [".\n\nThank you,\nBrightside Electric", ""],
        ],
    }


def mail(m) -> tuple[str, str, str]:
    return (
        "office@riversidevets.example",
        "Biscuit's booster",
        f"Hello,\n\nBiscuit's booster is on {_say(m, 15)} at 9:30am.\n\n{'$' if m.us else '£'}45.00 is payable by {_say(m, 15)}.\n\nThank you,\nRiverside Vets",
    )


def state(m) -> dict:
    return {
        "done": m.journal.get("steps") or [],
        "steps": STEPS,
        "electric": electric(m),
        "ask": ASK,
        "cancel": CANCEL,
        "say": [SAY, *welcome.tries(False)[1:]] if m.brain.on else welcome.tries(False),
    }


def step(m, what: str, part: str = "") -> dict:
    if not m.trial:
        raise Refused("That only works in the tour.")

    def add(kind, **f):
        m.apps["desk"].create(kind, f, new_id("k"))

    done = m.journal.get("steps") or []
    if what == "build":
        if part not in PARTS:
            raise Refused("I don't know that part")
        if part not in (built := m.journal.get("built") or []):
            PARTS[part](m, add)
            m.journal.set("built", [*built, part])
    elif what == "done":
        if part in STEPS and part not in done:
            m.journal.set("steps", [*done, part])
    elif what == "letter":
        return welcome.practise(m)
    elif what == "bill":
        item = electric(m)
        return m.give(item["name"], welcome.words(item))
    elif what == "mail":
        sender, subject, text = mail(m)
        return m.give(subject, text, first=False, mail=sender)
    elif what == "statement":
        return m.give("This week.csv", statement(m))
    else:
        raise Refused("I don't know that step")
    return {"done": m.journal.get("steps") or []}


def start(m, name: str, ai) -> None:
    m.journal.set("name", name)
    m.journal.set("welcomed", time.time())
    m.journal.set("ai", ai if ai is not None else False)
