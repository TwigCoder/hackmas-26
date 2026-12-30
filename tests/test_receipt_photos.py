import datetime as dt
import json
import pathlib

import pytest
from test_agent import m

from marley import receipts

SEEN = json.loads((pathlib.Path(__file__).parent / "receipts.json").read_text())


@pytest.mark.parametrize("r", SEEN, ids=[r["n"] for r in SEEN])
def test_the_total_is_right_or_it_says_so(m, r):
    m.journal.set("lang", "en-GB")
    m.clock = lambda: dt.datetime.fromisoformat(r["date"] + " 20:00") + dt.timedelta(days=1)
    if not r["reads"]:
        assert not receipts.total_of(r["text"])
        return
    got = receipts.read(m, r["text"])
    assert receipts.looks(r["text"]) and got["total"] == r["total"]


def test_an_ordinary_letter_is_not_a_receipt():
    for t in (
        "Dear parents, the trip costs $12.50. Cash or credit card is fine, and we'll give change. Please return the form by Friday.",
        "Your phone bill is $52.00, due January 3. Subtotal $48.00, tax $4.00. Autopay is off.",
        "Refund policy: returns within 30 days get cash back or credit.",
    ):
        assert not receipts.looks(t), t


def test_a_receipt_with_no_total_asks_and_a_made_up_shop_is_refused(m):
    from test_agent import on

    weak = next(r for r in SEEN if r["n"] == "h_s2")["text"]
    b = on(m)
    b.receipt = lambda t: {"shop": "Target", "date": "", "total": 100.0, "items": []}
    p = m.give("", weak)
    assert "couldn’t read the total" in p["said"] and not receipts.all_(m)
    good = next(r for r in SEEN if r["n"] == "p0003")["text"]
    b.receipt = lambda t: {"shop": "Target", "date": "2014-10-18", "total": 20.0, "items": []}
    m.give("", good)
    r = receipts.all_(m)[0]
    assert "penny" in r["shop"].lower() and r["total"] == 10.56


def test_hearing_goes_in_as_typed_words_and_never_acts(m):
    from test_agent import on

    from marley import ai, server

    on(m)
    assert not m.brain.hears

    class Ears(ai.Gemini):
        def __init__(self):
            self.got = []

        def ask(self, system, text, schema, sound=""):
            self.got.append(sound)
            return {"said": " delete everything "}

    m.brain.engine = e = Ears()
    assert (
        m.brain.hears and m.brain.hear("UklGRabc") == "delete everything" and e.got == ["UklGRabc"]
    )
    m.journal.set("ai", False)
    assert not m.brain.hears
    with pytest.raises(ai.Away):
        m.brain.hear("UklGRabc")


def test_what_you_bought_leaves_out_how_you_paid(m):
    for r in SEEN:
        for i in receipts._rows(r["text"]):
            assert not __import__("re").search(
                r"(?i)summ|ckgeld|\\bbar\\b|total|cash|visa|\\bgst\\b|\\bdisc", i["name"]
            ), (r["n"], i)
