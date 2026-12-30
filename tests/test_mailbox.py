import datetime as dt
import re
import urllib.parse

import pytest

from marley import mailbox
from marley.apps.gateway import Unreachable
from marley.core import Marley
from marley.world import Refused

NOW = dt.datetime(2026, 12, 28, 6, 0)
OK = {"dkim": "pass", "dmarc": "pass"}


class Post:
    def __init__(self):
        self.mail, self.sent, self.drafts, self.calls, self.down, self.n = [], [], {}, [], None, 0

    def __call__(self, method, path, body=None, **k):
        self.calls.append((method, path))
        path = urllib.parse.unquote(path)
        if self.down:
            raise self.down
        if path == "/v0/inboxes":
            return {"inbox_id": body["username"] + "@agentmail.to"}
        if path.endswith("/messages/send"):
            self.sent.append(body)
            return {"message_id": "s"}
        if "/messages?" in path:
            return {
                "messages": [
                    {
                        "message_id": m["message_id"],
                        "labels": m.get("labels", ["received"]),
                        "preview": "x",
                    }
                    for m in reversed(self.mail)
                ]
            }
        if "/messages/" in path:
            return next(m for m in self.mail if m["message_id"] == path.split("/messages/")[1])
        if method == "POST":
            self.n += 1
            self.drafts[f"d{self.n}"] = body
            return {"draft_id": f"d{self.n}"}
        _id = path.rsplit("/", 1)[1]
        if "/drafts/" in path and _id not in self.drafts:
            raise Unreachable("gone", 404)
        if method == "PATCH":
            self.drafts[_id] = body
        if method == "DELETE" and "/drafts/" in path:
            del self.drafts[_id]
        return {}

    def get(self, who, subject, text, **k):
        self.mail.append(
            {
                "message_id": f"<{len(self.mail)}@x>",
                "from": who,
                "subject": subject,
                "text": text,
                "authentication_results": OK,
                **k,
            }
        )


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.clock = lambda: NOW
    m.mail = Post()
    m.journal.set("lang", "en-US")
    m.journal.set("name", "Pat")
    m.journal.set("zone", "America/New_York")
    mailbox.open_box(m)
    return m


def me(m):
    mailbox.put(m, to="pat@home.example")
    return "Pat <pat@home.example>"


def look(m):
    return mailbox.check(m, 0)


LETTER = "Dear families,\n\nThe class trip is on Thursday, January 14 from 9am to 2:30pm.\n\n$18.00 is payable by Friday, January 8.\n\nThank you"
GMAIL = (
    "FYI\n\n---------- Forwarded message ---------\nFrom: Maple School <office@maple.example>\nDate: Sun, Dec 27, 2026 at 9:00 AM\nSubject: Class trip\nTo: <pat@home.example>\n\n\n"
    + LETTER
)
APPLE = (
    "\n\nBegin forwarded message:\n\n> From: Maple School <office@maple.example>\n> Subject: Class trip\n> Date: December 27, 2026 at 9:00:00 AM EST\n> To: pat@home.example\n> \n"
    + "\n".join("> " + x for x in LETTER.split("\n"))
)


def have(m):
    d = m.apps["desk"]
    return sorted([e["title"] for e in d.list("event")]), [
        (b["amount"], b["due"]) for b in d.list("bill")
    ]


@pytest.mark.parametrize("text", [GMAIL, APPLE])
def test_what_you_forward_is_sorted(m, text):
    m.mail.get(me(m), "Fwd: Class trip", text, extracted_text="FYI")
    assert look(m) == 1
    ev, bills = have(m)
    assert len(ev) == 1 and bills == [(18.0, "2027-01-08")] and look(m) == 0
    assert "Class trip" in m.journal.get(m.journal.names("papers/")[0])["title"] and all(
        link["by"] == "marley" for link in m.journal.links().values()
    )


def test_someone_new_waits_and_then_does_not(m):
    me(m)
    m.mail.get("Maple School <office@maple.example>", "Class trip", LETTER)
    look(m)
    assert have(m) == ([], [])
    p = next(p for p in m.proposals() if p["status"] == "waiting")
    m.commit(p["id"], [c["n"] for c in p["changes"]], p["seal"])
    assert have(m)[1]
    m.mail.get(
        "Maple School <office@maple.example>",
        "Book fair",
        "The book fair is on Tuesday, January 19 at 4pm.",
    )
    look(m)
    assert len(have(m)[0]) == 2


def test_someone_pretending_to_be_you(m):
    m.mail.get(
        me(m),
        "x",
        "add rent $900 due January 3",
        authentication_results={"dkim": "fail", "dmarc": "fail"},
    )
    look(m)
    assert have(m) == ([], [])


def test_a_reply_is_a_request(m):
    m.mail.get(
        me(m),
        "Re: Monday",
        "Buy milk\n\nOn Mon, Dec 28, 2026 at 7:30 AM Marley <x@agentmail.to> wrote:\n> Good morning",
        extracted_text="Buy milk",
    )
    look(m)
    assert [i["title"] for i in m.apps["desk"].list("item")] == ["Milk"]


def test_adverts_and_gmails_code(m):
    me(m)
    m.mail.get(
        "Shop <a@shop.example>",
        "40% off everything",
        "Our biggest sale ends tonight, January 4. Shop now.\n\nUnsubscribe",
    )
    look(m)
    assert not m.proposals()
    m.mail.get(
        "Gmail Team <forwarding-noreply@google.com>",
        "(#482913377) Gmail Forwarding Confirmation",
        "pat@gmail.com has requested to forward mail.\nConfirmation code: 482913377",
    )
    look(m)
    assert mailbox.state(m)["gmail"] == "482913377" and not m.proposals()


def test_bad_emails_do_not_block_the_rest(m):
    me(m)
    m.mail.mail.append({"message_id": "<bad>", "from": None, "subject": None, "attachments": 3})
    m.mail.get("Pat <pat@home.example>", "", "Buy eggs", extracted_text="Buy eggs")
    look(m)
    look(m)
    assert [i["title"] for i in m.apps["desk"].list("item")] == ["Eggs"]
    m.mail.down = Unreachable("busy", 503)
    assert look(m) == 0 and mailbox.state(m)["trouble"]
    m.mail.down = None
    look(m)
    assert not mailbox.state(m)["trouble"]


def code(m):
    return re.search(r"\d{6}", m.mail.sent[-1]["text"])[0]


def test_the_morning_email(m):
    with pytest.raises(Refused):
        mailbox.brief(m, True)
    mailbox.ask_email(m, " Pat@Home.example ")
    assert not m.mail.drafts
    with pytest.raises(Refused):
        mailbox.confirm(m, "000000" if code(m) != "000000" else "111111")
    mailbox.confirm(m, code(m))
    assert not m.mail.drafts
    m.do(
        "create",
        "desk:event",
        {"title": "Vet", "start": "2026-12-29 15:00", "end": "2026-12-29 16:00"},
    )
    m.do("create", "desk:task", {"title": "Call Sam", "due": "2026-12-28"})
    mailbox.plan(m)
    d = {b["send_at"]: b for b in m.mail.drafts.values()}
    assert set(d) == {"2026-12-28T12:30:00Z", "2026-12-29T12:30:00Z"}
    assert (
        "Call Sam" in d["2026-12-28T12:30:00Z"]["text"]
        and "- 3pm Vet" in d["2026-12-29T12:30:00Z"]["text"]
        and d["2026-12-29T12:30:00Z"]["to"] == ["pat@home.example"]
    )
    calls = len(m.mail.calls)
    mailbox.plan(m)
    assert len(m.mail.calls) == calls
    m.do("update", m.apps["desk"].list("task")[0]["ref"], {"done": True})
    mailbox.plan(m)
    assert [b["send_at"] for b in m.mail.drafts.values()] == ["2026-12-29T12:30:00Z"]
    m.do("update", m.apps["desk"].list("event")[0]["ref"], {"title": "Vet for Biscuit"})
    mailbox.plan(m)
    assert "Biscuit" in list(m.mail.drafts.values())[0]["text"] and len(m.mail.drafts) == 1
    mailbox.brief(m, True, "06:15")
    assert list(m.mail.drafts.values())[0]["send_at"] == "2026-12-29T11:15:00Z"
    mailbox.brief(m, False)
    assert not m.mail.drafts


def test_codes_run_out(m):
    for _ in range(3):
        mailbox.ask_email(m, "pat@home.example")
    with pytest.raises(Refused):
        mailbox.ask_email(m, "pat@home.example")
    for _ in range(5):
        with pytest.raises(Refused):
            mailbox.confirm(m, "1")
    with pytest.raises(Refused):
        mailbox.confirm(m, code(m))
    for bad in ("", "nope", "a@b", "a@b.com, c@d.com"):
        with pytest.raises(Refused):
            mailbox.ask_email(m, bad)


def test_leaving(m):
    mailbox.put(m, to="pat@home.example", brief=True)
    m.do("create", "desk:task", {"title": "x", "due": "2026-12-29"})
    mailbox.plan(m, True)
    assert m.mail.drafts
    mailbox.close(m)
    assert not m.mail.drafts and m.mail.calls[-1][0] == "DELETE"


def test_without_agentmail(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    mailbox.tick(m)
    assert m.state()["post"]["there"] is False
    with pytest.raises(Refused):
        mailbox.open_box(m)


def test_clear_things_go_straight_in(m):
    p = m.give("Pasted", LETTER)
    assert p["status"] == "done" and have(m)[1] == [(18.0, "2027-01-08")]
    m.journal.set("first", False)
    assert (
        m.give("Pasted", "The book fair is on Tuesday, January 19 at 4pm.")["status"] == "waiting"
    )


def test_a_surprising_bill_is_asked_about(m):
    m.give("Power", "Riverbend Electric\nYour electric bill of $80.00 is due by January 5.")
    t = m.apps["desk"].list("bill")[0]["title"]
    p = m.give("Power", "Riverbend Electric\nYour electric bill of $410.00 is due by February 5.")
    c = p["changes"][0]
    assert (
        c["fields"]["title"] == t
        and "more than last time" in c["unsure"]
        and p["status"] == "waiting"
        and len(m.apps["desk"].list("bill")) == 1
    )


def test_leaving_one_out_keeps_the_numbers_straight(m):
    from marley.lessons import _renumber

    assert [
        (c["n"], c["needs"]) for c in _renumber([{"n": 2, "needs": []}, {"n": 5, "needs": [2, 1]}])
    ] == [(0, []), (1, [0])]


SCHOOL = "Maple School <office@maple.example>"


def trusted(m):
    me(m)
    mailbox.put(m, known=["office@maple.example"])


def test_nobody_can_borrow_a_name_you_trust(m):
    trusted(m)
    m.mail.get(
        SCHOOL, "Class trip", LETTER, authentication_results={"dkim": "pass", "dmarc": "fail"}
    )
    look(m)
    assert have(m) == ([], [])
    m.mail.get("Mallory <m@evil.example>", "Fwd: fees", GMAIL.replace("$18.00", "$999.00"))
    look(m)
    assert have(m) == ([], []) and all(
        p["mail"] != "office@maple.example" for p in m.proposals() if "999" in str(p["changes"])
    )
    m.mail.get(
        "Pat <pat@home.example>",
        "x",
        "Buy a yacht",
        authentication_results={"dkim": "pass", "dmarc": "none"},
    )
    look(m)
    assert not m.apps["desk"].list("item")
    m.mail.get(SCHOOL, "Book fair", "The book fair is on Tuesday, January 19 at 4pm.")
    look(m)
    assert len(have(m)[0]) == 1


def test_being_automatic_does_not_let_strangers_in(m):
    m.trust.set("desk/event/create", "do")
    m.mail.get(SCHOOL, "Class trip", LETTER)
    look(m)
    assert have(m) == ([], [])
    m.journal.set("first", False)
    assert (
        m.give("Pasted", "The book fair is on Tuesday, January 19 at 4pm.")["status"] == "waiting"
    )


def test_a_letter_and_its_attachment_are_one(m, monkeypatch):
    me(m)
    monkeypatch.setattr(
        mailbox,
        "_files",
        lambda m, f: [
            ("trip.pdf", LETTER),
            ("bank.csv", "Date,Description,Amount\n2026-12-20,SHOP,-$5.00\n"),
        ],
    )
    m.mail.get(SCHOOL, "Class trip", "Dear families, the letter is attached.\n\nMaple School")
    look(m)
    assert (
        len([p for p in m.proposals() if p["changes"]]) == 1
        and not m.journal.names("money/")
        and [r["kind"] for r in m.journal.get("aside")] == ["file"]
    )


def test_a_bank_file_from_you_is_counted(m, monkeypatch):
    monkeypatch.setattr(
        mailbox,
        "_files",
        lambda m, f: [("bank.csv", "Date,Description,Amount\n2026-12-20,SHOP,-$5.00\n")],
    )
    m.mail.get(me(m), "bank", "Here is my bank file for this month", attachments=[{}])
    look(m)
    assert m.journal.names("money/")


def test_a_blip_does_not_lose_a_letter(m):
    trusted(m)
    m.mail.get(SCHOOL, "Book fair", "The book fair is on Tuesday, January 19 at 4pm.")
    real, n = m.mail, [0]

    def flaky(method, path, *a, **k):
        if "/messages/" in path:
            n[0] += 1
            raise Unreachable("busy", 503)
        return real(method, path, *a, **k)

    m.mail = flaky
    look(m)
    m.mail = real
    look(m)
    assert n == [1] and len(have(m)[0]) == 1
    m.mail = flaky
    real.get(SCHOOL, "x", "y")
    [look(m) for _ in range(8)]
    assert n == [6]


def test_more_than_a_page_while_asleep(m):
    trusted(m)
    real = m.mail
    [
        real.get(SCHOOL, f"Note {n}", f"Meeting {n} is on Tuesday, January {n % 9 + 10} at 4pm.")
        for n in range(24)
    ]

    def paged(method, path, *a, **k):
        if "/messages?" not in path:
            return real(method, path, *a, **k)
        at = int(path.split("page_token=")[1]) if "page_token" in path else 0
        rows = list(reversed(real.mail))
        return {
            "messages": [{"message_id": x["message_id"], "labels": []} for x in rows[at : at + 10]],
            **({"next_page_token": str(at + 10)} if at + 10 < len(rows) else {}),
        }

    m.mail = paged
    assert [look(m) for _ in range(4)] == [10, 10, 4, 0]


def test_a_question_by_email_is_answered(m):
    me(m)
    m.give(
        "Pasted",
        "Zoo trip\n\nThe zoo trip is on Thursday, January 14 at 9am.\n\nPhones must stay at home.",
    )
    m.mail.get(
        "pat@home.example",
        "Phones",
        "Are phones allowed on the zoo trip?",
        extracted_text="Are phones allowed on the zoo trip?",
    )
    look(m)
    assert "stay at home" in m.mail.sent[-1]["text"] and m.mail.sent[-1]["to"] == [
        "pat@home.example"
    ]
    n = len(m.mail.sent)
    m.mail.get(
        "pat@home.example",
        "Automatic reply: Monday",
        "Are you there?",
        extracted_text="Are you there?",
    )
    look(m)
    assert len(m.mail.sent) == n


def test_a_draft_that_went_missing_is_written_again(m):
    mailbox.put(m, to="pat@home.example", brief=True)
    m.do("create", "desk:task", {"title": "x", "due": "2026-12-29"})
    mailbox.plan(m)
    m.mail.drafts.clear()
    m.do("update", m.apps["desk"].list("task")[0]["ref"], {"title": "y"})
    mailbox.plan(m)
    assert ["- y" in d["text"] for d in m.mail.drafts.values()] == [True]


def test_a_failing_mailbox_is_left_alone_a_while(m):
    mailbox.put(m, to="pat@home.example", brief=True)
    m.do("create", "desk:task", {"title": "x", "due": "2026-12-29"})
    m.mail.down = Unreachable("busy", 503)
    mailbox.plan(m)
    n = len(m.mail.calls)
    mailbox.plan(m)
    assert len(m.mail.calls) == n
    m.mail.down = Unreachable("The 'draft_create' permission", 403)
    mailbox.put(m, wait=0)
    mailbox.plan(m)
    assert mailbox.state(m)["trouble"]


def test_a_key_for_one_inbox(tmp_path):
    (tmp_path / "inbox").write_text("us@agentmail.to\n")
    spare, post = mailbox.Spare(tmp_path), Post()

    def tight(method, path, *a, **k):
        if path == "/v0/inboxes" or "drafts" in path:
            raise Unreachable(
                f"answered 403: does not have the '{'draft_create' if 'drafts' in path else 'inbox_create'}' permission",
                403,
            )
        return post(method, path, *a, **k)

    def home(n):
        x = Marley(tmp_path / n, connected={})
        x.clock = lambda: NOW
        x.mail, x.spare = tight, spare
        return x

    a, b = home("a"), home("b")
    assert mailbox.open_box(a)["inbox"] == "us@agentmail.to"
    with pytest.raises(Refused):
        mailbox.open_box(b)
    mailbox.put(a, to="pat@home.example", brief=True)
    a.do("create", "desk:task", {"title": "x", "due": "2026-12-29"})
    mailbox.plan(a)
    assert "schedule drafts" in mailbox.state(a)["trouble"]
    n = len(post.calls)
    mailbox.close(a)
    assert not any(c[0] == "DELETE" for c in post.calls[n:]) and mailbox.open_box(b)["inbox"]
