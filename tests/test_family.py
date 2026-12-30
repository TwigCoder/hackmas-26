import datetime as dt

import pytest

from marley import ahead, family, mailbox, papers, server
from marley.core import Marley
from marley.world import Refused


def moved(tmp_path, now, lang="en-US"):
    m = Marley(tmp_path / f"t{now:%m%d}{lang}", connected={})
    m.clock = lambda: now
    m.trial = True
    m.journal.set("lang", lang)
    m.journal.set("name", "Pat")
    for p in family.PARTS:
        family.step(m, "build", p)
    return m


@pytest.mark.parametrize("n", range(0, 400, 23))
def test_something_goes_wrong_on_every_day_of_the_year(tmp_path, n):
    m = moved(
        tmp_path,
        dt.datetime(2026, 12, 27, 10) + dt.timedelta(days=n),
        "en-GB" if n % 2 else "en-US",
    )
    s = m.state()
    k = [a["kind"] for a in s["ahead"]]
    assert {"clash", "ready", "weather", "gift"} == set(k) and k.count("clash") == 1, k
    assert "library" in str(s["reminders"]) and s["money"]["months"] and len(s["papers"]) == 5
    family.step(m, "statement")
    k = [a["kind"] for a in ahead.notes(m)]
    assert "price" in k and "twice" in k
    p = family.step(m, "bill")
    assert (
        p["status"] == "partly"
        and "more than last time" in str(p["changes"])
        and not [b for b in m.apps["desk"].list("bill") if b["amount"] > 300 and b["amount"] < 1000]
    )
    p = family.step(m, "mail")
    assert p["status"] == "waiting" and len(p["changes"]) == 2
    m.commit(p["id"])
    assert "office@riversidevets.example" in mailbox.get(m)["known"]
    p = family.step(m, "letter")
    assert p["status"] == "done" and len(p["changes"]) == 6
    assert "nut" not in str(
        [c["fields"] for c in m.propose(recipe="dinners")["changes"]]
    ).lower().replace("butternut", "").replace("coconut", "").replace("donut", "")


def test_the_familys_letters_have_the_answers(tmp_path):
    m = moved(tmp_path, dt.datetime(2026, 12, 27, 10))
    family.step(m, "letter")

    def say(q):
        return papers.ask(m, q)["answers"][0]["said"]

    assert [
        w in say(q)
        for q, w in zip(family.ASK, ("8:50am", "any food after 10pm", "stay at home"), strict=False)
    ] == [True] * 3
    d = m.propose(goal=family.CANCEL)
    assert d["status"] == "draft" and "gym" in d["draft"]["body"].lower()


def test_building_twice_makes_one_family(tmp_path):
    m = moved(tmp_path, dt.datetime(2026, 12, 27, 10))
    n = len(m.apps["desk"].list("event"))
    family.step(m, "build", "week")
    assert len(m.apps["desk"].list("event")) == n
    family.step(m, "done", "rain")
    family.step(m, "done", "rain")
    family.step(m, "done", "nonsense")
    assert family.state(m)["done"] == ["rain"]


def test_nothing_of_theirs_reaches_your_home(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "MARLEY_CONNECTORS", '{"pinecone":"http://127.0.0.1:1","agentmail":"http://127.0.0.1:2"}'
    )
    room = server.Homes(tmp_path)
    who = "a" * 32

    def h(world=""):
        return {
            "X-Marley-Visitor": who,
            "X-Marley-World": world,
            "X-Marley-Zone": "America/New_York",
            "X-Marley-Lang": "en-US",
        }

    room.url = None
    own = room.get(h())
    own.journal.set("name", "Pat")
    own.journal.set("ai", False)
    room.url = "http://127.0.0.1:1"
    before = own.journal.head()
    t = room.get(h("tour"))
    assert (
        t is not own
        and t.trial
        and not own.trial
        and t.journal.get("name") == "Pat"
        and t.journal.get("ai") is False
    )
    assert t.mind.cloud is None and t.mail is None and t.spare is None
    for p in family.PARTS:
        family.step(t, "build", p)
    assert (
        len(t.apps["desk"].list("event")) == 10
        and not own.apps["desk"].list("event")
        and own.journal.head() == before
    )
    with pytest.raises(Refused):
        family.step(own, "build", "week")
    where = t.root
    room.erase(h("tour"))
    assert (
        not where.exists()
        and own.root.exists()
        and own.journal.get("name") == "Pat"
        and room.get(h()) is own
    )
    assert not room.get(h("tour")).apps["desk"].list("event")
