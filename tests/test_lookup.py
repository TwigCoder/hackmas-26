import datetime as dt

import pytest

from marley import family, letters, lookup
from marley.core import Marley

NOW = dt.datetime(2026, 12, 27, 12, 0)
GYM = "Northside Gym\n\nYour membership is $38.00 a month.\n\nTo cancel, write to us at least 30 days before your next payment.\n\nThank you,\nThe team"


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    m.journal.set("name", "Pranav")
    return m


@pytest.mark.parametrize(
    "title,text,who",
    [
        ("Gym membership", GYM, "Northside Gym"),
        (
            "Zoo trip",
            "Dear families,\n\nOur trip is on Friday.\n\nThank you,\nMaple Street School",
            "Maple Street School",
        ),
        (
            "Your bill",
            "Dear customer,\n\nYour bill is ready.\n\nKind regards,\nJo Smith\nBrightside Electric",
            "Brightside Electric",
        ),
        ("Gym membership", "Hi there, come in and see us.", ""),
        (
            "Northern Motors Insurance",
            "Policy number NM-448812. Call us.",
            "Northern Motors Insurance",
        ),
        ("A letter", "Hello,\n\nPay $20 by Friday.\n\nThanks!", ""),
    ],
)
def test_who_a_letter_is_from(title, text, who):
    assert letters.writer(title, text) == who


def test_a_cancellation_that_is_yours(m):
    m.give("Gym membership", GYM)
    m.do(
        "create",
        "desk:bill",
        {
            "title": "Gym membership",
            "amount": 38,
            "currency": "$",
            "due": "2027-01-15",
            "every": "month",
        },
    )
    d = m.propose("cancel my gym membership")["draft"]
    assert (
        d["body"].startswith("Hello Northside Gym,")
        and "$38.00 a month" in d["body"]
        and "January 15" in d["body"]
        and "so I understand that one may be the last" in d["body"]
        and "[your number, if you have one]" in d["body"]
        and d["find"] == "Northside Gym"
    )
    m.journal.set("fullname", "Pranav Verma")
    assert m.propose("cancel my gym membership")["draft"]["body"].endswith("Pranav Verma")


def test_not_knowing_is_said_plainly(m):
    d = m.propose("cancel my gym membership")["draft"]
    assert (
        d["body"].startswith("Hello,\n") and d["find"] == "" and "Gym membership," not in d["body"]
    )
    d = m.propose("cancel netflix")["draft"]
    assert "account settings" in d["tip"] and not d["find"]


HOME = '<a href="/membership/cancel">Cancel</a> <a href="/contact-us">Contact</a> <a href="https://facebook.com/x/contact">fb</a> <p>jobs@northsidegym.com</p>'


def pages(seen, **has):
    def get(url):
        seen.append(url)
        u = url if "://" in url else "https://" + url
        for k, v in has.items():
            if u.rstrip("/").endswith(k.replace("_", "/")):
                return u, v
        if "/" not in u.split("://")[1].rstrip("/"):
            return u, HOME
        raise OSError("404")

    return get


def test_reading_their_own_website():
    seen = []
    lookup.on_site(
        "northsidegym.com",
        pages(
            seen,
            contact__us="<p>Write to info&#64;northsidegym.com or noreply@northsidegym.com or someone@gmail.com</p>".replace(
                "contact__us", ""
            ),
        ),
    )
    assert "facebook" not in str(seen)
    get = pages(
        seen := [],
        **{
            "contact-us": "<p>info&#64;northsidegym.com, noreply@northsidegym.com</p>",
            "cancel": "<a href='mailto:Membership@northsidegym.com?subject=x'>write</a>",
        },
    )
    assert lookup.on_site("northsidegym.com", get) == {
        "email": "membership@northsidegym.com",
        "page": "https://northsidegym.com/membership/cancel",
    }
    assert lookup.on_site("northsidegym.com", pages([]))["email"] == ""


def test_the_map_only_gives_the_place_you_meant():
    town = {"name": "Austin", "area": "Texas"}
    lookup._last[0] = 0

    def row(n, **t):
        return {
            "name": n,
            "display_name": f"{n}, 1 High St, Hyde Park, Austin, Texas",
            "extratags": t,
        }

    got = lookup.on_map(
        "Northside Gym",
        town,
        lambda q: [
            row("Southside Gym", website="https://no.com"),
            row("Northside Gym"),
            row(
                "Northside Gym & Pool", website="https://northsidegym.com", phone="+1-512-555-0100"
            ),
        ],
    )
    assert got["site"] == "https://northsidegym.com" and got["phone"]


@pytest.mark.parametrize(
    "url",
    [
        "http://sprite.internal/v1/gateway",
        "http://localhost:8080/",
        "http://127.0.0.1/",
        "https://169.254.169.254/latest",
        "http://10.0.0.1/",
        "file:///etc/passwd",
        "https://example.com:8080/",
        "http://metadata/",
        "https://[::1]/",
        "ftp://example.com/",
    ],
)
def test_it_never_looks_inside(url):
    with pytest.raises((OSError, ValueError)):
        lookup.page(url)


def test_your_letter_comes_first_and_the_answer_is_kept(m, monkeypatch):
    calls = []
    monkeypatch.setattr(
        lookup,
        "on_map",
        lambda n, t: (
            calls.append(n)
            or {
                "name": n,
                "site": "northsidegym.com",
                "email": "",
                "phone": "512",
                "place": "Austin",
            }
        ),
    )
    monkeypatch.setattr(
        lookup,
        "on_site",
        lambda s: {"email": "info@northsidegym.com", "page": "https://northsidegym.com/contact"},
    )
    assert (
        lookup.find(m, "Northside Gym", "Write to billing@northsidegym.com")["from"] == "letter"
        and not calls
    )
    assert lookup.find(m, "Northside Gym")["email"] == ""
    m.journal.drop("contacts")
    m.journal.set("town", {"name": "Austin", "area": "Texas", "lat": 1, "lon": 1})
    a = lookup.find(m, "Northside Gym")
    assert (
        (a["email"], a["from"], a["phone"]) == ("info@northsidegym.com", "site", "512")
        and lookup.find(m, "northside gym")["email"]
        and len(calls) == 1
    )


def test_the_parkers_gym_is_on_no_map(tmp_path, monkeypatch):
    m = Marley(tmp_path / "t", connected={})
    m.trial = True
    m.clock = lambda: NOW
    m.journal.set("lang", "en-US")
    m.journal.set("town", {"name": "Austin", "area": "Texas"})
    monkeypatch.setattr(lookup, "on_map", lambda *a: 1 / 0)
    for p in ("letters", "bills"):
        family.step(m, "build", p)
    d = m.propose(goal=family.CANCEL)["draft"]
    assert (
        d["who"] == "Northside Gym"
        and "$38.00" in d["body"]
        and "30 days before a payment" in d["body"]
        and letters.contact(m, d["find"], d["paper"])["email"] == "membership@northsidegym.example"
    )
    assert not lookup.find(m, "Somewhere else")["email"]


def test_your_own_address_is_not_theirs(m):
    assert (
        lookup.find(
            m,
            "Northside Gym",
            "To: contact.me@gmail.com\nForwarded to marley-x@agentmail.to\nWrite to desk@northsidegym.com",
        )["email"]
        == "desk@northsidegym.com"
    )


def test_a_branch_in_another_city_is_not_yours():
    def row(lat, lon, **t):
        return {
            "name": "Blink Fitness",
            "display_name": "Blink Fitness, 1 St",
            "lat": str(lat),
            "lon": str(lon),
            "extratags": t,
        }

    lookup._last[0] = 0
    got = lookup.on_map(
        "Blink Fitness",
        {"name": "New York", "area": "New York", "lat": 40.71, "lon": -74.0},
        lambda q: [row(43.04, -76.2, phone="315"), row(40.68, -73.95, phone="718")],
    )
    assert got["phone"] == "718"


def test_notice_in_time_and_notice_that_counts_from_today(m):
    T = "Planet Fitness\n\nThanks for being a member. Your Black Card is $24.99 a month and your next payment is January 17, 2027. To cancel, send a letter at least 7 days before your billing date.\n\nThe team at Planet Fitness"
    m.give("Planet Fitness membership", T)
    assert m.apps["desk"].list("bill")[0]["amount"] == 24.99
    d = m.propose("cancel my gym membership")["draft"]
    assert (
        d["body"].startswith("Hello Planet Fitness,")
        and "I pay $24.99 a month" in d["body"]
        and "this is 21 days ahead, so please don't take that one" in d["body"]
        and d["find"] == "Planet Fitness"
    )


def test_plain_notice(m):
    m.give(
        "Lawn care",
        "Greenway Lawns\n\nYou can cancel your lawn care contract with 30 days notice.\n\nThanks,\nGreenway Lawns",
    )
    d = m.propose("cancel my lawn care contract")["draft"]
    assert (
        "30 days' notice, starting today" in d["body"]
        and "January 26" in d["body"]
        and d["body"].startswith("Hello Greenway Lawns,")
    )
