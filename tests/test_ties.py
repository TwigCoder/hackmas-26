import datetime as dt

import pytest
from test_agent import NOW, PARTY, TOWN, m, on

from marley import ahead, know, money, ties

NAMES = ("Bread, 1 loaf", "Cheese, 8 oz", "Apples, 4", "Orange juice, 2 bottles", "Napkins, 1 pack")
PICNIC = {
    **PARTY,
    "events": [
        {
            "title": "Picnic",
            "date": "2026-12-30",
            "time": "14:00",
            "minutes": 120,
            "notes": "Menu: chicken sandwiches.",
        }
    ],
    "tasks": [{"title": "Make sandwiches", "date": "2026-12-30", "notes": ""}],
    "items": [{"title": n, "for": "Picnic"} for n in NAMES],
}


@pytest.fixture
def p(m):
    on(m, scheme=PICNIC)
    m.propose("just plan a picnic wednesday")
    m.ref = m.apps["desk"].list("event")[0]["ref"]
    return m


def due(m):
    return [t["due"] for t in m.apps["desk"].list("task")]


def got(m):
    return sorted(i["title"] for i in m.apps["desk"].list("item") if i["got"])


def test_moving_it_moves_what_goes_with_it(p):
    r = p.do("update", p.ref, {"start": "2027-01-01 14:00", "end": "2027-01-01 16:00"})
    assert due(p) == ["2027-01-01"] and r["also"] == "1 to-do for it moves too."
    p.undo(r["links"])
    assert due(p) == ["2026-12-30"] and p.apps["desk"].read(p.ref)["start"] == "2026-12-30 14:00"


def test_a_new_time_the_same_day_moves_nothing(p):
    assert not p.do("update", p.ref, {"start": "2026-12-30 15:00", "end": "2026-12-30 17:00"})[
        "also"
    ] and due(p) == ["2026-12-30"]


def test_never_into_the_past(p):
    p.do("update", p.apps["desk"].list("task")[0]["ref"], {"due": "2026-12-28"})
    p.do("update", p.ref, {"start": "2026-12-28 14:00", "end": "2026-12-28 16:00"})
    assert due(p) == ["2026-12-27"]


def test_deleting_it_takes_the_rest(p):
    p.do(
        "update",
        next(i["ref"] for i in p.apps["desk"].list("item") if "Bread" in i["title"]),
        {"got": True},
    )
    p.do("create", "desk:item", {"title": "Dog food"})
    r = p.do("remove", p.ref, {})
    assert (
        r["also"] == "1 to-do and 4 things to buy for it go too."
        and not due(p)
        and {i["title"] for i in p.apps["desk"].list("item")} == {"Bread, 1 loaf", "Dog food"}
    )
    p.undo(r["links"])
    assert len(p.apps["desk"].list("item")) == 6 and due(p) == ["2026-12-30"]


def test_said_in_words(p):
    x = p.propose("move the picnic to friday")
    assert "1 to-do for it moves too" in x["said"] and {c["kind"] for c in x["changes"]} == {
        "event",
        "task",
    }


def test_the_page_knows_what_goes_together(p):
    assert len(p.state()["ties"][p.ref]) == 6


RECEIPT = "TARGET\n12/27/2026\nBREAD LOAF 3.00\nAPPLE JUICE 4.00\nCHEDDAR CHEESE 5.00\nTOTAL 12.00\nVISA 12.00\nThank you for shopping"


def test_a_receipt_ticks_off_the_list(p):
    x = p.give("photo.txt", RECEIPT)
    assert (
        got(p) == ["Bread, 1 loaf", "Cheese, 8 oz"]
        and "I ticked" in x["said"]
        and "I ticked" not in p.give("photo.txt", RECEIPT)["said"]
    )


def bill(m, **k):
    m.do(
        "create",
        "desk:bill",
        {"title": "Rent", "amount": 850, "currency": "$", "due": "2026-12-28", **k},
    )


CSV = "Date,Description,Amount\n2026-12-26,RENT PAYMENT ACME,-850.00\n2026-12-20,KROGER,-40.00\n"


def test_a_payment_ticks_off_its_bill(m):
    bill(m)
    x = m.give("bank.csv", CSV)
    assert (
        m.apps["desk"].list("bill")[0]["paid"]
        and "Rent is paid, so I ticked it off." in x["said"]
        and money.summary(m)["months"]["2026-12"]["total"] == 890
    )


def test_one_that_repeats_moves_on_once(m):
    bill(m, every="month")
    m.give("bank.csv", CSV)
    m.give("again.csv", CSV)
    assert m.apps["desk"].list("bill")[0]["due"] == "2027-01-28"


@pytest.mark.parametrize("k", [{"amount": 851}, {"title": "Gym"}, {"due": "2027-02-01"}])
def test_not_somebody_elses_payment(m, k):
    bill(m, **k)
    m.give("bank.csv", CSV)
    b = m.apps["desk"].list("bill")[0]
    assert not b["paid"]


def test_rain_offers_a_dry_day(p, monkeypatch):
    p.journal.set("town", TOWN)
    p.do(
        "create",
        "desk:event",
        {"title": "Class", "start": "2026-12-31 13:00", "end": "2026-12-31 17:00"},
    )
    rows = [
        {
            "day": str(NOW.date() + dt.timedelta(days=n)),
            "kind": "rain" if o > 50 else "clear",
            "hi": "",
            "lo": "",
            "odds": o,
            "wet": "",
        }
        for n, o in enumerate([0, 0, 0, 90, 0, 0, 0, 0])
    ]
    p.journal.set(
        "sky",
        {
            "at": 0,
            "mark": "",
            "days": rows,
            "tips": [
                {
                    "ref": p.ref,
                    "start": "2026-12-30 14:00",
                    "title": "Picnic",
                    "text": "rain likely (90% chance)",
                    "tags": ["wet"],
                    "bring": [],
                    "rethink": False,
                }
            ],
        },
    )
    d = next(n for n in ahead.notes(p) if n["kind"] == "weather")["do"][-1]
    assert d["label"] == "Move it to Friday, it looks dry" and d["fields"] == {
        "start": "2027-01-01 14:00",
        "end": "2027-01-01 16:00",
    }


def test_what_you_learn_later_is_checked_against_plans(p):
    p.do("update", p.ref, {"title": "Picnic with Sam"})
    assert not [n for n in ahead.notes(p) if n["kind"] == "diet"]
    know.add(p, "Sam", "Vegetarian")
    n = next(n for n in ahead.notes(p) if n["kind"] == "diet")
    assert (
        n["text"] == "Picnic with Sam has chicken on the menu." and "Sam: vegetarian" in n["note"]
    )
    p.do("update", p.ref, {"notes": "Menu: vegetarian chicken wraps, no beef."})
    assert not [n for n in ahead.notes(p) if n["kind"] == "diet"]


def test_meals_share_a_list_so_nothing_is_guessed(m):
    from test_agent import MEALS

    on(m, meals=MEALS)
    m.propose("just plan it: lunches for the week")
    n = len(m.apps["desk"].list("item"))
    e = m.apps["desk"].list("event")[0]
    m.do("remove", e["ref"], {})
    left = m.apps["desk"].list("item")
    assert n - len(left) <= 2 and any("Rice" in i["title"] for i in left)


@pytest.fixture
def sam(p):
    p.do("update", p.ref, {"title": "Picnic with Sam"})
    p.do(
        "create",
        "desk:event",
        {"title": "Dentist", "start": "2026-12-31 10:00", "end": "2026-12-31 11:00"},
    )
    return p


@pytest.mark.parametrize(
    "msg,start",
    [
        (
            "Sam: hey I can't make the picnic wednesday, can we do saturday instead?",
            "2027-01-02 14:00",
        ),
        ("Sam: can we do 4pm instead?", "2026-12-30 16:00"),
        ("Sam: could we move it to thursday at 1pm", "2026-12-31 13:00"),
        ("Sam said how about friday for the picnic", "2027-01-01 14:00"),
        ("Sam: so sorry, have to cancel the picnic, i'm sick", ""),
        ("Sam: can't make it :(", ""),
    ],
)
def test_a_friend_changes_it(sam, msg, start):
    r = sam.give("Message", msg)
    [sam.commit(r["id"], None, r["seal"])] if r["status"] == "waiting" else None
    e = [x for x in sam.apps["desk"].list("event") if "Picnic" in x["title"]]
    assert (
        [x["start"] for x in e] == ([start] if start else [])
        and due(sam) == ([start[:10]] if start else [])
        and "Sam" in r["said"]
        and len(sam.apps["desk"].list("item")) == (5 if start else 0)
    )


@pytest.mark.parametrize(
    "msg",
    [
        "Sam: can't wait for the picnic!",
        "Priya: can't make it wednesday",
        "Sam: what about the dog?",
        "Sam: see you wednesday",
    ],
)
def test_a_friend_who_changes_nothing(sam, msg):
    assert not ties.changed_by(sam, msg)


def test_moved_onto_something_else(sam):
    sam.do(
        "create",
        "desk:event",
        {"title": "Class", "start": "2027-01-02 13:00", "end": "2027-01-02 15:00"},
    )
    r = sam.give("Message", "Sam: can we do saturday instead?")
    assert "You have Class then, but you’re free at 3pm." in r["said"] or "free at" in r["said"]


def test_what_you_learn_says_so_at_once(sam):
    assert "Picnic with Sam has chicken on the menu" in sam.propose("Sam is vegetarian")["said"]


@pytest.mark.parametrize(
    "said,left",
    [
        ("im sick, clear my day tomorrow", {"Dinner"}),
        ("cancel everything on monday", {"Dinner"}),
        ("clear my afternoon tomorrow", {"Dinner", "Gym"}),
        ("clear my calendar on friday", {"Dinner", "Gym", "Class"}),
    ],
)
def test_clearing_a_day(m, said, left):
    for t, a, b, k in (
        ("Gym", "2026-12-28 07:00", "2026-12-28 08:00", {}),
        ("Class", "2026-12-21 13:00", "2026-12-21 14:00", {"every": "week"}),
        ("Dinner", "2026-12-29 18:00", "2026-12-29 19:00", {}),
    ):
        m.do("create", "desk:event", {"title": t, "start": a, "end": b, **k})
    p = m.propose(said)
    assert "clear" in p["said"]
    p["status"] == "waiting" and m.commit(p["id"], None, p["seal"])
    from marley import say

    ev = [
        e["title"]
        for e in say.expand(
            m.apps["desk"].list("event"), dt.date(2026, 12, 28), dt.date(2026, 12, 29)
        )
    ]
    assert set(ev) == left and any(e["title"] == "Class" for e in m.apps["desk"].list("event"))


def test_the_same_bill_isnt_added_twice(m):
    m.do(
        "create",
        "desk:bill",
        {
            "title": "Phone bill",
            "amount": 45,
            "currency": "$",
            "due": "2027-01-03",
            "every": "month",
        },
    )
    p = m.give(
        "Mail",
        "Subject: Your phone bill\n\nHi Pat, your phone bill of $52.00 is due January 3, 2027.",
    )
    if p["status"] == "waiting":
        m.commit(p["id"], None, p["seal"])
    b = m.apps["desk"].list("bill")
    assert [(x["amount"], x["every"]) for x in b] == [(52, "month")] and "not $45.00" in p["said"]


def test_a_reminder_before_something_follows_it(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Flight to Atlanta", "start": "2027-01-08 18:45", "end": "2027-01-08 21:00"},
    )

    def w(w):
        return (
            w.change("create", "desk:task", {"title": "Submit form", "due": "2027-01-06"}, "x")
            and ""
        )

    p = m.propose(goal="remind me to submit the form 2 days before my flight", work=w)
    m.commit(p["id"], None, p["seal"])
    e = m.apps["desk"].list("event")[0]["ref"]
    m.do("update", e, {"start": "2027-01-10 18:45", "end": "2027-01-10 21:00"})
    assert due(m) == ["2027-01-08"]
    m.do("remove", e, {})
    assert due(m) == ["2027-01-08"]


def test_can_we_do_8(sam):
    sam.do(
        "update",
        sam.ref,
        {"title": "Dinner with Sam", "start": "2026-12-30 18:30", "end": "2026-12-30 20:00"},
    )
    x = ties.changed_by(sam, "Sam: actually can we do 8 instead")
    assert x["time"] == "20:00" and x["day"] == "2026-12-30"


def test_shares(m):
    assert know.catch("my roommate alex pays half the rent") == [
        ("Alex", "Pays half the rent")
    ] and know.catch("my phone bill is $45 and Sam pays half of the internet") == [
        ("Sam", "Pays half of the internet")
    ]


def test_an_answer_from_everything(m):
    from marley import solve, whole

    m.do(
        "create",
        "desk:bill",
        {"title": "Rent", "amount": 850, "currency": "$", "due": "2027-01-01", "every": "month"},
    )
    know.add(m, "Alex", "Pays half the rent")
    b = on(m)
    L = whole.lines(m)
    n = [i + 1 for i, r in enumerate(L) if r["kind"] in ("bill", "fact")]
    ask = b.ask
    b.ask = lambda s, t, c: (
        {
            "known": True,
            "answer": "Your share is {total}, due January 1.",
            "sum": "850 / 2",
            "lines": n,
        }
        if "sum" in c["properties"]
        else ask(s, t, c)
    )
    assert (
        solve.answer(m, "what's my share of the rent", [])["told"]
        == "Your share is $425.00, due January 1."
    )
    b.ask = lambda s, t, c: {"known": True, "answer": "You owe $900.", "sum": "", "lines": n}
    assert whole.answer(m, "x") is None


@pytest.mark.parametrize(
    "s,v",
    [
        ("850 / 2", 425),
        ("$1,000 + 45", None),
        ("45 + 850", 895),
        ("__import__('os')", None),
        ("850 ** 9", None),
        ("850 / 0", None),
        ("999", None),
    ],
)
def test_sums(s, v):
    from marley import whole

    assert whole.work_out(s, {"850", "45"}) == v


def test_a_monthly_bill_gets_its_day(m):
    on(
        m,
        request={
            "intent": "do",
            "reply": "",
            "question": "",
            "steps": [{"step": "add", "kind": "bill", "title": "Phone bill", "amount": 45}],
        },
    )
    p = m.propose(
        "so my phone thing is $45 on the 3rd every month and it's annoying, put that down please ok"
    )
    c = p["changes"][0]["fields"]
    assert c["due"] == "2027-01-03" and c["every"] == "month"


def test_one_thing_isnt_the_whole_calendar():
    from marley import papers

    assert (
        papers.agenda(
            type("M", (), {"clock": lambda s: NOW, "us": True})(), "whats left on the group project"
        )
        is None
    )


def test_cooking_for_someone_is_a_plan(town_):
    assert (
        town_.propose("plan dinner at home with Sam on saturday, chicken pasta", straight=True)[
            "status"
        ]
        == "done"
    )


@pytest.fixture
def town_(m):
    m.journal.set("town", TOWN)
    on(m, scheme=PARTY)
    return m


@pytest.mark.parametrize(
    "said,got",
    [
        ("sam is vegetarian", [("Sam", "Vegetarian")]),
        (
            "alex is allergic to nuts and priya loves ramen",
            [("Alex", "Allergic to nuts"), ("Priya", "Loves ramen")],
        ),
        ("this is vegetarian", []),
        ("dinner is vegetarian", []),
        ("maya can't eat pork", [("Maya", "Can't eat pork")]),
    ],
)
def test_names_in_lower_case(said, got):
    assert know.catch(said) == got


def test_already_paid(m):
    bill(m)
    p = m.propose("i already paid the rent")
    assert p["changes"][0]["fields"] == {"paid": True}


def test_paid_back(m):
    m.do("create", "desk:task", {"title": "Collect $20 from Maya"})
    p = m.propose("maya paid me back")
    assert p["changes"][0]["fields"] == {"done": True}


def test_a_busy_ai_says_so(m):
    from marley import ai

    b = on(m)

    def ask(*a):
        raise ai.Away("busy")

    b.ask = ask
    assert (
        "AI is busy" in m.propose("frobnicate the quux with a bibble when you get a chance")["said"]
    )


def test_what_was_added_later_goes_too(p):
    b = p.brain.engine
    b.k["adjust"] = {
        "reply": "Added hummus.",
        "facts": [],
        "steps": [{"step": "add", "kind": "item", "title": "Hummus, 1 tub"}],
    }
    p.revise("add something vegan")
    assert any("Hummus" in i["title"] for i in p.apps["desk"].list("item"))
    p.do("remove", p.ref, {})
    assert not p.apps["desk"].list("item")


def test_sessions_get_a_time(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Class", "start": "2026-12-29 17:00", "end": "2026-12-29 18:00"},
    )
    on(
        m,
        request={
            "intent": "do",
            "reply": "",
            "question": "",
            "steps": [{"step": "add", "kind": "event", "title": "Gym", "date": "2026-12-29"}],
        },
    )
    m.propose("3 gym sessions next week around my classes thx")
    c = m.proposals()[0]["changes"][0]["fields"]
    assert c["start"] == "2026-12-29 18:00" and not c.get("allday")


def test_a_debt_kept_as_a_note(m):
    m.do("create", "desk:note", {"title": "Maya owes me $20", "text": ""})
    p = m.propose("maya paid me back")
    assert p["changes"][0]["op"] == "remove" and "Settled" in p["said"]


def test_shopping_is_told_apart(p):
    from marley import whole

    p.do("create", "desk:item", {"title": "Dog food"})
    t = [r["text"] for r in whole.lines(p) if r["kind"] == "list"]
    assert "Picnic" in t[0] and "Dog food" not in t[0] and "Dog food" in t[1]


def test_a_reply_is_ready(sam):
    assert (
        sam.give("Message", "Sam: can we do saturday instead?")["back"]
        == "Saturday at 2pm works for me. See you then!"
        and sam.proposals()[0]["goal"] == "Picnic with Sam"
    )
    assert "No worries, Sam" in sam.give("Message", "Sam: have to cancel the picnic, sorry")["back"]


@pytest.mark.parametrize(
    "msg,day",
    [
        ("Sam: can we do it on saturday the 9th instead?", "2027-01-09"),
        ("Sam: could we do jan 6 instead", "2027-01-06"),
        ("Sam: how about the 5th", "2027-01-05"),
        ("Sam: can we do saturday at 3 instead", "2027-01-02"),
    ],
)
def test_the_day_they_really_said(sam, msg, day):
    assert ties.changed_by(sam, msg)["day"] == day


def _give(m, t):
    p = m.give("Mail", t)
    p["status"] == "waiting" and m.commit(p["id"], None, p["seal"])
    return p


def test_a_moved_event_isnt_added_twice(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Winter concert", "start": "2027-01-07 18:00", "end": "2027-01-07 19:30"},
    )
    p = _give(
        m,
        "Subject: Winter concert moved\n\nDear families, the winter concert is now on Friday, January 8 at 6pm because of the weather.",
    )
    assert [(e["start"], e["end"]) for e in m.apps["desk"].list("event")] == [
        ("2027-01-08 18:00", "2027-01-08 19:30")
    ], p["said"]


def test_one_week_of_something_weekly_moves(m):
    from marley import say
    from marley.world import Rehearsal

    m.do(
        "create",
        "desk:event",
        {
            "title": "Leo's soccer",
            "start": "2027-01-02 10:00",
            "end": "2027-01-02 11:00",
            "every": "week",
        },
    )
    w = Rehearsal(m.apps)
    w.change(
        "create",
        "desk:event",
        {"title": "Soccer practice", "start": "2027-01-02 11:00", "end": "2027-01-02 12:00"},
        "x",
    )
    assert "this time" in ties.same_event(m, w, "this Saturday's soccer moves to 11am")
    m.live.commit(w.changes, "r-1", "x")
    ev = say.expand(m.apps["desk"].list("event"), dt.date(2027, 1, 1), dt.date(2027, 1, 10))
    assert [e["start"] for e in ev] == ["2027-01-02 11:00", "2027-01-09 10:00"]


def test_two_different_things_stay_two(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Winter concert", "start": "2027-01-07 18:00", "end": "2027-01-07 19:30"},
    )
    _give(m, "Subject: Book fair\n\nThe book fair has moved to Friday, January 8 at 6pm.")
    assert len(m.apps["desk"].list("event")) == 2


def test_he_is_leo(m):
    assert (
        know.catch("leo has soccer every saturday at 10 and he's allergic to peanuts")
        == [("Leo", "Allergic to peanuts")]
        and know.without("leo has soccer every saturday at 10 and he's allergic to peanuts")
        == "leo has soccer every saturday at 10"
    )
    p = m.propose("leo has soccer every saturday at 10 and he's allergic to peanuts")
    assert (
        p["changes"][0]["fields"]["title"] == "Leo has soccer"
        or "peanut" not in p["changes"][0]["fields"]["title"]
    )


def test_only_who_they_asked_about(m):
    from marley import alert

    alert.put(m, watch=[{"id": "1", "say": "if the school writes"}])
    b = on(m)
    b.ask = lambda s, t, c: {
        "from": "friend",
        "rules": [1],
        "urgent": False,
        "say": "Dana can't come.",
    }
    assert alert.judge(m, "we have to cancel", "Dana <d@x>") == ("", "")
    b.ask = lambda s, t, c: {
        "from": "school",
        "rules": [1],
        "urgent": False,
        "say": "The concert moved.",
    }
    assert alert.judge(m, "the concert moved", "Maple <o@x>")[0]


SYL = "CS 357 Numerical Methods, Spring 2027\nQuizzes: Quiz 1 February 9, Quiz 2 March 9, Quiz 3 April 13.\nFinal exam: May 11, 2027, 8am to 11am.\nLate homework loses 20% per day."


def test_a_plan_knows_the_syllabus(m):
    from marley import ai, papers

    papers.keep(m, "Syllabus", SYL)
    assert ai.named_day(m, "make a study plan for quiz 1") == dt.date(2027, 2, 9) and ai.named_day(
        m, "study for quiz 3"
    ) == dt.date(2027, 4, 13)
    b = on(m, scheme=PARTY)
    m.propose("just make a study plan for quiz 1")
    assert "Quiz 1 February 9" in b.seen[-1][1] or any("Quiz 1 February 9" in t for _, t in b.seen)


def test_a_quiz_isnt_the_final(m):
    m.do(
        "create",
        "desk:event",
        {
            "title": "Numerical Methods final exam",
            "start": "2027-05-11 08:00",
            "end": "2027-05-11 11:00",
        },
    )
    on(
        m,
        request={
            "intent": "do",
            "reply": "",
            "question": "",
            "steps": [
                {
                    "step": "change",
                    "id": "e1",
                    "kind": "event",
                    "title": "Quiz 1",
                    "date": "2027-02-11",
                }
            ],
        },
    )
    p = m.propose("quiz 1 got pushed to feb 11")
    assert p["changes"][0]["op"] == "create" and p["changes"][0]["fields"]["title"] == "Quiz 1"


def test_letters_count_in_an_answer_from_everything(m):
    from marley import papers, whole

    papers.keep(m, "Dana", "Lunch on Saturday, I am making peanut butter sandwiches and soup.")
    assert any("peanut" in r["text"] for r in whole.lines(m, "can leo eat lunch at dana's"))


def test_a_question_by_email_gets_an_answer(m):
    from test_mailbox import Post

    from marley import mailbox

    m.mail = Post()
    mailbox.open_box(m)
    mailbox.put(m, to="pat@home.example")
    m.do(
        "create",
        "desk:event",
        {"title": "Dentist", "start": "2027-01-01 10:00", "end": "2027-01-01 11:00"},
    )
    m.mail.get("Pat <pat@home.example>", "", "what's on friday?")
    mailbox.check(m, 0)
    assert "Dentist" in m.mail.sent[-1]["text"]


@pytest.mark.parametrize(
    "said,kind,title,amount",
    [
        (
            "maya and i are splitting groceries, she paid 64.50",
            "bill",
            "Maya, for half the groceries",
            32.25,
        ),
        (
            "i'm splitting the gas with tom, i paid $40",
            "task",
            "Collect $20.00 from Tom for gas",
            None,
        ),
    ],
)
def test_splitting(m, said, kind, title, amount):
    c = m.propose(said)["changes"][0]
    assert (
        c["kind"] == kind
        and c["fields"]["title"] == title
        and (amount is None or c["fields"]["amount"] == amount)
    )


def test_a_budget_however_its_said(m):
    assert m.propose("set a budget of $600 a month")["said"] == "Your monthly budget is $600."


def test_a_slow_ai_never_adds_on_its_own(m):
    from marley import ai

    b = on(m)

    def ask(*a):
        raise ai.Away("slow")

    b.ask = ask
    p = m.give("Mail", "Class trip\n\nThe trip is on Thursday, January 14 at 9am.")
    assert (
        p["busy"]
        and p["status"] == "waiting"
        and "simple way" in p["said"]
        and not m.apps["desk"].list("event")
    )


def test_quiz_1_february_9(m):
    p = m.give("Mail", "Quiz 1 February 9 at 10am in room 4.")
    assert (
        p["changes"][0]["fields"]["start"][:10] == "2027-02-09"
        if p["changes"]
        else m.apps["desk"].list("event")[0]["start"][:10] == "2027-02-09"
    )


def test_bought_is_money(m):
    on(m)
    p = m.propose("i bought the textbook for $92")
    assert p["changes"][0]["kind"] == "spend" and p["changes"][0]["fields"]["amount"] == 92


def test_it_got_moved(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Quiz 1", "start": "2027-02-09 10:00", "end": "2027-02-09 11:00"},
    )
    p = m.propose("quiz 1 got pushed to feb 11")
    assert (
        p["changes"][0]["op"] == "update"
        and p["changes"][0]["fields"]["start"] == "2027-02-11 10:00"
    )


def test_a_letters_deadline_stays_put(m):
    _give(
        m,
        "Winter concert\n\nThe winter concert is on Thursday, January 7 at 6pm.\n\nPlease return the form by Monday, January 4.",
    )
    e = m.apps["desk"].list("event")[0]
    had = due(m)
    assert had == ["2027-01-04"]
    m.do("update", e["ref"], {"start": "2027-01-08 18:00", "end": "2027-01-08 19:00"})
    assert due(m) == had


def test_how_the_budget_is_going(m):
    from marley import solve

    m.propose("set a budget of $600 a month")
    m.do(
        "create",
        "desk:spend",
        {"title": "Book", "amount": 92, "currency": "$", "date": "2026-12-27"},
    )
    m.do(
        "create", "desk:bill", {"title": "Gym", "amount": 20, "currency": "$", "due": "2026-12-30"}
    )
    assert (
        solve.answer(m, "how am i doing on budget", [])["answers"][0]["said"]
        == "You’ve spent $92 of $600 this month, so $508 is left, with 4 days to go. Still to pay this month: Gym $20."
    )


def test_quiz_1_isnt_the_quiz_review(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Final quiz review", "start": "2027-02-07 10:00", "end": "2027-02-07 11:00"},
    )
    p = m.propose("quiz 1 got pushed to feb 11")
    assert not any(c["op"] == "update" for c in p["changes"])


def test_did_the_thing(m):
    m.do("create", "desk:task", {"title": "Call mom"})
    assert m.propose("did the call mom thing")["changes"][0]["fields"] == {"done": True}


def test_a_name_without_a_capital(sam):
    assert ties.changed_by(sam, "sam: hey running late, can we do 7?")["time"] == "19:00"


def test_who_is_gluten_free():
    assert know.catch("alex is bringing jordan who's gluten free") == [("Jordan", "Gluten free")]


def test_a_plans_parts_can_overlap(m):
    on(
        m,
        scheme={
            **PARTY,
            "events": [
                {
                    "title": "Party",
                    "date": "2026-12-31",
                    "time": "20:00",
                    "minutes": 300,
                    "notes": "",
                },
                {
                    "title": "Fireworks",
                    "date": "2026-12-31",
                    "time": "21:00",
                    "minutes": 30,
                    "notes": "",
                },
            ],
        },
    )
    m.propose("just plan my new year's eve")
    assert sorted(e["start"][11:] for e in m.apps["desk"].list("event")) == ["20:00", "21:00"]


def test_before_the_year_ends(m):
    from marley import papers

    m.do("create", "desk:task", {"title": "Lab report", "due": "2026-12-29"})
    m.do("create", "desk:task", {"title": "Later", "due": "2027-01-02"})
    assert [
        r["title"] for r in papers.ask(m, "what's left before the end of the year")["agenda"]
    ] == ["Lab report"]


def test_what_to_cook_is_one_dinner(m):
    on(m)
    p = m.propose("what should i cook")
    assert (
        p["status"] == "form"
        and next(f["value"] for f in p["form"]["fields"] if f["id"] == "days") == "1"
    )


def test_a_reminder_to_plan_isnt_a_plan(m):
    on(
        m,
        scheme=PARTY,
        request={
            "intent": "do",
            "reply": "",
            "question": "",
            "steps": [
                {
                    "step": "add",
                    "kind": "task",
                    "title": "Plan my week",
                    "repeat": "week",
                    "date": "2027-01-03",
                }
            ],
        },
    )
    m.propose("every sunday night remind me to plan my week")
    assert not m.apps["desk"].list("event")


def test_everything_about_the_car(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Drop car at shop", "start": "2026-12-28 09:00", "end": "2026-12-28 10:00"},
    )
    m.do("create", "desk:task", {"title": "Pick up car from shop"})
    m.do("create", "desk:task", {"title": "Buy a card"})
    p = m.propose("delete everything about the car")
    assert sorted(c["before"]["title"] for c in p["changes"]) == [
        "Drop car at shop",
        "Pick up car from shop",
    ]


def test_skipping_a_one_off(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Gym", "start": "2026-12-29 07:00", "end": "2026-12-29 08:00"},
    )
    p = m.propose("skip gym this week")
    assert p["changes"][0]["op"] == "remove"


def test_letters_are_found_by_meaning(m):
    from marley import papers, whole

    papers.keep(m, "Dana", "Lunch on Saturday: peanut butter sandwiches.")
    papers.keep(m, "Bank", "Your statement is ready to view online.")
    hit = next(r for r in m.mind.all("paper") if "peanut" in r["text"])

    class Cloud:
        def like(self, where, q, *a):
            assert where.endswith("paper")
            return [{"_id": hit["id"]}]

    m.mind.cloud, m.mind.online = Cloud(), True
    assert whole.letters(m, "zzz allergies qqq")[0]["title"] == "Dana"
    m.mind.online = False
    assert not whole.letters(m, "zzz qqq")
    m.mind.cloud = None


def test_cooking_for_who_is_coming(m):
    m.do(
        "create",
        "desk:event",
        {
            "title": "Dinner with Alex and Jordan (gluten free)",
            "start": "2026-12-28 19:00",
            "end": "2026-12-28 21:00",
        },
    )
    know.add(m, "Jordan", "Gluten free")
    know.add(m, "Alex", "Allergic to nuts")
    on(
        m,
        meals={
            "cost": 20,
            "meals": [
                {
                    "date": "2026-12-28",
                    "dish": "Roast chicken with potatoes",
                    "minutes": 60,
                    "steps": ["Roast it."],
                    "buy": [{"name": "Chicken", "amount": "1"}],
                }
            ],
        },
    )
    p = m.propose("what should i cook")
    v = {f["id"]: f["value"] for f in p["form"]["fields"]}
    assert (
        v["people"] == "3"
        and "luten" in v["avoid"]
        and "nuts" in v["avoid"]
        and p["form"]["from"] == 1
    )
    from marley import meals

    meals.answered(m, p["goal"], {**v, "meal": "dinner", "from": p["form"]["from"]}, False)
    e = m.apps["desk"].list("event")
    assert len(e) == 1 and e[0]["notes"].startswith("Roast chicken")


def test_the_same_to_do_twice(m):
    from marley.world import Rehearsal

    m.do("create", "desk:task", {"title": "Pick up my prescription", "due": "2026-12-28"})
    w = Rehearsal(m.apps)
    w.change("create", "desk:task", {"title": "Pick up prescription", "due": "2027-01-02"}, "x")
    ties.same_task(m, w)
    assert not w.changes


def test_a_price_that_starts_later(m):
    m.do(
        "create",
        "desk:bill",
        {"title": "Rent", "amount": 850, "currency": "$", "due": "2027-01-01", "every": "month"},
    )
    p = m.propose("my landlord emailed: rent goes up to 900 starting february")
    m.commit(p["id"], None, p["seal"])
    assert "February 1" in p["said"]
    ties.new_prices(m)
    assert m.apps["desk"].list("bill")[0]["amount"] == 850
    m.do("update", m.apps["desk"].list("bill")[0]["ref"], {"paid": True})
    ties.new_prices(m)
    b = m.apps["desk"].list("bill")[0]
    assert b["due"] == "2027-02-01" and b["amount"] == 900 and not m.apps["desk"].list("note")


def test_grandma_isnt_coming(m):
    m.do(
        "create",
        "desk:event",
        {
            "title": "Grandma's visit",
            "start": "2027-01-01 00:00",
            "end": "2027-01-03 23:59",
            "allday": True,
        },
    )
    on(
        m,
        scheme={
            **PARTY,
            "events": [
                {
                    "title": "Jazz afternoon",
                    "date": "2027-01-02",
                    "time": "14:00",
                    "minutes": 120,
                    "notes": "",
                }
            ],
            "items": [{"title": "Scones, 6", "for": ""}],
        },
    )
    m.propose("just plan something fun for grandma saturday")
    p = m.propose("grandma got a cold, she's not coming anymore")
    assert {c["before"]["title"] for c in p["changes"]} == {
        "Grandma's visit",
        "Jazz afternoon",
        "Scones, 6",
    } and p["status"] == "waiting"


def test_the_right_gym_is_skipped(m):
    for d in ("2026-12-28", "2026-12-30", "2027-01-01"):
        m.do(
            "create",
            "desk:event",
            {"title": "Gym", "start": f"{d} 07:00", "end": f"{d} 08:00", "every": "week"},
        )
    on(m)
    p = m.propose("no gym on friday this week")
    c = p["changes"][0]
    assert (
        c["op"] == "update"
        and c["fields"]["skip"] == ["2027-01-01"]
        and c["before"]["start"][:10] == "2027-01-01"
    )


def test_a_cake_is_a_to_do(m):
    p = m.propose("order a cake for priya's birthday jan 20")
    assert p["changes"][0]["kind"] != "person"


def test_being_broke_rewrites_nothing(m):
    m.do("create", "desk:item", {"title": "Butter, 1 pound"})
    on(
        m,
        request={
            "intent": "do",
            "reply": "",
            "question": "",
            "steps": [
                {
                    "step": "change",
                    "id": "i1",
                    "kind": "item",
                    "title": "Look for store brand butter",
                }
            ],
        },
    )
    m.propose("im broke this week keep it cheap")
    assert m.apps["desk"].list("item")[0]["title"] == "Butter, 1 pound"


def _busy(m):
    from marley import ai

    b = on(m)

    def ask(*a):
        raise ai.Away("busy")

    b.ask = ask
    return m


def test_gym_three_days_without_ai(m):
    p = m.propose("gym mon wed fri at 7am")
    assert [c["fields"]["title"] for c in p["changes"]] == ["Gym"] * 3


def test_make_gym_8am(m):
    for d in ("2026-12-28", "2026-12-30"):
        m.do(
            "create",
            "desk:event",
            {"title": "Gym", "start": f"{d} 07:00", "end": f"{d} 08:00", "every": "week"},
        )
    p = m.propose("actually make gym 8am")
    assert [c["fields"]["start"][11:] for c in p["changes"]] == ["08:00", "08:00"]


def test_a_busy_ai_doesnt_leave_junk(m):
    p = _busy(m).propose("actually the plumber thing moved so friday instead at 3pm")
    assert not p["changes"] and "busy" in p["said"]


def test_a_busy_ai_still_does_the_simple_things(m):
    assert _busy(m).propose("dentist friday at 3pm")["changes"][0]["fields"]["title"] == "Dentist"


def test_move_it_to_sunday_needs_no_ai(m):
    p = m.propose("jazz tea saturday at 3pm")
    m.commit(p["id"], None, p["seal"]) if p["status"] == "waiting" else p
    e = m.apps["desk"].list("event")[-1]
    day = dt.date.fromisoformat(e["start"][:10])
    m.journal.set(
        "plan",
        {
            "id": p["id"],
            "runs": [p["id"]],
            "goal": "jazz",
            "said": "",
            "at": __import__("time").time(),
        },
    )
    r = _busy(m).revise("move it to sunday")
    x = m.apps["desk"].read(e["ref"])
    assert (
        x["start"][:10] == (day + dt.timedelta(1)).isoformat()
        and x["start"][11:] == e["start"][11:]
        and r["changed"] == 1
    )
    m.revise("make it 5pm")
    assert m.apps["desk"].read(e["ref"])["start"][11:] == "17:00"


def test_a_follow_up_question_keeps_the_first(m):
    from marley import solve, whole

    on(m)
    seen = []
    was = whole.answer
    whole.answer = lambda m, q: seen.append(q) or {"question": q, "told": "x", "answers": []}
    try:
        solve.answer(m, "whats my rent in february", [])
        r = solve.answer(m, "and with alex paying half?", [])
    finally:
        whole.answer = was
    assert (
        seen[-1] == "whats my rent in february and with alex paying half?"
        and r["question"] == "and with alex paying half?"
    )


def test_rent_said_the_way_people_say_it(m):
    _busy(m)

    def say_(q):
        p = m.propose(q)
        p["status"] == "waiting" and m.commit(p["id"], None, p["seal"])
        return p

    say_("my rent is 850 due on the 1st")
    b = m.apps["desk"].list("bill")
    assert [(x["title"], x["amount"], x["due"], x["every"]) for x in b] == [
        ("Rent", 850, "2027-01-01", "month")
    ]
    assert (
        "already" in say_("rent is 850 due on the 1st every month")["said"]
        and len(m.apps["desk"].list("bill")) == 1
    )
    assert "$900.00 from" in say_("rent goes up to 900 starting february")["said"].replace(
        "£", "$"
    ).replace("Rent will be 900", "Rent will be $900")
    assert (
        "900.00 now" in say_("my rent is 900 due on the 1st")["said"]
        and len(m.apps["desk"].list("bill")) == 1
    )


def test_a_follow_up_says_when_the_ai_is_busy(m):
    from marley import solve

    _busy(m)
    m.do(
        "create",
        "desk:bill",
        {"title": "Rent", "amount": 850, "due": "2027-01-01", "every": "month"},
    )
    assert "busy" in solve.answer(m, "what should i do first today", [])["told"]
    solve.answer(m, "whats my rent in february", [])
    assert "busy" in solve.answer(m, "and with alex paying half?", [])["told"]
    m.do(
        "create",
        "desk:event",
        {"title": "Flight", "start": "2027-01-08 18:00", "end": "2027-01-08 21:00"},
    )
    assert "busy" in solve.answer(m, "what about january?", [])["told"]
