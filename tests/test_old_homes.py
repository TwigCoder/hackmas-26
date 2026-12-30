import datetime as dt

import pytest

from marley import ics, papers
from marley.apps.desk import SHAPE
from marley.core import Marley

NOW = dt.datetime(2026, 12, 28, 8, 10)
FIRST = {
    "task": {"title": "Call Sam", "done": False, "due": "2026-12-28", "notes": ""},
    "event": {
        "title": "Dentist",
        "start": "2026-12-29 10:00",
        "end": "2026-12-29 11:00",
        "place": "",
        "notes": "",
        "with": [],
    },
    "note": {"title": "Wifi"},
    "item": {"title": "Milk", "got": False},
    "bill": {"title": "Gas", "amount": 40, "due": "2026-12-30"},
    "spend": {"title": "Shop", "amount": 9, "date": "2026-12-20"},
    "person": {"name": "Mia", "birthday": "12-30"},
}


@pytest.mark.parametrize(
    "missing",
    [
        None,
        *[
            (k, f)
            for k in SHAPE
            for f in SHAPE[k]
            if f not in ("title", "name", "start", "end", "amount", "date", "birthday")
        ],
    ],
)
def test_an_older_home(tmp_path, missing):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    for k, row in FIRST.items():
        if missing:
            row = {**SHAPE[k], **row}
        if missing and missing[0] == k:
            row.pop(missing[1])
        m.journal.set(f"desk/{k}/old", row)
    assert m.state()["desk"]["task"][0]["time"] == ""
    m.check_mail() if hasattr(m, "check_mail") else None
    for q in (
        "what is on this week?",
        "what do i owe?",
        "how much did i spend?",
        "when is the dentist?",
        "what is the wifi?",
    ):
        papers.ask(m, q)
    for g in ("move the dentist to friday", "paid the gas bill", "got milk", "done call sam"):
        p = m.propose(goal=g)
        if p["changes"]:
            m.commit(p["id"], [c["n"] for c in p["changes"]], p["seal"])
    ics.calendar({k: m.apps["desk"].list(k) for k in ("event", "task", "bill", "person")}, NOW)
    for k in SHAPE:
        r = m.do("update", f"desk:{k}/old", {"name" if k == "person" else "title": "New name"})
        m.undo([r["link"]])
        assert (
            m.apps["desk"].read(f"desk:{k}/old")["name" if k == "person" else "title"] != "New name"
        )
    m.state()


def test_undoing_something_added_before(tmp_path, monkeypatch):
    from marley.apps import desk

    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    monkeypatch.setitem(
        desk.SHAPE, "task", {k: v for k, v in SHAPE["task"].items() if k not in ("time", "every")}
    )
    r = [m.do("create", "desk:task", {"title": t}) for t in ("One", "Two")]
    monkeypatch.undo()
    assert len(m.apps["desk"].list("task")) == 2
    m.undo([r[0]["link"]])
    assert [t["title"] for t in m.apps["desk"].list("task")] == ["Two"]
