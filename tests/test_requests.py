import datetime as dt

import pytest

from marley import say
from marley.core import Marley

NOW = dt.datetime(2026, 12, 27, 12, 0)


class E:
    name = "Test"

    def __init__(self, *steps, **k):
        self.got = {
            "intent": "do",
            "reply": "",
            "question": "",
            "suggested": False,
            "steps": list(steps),
            **k,
        }

    def ask(self, *a):
        return self.got


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    m.journal.set("ai", True)
    return m


def ask(m, said, *steps, **k):
    m.brain.engine = E(*steps, **k)
    return m.propose(said)


def test_a_free_time_is_found(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Class", "start": "2027-01-04 17:30", "end": "2027-01-04 18:45", "every": "week"},
    )
    m.do(
        "create",
        "desk:event",
        {
            "title": "Holiday",
            "start": "2027-01-19 00:00",
            "end": "2027-01-19 23:59",
            "allday": True,
        },
    )

    def s(d):
        return {
            "step": "add",
            "kind": "event",
            "title": "Study for ECE 210",
            "date": d,
            "minutes": 120,
        }

    p = ask(
        m,
        "exam jan 20 at 7pm, block 2 hrs a day the 3 days before to study for it please",
        s("2027-01-17"),
        s("2027-01-18"),
        s("2027-01-19"),
    )
    assert [(c["fields"]["start"][5:], c["fields"]["end"][11:]) for c in p["changes"]] == [
        ("01-17 10:00", "12:00"),
        ("01-18 19:00", "21:00"),
        ("01-19 17:00", "19:00"),
    ] and "free" in p["changes"][0]["why"]


def test_two_blocks_the_same_day_never_overlap(m):
    s = {"step": "add", "kind": "event", "title": "Reading", "date": "2027-01-04", "minutes": 60}
    p = ask(
        m,
        "block 2 separate hours on monday january 4 to read and also to write up my notes in the morning",
        s,
        {**s, "title": "Notes"},
    )
    assert [c["fields"]["start"][11:] for c in p["changes"]] == ["08:00", "09:00"]


def test_a_full_day_has_no_opening():
    assert (
        say.opening(
            [{"title": "x", "start": "2027-01-04 08:00", "end": "2027-01-04 22:00"}],
            dt.date(2027, 1, 4),
            60,
            NOW,
        )
        == ""
        and say.opening([], NOW.date(), 60, NOW.replace(hour=21, minute=45)) == ""
    )


def test_an_all_day_event_stays_all_day(m):
    assert ask(
        m,
        "put the science fair on january 4 on my calendar and remind me what to pack for it",
        {
            "step": "add",
            "kind": "event",
            "title": "Science fair",
            "date": "2027-01-04",
            "minutes": 60,
        },
    )["changes"][0]["fields"].get("allday")


def test_leaving_two_hours_before(m):
    p = ask(
        m,
        "flight UA 1234 to denver jan 9 7:15am need to leave 2 hrs before",
        {
            "step": "add",
            "kind": "event",
            "title": "Flight UA 1234",
            "date": "2027-01-09",
            "time": "07:15",
        },
        {
            "step": "add",
            "kind": "task",
            "title": "Leave for airport",
            "date": "2027-01-09",
            "time": "05:15",
        },
    )
    assert p["changes"][1]["fields"]["time"] == "05:15"


def test_eggs_twice(m):
    m.do("create", "desk:item", {"title": "Eggs", "for": ""})

    def s(t):
        return {"step": "add", "kind": "item", "title": t}

    assert [
        c["fields"]["title"]
        for c in ask(
            m,
            "add milk, bread, eggs and 2 lbs chicken to the list for sunday lunch",
            s("Milk"),
            s("eggs"),
        )["changes"]
    ] == ["Milk"] and "already" in ask(
        m, "we need eggs and also could you make sure eggs are on there for sunday", s("eggs")
    )["said"]


@pytest.mark.parametrize(
    "said,back",
    [
        ("split a $96 dinner 4 ways", "$24.00 each."),
        ("split $100 between 3", "$33.33 each, and 1 person pays a cent more."),
        ("Divide £45.50 by two", "£22.75 each."),
        ("split the $1,200 rent three ways?", "$400.00 each."),
        ("split the bill 4 ways", ""),
        ("share $20 with Sam", ""),
        ("split $20 1 way", ""),
    ],
)
def test_splitting(m, said, back):
    assert say.split(said) == back and (not back or m.propose(said)["said"] == back)


def test_what_changed_is_said(m):
    m.do(
        "create",
        "desk:bill",
        {"title": "Rent", "amount": 850, "currency": "$", "due": "2027-01-01", "every": "month"},
    )
    b = m.apps["desk"].list("bill")[0]
    s = say
    assert (
        s.told(
            [
                {
                    "op": "update",
                    "kind": "bill",
                    "fields": {"amount": 900.0},
                    "before": b,
                    "after": {**b, "amount": 900.0},
                }
            ],
            True,
        )
        == "Rent is now $900."
        and s.told(
            [
                {
                    "op": "update",
                    "kind": "task",
                    "fields": {"due": "2027-01-04"},
                    "before": {"title": "Return books"},
                    "after": {},
                }
            ],
            True,
        )
        == "Return books is now due Monday, January 4."
    )


@pytest.mark.parametrize(
    "said,title",
    [
        ("dinner with sam friday 7pm", "Dinner with Sam"),
        ("lunch w priya jan 5 12:30pm", "Lunch with Priya"),
        ("coffee w/ alex jan 5 at 10am", "Coffee with Alex"),
        ("lunch with friends jan 5 at noon", "Lunch with friends"),
        ("meeting with the landlord jan 5 at 3pm", "Meeting with the landlord"),
    ],
)
def test_who_it_is_with(tmp_path, said, title):
    m = Marley(tmp_path / "r", connected={})
    m.clock = lambda: NOW
    assert m.propose(said)["changes"][0]["fields"]["title"] == title
