import datetime as dt

import pytest

from marley import papers
from marley.core import Marley

NOW = dt.datetime(2026, 12, 27, 12, 0)


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.practice = True
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    for k, f in [
        ("event", {"title": "Dentist", "start": "2027-01-05 09:00", "end": "2027-01-05 10:00"}),
        (
            "event",
            {"title": "Lunch at Rose's", "start": "2027-01-01 12:00", "end": "2027-01-01 14:00"},
        ),
        ("event", {"title": "Bake sale", "start": "2026-12-28 09:00", "end": "2026-12-28 11:00"}),
        ("task", {"title": "Water the plants", "due": "2026-12-28"}),
        (
            "bill",
            {
                "title": "Rent",
                "amount": 1450,
                "currency": "$",
                "due": "2027-01-05",
                "every": "month",
            },
        ),
        (
            "bill",
            {
                "title": "Filmbox",
                "amount": 15.49,
                "currency": "$",
                "due": "2027-01-08",
                "every": "month",
            },
        ),
        (
            "bill",
            {
                "title": "Cloud storage",
                "amount": 24,
                "currency": "$",
                "due": "2027-03-08",
                "every": "year",
            },
        ),
        ("item", {"title": "Milk", "for": ""}),
        ("person", {"name": "Mia", "birthday": "2021-02-06"}),
    ]:
        m.do("create", f"desk:{k}", f)
    return m


def said(m, q):
    r = papers.ask(m, q)
    return r.get("say") or (r["answers"] or [{"said": ""}])[0]["said"]


def on(m, q):
    r = papers.ask(m, q)
    return [x["title"] for x in r["agenda"]], r["name"]


@pytest.mark.parametrize(
    "q,a",
    [
        ("am i free friday night", "Yes, nothing’s on Friday night."),
        ("am i free tonight", "Yes, nothing’s on tonight."),
        ("am i busy tmrw morning", "Yes, there’s something on tomorrow morning."),
        ("are we free friday", "Not all of it, there’s something on Friday, January 1."),
        ("how many days until the dentist", "9 days. Dentist is on Tuesday, January 5."),
        (
            "how many days until mia's birthday",
            "41 days. Mia’s birthday is on Saturday, February 6.",
        ),
        ("how many days until christmas", "363 days. That’s Saturday, December 25, 2027."),
        ("how many weeks until march 20?", "11 weeks and 6 days. That’s Saturday, March 20."),
        ("how long until the bake sale", "Bake sale is tomorrow."),
        (
            "how much am i spending on subscriptions",
            "$17.49 a month: Cloud storage $24.00 a year, Filmbox $15.49.",
        ),
        ("do we need milk", "Milk: on the shopping list, so not bought yet."),
    ],
)
def test_exact_answers(m, q, a):
    assert said(m, q) == a


def test_someone_not_known_is_not_swapped_for_someone_else(m):
    assert "don’t have Mom’s birthday" in said(m, "when's mom's birthday") and "February 6" in said(
        m, "when is mia's birthday"
    )


@pytest.mark.parametrize(
    "q,titles,name",
    [
        ("whats on tmrw", ["Bake sale", "Water the plants"], "tomorrow"),
        ("hows tomorrow looking", ["Bake sale", "Water the plants"], "tomorrow"),
        ("show me my bills", ["Rent", "Filmbox"], "in the next two weeks"),
        ("any bills due", ["Rent", "Filmbox"], "in the next two weeks"),
        (
            "hows my week looking",
            ["Bake sale", "Water the plants", "Lunch at Rose's"],
            "in the next seven days",
        ),
        ("show me my to-dos", ["Water the plants"], "in the next two weeks"),
        ("any plans this weekend", [], "this weekend"),
    ],
)
def test_what_is_on(m, q, titles, name):
    assert on(m, q) == (titles, name)


def test_the_day_you_said_is_the_day_you_get(m):
    assert [
        said(m, q).split(" ")[0]
        for q in (
            "weather sat",
            "do i need a coat tmrw",
            "weather sunday",
            "is it going to rain today",
        )
    ] == ["Saturday", "Tomorrow", "Today", "Today"]


def test_sat_is_also_a_verb():
    assert (
        papers._long("who sat by Leo") == "who sat by Leo"
        and papers._long("am i free sat night") == "am i free saturday night"
    )
