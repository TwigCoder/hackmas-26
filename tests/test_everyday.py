"""Things people say without the AI on, that once went in as the wrong thing."""
import datetime as dt

import pytest

from marley import papers
from marley.world import Refused
from test_agent import m


@pytest.fixture
def home(m):
    m.clock = lambda: dt.datetime(2026, 12, 29, 9, 0)  # a Tuesday
    m.do("create", "desk:event", {"title": "Leo's swimming club", "start": "2026-12-16 18:00", "end": "2026-12-16 18:45", "every": "week"})
    m.do("create", "desk:event", {"title": "Biscuit at the vet", "start": "2027-01-06 10:00", "end": "2027-01-06 10:30"})
    m.do("create", "desk:bill", {"title": "Gym membership", "amount": 38, "currency": "$", "due": "2027-01-17", "every": "month"})
    return m


def got(m, said):
    r = m.propose(said); return r, [(c["op"], c["kind"], c.get("fields") or {}) for c in r["changes"]]


@pytest.mark.parametrize("said", ["swimming is cancelled this week", "cancel swimming this week", "swimming is off this week", "skip swimming this week"])
def test_one_week_off(home, said):
    r, ((op, kind, fields),) = got(home, said)
    assert (op, kind, fields["skip"]) == ("update", "event", ["2026-12-30"]) and "other days stay" in r["said"]


def test_next_week_is_next_week(home): assert got(home, "skip swimming next week")[1][0][2]["skip"] == ["2027-01-06"]


def test_a_day_its_not_on_is_said(home):
    with pytest.raises(Refused, match="isn't on then. It's next on Wednesday, December 30"): home.propose("no swimming this friday")


def test_something_called_off_comes_off(home): assert got(home, "the vet is cancelled")[1][0][:2] == ("remove", "event")


@pytest.mark.parametrize("said, start", [("the vet is at 11 not 10", "2027-01-06 11:00"), ("push the vet back a week", "2027-01-13 10:00"), ("move the vet forward 2 days", "2027-01-04 10:00"), ("move the vet to the 12th", "2027-01-12 10:00")])
def test_moved(home, said, start): assert got(home, said)[1][0][2]["start"] == start


@pytest.mark.parametrize("said, kind, want", [
    ("remind me about the car on the 10th", "task", {"title": "Car", "due": "2027-01-10"}),
    ("dentist is $90 due friday", "bill", {"title": "Dentist", "amount": 90, "due": "2027-01-01"}),
    ("running low on coffee", "item", {"title": "Coffee"}), ("we're almost out of dish soap", "item", {"title": "Dish soap"}),
    ("gym bill went up to 42", "bill", {"amount": 42})])
def test_goes_where_it_belongs(home, said, kind, want):
    _, ((_, k, f),) = got(home, said)
    assert k == kind and want.items() <= f.items()


def test_one_budget(home):
    r = home.propose("set my grocery budget to 400")
    assert "one budget for the whole month" in r["said"] and not home.journal.get("budget")


def test_what_to_buy(home):
    say = lambda q: papers.ask(home, q)["answers"][0]["said"]
    assert say("what do I need to buy") == "Your shopping list is empty."
    home.do("create", "desk:item", {"title": "Milk"})
    assert say("what do we need from the store?") == "On the shopping list: Milk."


def test_whose_birthday_is_next(home):
    home.do("create", "desk:person", {"name": "Mia", "birthday": "02-08"}); home.do("create", "desk:person", {"name": "Rose", "birthday": "1947-01-04"})
    assert papers.ask(home, "who's birthday is next")["answers"][0]["said"] == "Rose, on Monday, January 4."
