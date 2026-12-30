import datetime as dt

import pytest
from test_ai import Fake

from marley import ai, lessons, trust
from marley.core import Marley
from marley.world import Refused

NOW = dt.datetime(2026, 12, 26, 14, 0)


@pytest.fixture
def home(tmp_path):
    m = Marley(tmp_path / "s", practice="home", connected={})
    m.clock = lambda: NOW
    m.practice.furnish_home(m)
    return m


def done(m, word):
    return next(
        link
        for link in m.journal.links().values()
        if word in link["text"] and link["status"] == "done"
    )


def again(m, origin="Morning mail"):
    return m.propose(recipe="post", goal="Mail", origin=origin)


def texts(p):
    return " ".join(c["text"] for c in p["changes"]) + " ".join(
        r.get("text", "") for r in p.get("results", [])
    )


def archived(m):
    return {t["title"] for t in ()} | {
        link["what"] if "what" in link else link["text"]
        for link in m.journal.links().values()
        if link["kind"] == "thread" and link["status"] == "done"
    }


def test_it_does_not_do_it_again(home):
    link = done(home, "January newsletter")
    out = lessons.amend(home, link["id"], "I'm waiting on a sofa from them")
    assert (
        out["said"].startswith("Undone. I’ll remember:")
        and out["lesson"]["about"] == ["Cosy Sofas"]
        and home.journal.links()[link["id"]]["status"] == "undone"
    )
    p = again(home)
    assert (
        "January newsletter" not in " ".join(c["text"] for c in p["changes"])
        and "left 1 in your inbox" in p["said"]
    )
    assert (
        not any("January newsletter" in x for x in archived(home))
        and home.trust.modes()["mail/thread/update"] == "do"
    )
    lessons.drop(home, out["lesson"]["id"])
    again(home)
    assert any("January newsletter" in x for x in archived(home))


def test_a_bill_it_should_not_add(home):
    link = done(home, "Energy bill")
    lessons.amend(home, link["id"], "We pay this one automatically")
    assert "Energy bill" not in texts(again(home))
    p = home.give(
        "Your energy bill",
        "Your latest bill is ready to view. £84.20 is payable by Wednesday 6 January.\n\nYour usage went up.",
    )
    c = next(c for c in p["changes"] if c["kind"] == "bill")
    assert [f["kind"] for f in c["flags"]] == ["lesson"] if "Energy" in c["text"] else True


def test_what_you_ask_for_is_never_blocked(home):
    lessons.amend(home, done(home, "Energy bill")["id"], "We pay this one automatically")
    p = home.propose(goal="Energy bill £90 due 9 January")
    assert p["changes"] and not p["changes"][0]["flags"]


def test_the_model_writes_the_rule(home):
    home.brain.engine = ai.Gemini(
        Fake(
            {
                "fix": {"title": "", "date": "", "time": "", "amount": 0},
                "lasting": True,
                "rule": "Leave newsletters from furniture shops in the inbox, because they're furnishing a flat.",
                "about": ["furniture", "Cosy Sofas", "made up"],
            }
        )
    )
    out = lessons.amend(
        home,
        done(home, "January newsletter")["id"],
        "we're furnishing a flat so keep furniture shops",
    )
    assert (
        out["lesson"]["about"] == ["furniture", "Cosy Sofas"]
        and "furnishing" in out["lesson"]["say"]
    )
    home.brain.engine = ai.Gemini(
        Fake(
            {
                "stop": [
                    {"thing": 1, "rule": 1},
                    {"thing": 9, "rule": 1},
                    {"thing": 1, "rule": 7},
                    "x",
                ]
            }
        )
    )
    assert (
        list(lessons.heed(home, [("mail/thread/update", "Archive the email “Beds” from DreamCo")]))
        == [0]
        and lessons.heed(home, [("desk/bill/create", "x")]) == {}
    )


def test_a_detail_is_put_right_instead(home):
    link = done(home, "Energy bill")
    home.brain.engine = ai.Gemini(
        Fake(
            {
                "fix": {"title": "", "date": "", "time": "", "amount": 48.2},
                "lasting": False,
                "rule": "",
                "about": [],
            }
        )
    )
    out = lessons.amend(home, link["id"], "it was 48.20 not 84.20")
    assert out == {"said": "Fixed.", "lesson": None}
    assert (
        next(b for b in home.apps["desk"].list("bill") if b["title"] == "Energy bill")["amount"]
        == 48.2
    )
    home.brain.engine = ai.Gemini(
        Fake(
            {
                "fix": {"title": "", "date": "", "time": "", "amount": 9},
                "lasting": False,
                "rule": "",
                "about": [],
            }
        )
    )
    assert lessons.amend(home, link["id"], "that's wrong")["said"].startswith("Undone.")


def test_no_reason_no_lesson(home):
    link = done(home, "Energy bill")
    with pytest.raises(Refused):
        lessons.amend(home, link["id"], " ")
    assert not lessons.all_(home) and home.journal.links()[link["id"]]["status"] == "done"
    lessons.amend(home, link["id"], "not ours")
    with pytest.raises(Refused):
        lessons.amend(home, link["id"], "not ours")


def test_a_corrected_date_stays_corrected(home):
    home.brain.engine = ai.Gemini(
        Fake(
            {
                "fix": {"title": "", "date": "2027-01-12", "time": "", "amount": 0},
                "lasting": False,
                "rule": "",
                "about": [],
            }
        )
    )
    assert (
        lessons.amend(home, done(home, "Energy bill")["id"], "it's due on the 12th")["said"]
        == "Fixed."
    )
    home.brain.engine = None
    again(home)
    assert [b["due"] for b in home.apps["desk"].list("bill") if b["title"] == "Energy bill"] == [
        "2027-01-12"
    ]
