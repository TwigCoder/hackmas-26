"""Things that went wrong with real, messy email. The model's answers here are ones it really gave."""
import datetime as dt
import pytest
from marley import ai, reader, say
from marley.core import Marley
NOW = dt.datetime(2026, 12, 27, 12, 0)

class E:
    name = "Test"
    def __init__(self, *entries, **k): self.got = {"about": "A letter", "gist": "", "warning": "", "entries": list(entries), **k}
    def ask(self, system, text, schema): return self.got
@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={}); m.clock = lambda: NOW; m.journal.set("lang", "en-US"); m.journal.set("zone", "America/Chicago"); m.journal.set("name", "Pranav"); return m
def e(kind, title, date="", quote="", **k): return {"kind": kind, "title": title, "date": date, "time": "", "quote": quote, **k}
def read(m, text, *entries, **k): m.brain.engine = E(*entries, **k); return m.give("Pasted", text)
def events(m): return [(x["title"], x["start"], x["end"][11:]) for x in m.apps["desk"].list("event")]

def test_a_deadline_that_has_gone_is_said_not_hidden(m):
    t = "You have been offered a fellowship.\n\nPlease respond to this offer by April 16, 2026."
    for p in (read(m, t, e("task", "Respond to fellowship offer", "2026-04-16", "Please respond to this offer by April 16, 2026")), None):
        if p is None: m.brain.engine = None; p = m.give("Pasted", t + " ")  # and without the AI
        assert p["said"] == "The date in this has passed." and p["gone"][0]["fields"]["due"] == "2026-04-16" and not p["changes"]
    f = p["gone"][0]["fields"]; m.do("create", "desk:task", f); assert m.apps["desk"].list("task")[0]["due"] == "2026-04-16"  # yours to add anyway

def test_a_time_somewhere_else(m):
    q = "Would Tue 1/12 at 2:30pm PT work"; read(m, f"We'd love to set up a 45 min technical screen with Priya.\n\n{q}?", e("event", "Technical screen", "2027-01-12", q, time="14:30", minutes=45)); assert events(m) == [("Technical screen", "2027-01-12 16:30", "17:15")]
    m.brain.engine = None; m.give("Pasted", "Research call\n\nThe research call is on Tuesday, January 19 at 11am ET.\n\nThanks"); assert "2027-01-19 10:00" in [x[1] for x in events(m)]
    assert [say.zone_of(*x) for x in (("Meet at 2pm. PT session at 4pm", "14:00"), ("7pm in the central hall", "19:00"), ("10am ET / 7am PT", "07:00"), ("2-3pm ET", "14:00"), ("1:00 p.m. EST", "13:00"))] == ["", "", "America/Los_Angeles", "America/New_York", "America/New_York"]

def test_past_midnight(m):
    q = "Doors 9pm, ends 1am on Friday, January 8"; read(m, q, e("event", "Show", "2027-01-08", q, time="21:00", end_time="01:00")); assert m.apps["desk"].list("event")[0]["end"] == "2027-01-09 01:00"

def test_a_scam_adds_nothing(m):
    t = "USPS: Your package is on hold. Update within 12 hours: http://usps-redeliver.top/x A $1.99 fee applies."
    p = read(m, t, e("task", "Update address", "2026-12-27", "Update within 12 hours"), warning="The link isn't the postal service's own."); assert p["status"] == "empty" and "scam" in p["said"] and "Don’t open the link" in p["letter"]["gist"]
    m.brain.engine = None; p = m.give("Pasted", t + "\n\nPlease update your address by January 5."); assert "scam" in p["said"] and not p["changes"] and not m.apps["desk"].list("task")
    assert not reader.fishy("Your Chase payment of $245 is due January 19. Sign in at https://chase.com within 24 hours") and not reader.fishy("Notice CP14. Amount due January 25. Pay at www.irs.gov/payments. Final notice")

def test_an_invitation_in_words(m):
    t = "Saturday, the twenty-second of May\ntwo thousand twenty-seven\nat half past four in the afternoon\nThe Morton Arboretum"
    p = read(m, t, e("event", "Wedding", "2027-05-22", "Saturday, the twenty-second of May", time="16:30"), gist="The wedding is on May 22, 2027."); assert events(m) == [("Wedding", "2027-05-22 16:30", "17:30")] and p["letter"]["gist"]
    assert ai.unspell("the first of June, two thousand and twenty-seven at quarter to eight in the evening") == "the 1 of June, 2027 at 7:45pm in the evening"

def test_two_days_a_week(m):
    q = "We meet every Tuesday and Thursday 7-9pm starting January 19"; p = read(m, q, *(e("event", "Climbing", d, q, time="19:00", end_time="21:00", repeat="week") for d in ("2027-01-19", "2027-01-21"))); assert p["status"] == "done" and len(events(m)) == 2

def test_something_that_moved_is_not_added_twice(m):
    m.do("create", "desk:event", {"title": "Potluck", "start": "2027-01-08 18:00", "end": "2027-01-08 20:00"}); q = "The potluck got moved from the 8th to the 15th"
    p = read(m, q, e("event", "Potluck at Lena's", "2027-01-15", q, was="2027-01-08")); assert [c["op"] for c in p["changes"]] == ["update"] and p["status"] == "waiting"
    m.commit(p["id"]); assert events(m) == [("Potluck", "2027-01-15 18:00", "20:00")]

def test_a_free_trial(m):
    t = "Your 14-day free trial starts today. You won't be charged until January 10, 2027. After that it's $12.99/month."; q = "You won't be charged until January 10, 2027"
    p = read(m, t, e("task", "Cancel Notably Pro trial", "2027-01-09", q)); assert p["status"] == "done" and m.apps["desk"].list("task")[0]["due"] == "2027-01-09"
    m2 = m; [m2.do("remove", x["ref"], {}) for x in m2.apps["desk"].list("task")]; read(m2, t + " ", e("bill", "Notably Pro subscription", "2027-01-10", q, amount=12.99)); assert [x["due"] for x in m2.apps["desk"].list("task")] == ["2027-01-09"]

def test_small_things(m):
    p = read(m, "Call us to book your check up.\n\nPranav's shift is on Tuesday, January 5 from 4pm to 9pm.", e("task", "Book check up", "2026-12-27", "Call us to book your check up"), e("event", "Pranav's shift", "2027-01-05", "shift is on Tuesday, January 5 from 4pm to 9pm", time="16:00", end_time="21:00"))
    assert m.apps["desk"].list("task")[0]["due"] == "" and events(m)[0][0] == "Shift"  # nobody gave a day, and you know your own name
    p = read(m, "The Union has reduced hours through January 17.", gist="The Union has reduced hours."); assert p["said"].startswith("There’s nothing to add") and m.journal.names("papers/")
    assert reader.subject_of("All,\n\nNo class on Monday.\n\nThanks", NOW.date(), True) != "All,"

@pytest.mark.parametrize("text,amount,due", [("Northside Gym\n\nYour membership is $38.00 a month. Your next payment is due January 15, 2027.\n\nThank you,\nThe team", 38, "2027-01-15"), ("Hi,\n\nYour plan is $12.99/month. Next charge: Jan 9.\n\nStreamly", 12.99, "2027-01-09"), ("Your plan renews on January 9 for $12.99 per month.", 12.99, "2027-01-09")])
def test_a_price_and_its_date_in_two_sentences(tmp_path, text, amount, due):
    m = Marley(tmp_path / "p", connected={}); m.clock = lambda: dt.datetime(2026, 12, 27, 12); m.journal.set("lang", "en-US"); m.give("Gym membership", text)
    b = m.apps["desk"].list("bill"); assert [(x["amount"], x["due"], x["every"]) for x in b] == [(amount, due, "month")], b
def test_the_price_of_something_else_is_left_alone(tmp_path):
    m = Marley(tmp_path / "p", connected={}); m.clock = lambda: dt.datetime(2026, 12, 27, 12); m.journal.set("lang", "en-US"); m.give("Shop", "Socks are $5.00. Hats are $9.00. Your next payment is due January 15.\n\nThanks"); assert not m.apps["desk"].list("bill")
