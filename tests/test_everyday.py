import contextlib
import datetime as dt

import pytest
from test_agent import m, on

from marley import core, meals, money, papers, plain, say
from marley.world import Refused


@pytest.fixture
def home(m):
    m.clock = lambda: dt.datetime(2026, 12, 29, 9, 0)
    m.do(
        "create",
        "desk:event",
        {
            "title": "Leo's swimming club",
            "start": "2026-12-16 18:00",
            "end": "2026-12-16 18:45",
            "every": "week",
        },
    )
    m.do(
        "create",
        "desk:event",
        {"title": "Biscuit at the vet", "start": "2027-01-06 10:00", "end": "2027-01-06 10:30"},
    )
    m.do(
        "create",
        "desk:bill",
        {
            "title": "Gym membership",
            "amount": 38,
            "currency": "$",
            "due": "2027-01-17",
            "every": "month",
        },
    )
    return m


def got(m, said):
    r = m.propose(said)
    return r, [(c["op"], c["kind"], c.get("fields") or {}) for c in r["changes"]]


@pytest.mark.parametrize(
    "said",
    [
        "swimming is cancelled this week",
        "cancel swimming this week",
        "swimming is off this week",
        "skip swimming this week",
    ],
)
def test_one_week_off(home, said):
    r, ((op, kind, fields),) = got(home, said)
    assert (op, kind, fields["skip"]) == (
        "update",
        "event",
        ["2026-12-30"],
    ) and "other days stay" in r["said"]


def test_next_week_is_next_week(home):
    assert got(home, "skip swimming next week")[1][0][2]["skip"] == ["2027-01-06"]


def test_a_day_its_not_on_is_said(home):
    with pytest.raises(Refused, match="isn't on then. It's next on Wednesday, December 30"):
        home.propose("no swimming this friday")


def test_something_called_off_comes_off(home):
    assert got(home, "the vet is cancelled")[1][0][:2] == ("remove", "event")


@pytest.mark.parametrize(
    "said, start",
    [
        ("the vet is at 11 not 10", "2027-01-06 11:00"),
        ("push the vet back a week", "2027-01-13 10:00"),
        ("move the vet forward 2 days", "2027-01-04 10:00"),
        ("move the vet to the 12th", "2027-01-12 10:00"),
    ],
)
def test_moved(home, said, start):
    assert got(home, said)[1][0][2]["start"] == start


@pytest.mark.parametrize(
    "said, kind, want",
    [
        ("remind me about the car on the 10th", "task", {"title": "Car", "due": "2027-01-10"}),
        (
            "dentist is $90 due friday",
            "bill",
            {"title": "Dentist", "amount": 90, "due": "2027-01-01"},
        ),
        ("running low on coffee", "item", {"title": "Coffee"}),
        ("we're almost out of dish soap", "item", {"title": "Dish soap"}),
        ("gym bill went up to 42", "bill", {"amount": 42}),
    ],
)
def test_goes_where_it_belongs(home, said, kind, want):
    _, ((_, k, f),) = got(home, said)
    assert k == kind and want.items() <= f.items()


def test_one_budget(home):
    r = home.propose("set my grocery budget to 400")
    assert "one budget for the whole month" in r["said"] and not home.journal.get("budget")


def test_what_to_buy(home):
    def say(q):
        return papers.ask(home, q)["answers"][0]["said"]

    assert say("what do I need to buy") == "Your shopping list is empty."
    home.do("create", "desk:item", {"title": "Milk"})
    assert say("what do we need from the store?") == "On the shopping list: Milk."


def test_whose_birthday_is_next(home):
    home.do("create", "desk:person", {"name": "Mia", "birthday": "02-08"})
    home.do("create", "desk:person", {"name": "Rose", "birthday": "1947-01-04"})
    assert (
        papers.ask(home, "who's birthday is next")["answers"][0]["said"]
        == "Rose, on Monday, January 4."
    )


def test_a_new_time_for_one_week_or_for_good(home):
    r, (skip, new) = got(home, "swimming is at 5 this week")
    assert (
        skip[2]["skip"] == ["2026-12-30"]
        and new[2]["start"] == "2026-12-30 17:00"
        and "other days stay" in r["said"]
    )
    assert (
        got(home, "swimming moved to 5")[1][0][2]["start"][11:] == "17:00"
        and "every time" in home.propose("swimming is at 5 from now on")["said"]
    )


@pytest.mark.parametrize(
    "said, kind, want",
    [
        (
            "Grandma is staying from the 8th to the 11th",
            "event",
            {"title": "Grandma staying", "start": "2027-01-08 00:00", "end": "2027-01-11 23:59"},
        ),
        (
            "I'm out of town next week",
            "event",
            {"title": "Out of town", "start": "2027-01-04 00:00", "end": "2027-01-10 23:59"},
        ),
        (
            "add dentist to calendar jan 20 2pm",
            "event",
            {"title": "Dentist", "start": "2027-01-20 14:00"},
        ),
        (
            "dinner at Rosa's friday 7",
            "event",
            {"title": "Dinner at Rosa's", "start": "2027-01-01 19:00"},
        ),
        ("dinner is at 7 not 6", "event", {"title": "Dinner", "start": "2026-12-29 19:00"}),
        (
            "ballet recital feb 6 at 2, bring flowers",
            "event",
            {"title": "Ballet recital", "notes": "Bring flowers"},
        ),
        (
            "buy a gift for grandma before the 4th",
            "task",
            {"title": "Buy a gift for grandma", "due": "2027-01-04"},
        ),
        (
            "remind me every month on the 1st to change the filter",
            "task",
            {"title": "Change the filter", "every": "month", "due": "2027-01-01"},
        ),
        ("coffee 4.50", "spend", {"title": "Coffee", "amount": 4.5}),
        ("we ate out, 62 dollars", "spend", {"amount": 62, "group": "Eating out"}),
        ("Leo needs new shoes", "task", {"title": "New shoes for Leo"}),
        ("gym is 45 now", "bill", {"amount": 45}),
    ],
)
def test_said_the_short_way(home, said, kind, want):
    _, ((_, k, f),) = got(home, said)
    assert k == kind and want.items() <= f.items(), f


def test_twice_a_day(home):
    assert [c[2]["time"] for c in got(home, "take meds at 8am and 8pm every day")[1]] == [
        "08:00",
        "20:00",
    ]


def test_paid_said_backwards(home):
    assert got(home, "gym is paid")[1][0][:2] == ("update", "bill")


@pytest.mark.parametrize(
    "said, kinds",
    [
        ("mia's recital is on the 16th at 4, and we're out of milk", ["event", "item"]),
        (
            "Mia's recital is on Friday at 5, we're out of eggs, and remind me to call Grandma Rose tomorrow",
            ["event", "item", "task"],
        ),
        ("skip swimming this week and remind me to call the pool", ["event", "task"]),
        ("buy milk and call mom", ["item", "task"]),
        ("remind me to buy milk and call mom", ["task", "task"]),
        ("milk, eggs and bread", ["item", "item", "item"]),
    ],
)
def test_several_things_at_once(home, said, kinds):
    assert [c[1] for c in got(home, said)[1]] == kinds, got(home, said)


def test_owing_somebody_isnt_spending(home):
    assert got(home, "owe Dave $20")[1][0][1] == "task"


@pytest.mark.parametrize(
    "said",
    [
        "hey can you figure out when I'm free to call the plumber",
        "swimming is cancelled this week",
        "skip dinner",
        "the vet is at 11 not 10",
        "buy a gift for whoever has a birthday next",
        "Leo needs new shoes",
        "add everything for tacos to the list",
        "I'm out of town next week",
        "running low on coffee",
    ],
)
def test_the_ai_gets_it_first(home, said):
    brain = on(home)
    with contextlib.suppress(Refused):
        home.propose(said)
    assert any("steps" in props for props, _ in brain.seen), said


@pytest.mark.parametrize("said", ["buy milk", "hi", "thanks marley", "spent $12 on lunch"])
def test_not_worth_asking_the_ai(home, said):
    brain = on(home)
    home.propose(said)
    assert not brain.seen


def test_gas_is_for_the_car_and_titles_have_no_loose_words():
    assert money.group_of("gas") == "Getting around"
    assert money.group_of("NORTHSIDE GAS AND ELECTRIC") == "Bills"
    got = plain.when("plan tacos for friday for 5 people", dt.datetime(2027, 1, 1, 9), True)
    assert got[:2] == ("plan tacos for 5 people", "2027-01-08")


def test_a_week_off_covers_every_class_that_week_and_no_other(home):
    for day in ("2026-12-28", "2026-12-30"):
        home.do(
            "create",
            "desk:event",
            {"title": "Yoga", "start": f"{day} 07:00", "end": f"{day} 08:00", "every": "week"},
        )
    _, changes = got(home, "no yoga next week")
    assert sorted(c[2]["skip"] for c in changes) == [["2027-01-04"], ["2027-01-06"]]
    home.clock = lambda: dt.datetime(2027, 1, 1, 9)
    r, changes = got(home, "no yoga this week")
    assert not changes and "next on Monday, January 4" in r["said"]


def test_a_habit_drops_the_word_add(home):
    _, ((_, _, fields),) = got(home, "add a 30 min walk every day")
    assert fields["title"].lower() == "30 min walk" and fields["every"] == "day"


def test_one_vegetarian_dinner_is_not_all_of_them():
    assert meals.wants("plan dinners for 3 days, one vegetarian")["like"] == "One vegetarian"
    assert meals.wants("plan vegetarian dinners for 3 days")["like"] == "Vegetarian"


def test_clearing_a_day_named_first(home):
    for title, day in (("Work", "2026-12-29"), ("Gym", "2026-12-30")):
        home.do(
            "create", "desk:event", {"title": title, "start": f"{day} 09:00", "end": f"{day} 10:00"}
        )
    said = home.propose("im sick tomorrow clear my day")["said"]
    assert said.startswith("Wednesday, December 30") or "30 December" in said
    assert "Gym" in said and "Work" not in said


def test_a_passport_is_remembered_six_months_early(home):
    r, ((_, _, task),) = got(home, "my passport expires on May 3, 2029")
    assert task["due"] == "2028-11-04" and "2029" in task["notes"]
    assert "2028" in r["said"] and "six months" in r["said"]


def test_a_date_years_away_says_which_year():
    assert say.day("2035-05-03", True) == "Thursday, May 3, 2035"


def test_when_a_holiday_is(home):
    home.clock = lambda: dt.datetime(2027, 1, 1, 9)
    assert "November" in papers.exact(home, "when is thanksgiving?")["answers"][0]["said"]
    assert papers.exact(home, "when is the dentist?") is None


def test_a_tip():
    assert say.tip("whats 15% tip on 48.50", True) == "$7.28, so $55.78 with the tip."
    assert say.tip("20% of $80", True) == "$16.00."
    assert not say.tip("remind me to pay 15% on friday", True)


@pytest.mark.parametrize(
    "shop, group",
    [
        ("SCHNUCKS #112 URBANA IL", "Groceries"),
        ("COUNTY MARKET 334", "Groceries"),
        ("CULVER'S OF CHAMPAIGN", "Eating out"),
        ("CASEY'S 2231", "Getting around"),
        ("DOLLAR GENERAL 8812", "Shopping"),
        ("MEIJER 214", "Groceries"),
    ],
)
def test_more_shops(shop, group):
    assert money.group_of(shop) == group


STATEMENT = """Date,Description,Amount
12/03/2026,NETFLIX.COM,-15.49
11/03/2026,NETFLIX.COM,-15.49
10/03/2026,NETFLIX.COM,-13.99
12/05/2026,SCHNUCKS #112 URBANA IL,-82.14
11/01/2026,GREEN ST PROPERTIES RENT,-1450.00
12/01/2026,GREEN ST PROPERTIES RENT,-1450.00
"""


@pytest.mark.parametrize(
    "q, said",
    [
        ("did netflix go up", "Yes. Netflix went from $13.99 in October to $15.49 in November."),
        ("has my rent gone up", "No. Green St Properties Rent has been $1,450.00 every time"),
        ("how much on groceries in december", "$82.14"),
        ("how much was rent in november", "$1,450.00"),
    ],
)
def test_asking_about_a_statement(tmp_path, q, said):
    m = core.Marley(tmp_path / "s", connected={})
    m.clock = lambda: dt.datetime(2026, 12, 29, 9)
    m.journal.set("lang", "en-US")
    m.give("statement.csv", STATEMENT)
    assert said in money.answer(m, q)["answers"][0]["said"]


def test_next_saturday_is_never_tomorrow():
    friday = dt.datetime(2027, 1, 1, 9)
    assert plain.when("bbq next saturday", friday, True)[1] == "2027-01-09"
    assert plain.when("bbq saturday", friday, True)[1] == "2027-01-02"
    assert plain.when("bbq next tuesday", friday, True)[1] == "2027-01-05"
    assert plain.when("bbq next friday", dt.datetime(2027, 1, 4, 9), True)[1] == "2027-01-15"


def test_moving_a_whole_day(home):
    rows = (
        ("Lunch", "2027-01-04 12:00", "2027-01-04 13:00", ""),
        ("Gym", "2026-12-28 18:00", "2026-12-28 19:00", "week"),
        ("Late", "2027-01-08 09:00", "2027-01-08 10:00", ""),
    )
    for title, start, end, every in rows:
        home.do(
            "create", "desk:event", {"title": title, "start": start, "end": end, "every": every}
        )
    said = home.propose("move everything on january 4 to january 5")["said"]
    assert "Lunch" in said and "Gym" in said and "Late" not in said
    now = {(e["title"], e["start"]) for e in home.apps["desk"].list("event")}
    assert {
        ("Lunch", "2027-01-05 12:00"),
        ("Gym", "2027-01-05 18:00"),
        ("Late", "2027-01-08 09:00"),
    } <= now


def test_what_did_you_just_do(home):
    home.do("create", "desk:item", {"title": "Charcoal"})
    assert "Charcoal" in home.propose("what did you just do?")["said"]


def test_two_things_that_match_equally_well_are_asked_about(home):
    for title in ("Call the bank about the card", "Call the bank about the loan"):
        home.do("create", "desk:task", {"title": title})
    with contextlib.suppress(Refused):
        home.propose("done with call the bank")


def test_what_did_you_just_do_after_ticking_off(home):
    ref = (
        home.do("create", "desk:item", {"title": "Limes"})
        and home.apps["desk"].list("item")[-1]["ref"]
    )
    home.do("update", ref, {"got": True})
    assert home.propose("what did you do")["said"].startswith("Last, I ticked off Limes.")
