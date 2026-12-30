import datetime as dt

import pytest

from marley import remind
from marley.core import Marley


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.journal.set("lang", "en-US")
    at(m, "2026-12-20 09:00")
    return m


def at(m, when):
    m.clock = lambda: dt.datetime.strptime(when, "%Y-%m-%d %H:%M")


def say(m):
    return [r["text"] for r in remind.due(m)]


def add(m, kind, key, **f):
    return m.apps["desk"].create(kind, f, key)


def test_a_birthday_is_said_from_midnight_and_once(m):
    ref = add(m, "person", "g", name="Grandma", birthday="12-27")
    at(m, "2026-12-19 23:59")
    assert not say(m)
    at(m, "2026-12-20 00:01")
    assert say(m) == ["Grandma's birthday is on Sunday, December 27."]
    remind.told(m, [remind.due(m)[0]["key"]])
    at(m, "2026-12-26 23:59")
    assert not say(m)
    at(m, "2026-12-27 00:00")
    assert say(m) == ["It's Grandma's birthday today."]
    m.apps["desk"].update(ref, {"name": "Nana"})
    assert say(m) == ["It's Nana's birthday today."]
    remind.told(m, [remind.due(m)[0]["key"]])
    assert not say(m)
    m.apps["desk"].update(ref, {"birthday": "12-30"})
    assert say(m) == ["Nana's birthday is on Wednesday."]
    at(m, "2026-12-30 08:00")
    assert say(m) == ["It's Nana's birthday today."]
    m.apps["desk"].remove(ref)
    assert not say(m)


def test_one_you_missed_is_still_said(m):
    add(m, "person", "g", name="Leo", birthday="2019-12-31")
    at(m, "2027-01-02 09:00")
    assert say(m) == ["Leo's birthday was on Thursday, December 31. Leo turned 7."]
    at(m, "2027-01-04 09:00")
    assert not say(m)


def test_next_year_it_comes_round_again(m):
    add(m, "person", "g", name="Grandma", birthday="12-27")
    at(m, "2026-12-27 09:00")
    remind.told(m, [r["key"] for r in remind.due(m)])
    assert not say(m)
    at(m, "2027-12-27 09:00")
    assert say(m) == ["It's Grandma's birthday today."]


def test_bills_tasks_and_events(m):
    add(m, "bill", "b", title="Rent", amount=1450, currency="$", due="2027-01-01")
    t = add(m, "task", "t", title="Call Mom", due="2026-12-29", time="18:00")
    add(m, "event", "e", title="Dentist", start="2026-12-29 09:00", end="2026-12-29 10:00")
    at(m, "2026-12-28 08:00")
    assert say(m) == ["Dentist is tomorrow at 9am."]
    at(m, "2026-12-29 08:00")
    assert say(m) == [
        "Dentist is today at 9am.",
        "Call Mom: due today at 6pm.",
        "Rent, $1,450.00, is due on Friday.",
    ]
    at(m, "2026-12-29 11:00")
    assert "Dentist" not in str(say(m))
    m.do("update", t, {"done": True})
    assert say(m) == ["Rent, $1,450.00, is due on Friday."]
    at(m, "2027-01-03 08:00")
    assert say(m) == ["Rent, $1,450.00, was due on Friday, January 1."]


def test_tomorrow_brings_it_back(m):
    add(m, "bill", "b", title="Rent", amount=9, currency="$", due="2026-12-20")
    at(m, "2026-12-22 08:00")
    remind.told(m, [remind.due(m)[0]["key"]], later=True)
    assert not say(m)
    at(m, "2026-12-23 00:01")
    assert say(m)
    remind.told(m, ["nonsense"])
    assert "nonsense" not in m.journal.get("reminded")


def test_what_you_just_added_is_not_news(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    day = m.clock().date()
    m.do("create", "desk:task", {"title": "Call Bob", "due": day.isoformat()})
    m.do("create", "desk:person", {"name": "Ana", "birthday": f"{day:%m-%d}"})
    assert say(m) == ["It's Ana's birthday today."]
    real = m.clock
    m.clock = lambda: real() + dt.timedelta(days=1)
    assert any("Call Bob" in x for x in say(m))


def test_got_it_on_the_day_is_the_end_of_it(m):
    add(m, "person", "g", name="Mom", birthday="12-27")
    add(m, "bill", "b", title="Rent", amount=9, currency="$", due="2026-12-27")
    at(m, "2026-12-27 09:00")
    remind.told(m, [r["key"] for r in remind.due(m)])
    assert not say(m)
    at(m, "2026-12-28 09:00")
    assert say(m) == ["Rent, $9.00, was due yesterday."]


def test_undoing_a_move_brings_the_reminder_back(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    day = m.clock().date()
    t = add(m, "task", "t", title="Call Bob", due=day.isoformat())
    before = say(m)
    assert before
    r = m.do("update", t, {"due": (day + dt.timedelta(days=1)).isoformat()})
    assert not say(m)
    m.undo([r["link"]])
    assert say(m) == before
