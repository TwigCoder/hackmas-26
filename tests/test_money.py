import datetime as dt

import pytest

from marley import money, papers
from marley.core import Marley
from marley.world import Refused

NOW = dt.datetime(2026, 12, 26, 14, 0)
CSV = (
    "Date,Description,Amount\n"
    + "".join(
        f"2026-{mo:02d}-{d:02d},{w},-{v}\n"
        for mo in (9, 10, 11, 12)
        for d, w, v in (
            (2, "NETFLIX.COM 8812", 15.49),
            (3, "TRADER JOE S #552", 80 + mo),
            (9, "SHELL OIL 5744", 40),
            (14, "CHIPOTLE 1209", 13.25),
            (15, "CREDIT CARD PAYMENT THANK YOU", 500),
            (20, "JOES BIKES", 30),
        )
    )
    + "2026-12-24,PAYROLL,2500\n"
)


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    return m


def test_a_statement_becomes_spending(m):
    p = m.give("checking.csv", CSV)
    assert (
        p["money"]
        and "24 payments" in p["said"]
        and " $" in p["said"]
        and "Netflix" in [c["fields"]["title"] for c in p["changes"]]
    )
    s = money.summary(m)
    dec = s["months"]["2026-12"]
    assert (
        dec["total"] == round(15.49 + 92 + 40 + 13.25 + 30, 2)
        and dec["groups"]["Groceries"] == 92
        and dec["groups"]["Eating out"] == 13.25
        and "Not spending" not in dec["groups"]
    )
    m.give("checking.csv", CSV)
    assert money.summary(m)["months"] == s["months"]
    money.regroup(m, "joes bikes", "Getting around")
    assert money.summary(m)["months"]["2026-11"]["groups"]["Getting around"] == 70
    with pytest.raises(Refused):
        money.regroup(m, "joes bikes", "Nonsense")
    m.journal.drop("money/" + s["files"][0]["id"])
    assert not money.summary(m)["months"]


def test_paying_a_bill_counts_and_undoing_it_does_not(m):
    d = m.apps["desk"]
    b = d.create(
        "bill",
        {
            "title": "Electric bill",
            "amount": 84,
            "currency": "$",
            "due": "2027-01-01",
            "every": "month",
        },
        "b1",
    )
    r = m.do("update", b, {"paid": True})
    assert r["next"] == "2027-02-01" and len(r["links"]) == 2
    assert money.summary(m)["months"]["2026-12"]["groups"] == {"Bills": 84}
    m.undo([r["links"][0]])
    assert not money.summary(m)["months"] and d.read(b)["due"] == "2027-01-01"


def test_what_you_say_you_spent(m):
    for t in (
        "spent $40 on groceries",
        "I spent 12.50 at Starbucks yesterday",
        "paid $25 for lunch on friday",
        "bought shoes for $80",
    ):
        p = m.propose(goal=t)
        assert p["sure"], t
        m.commit(p["id"])
    assert {
        (x["title"], x["amount"], x["date"], x["group"]) for x in m.apps["desk"].list("spend")
    } == {
        ("Groceries", 40, "2026-12-26", "Groceries"),
        ("Starbucks", 12.5, "2026-12-25", "Eating out"),
        ("Lunch", 25, "2026-12-25", "Eating out"),
        ("Shoes", 80, "2026-12-26", "Shopping"),
    }
    m.give("a.csv", CSV)
    assert money.summary(m)["months"]["2026-12"]["groups"]["Eating out"] == 13.25 + 37.5


def test_sums_are_added_up(m):
    m.give("a.csv", CSV)

    def say(q):
        return papers.ask(m, q)["answers"][0]["said"]

    assert (
        say("How much did I spend on groceries last month?")
        == "You spent $91.00 on groceries last month."
    )
    assert say("how much have I spent this month?").startswith("You spent $190.74 this month.")
    assert (
        say("how much did we spend at Netflix in October")
        == "You spent $15.49 on Netflix in October."
    )
    assert "don't have any" in say("how much did I spend on yachts")
    assert (
        m.propose(goal="set my budget to $1,500")["said"] == "Your monthly budget is $1,500."
        and money.summary(m)["budget"] == 1500
    )
    with pytest.raises(Refused):
        money.budget(m, "lots")


def test_a_price_is_no_answer_to_can_the_dog_come(m):
    d = m.apps["desk"]
    d.create(
        "bill", {"title": "Boiler service", "amount": 72, "currency": "$", "due": "2027-01-19"}, "b"
    )
    d.create(
        "event",
        {"title": "Boiler service", "start": "2027-01-05 09:00", "end": "2027-01-05 13:00"},
        "e",
    )
    d.create("task", {"title": "Clear the cupboard around the boiler", "due": "2027-01-04"}, "t")
    a = papers.ask(m, "Can my dog be near the boiler on Jan 19")
    assert not a["answers"] and a["related"]
    assert papers.ask(m, "how much is the boiler service?")["answers"][0][
        "kind"
    ] == "bill" and papers.ask(m, "when is the boiler service?")["answers"][0]["kind"] in (
        "date",
        "bill",
    )
    m.give(
        "Pasted",
        "Hearth Heating\nDear customer\nPlease keep any dog away from the boiler while our technician works.\nThank you",
    )
    assert (
        "keep any dog away"
        in papers.ask(m, "Can my dog be near the boiler on Jan 19")["answers"][0]["said"]
    )


def test_the_demo_question_works_for_everyone(tmp_path):
    from marley import welcome

    for lang, heater in (("en-US", "furnace"), ("en-GB", "boiler")):
        m = Marley(tmp_path / lang, connected={})
        m.clock = lambda: NOW
        m.journal.set("lang", lang)
        welcome.welcome(m, "Pat", [], [])
        item = welcome.service(NOW, m.us)
        m.give(item["name"], welcome.words(item))
        for q in (
            welcome.DOG,
            f"Can my dog be near the {heater} on Jan 19",
            "is the cat allowed in the kitchen?",
        ):
            assert (
                papers.ask(m, q)["answers"][0]["said"]
                == "Please keep pets out of the kitchen while our technician works."
            ), q
        welcome.practise(m)
        assert papers.ask(m, welcome.QUESTION)["answers"][0]["said"] == "Phones must stay at home."
        welcome.tour(m, "clear")
        assert not papers.listed(m)
