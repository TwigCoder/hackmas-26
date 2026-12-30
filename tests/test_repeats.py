import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from marley import ics, papers, reader, say
from marley.core import Marley
from marley.world import Rehearsal

NOW = dt.datetime(2026, 12, 28, 8, 10)


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    return m


def tell(m, *said):
    for g in said:
        p = m.propose(goal=g)
        p["changes"] and m.commit(p["id"], [c["n"] for c in p["changes"]], p["seal"])
    return m.apps["desk"]


def test_skipping_one(m):
    (e,) = tell(
        m,
        "soccer practice every wednesday at 5:30",
        "skip soccer this week",
        "cancel soccer on january 13",
    ).list("event")
    assert [d.isoformat() for d in say.days_of(e, NOW.date(), dt.date(2027, 1, 20))] == [
        "2027-01-06",
        "2027-01-20",
    ]


def test_two_days_a_week(m):
    assert sorted(
        (e["title"], e["start"], e["every"])
        for e in tell(m, "piano on mondays and wednesdays at 4").list("event")
    ) == [("Piano", "2026-12-28 16:00", "week"), ("Piano", "2026-12-30 16:00", "week")]


def test_the_first_monday(m):
    (e,) = tell(m, "book club first monday of every month at 7").list("event")
    assert (e["start"], e["every"]) == ("2027-01-04 19:00", "first monday")
    assert [d.isoformat() for d in say.days_of(e, NOW.date(), dt.date(2027, 4, 1))] == [
        "2027-01-04",
        "2027-02-01",
        "2027-03-01",
    ]


def test_a_stretch_of_days(m):
    assert [
        (e["title"], e["start"][:10], e["end"][:10])
        for e in tell(m, "christmas break until jan 4").list("event")
    ] == [("Christmas break", "2026-12-28", "2027-01-04")]


def test_a_bill_without_a_sign(m):
    (b,) = tell(m, "rent 1450 due on the 1st every month").list("bill")
    assert (b["title"], b["amount"], b["due"], b["every"]) == ("Rent", 1450, "2027-01-01", "month")


def test_at_six_means_the_next_six(m):
    assert [
        (t["due"], t["time"])
        for t in tell(m, "remind me at 6 to turn off the oven", "remind me at 7am to run").list(
            "task"
        )
    ] in (
        [("2026-12-28", "18:00"), ("2026-12-29", "07:00")],
        [("2026-12-29", "07:00"), ("2026-12-28", "18:00")],
    )


def test_everything_bought(m):
    d = tell(m, "buy milk, eggs", "got everything")
    assert all(i["got"] for i in d.list("item"))


def test_exact_answers(m):
    tell(m, "anna's birthday is 9 may 2019")
    assert (
        papers.ask(m, "how old is Anna?")["answers"][0]["said"]
        == "Anna is 7, and turns 8 on May 9."
    )
    assert "planned" in papers.ask(m, "what's for dinner?")["answers"][0]["said"]


@pytest.mark.parametrize(
    "start,every,n,want",
    [
        ("2027-01-29", "last friday", 3, ["2027-02-26", "2027-03-26", "2027-04-30"]),
        ("2027-01-31", "month", 3, ["2027-02-28", "2027-03-31", "2027-04-30"]),
        ("2027-01-01", "weekday", 2, ["2027-01-04", "2027-01-05"]),
        ("2028-02-29", "year", 1, ["2029-02-28"]),
        ("2027-01-12", "second tuesday", 2, ["2027-02-09", "2027-03-09"]),
    ],
)
def test_the_page_and_the_server_agree(start, every, n, want):
    d, got, first = dt.date.fromisoformat(start), [], dt.date.fromisoformat(start).day
    for _ in range(n):
        d = say.following(d, every, first)
        got.append(d.isoformat())
    assert got == want
    if not shutil.which("node"):
        return
    js = (Path(__file__).parent.parent / "web/views.js").read_text()
    f = js[js.index("function nextOn") :]
    f = f[: f.index("\n}\n") + 2]
    out = subprocess.run(
        [
            "node",
            "-e",
            f"const dayOf = d => d.toLocaleDateString('en-CA'), at12 = iso => new Date(iso.slice(0, 10) + 'T12:00'), plus = (iso, n) => {{ const d = at12(iso); d.setDate(d.getDate() + n); return dayOf(d); }};{f};let d = '{start}'; const out = []; for (let i = 0; i < {n}; i++) {{ d = nextOn(d, '{every}', {first}); out.push(d); }} console.log(JSON.stringify(out))",
        ],
        capture_output=True,
        text=True,
    )
    assert json.loads(out.stdout) == want, out.stderr


def test_out_to_a_calendar_and_back(m, tmp_path):
    d = tell(
        m,
        "soccer practice every wednesday at 5:30 until march",
        "skip soccer this week",
        "book club first monday of every month at 7",
        "vacation feb 12 to feb 16",
    )
    text, n = ics.calendar({k: d.list(k) for k in ("event", "task", "bill", "person")}, NOW)
    assert n == 3
    other = Marley(tmp_path / "b", connected={})
    other.clock = lambda: NOW
    p = other.give("x.ics", text)

    def pick(e):
        return (
            e["title"],
            e["start"],
            e["end"],
            e.get("every", ""),
            e.get("until", ""),
            e.get("skip") or [],
            bool(e.get("allday")),
        )

    assert sorted(pick(c["fields"]) for c in p["changes"]) == sorted(
        pick(e) for e in d.list("event")
    )


GOOGLE = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART;TZID=America/New_York:20260901T160000
DTEND;TZID=America/New_York:20260901T170000
RRULE:FREQ=WEEKLY;UNTIL=20270615T035959Z;BYDAY=TU,TH
EXDATE;TZID=America/New_York:20261229T160000
SUMMARY:Swim team
LOCATION:Fuller Park\\, Pool 2
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20270705
DTEND;VALUE=DATE:20270710
SUMMARY:Camp
END:VEVENT
BEGIN:VEVENT
DTSTART:20200101T100000Z
DTEND:20200101T110000Z
RRULE:FREQ=WEEKLY;COUNT=4
SUMMARY:Long over
END:VEVENT
END:VCALENDAR""".replace("\n", "\r\n")


def test_a_google_calendar(m):
    p = m.give("basic.ics", GOOGLE)
    got = {(c["fields"]["title"], c["fields"]["start"], c["fields"]["end"]) for c in p["changes"]}
    assert got == {
        ("Swim team", "2026-09-01 16:00", "2026-09-01 17:00"),
        ("Swim team", "2026-09-03 16:00", "2026-09-03 17:00"),
        ("Camp", "2027-07-05 00:00", "2027-07-09 23:59"),
    }
    assert p["changes"][0]["fields"]["place"] == "Fuller Park, Pool 2" and p["changes"][0][
        "fields"
    ]["until"].startswith("2027-06-1")
