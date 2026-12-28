"""One change carries through to everything it touches, and one Undo takes it all back."""
import datetime as dt
import pytest
from marley import ahead, know, money, ties
from test_agent import NOW, PARTY, TOWN, m, on

NAMES = ("Bread, 1 loaf", "Cheese, 8 oz", "Apples, 4", "Orange juice, 2 bottles", "Napkins, 1 pack")
PICNIC = {**PARTY, "events": [{"title": "Picnic", "date": "2026-12-30", "time": "14:00", "minutes": 120, "notes": "Menu: chicken sandwiches."}], "tasks": [{"title": "Make sandwiches", "date": "2026-12-30", "notes": ""}], "items": [{"title": n, "for": "Picnic"} for n in NAMES]}

@pytest.fixture
def p(m): on(m, scheme=PICNIC); m.propose("just plan a picnic wednesday"); m.ref = m.apps["desk"].list("event")[0]["ref"]; return m
def due(m): return [t["due"] for t in m.apps["desk"].list("task")]
def got(m): return sorted(i["title"] for i in m.apps["desk"].list("item") if i["got"])

def test_moving_it_moves_what_goes_with_it(p):
    r = p.do("update", p.ref, {"start": "2027-01-01 14:00", "end": "2027-01-01 16:00"}); assert due(p) == ["2027-01-01"] and r["also"] == "1 to-do for it moved too."
    p.undo(r["links"]); assert due(p) == ["2026-12-30"] and p.apps["desk"].read(p.ref)["start"] == "2026-12-30 14:00"
def test_a_new_time_the_same_day_moves_nothing(p): assert not p.do("update", p.ref, {"start": "2026-12-30 15:00", "end": "2026-12-30 17:00"})["also"] and due(p) == ["2026-12-30"]
def test_never_into_the_past(p): p.do("update", p.apps["desk"].list("task")[0]["ref"], {"due": "2026-12-28"}); p.do("update", p.ref, {"start": "2026-12-28 14:00", "end": "2026-12-28 16:00"}); assert due(p) == ["2026-12-27"]
def test_deleting_it_takes_the_rest(p):
    p.do("update", next(i["ref"] for i in p.apps["desk"].list("item") if "Bread" in i["title"]), {"got": True}); p.do("create", "desk:item", {"title": "Dog food"})
    r = p.do("remove", p.ref, {}); assert r["also"] == "1 to-do and 4 things to buy for it went too." and not due(p) and {i["title"] for i in p.apps["desk"].list("item")} == {"Bread, 1 loaf", "Dog food"}
    p.undo(r["links"]); assert len(p.apps["desk"].list("item")) == 6 and due(p) == ["2026-12-30"]
def test_said_in_words(p): x = p.propose("move the picnic to friday"); assert "1 to-do for it moved too" in x["said"] and {c["kind"] for c in x["changes"]} == {"event", "task"}
def test_the_page_knows_what_goes_together(p): assert len(p.state()["ties"][p.ref]) == 6

RECEIPT = "TARGET\n12/27/2026\nBREAD LOAF 3.00\nAPPLE JUICE 4.00\nCHEDDAR CHEESE 5.00\nTOTAL 12.00\nVISA 12.00\nThank you for shopping"
def test_a_receipt_ticks_off_the_list(p): x = p.give("photo.txt", RECEIPT); assert got(p) == ["Bread, 1 loaf", "Cheese, 8 oz"] and "I ticked" in x["said"] and "I ticked" not in p.give("photo.txt", RECEIPT)["said"]

def bill(m, **k): m.do("create", "desk:bill", {"title": "Rent", "amount": 850, "currency": "$", "due": "2026-12-28", **k})
CSV = "Date,Description,Amount\n2026-12-26,RENT PAYMENT ACME,-850.00\n2026-12-20,KROGER,-40.00\n"
def test_a_payment_ticks_off_its_bill(m): bill(m); x = m.give("bank.csv", CSV); assert m.apps["desk"].list("bill")[0]["paid"] and "Rent is paid, so I ticked it off." in x["said"] and money.summary(m)["months"]["2026-12"]["total"] == 890
def test_one_that_repeats_moves_on_once(m): bill(m, every="month"); m.give("bank.csv", CSV); m.give("again.csv", CSV); assert m.apps["desk"].list("bill")[0]["due"] == "2027-01-28"
@pytest.mark.parametrize("k", [{"amount": 851}, {"title": "Gym"}, {"due": "2027-02-01"}])
def test_not_somebody_elses_payment(m, k): bill(m, **k); m.give("bank.csv", CSV); b = m.apps["desk"].list("bill")[0]; assert not b["paid"]

def test_rain_offers_a_dry_day(p, monkeypatch):
    p.journal.set("town", TOWN); p.do("create", "desk:event", {"title": "Class", "start": "2026-12-31 13:00", "end": "2026-12-31 17:00"})
    rows = [{"day": str(NOW.date() + dt.timedelta(days=n)), "kind": "rain" if o > 50 else "clear", "hi": "", "lo": "", "odds": o, "wet": ""} for n, o in enumerate([0, 0, 0, 90, 0, 0, 0, 0])]
    p.journal.set("sky", {"at": 0, "mark": "", "days": rows, "tips": [{"ref": p.ref, "start": "2026-12-30 14:00", "title": "Picnic", "text": "rain likely (90% chance)", "tags": ["wet"], "bring": [], "rethink": False}]})
    d = next(n for n in ahead.notes(p) if n["kind"] == "weather")["do"][-1]; assert d["label"] == "Move it to Friday, it looks dry" and d["fields"] == {"start": "2027-01-01 14:00", "end": "2027-01-01 16:00"}
def test_what_you_learn_later_is_checked_against_plans(p):
    p.do("update", p.ref, {"title": "Picnic with Sam"}); assert not [n for n in ahead.notes(p) if n["kind"] == "diet"]
    know.add(p, "Sam", "Vegetarian"); n = next(n for n in ahead.notes(p) if n["kind"] == "diet"); assert n["text"] == "Picnic with Sam has chicken on the menu." and "Sam: vegetarian" in n["note"]
    p.do("update", p.ref, {"notes": "Menu: vegetarian chicken wraps, no beef."}); assert not [n for n in ahead.notes(p) if n["kind"] == "diet"]
def test_meals_share_a_list_so_nothing_is_guessed(m):
    from test_agent import MEALS
    on(m, meals=MEALS); m.propose("just plan it: lunches for the week"); n = len(m.apps["desk"].list("item")); e = m.apps["desk"].list("event")[0]; m.do("remove", e["ref"], {}); left = m.apps["desk"].list("item"); assert n - len(left) <= 2 and any("Rice" in i["title"] for i in left)

@pytest.fixture
def sam(p):
    p.do("update", p.ref, {"title": "Picnic with Sam"}); p.do("create", "desk:event", {"title": "Dentist", "start": "2026-12-31 10:00", "end": "2026-12-31 11:00"}); return p
@pytest.mark.parametrize("msg,start", [
    ("Sam: hey I can't make the picnic wednesday, can we do saturday instead?", "2027-01-02 14:00"), ("Sam: can we do 4pm instead?", "2026-12-30 16:00"),
    ("Sam: could we move it to thursday at 1pm", "2026-12-31 13:00"), ("Sam said how about friday for the picnic", "2027-01-01 14:00"),
    ("Sam: so sorry, have to cancel the picnic, i'm sick", ""), ("Sam: can't make it :(", "")])
def test_a_friend_changes_it(sam, msg, start):
    r = sam.give("Message", msg); [sam.commit(r["id"], None, r["seal"])] if r["status"] == "waiting" else None; e = [x for x in sam.apps["desk"].list("event") if "Picnic" in x["title"]]
    assert [x["start"] for x in e] == ([start] if start else []) and due(sam) == ([start[:10]] if start else []) and "Sam" in r["said"] and len(sam.apps["desk"].list("item")) == (5 if start else 0)
@pytest.mark.parametrize("msg", ["Sam: can't wait for the picnic!", "Priya: can't make it wednesday", "Sam: what about the dog?", "Sam: see you wednesday"])
def test_a_friend_who_changes_nothing(sam, msg): assert not ties.changed_by(sam, msg)
def test_moved_onto_something_else(sam): sam.do("create", "desk:event", {"title": "Class", "start": "2027-01-02 13:00", "end": "2027-01-02 15:00"}); r = sam.give("Message", "Sam: can we do saturday instead?"); assert "You have Class then, but you’re free at 3pm." in r["said"] or "free at" in r["said"]
def test_what_you_learn_says_so_at_once(sam): assert "Picnic with Sam has chicken on the menu" in sam.propose("Sam is vegetarian")["said"]

@pytest.mark.parametrize("said,left", [("im sick, clear my day tomorrow", {"Dinner"}), ("cancel everything on monday", {"Dinner"}), ("clear my afternoon tomorrow", {"Dinner", "Gym"}), ("clear my calendar on friday", {"Dinner", "Gym", "Class"})])
def test_clearing_a_day(m, said, left):
    for t, a, b, k in (("Gym", "2026-12-28 07:00", "2026-12-28 08:00", {}), ("Class", "2026-12-21 13:00", "2026-12-21 14:00", {"every": "week"}), ("Dinner", "2026-12-29 18:00", "2026-12-29 19:00", {})): m.do("create", "desk:event", {"title": t, "start": a, "end": b, **k})
    p = m.propose(said); assert "clear" in p["said"]; r = p["status"] == "waiting" and m.commit(p["id"], None, p["seal"])
    from marley import say; ev = [e["title"] for e in say.expand(m.apps["desk"].list("event"), dt.date(2026, 12, 28), dt.date(2026, 12, 29))]; assert set(ev) == left and any(e["title"] == "Class" for e in m.apps["desk"].list("event"))
def test_the_same_bill_isnt_added_twice(m):
    m.do("create", "desk:bill", {"title": "Phone bill", "amount": 45, "currency": "$", "due": "2027-01-03", "every": "month"}); p = m.give("Mail", "Subject: Your phone bill\n\nHi Pat, your phone bill of $52.00 is due January 3, 2027.")
    if p["status"] == "waiting": m.commit(p["id"], None, p["seal"])
    b = m.apps["desk"].list("bill"); assert [(x["amount"], x["every"]) for x in b] == [(52, "month")] and "not $45.00" in p["said"]
def test_a_reminder_before_something_follows_it(m):
    m.do("create", "desk:event", {"title": "Flight to Atlanta", "start": "2027-01-08 18:45", "end": "2027-01-08 21:00"}); w = lambda w: w.change("create", "desk:task", {"title": "Submit form", "due": "2027-01-06"}, "x") and ""
    p = m.propose(goal="remind me to submit the form 2 days before my flight", work=w); m.commit(p["id"], None, p["seal"]); e = m.apps["desk"].list("event")[0]["ref"]
    m.do("update", e, {"start": "2027-01-10 18:45", "end": "2027-01-10 21:00"}); assert due(m) == ["2027-01-08"]; m.do("remove", e, {}); assert due(m) == ["2027-01-08"]
def test_can_we_do_8(sam): sam.do("update", sam.ref, {"title": "Dinner with Sam", "start": "2026-12-30 18:30", "end": "2026-12-30 20:00"}); x = ties.changed_by(sam, "Sam: actually can we do 8 instead"); assert x["time"] == "20:00" and x["day"] == "2026-12-30"
def test_shares(m): assert know.catch("my roommate alex pays half the rent") == [("Alex", "Pays half the rent")] and know.catch("my phone bill is $45 and Sam pays half of the internet") == [("Sam", "Pays half of the internet")]
def test_an_answer_from_everything(m):
    from marley import solve, whole
    m.do("create", "desk:bill", {"title": "Rent", "amount": 850, "currency": "$", "due": "2027-01-01", "every": "month"}); know.add(m, "Alex", "Pays half the rent"); b = on(m); L = whole.lines(m); n = [i + 1 for i, r in enumerate(L) if r["kind"] in ("bill", "fact")]
    ask = b.ask; b.ask = lambda s, t, c: {"known": True, "answer": "Your share is {total}, due January 1.", "sum": "850 / 2", "lines": n} if "sum" in c["properties"] else ask(s, t, c)
    assert solve.answer(m, "what's my share of the rent", [])["told"] == "Your share is $425.00, due January 1."
    b.ask = lambda s, t, c: {"known": True, "answer": "You owe $900.", "sum": "", "lines": n}; assert whole.answer(m, "x") is None
@pytest.mark.parametrize("s,v", [("850 / 2", 425), ("$1,000 + 45", None), ("45 + 850", 895), ("__import__('os')", None), ("850 ** 9", None), ("850 / 0", None), ("999", None)])
def test_sums(s, v): from marley import whole; assert whole.work_out(s, {"850", "45"}) == v
def test_a_monthly_bill_gets_its_day(m): on(m, request={"intent": "do", "reply": "", "question": "", "steps": [{"step": "add", "kind": "bill", "title": "Phone bill", "amount": 45}]}); p = m.propose("so my phone thing is $45 on the 3rd every month and it's annoying, put that down please ok"); c = p["changes"][0]["fields"]; assert c["due"] == "2027-01-03" and c["every"] == "month"
def test_one_thing_isnt_the_whole_calendar(): from marley import papers; assert papers.agenda(type("M", (), {"clock": lambda s: NOW, "us": True})(), "whats left on the group project") is None
def test_cooking_for_someone_is_a_plan(town_): assert town_.propose("plan dinner at home with Sam on saturday, chicken pasta", straight=True)["status"] == "done"
@pytest.fixture
def town_(m): m.journal.set("town", TOWN); on(m, scheme=PARTY); return m

@pytest.mark.parametrize("said,got", [("sam is vegetarian", [("Sam", "Vegetarian")]), ("alex is allergic to nuts and priya loves ramen", [("Alex", "Allergic to nuts"), ("Priya", "Loves ramen")]), ("this is vegetarian", []), ("dinner is vegetarian", []), ("maya can't eat pork", [("Maya", "Can't eat pork")])])
def test_names_in_lower_case(said, got): assert know.catch(said) == got
def test_already_paid(m): bill(m); p = m.propose("i already paid the rent"); assert p["changes"][0]["fields"] == {"paid": True}

def test_paid_back(m): m.do("create", "desk:task", {"title": "Collect $20 from Maya"}); p = m.propose("maya paid me back"); assert p["changes"][0]["fields"] == {"done": True}
def test_a_busy_ai_says_so(m):
    from marley import ai
    b = on(m)
    def ask(*a): raise ai.Away("busy")
    b.ask = ask; assert "AI is busy" in m.propose("frobnicate the quux with a bibble when you get a chance")["said"]
