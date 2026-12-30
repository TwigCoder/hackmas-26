import datetime as dt
import json
import stat

import pytest

from marley import alert, mailbox, wake
from marley.apps.gateway import Unreachable
from marley.core import Marley
from tests.test_mailbox import LETTER, Post
from tests.test_solve import Brain


class Clock:
    def __init__(self):
        self.at = dt.datetime(2026, 12, 29, 9, 0)

    def __call__(self, at=None):
        return self.at if at is None else dt.datetime.fromtimestamp(at)


@pytest.fixture
def m(tmp_path, monkeypatch):
    import time

    real, off = (
        time.time,
        dt.datetime(2026, 12, 29, 9, tzinfo=dt.timezone.utc).timestamp() + 5 * 3600 - time.time(),
    )
    monkeypatch.setattr(time, "time", lambda: real() + off)
    m = Marley(tmp_path / "s", connected={})
    m.clock = Clock()
    m.mail = Post()
    m.wakes = True
    m.journal.set("lang", "en-US")
    m.journal.set("name", "Pat")
    m.journal.set("zone", "America/New_York")
    mailbox.open_box(m)
    mailbox.put(m, to="pat@home.example")
    return m


def go(m, h, mi=0, d=29):
    m.clock.at = dt.datetime(2026, 12, d, h, mi)
    mailbox.check(m, 0)
    return alert.tick(m)


def subjects(m):
    return [x["subject"] for x in m.mail.sent]


def test_a_reminder_is_sent_at_its_minute_and_once(m):
    m.do("create", "desk:task", {"title": "Call mom", "due": "2026-12-29", "time": "17:00"})
    assert alert.soonest(m) == dt.datetime(2026, 12, 29, 17, 0)
    assert (
        go(m, 16, 59) == 0
        and go(m, 17) == 1
        and go(m, 17, 5) == 0
        and subjects(m) == ["Call mom"]
        and m.mail.sent[0]["to"] == ["pat@home.example"]
        and alert.soonest(m) is None
    )


def test_done_and_later_by_reply(m):
    m.do("create", "desk:task", {"title": "Call mom", "due": "2026-12-29", "time": "17:00"})
    go(m, 17)

    def t():
        return m.apps["desk"].list("task")[0]

    m.mail.get("Pat <pat@home.example>", "Re: Call mom", "Later", extracted_text="Later")
    go(m, 17, 10)
    assert t()["due"] == "2026-12-30" and not t()["done"]
    go(m, 17, 0, 30)
    assert len(m.mail.sent) == 2
    m.mail.get("Pat <pat@home.example>", "Re: Call mom", "Done!", extracted_text="Done!")
    go(m, 17, 10, 30)
    assert t()["done"] and len(m.apps["desk"].list("task")) == 1


def test_an_hour_before_or_as_you_like(m):
    m.do(
        "create",
        "desk:event",
        {
            "title": "Dentist",
            "start": "2026-12-29 15:00",
            "end": "2026-12-29 16:00",
            "place": "Main St",
        },
    )
    assert alert.soonest(m).hour == 14
    assert "30 minutes" in m.propose("message me 30 minutes before things on my calendar")[
        "said"
    ] and alert.soonest(m) == dt.datetime(2026, 12, 29, 14, 30)
    assert (
        go(m, 14, 30) == 1
        and "Main St" in m.mail.sent[0]["text"]
        and subjects(m) == ["3pm: Dentist"]
    )
    alert.put(m, lead=0)
    assert alert.upcoming(m) == []


def test_too_late_is_not_sent(m):
    m.do("create", "desk:task", {"title": "x", "due": "2026-12-29", "time": "10:00"})
    assert go(m, 12) == 0


def test_an_urgent_email_reaches_you_and_an_ordinary_one_does_not(m):
    m.mail.get(
        "Kim <kim@rent.example>",
        "Rent",
        "Please pay the rent of $850.00 by December 30 or a late fee applies. This is urgent.",
    )
    go(m, 10)
    assert (
        len(m.mail.sent) == 1
        and m.mail.sent[0]["subject"] == "Kim: Rent"
        and "urgent" in m.mail.sent[0]["text"]
    )
    m.mail.get("Maple School <o@maple.example>", "Class trip", LETTER)
    go(m, 11)
    assert len(m.mail.sent) == 1
    alert.put(m, urgent=False)
    m.mail.get("Kim <kim@rent.example>", "Again", "URGENT: call me now about December 30.")
    go(m, 12)
    assert len(m.mail.sent) == 1


@pytest.mark.parametrize(
    "said,rule",
    [
        ("message me if my landlord writes", "if my landlord writes"),
        ("Email me whenever a bill over $100 comes in.", "whenever a bill over $100 comes in"),
        ("let me know when my professor emails", "when my professor emails"),
        (
            "tell me right away if anything urgent comes from school",
            "if anything urgent comes from school",
        ),
        ("notify me about jury duty", "about jury duty"),
    ],
)
def test_asking_to_be_told(m, said, rule):
    p = m.propose(said)
    assert (
        alert.get(m)["watch"][0]["say"] == rule
        and p["said"].startswith("I’ll email you")
        and " my " not in p["said"]
        and not m.apps["desk"].list("task")
    )


@pytest.mark.parametrize(
    "said",
    [
        "tell me when the dentist is",
        "let me know my bills",
        "remind me to message Sam",
        "message sam that i'm late",
        "email the school about the trip",
    ],
)
def test_things_that_are_not_that(m, said):
    assert alert.wants(m, said) is None


def test_message_me_at_five_is_a_reminder(m):
    p = m.propose("message me at 5pm to call mom")
    assert (
        p["changes"][0]["fields"]["title"] == "Call mom"
        and p["changes"][0]["fields"]["time"] == "17:00"
    )


def test_a_rule_without_ai(m):
    m.propose("message me if my landlord writes")
    m.propose("message me about bills over $100")
    m.mail.get(
        "Landlord Kim <kim@rent.example>", "Boiler", "The boiler will be serviced on January 14."
    )
    go(m, 10)
    assert "You asked me to tell you if your landlord writes." in m.mail.sent[0]["text"]
    m.mail.get(
        "Power <a@power.example>", "Your bill", "Your bill of $240.00 is due by January 20, 2027."
    )
    go(m, 11)
    assert "over $100" in m.mail.sent[1]["text"]
    m.mail.get(
        "Water <a@water.example>", "Your bill", "Your bill of $40.00 is due by January 20, 2027."
    )
    go(m, 12)
    assert len(m.mail.sent) == 2


def test_with_ai_the_words_are_checked(m):
    m.propose("message me if my advisor writes")
    m.journal.set("ai", True)
    b = m.brain.engine = Brain()
    b.ask = lambda sy, t, sc: (
        {"rules": [1, 9], "urgent": False, "say": "Dr. Lin wants to meet on Friday at 3."}
        if "rules" in sc["properties"]
        else {"about": "Meeting", "gist": "", "warning": "", "entries": []}
    )
    m.mail.get("Wei Lin <lin@uni.example>", "Meeting", "Can you do Friday at 3?")
    go(m, 10)
    assert (
        "Dr. Lin wants to meet on Friday at 3." in m.mail.sent[0]["text"]
        and "your advisor" in m.mail.sent[0]["text"]
    )
    b.ask = lambda sy, t, sc: (
        {"rules": [1], "urgent": False, "say": "You owe $900."}
        if "rules" in sc["properties"]
        else {"about": "Hi", "gist": "", "warning": "", "entries": []}
    )
    m.mail.get("Wei Lin <lin@uni.example>", "Hello", "See you soon.")
    go(m, 11)
    assert "$900" not in m.mail.sent[1]["text"] and "See you soon" in m.mail.sent[1]["text"]


def test_at_night_it_waits_unless_urgent(m):
    m.propose("message me if my landlord writes")
    m.mail.get(
        "Landlord <kim@rent.example>", "Boiler", "The boiler will be serviced on January 14."
    )
    go(m, 23)
    assert not m.mail.sent and alert.soonest(m) == dt.datetime(2026, 12, 30, 7, 0)
    m.mail.get("Kim <k@rent.example>", "Leak", "Urgent: water is coming through the ceiling.")
    go(m, 23, 30)
    assert len(m.mail.sent) == 1
    assert go(m, 7, 0, 30) == 1 and len(m.mail.sent) == 2


def test_scams_and_your_own_mail_never_alert(m):
    m.mail.get(
        "USPS <i@usps-redeliver.top>",
        "Urgent",
        "Your package is on hold. Pay within 24 hours: https://usps-redeliver.top/pay",
    )
    m.mail.get(
        "Pat <pat@home.example>",
        "Fwd: x",
        "---------- Forwarded message ---------\nFrom: A <a@b.example>\nSubject: Urgent\n\nUrgent: reply by today, December 29.",
    )
    go(m, 10)
    assert not m.mail.sent


def test_never_a_flood_and_never_lost(m):
    for n in range(20):
        m.mail.get("Kim <k@rent.example>", f"n{n}", f"Urgent: number {n}, call me now.")
    for n in range(4):
        go(m, 10, n)
    assert len(m.mail.sent) == alert.MOST


def test_a_failed_send_is_tried_again(m):
    m.do("create", "desk:task", {"title": "Call mom", "due": "2026-12-29", "time": "17:00"})
    post = m.mail

    def down(method, path, body=None, **k):
        if "send" in path:
            raise Unreachable("no", 500)
        return post(method, path, body, **k)

    m.mail = down
    assert go(m, 17) == 0
    m.mail = post
    assert go(m, 17, 15) == 1


def test_the_morning_email_is_written_when_it_goes(m):
    m.do(
        "create",
        "desk:event",
        {"title": "Dentist", "start": "2026-12-29 15:00", "end": "2026-12-29 16:00"},
    )
    mailbox.brief(m, True, "07:30")
    assert not m.mail.drafts
    assert (
        go(m, 7, 29) == 0
        and go(m, 7, 31) == 1
        and go(m, 7, 45) == 0
        and "Dentist" in m.mail.sent[0]["text"]
        and m.mail.sent[0]["text"].count("Reply to this email") == 1
    )
    assert go(m, 7, 31, 30) == 0


def test_off_means_off(m):
    m.do("create", "desk:task", {"title": "x", "due": "2026-12-29", "time": "17:00"})
    alert.put(m, on=False)
    assert go(m, 17) == 0 and alert.soonest(m) is None


def test_no_address_yet(tmp_path):
    m = Marley(tmp_path / "n", connected={})
    assert "Settings" in m.propose("message me if my landlord writes")["said"] and not alert.ready(
        m
    )


@pytest.fixture
def tool(tmp_path, monkeypatch):
    f, log, db = tmp_path / "sprite-env", tmp_path / "log", tmp_path / "db.json"
    db.write_text(json.dumps({"other": "1 1 1 1 *"}))
    f.write_text(f"""#!/usr/bin/env python3
import sys,json
a=sys.argv[2:]; db=json.load(open({str(db)!r})); open({str(log)!r},'a').write(' '.join(a[:4])+chr(10))
if a[0]=='list': print(json.dumps({{"data":[{{"name":k,"when":{{"expression":v}}}} for k,v in db.items()]}}))
elif a[0]=='delete': del db[a[1]]
else: db[a[1]]=a[a.index('--cron')+1]
json.dump(db,open({str(db)!r},'w'))
""")
    f.chmod(f.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(wake, "TOOL", str(f))
    return db, log


def test_the_alarm_follows_your_plans(m, tool, tmp_path):
    db, log = tool
    w = wake.Wake(tmp_path, 8080)

    def have():
        return json.loads(db.read_text())

    m.do("create", "desk:task", {"title": "Call mom", "due": "2026-12-29", "time": "17:00"})
    w.set([m])
    assert (
        have()["marley-next"] == "0 22 29 12 *"
        and have()["marley-mail"].startswith("*/15 ")
        and "12," in have()["marley-mail"]
        and " 0,1,2," in have()["marley-mail"]
    )
    n = len(log.read_text().splitlines())
    w.set([m])
    assert len(log.read_text().splitlines()) == n
    t = m.apps["desk"].list("task")[0]
    m.do("update", t["ref"], {"time": "18:30"})
    w.set([m])
    assert have()["marley-next"] == "30 23 29 12 *"
    alert.put(m, on=False)
    w.set([m])
    assert (
        have() == {"other": "1 1 1 1 *"}
        and oct((tmp_path / "rounds.key").stat().st_mode)[-3:] == "600"
    )
