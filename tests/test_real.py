import datetime as dt

import pytest

from marley import ai, reader, say
from marley.core import Marley

NOW = dt.datetime(2026, 12, 27, 12, 0)


class E:
    name = "Test"

    def __init__(self, *entries, **k):
        self.got = {"about": "A letter", "gist": "", "warning": "", "entries": list(entries), **k}

    def ask(self, system, text, schema):
        return self.got


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    m.journal.set("zone", "America/Chicago")
    m.journal.set("name", "Pranav")
    return m


def e(kind, title, date="", quote="", **k):
    return {"kind": kind, "title": title, "date": date, "time": "", "quote": quote, **k}


def read(m, text, *entries, **k):
    m.brain.engine = E(*entries, **k)
    return m.give("Pasted", text)


def events(m):
    return [(x["title"], x["start"], x["end"][11:]) for x in m.apps["desk"].list("event")]


def test_a_deadline_that_has_gone_is_said_not_hidden(m):
    t = "You have been offered a fellowship.\n\nPlease respond to this offer by April 16, 2026."
    for p in (
        read(
            m,
            t,
            e(
                "task",
                "Respond to fellowship offer",
                "2026-04-16",
                "Please respond to this offer by April 16, 2026",
            ),
        ),
        None,
    ):
        if p is None:
            m.brain.engine = None
            p = m.give("Pasted", t + " ")
        assert (
            p["said"] == "The date in this has passed."
            and p["gone"][0]["fields"]["due"] == "2026-04-16"
            and not p["changes"]
        )
    f = p["gone"][0]["fields"]
    m.do("create", "desk:task", f)
    assert m.apps["desk"].list("task")[0]["due"] == "2026-04-16"


def test_a_time_somewhere_else(m):
    q = "Would Tue 1/12 at 2:30pm PT work"
    read(
        m,
        f"We'd love to set up a 45 min technical screen with Priya.\n\n{q}?",
        e("event", "Technical screen", "2027-01-12", q, time="14:30", minutes=45),
    )
    assert events(m) == [("Technical screen", "2027-01-12 16:30", "17:15")]
    m.brain.engine = None
    m.give(
        "Pasted",
        "Research call\n\nThe research call is on Tuesday, January 19 at 11am ET.\n\nThanks",
    )
    assert "2027-01-19 10:00" in [x[1] for x in events(m)]
    assert [
        say.zone_of(*x)
        for x in (
            ("Meet at 2pm. PT session at 4pm", "14:00"),
            ("7pm in the central hall", "19:00"),
            ("10am ET / 7am PT", "07:00"),
            ("2-3pm ET", "14:00"),
            ("1:00 p.m. EST", "13:00"),
        )
    ] == ["", "", "America/Los_Angeles", "America/New_York", "America/New_York"]


def test_past_midnight(m):
    q = "Doors 9pm, ends 1am on Friday, January 8"
    read(m, q, e("event", "Show", "2027-01-08", q, time="21:00", end_time="01:00"))
    assert m.apps["desk"].list("event")[0]["end"] == "2027-01-09 01:00"


def test_a_scam_adds_nothing(m):
    t = "USPS: Your package is on hold. Update within 12 hours: http://usps-redeliver.top/x A $1.99 fee applies."
    p = read(
        m,
        t,
        e("task", "Update address", "2026-12-27", "Update within 12 hours"),
        warning="The link isn't the postal service's own.",
    )
    assert (
        p["status"] == "empty"
        and "scam" in p["said"]
        and "Don’t open the link" in p["letter"]["gist"]
    )
    m.brain.engine = None
    p = m.give("Pasted", t + "\n\nPlease update your address by January 5.")
    assert "scam" in p["said"] and not p["changes"] and not m.apps["desk"].list("task")
    assert not reader.fishy(
        "Your Chase payment of $245 is due January 19. Sign in at https://chase.com within 24 hours"
    ) and not reader.fishy(
        "Notice CP14. Amount due January 25. Pay at www.irs.gov/payments. Final notice"
    )


def test_an_invitation_in_words(m):
    t = "Saturday, the twenty-second of May\ntwo thousand twenty-seven\nat half past four in the afternoon\nThe Morton Arboretum"
    p = read(
        m,
        t,
        e("event", "Wedding", "2027-05-22", "Saturday, the twenty-second of May", time="16:30"),
        gist="The wedding is on May 22, 2027.",
    )
    assert events(m) == [("Wedding", "2027-05-22 16:30", "17:30")] and p["letter"]["gist"]
    assert (
        ai.unspell(
            "the first of June, two thousand and twenty-seven at quarter to eight in the evening"
        )
        == "the 1 of June, 2027 at 7:45pm in the evening"
    )


def test_two_days_a_week(m):
    q = "We meet every Tuesday and Thursday 7-9pm starting January 19"
    p = read(
        m,
        q,
        *(
            e("event", "Climbing", d, q, time="19:00", end_time="21:00", repeat="week")
            for d in ("2027-01-19", "2027-01-21")
        ),
    )
    assert p["status"] == "done" and len(events(m)) == 2


def test_something_that_moved_is_not_added_twice(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Potluck", "start": "2027-01-08 18:00", "end": "2027-01-08 20:00"},
    )
    q = "The potluck got moved from the 8th to the 15th"
    p = read(m, q, e("event", "Potluck at Lena's", "2027-01-15", q, was="2027-01-08"))
    assert [c["op"] for c in p["changes"]] == ["update"] and p["status"] == "waiting"
    m.commit(p["id"])
    assert events(m) == [("Potluck", "2027-01-15 18:00", "20:00")]


def test_a_free_trial(m):
    t = "Your 14-day free trial starts today. You won't be charged until January 10, 2027. After that it's $12.99/month."
    q = "You won't be charged until January 10, 2027"
    p = read(m, t, e("task", "Cancel Notably Pro trial", "2027-01-09", q))
    assert p["status"] == "done" and m.apps["desk"].list("task")[0]["due"] == "2027-01-09"
    m2 = m
    [m2.do("remove", x["ref"], {}) for x in m2.apps["desk"].list("task")]
    read(m2, t + " ", e("bill", "Notably Pro subscription", "2027-01-10", q, amount=12.99))
    assert [x["due"] for x in m2.apps["desk"].list("task")] == ["2027-01-09"]


def test_small_things(m):
    p = read(
        m,
        "Call us to book your check up.\n\nPranav's shift is on Tuesday, January 5 from 4pm to 9pm.",
        e("task", "Book check up", "2026-12-27", "Call us to book your check up"),
        e(
            "event",
            "Pranav's shift",
            "2027-01-05",
            "shift is on Tuesday, January 5 from 4pm to 9pm",
            time="16:00",
            end_time="21:00",
        ),
    )
    assert m.apps["desk"].list("task")[0]["due"] == "" and events(m)[0][0] == "Shift"
    p = read(
        m, "The Union has reduced hours through January 17.", gist="The Union has reduced hours."
    )
    assert p["said"].startswith("There’s nothing to add") and m.journal.names("papers/")
    assert reader.subject_of("All,\n\nNo class on Monday.\n\nThanks", NOW.date(), True) != "All,"


@pytest.mark.parametrize(
    "text,amount,due",
    [
        (
            "Northside Gym\n\nYour membership is $38.00 a month. Your next payment is due January 15, 2027.\n\nThank you,\nThe team",
            38,
            "2027-01-15",
        ),
        ("Hi,\n\nYour plan is $12.99/month. Next charge: Jan 9.\n\nStreamly", 12.99, "2027-01-09"),
        ("Your plan renews on January 9 for $12.99 per month.", 12.99, "2027-01-09"),
    ],
)
def test_a_price_and_its_date_in_two_sentences(tmp_path, text, amount, due):
    m = Marley(tmp_path / "p", connected={})
    m.clock = lambda: dt.datetime(2026, 12, 27, 12)
    m.journal.set("lang", "en-US")
    m.give("Gym membership", text)
    b = m.apps["desk"].list("bill")
    assert [(x["amount"], x["due"], x["every"]) for x in b] == [(amount, due, "month")], b


def test_the_price_of_something_else_is_left_alone(tmp_path):
    m = Marley(tmp_path / "p", connected={})
    m.clock = lambda: dt.datetime(2026, 12, 27, 12)
    m.journal.set("lang", "en-US")
    m.give(
        "Shop", "Socks are $5.00. Hats are $9.00. Your next payment is due January 15.\n\nThanks"
    )
    assert not m.apps["desk"].list("bill")


def test_a_booking_with_no_year_is_the_next_one(m):
    t = "Your home in Nashville\nCheck-in: Fri, Mar 12, 4:00 PM\nCheckout: Mon, Mar 15, 11:00 AM\n\nFree cancellation until Mar 5."
    p = read(
        m,
        t,
        e(
            "event",
            "Nashville stay",
            "2021-03-12",
            "Check-in: Fri, Mar 12, 4:00 PM",
            time="16:00",
            end_date="2021-03-15",
            end_time="11:00",
        ),
        e(
            "task",
            "Last day to cancel Nashville free",
            "2021-03-05",
            "Free cancellation until Mar 5.",
        ),
    )
    assert (
        not p.get("gone")
        and m.apps["desk"].list("event")[0]["start"] == "2027-03-12 16:00"
        and m.apps["desk"].list("event")[0]["end"] == "2027-03-15 11:00"
        and m.apps["desk"].list("task")[0]["due"] == "2027-03-05"
    )


def test_which_year(m):
    d, now = dt.date, NOW.date()
    assert ai.meant(d(2026, 3, 12), now, "", "Fri, Mar 12\n© 2026 Airbnb") == d(2027, 3, 12)
    assert (
        ai.meant(d(2026, 4, 16), now, "", "respond by April 16, 2026") == d(2026, 4, 16)
        and ai.meant(d(2026, 12, 20), now, "", "We met on December 20") == d(2026, 12, 20)
        and ai.meant(d(2024, 2, 29), now, "", "Feb 29") == d(2024, 2, 29)
    )


def test_times_as_people_write_them(m):
    p = read(
        m,
        "Shifts: Wed 4:30-close (10pm), Sat 11-3.\nLa reunión será a las 6:30 de la tarde el jueves 14 de enero.",
        e(
            "event",
            "Work shift",
            "2026-12-30",
            "Wed 4:30-close (10pm)",
            time="16:30",
            end_time="22:00",
        ),
        e("event", "Shift", "2027-01-02", "Sat 11-3", time="11:00", end_time="15:00"),
        e("event", "Reunión", "2027-01-14", "6:30 de la tarde el jueves 14 de enero", time="18:30"),
        gist="The parents’ meeting is at 6:30 PM on January 14.",
    )
    assert (
        ("Work shift", "2026-12-30 16:30", "22:00") in events(m)
        and ("Reunión", "2027-01-14 18:30", "19:30") in events(m)
        and not any(c.get("unsure") for c in p["changes"])
        and "6:30 PM" in p["letter"]["gist"]
    )


def test_days_with_a_name(m):
    p = read(
        m,
        "ok so new year's eve at mine, 8pm?\nbring chips\nvenmo me $15 for pizza by weds",
        e(
            "event",
            "New Year's Eve at Lena's",
            "2026-12-31",
            "ok so new year's eve at mine, 8pm?",
            time="20:00",
        ),
        e("buy", "Chips", "2026-12-31", "bring chips"),
        e("task", "Venmo Lena $15", "2026-12-30", "venmo me $15 for pizza by weds"),
    )
    assert (
        p["status"] == "done"
        and len(events(m)) == 1
        and not any(c.get("unsure") for c in p["changes"])
    )


def test_the_last_day_to_cancel_is_not_an_order_to_cancel(m):
    read(
        m,
        "Free cancellation until Mar 5.",
        e("task", "Cancel Nashville home", "2027-03-05", "Free cancellation until Mar 5."),
    )
    assert m.apps["desk"].list("task")[0]["title"] == "Last day to cancel Nashville home for free"


def test_no_nuts_stays_with_the_lunch(m):
    read(
        m,
        "Every kid needs lunch (NO NUTS) and sunscreen.",
        e("buy", "Lunch", quote="lunch (NO NUTS)", note="No nuts"),
        e("buy", "Sunscreen", quote="sunscreen", note="For the pool"),
    )
    assert sorted(i["title"] for i in m.apps["desk"].list("item")) == [
        "Lunch (no nuts)",
        "Sunscreen",
    ]


def test_a_payment_with_an_amount_is_a_bill(m):
    read(
        m,
        "rent split this month is 425 each. venmo me by the 1st pls",
        e("task", "Pay rent share", "2027-01-01", "venmo me by the 1st pls", amount=425),
    )
    b = m.apps["desk"].list("bill")
    assert [(x["title"], x["amount"], x["due"]) for x in b] == [("Rent share", 425, "2027-01-01")]


def test_homework_that_moved_is_the_same_homework(m):
    m.do("create", "desk:task", {"title": "Homework 1", "due": "2027-01-20"})
    m.do("create", "desk:task", {"title": "Homework 2", "due": "2027-01-20"})
    p = read(
        m,
        "Homework 1 is now due Friday Jan 22 at 11:59pm instead of Wednesday.",
        e(
            "task",
            "Submit Homework 1",
            "2027-01-22",
            "Homework 1 is now due Friday Jan 22 at 11:59pm instead of Wednesday.",
            time="23:59",
            was="2027-01-20",
        ),
    )
    m.commit(p["id"]) if p["status"] in ("waiting", "partly") else None
    assert sorted((t["title"], t["due"]) for t in m.apps["desk"].list("task")) == [
        ("Homework 1", "2027-01-22"),
        ("Homework 2", "2027-01-20"),
    ]


def test_a_reading_that_skips_the_dates_is_done_again(m):
    class Twice(E):
        n = 0

        def ask(self, *a):
            self.n += 1
            return {
                "about": "Camp",
                "gist": "",
                "warning": "",
                "entries": [e("buy", "Lunch", quote="lunch (NO NUTS)", note="NO NUTS")]
                + (
                    [e("task", "Turn in waivers", "2026-12-28", "Waivers MUST be in by Monday.")]
                    if self.n > 1
                    else []
                ),
            }

    t = "Drop off is 8:15am. Bring lunch (NO NUTS). Waivers MUST be in by Monday."
    m.brain.engine = x = Twice()
    m.give("Camp", t)
    assert (
        x.n == 2
        and m.apps["desk"].list("task")[0]["due"] == "2026-12-28"
        and m.apps["desk"].list("item")[0]["title"] == "Lunch (no nuts)"
    )
    m.brain.engine = x = Twice()
    m.give("List", "Please bring lunch (NO NUTS).")
    assert x.n == 1


def test_a_prize_survey_is_an_advert(m):
    assert read(
        m,
        "Take our 2 minute survey and be entered to win a $50 gift card. Offer ends 1/15/27. Unsubscribe here.",
        e("task", "Complete feedback survey", "2027-01-15", "Take our 2 minute survey"),
    )["status"] == "empty" and not m.apps["desk"].list("task")


def test_a_sign_in_code_is_not_a_scam(m):
    assert not read(
        m,
        "Your verification code is 482913. It expires in 10 minutes. Never give it to anyone. If you didn't request this, ignore this email.",
        warning="It asks you to use a code.",
    ).get("scam")
    assert read(
        m,
        "Hi it's your bank. Your code is 482913, reply with it so we can stop the payment.",
        warning="It asks for a code.",
    ).get("scam")


def test_how_to_cancel_is_not_a_plan_to_cancel(m):
    read(
        m,
        "To cancel, send a letter at least 7 days before January 17, 2027.",
        e(
            "task",
            "Cancel membership",
            "2027-01-10",
            "To cancel, send a letter at least 7 days before January 17, 2027.",
        ),
    )
    assert [t["title"] for t in m.apps["desk"].list("task")] in (
        ["Last day to cancel membership"],
        [],
    ) and "Cancel membership" not in str(m.apps["desk"].list("task"))


@pytest.mark.parametrize(
    "line, want",
    [
        (
            "Children should bring a packed lunch. Nobody may bring peanut butter, because of an allergy in the class.",
            ["Packed lunch"],
        ),
        ("Children must not bring a ball.", []),
        ("Please bring a towel but not goggles.", ["Towel"]),
        ("Bring a coat, never bring sweets.", ["Coat"]),
        ("You don't need a bag.", []),
        ("Please bring a hat, a coat and some water.", ["Hat", "Coat", "Water"]),
    ],
)
def test_what_to_leave_at_home_is_not_shopping(tmp_path, line, want):
    from marley.core import Marley

    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: dt.datetime(2026, 12, 28, 9)
    assert [
        c["fields"]["title"]
        for c in m.give(
            "Letter", f"Maple School\n\nOur trip is on Thursday, January 21 at 9am.\n{line}"
        )["changes"]
        if c["kind"] == "item"
    ] == want


def test_the_ai_cant_add_what_to_leave_at_home(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: dt.datetime(2026, 12, 28, 9)
    m.journal.set("ai", True)
    m.brain.engine = type(
        "E",
        (),
        {
            "name": "Test",
            "ask": lambda self, *a: (
                {
                    "about": "Trip",
                    "entries": [
                        {
                            "kind": "item",
                            "title": "Ball",
                            "quote": "Children must not bring a ball",
                        },
                        {"kind": "item", "title": "Hat", "quote": "Please bring a hat"},
                    ],
                }
            ),
        },
    )()
    assert [
        c["fields"]["title"]
        for c in m.give(
            "Letter", "Maple School\n\nPlease bring a hat. Children must not bring a ball."
        )["changes"]
    ] == ["Hat"]
