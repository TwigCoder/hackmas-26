import datetime as dt
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from marley import accounts, server
from marley.vault import Key
from marley.world import Refused

GUEST, OTHER = "a" * 32, "b" * 32
WORD = "three blue kettles"


class Site:
    def __init__(self, tmp_path, monkeypatch, connected="{}"):
        monkeypatch.setenv("MARLEY_CONNECTORS", connected)
        self.room = server.Homes(tmp_path)
        self.root = tmp_path
        self.web = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(self.room))
        threading.Thread(target=self.web.serve_forever, daemon=True).start()

    def __call__(self, path, body=None, key=GUEST, cookie="", **extra):
        h = {
            "X-Marley-Visitor": key,
            **({"Cookie": f"x=1; marley={cookie}"} if cookie else {}),
            **extra,
        }
        r = urllib.request.Request(
            f"http://127.0.0.1:{self.web.server_port}/api/{path}",
            None if body is None else json.dumps(body).encode(),
            {k: v for k, v in h.items() if v is not None},
        )
        try:
            got = urllib.request.urlopen(r, timeout=20)
        except urllib.error.HTTPError as e:
            got = e
        self.set = got.headers.get("Set-Cookie") or ""
        return got.status if hasattr(got, "status") else got.code, json.loads(got.read())

    def held(self):
        return self.set.split(";")[0].partition("=")[2]


@pytest.fixture
def site(tmp_path, monkeypatch):
    s = Site(tmp_path, monkeypatch)
    yield s
    s.web.shutdown()


def add(site, **k):
    assert (
        site("do", {"op": "create", "target": "desk:task", "fields": {"title": "Call Sam"}}, **k)[0]
        == 200
    )


def tasks(site, **k):
    return [t["title"] for t in site("state", **k)[1]["desk"]["task"]]


def test_an_account_keeps_what_you_had_and_opens_anywhere(site):
    add(site)
    assert site("state")[1]["account"]["email"] == ""
    assert site("account/up", {"email": " Pat@Example.com ", "password": WORD})[0] == 200
    mine = site.held()
    assert "HttpOnly" in site.set and "SameSite=Lax" in site.set and "Secure" not in site.set
    assert (
        tasks(site, key=OTHER, cookie=mine) == ["Call Sam"]
        and site("state", key=OTHER, cookie=mine)[1]["account"]["email"] == "pat@example.com"
    )
    assert (
        site(
            "account/in",
            {"email": "PAT@example.com", "password": WORD},
            key=OTHER,
            **{"X-Forwarded-Proto": "https"},
        )[0]
        == 200
        and "Secure" in site.set
    )
    assert (
        tasks(site, key="c" * 32, cookie=site.held()) == ["Call Sam"]
        and site("state", key=OTHER, cookie=mine)[1]["account"]["devices"] == 2
    )


def test_the_old_key_stops_working(site):
    add(site)
    site("account/up", {"email": "pat@example.com", "password": WORD})
    code, said = site("state")
    assert code == 401 and said["signin"] and "desk" not in said
    assert (
        site("erase", {})[0] == 401
        and site("account/up", {"email": "eve@example.com", "password": WORD})[0] == 401
    )
    assert tasks(site, key=OTHER) == []


def test_signing_out(site):
    site("account/up", {"email": "pat@example.com", "password": WORD})
    mine = site.held()
    site("account/in", {"email": "pat@example.com", "password": WORD})
    two = site.held()
    assert (
        site("account/out", {}, cookie=mine)[0] == 200
        and "Max-Age=0" in site.set
        and site("state", cookie=mine, key=OTHER)[0] == 401
        and site("state", cookie=two, key=OTHER)[0] == 200
    )
    assert site("account/in", {"email": "pat@example.com", "password": WORD}, cookie=mine)[0] == 200


def test_another_sites_page_cant_use_it(site):
    site("account/up", {"email": "pat@example.com", "password": WORD})
    assert site("state", cookie=site.held(), key=None)[0] == 401


@pytest.mark.parametrize(
    "email,word",
    [
        ("pat", WORD),
        ("pat@example", WORD),
        ("a b@example.com", WORD),
        ("pat@example.com\nBcc: x@y.com", WORD),
        ("pat@example.com", "short"),
        ("pat@example.com", "password123"),
        ("pat@example.com", "aaaaaaaaaa"),
        ("pat@example.com", "PAT@example.com"),
        ("pat@example.com", None),
        ("pat@example.com", "x" * 201),
    ],
)
def test_what_isnt_accepted(site, email, word):
    assert site("account/up", {"email": email, "password": word})[0] == 409 and not site.set


def test_one_account_each(site):
    site("account/up", {"email": "pat@example.com", "password": WORD})
    assert (
        "already"
        in site("account/up", {"email": "Pat@example.com", "password": WORD}, key=OTHER)[1]["error"]
    )
    assert tasks(site, key=OTHER) == []


def test_guessing(site):
    site("account/up", {"email": "pat@example.com", "password": WORD})
    wrong = [
        site("account/in", {"email": "pat@example.com", "password": f"nope {n} nope"})
        for n in range(9)
    ]
    assert (
        wrong[0] == (409, {"error": "That email and password don’t match."})
        and "Too many" in wrong[8][1]["error"]
        and "Too many"
        in site("account/in", {"email": "pat@example.com", "password": WORD})[1]["error"]
    )
    assert (
        site("account/in", {"email": "nobody@example.com", "password": WORD}, key=OTHER)[1]
        == wrong[0][1]
    )


def test_changing_it(site):
    site("account/up", {"email": "pat@example.com", "password": WORD})
    mine = site.held()
    site("account/in", {"email": "pat@example.com", "password": WORD})
    two = site.held()
    assert (
        site(
            "account/password", {"old": "wrong wrong", "password": "four green lamps"}, cookie=mine
        )[0]
        == 409
        and site("account/password", {"old": WORD, "password": "four green lamps"}, cookie=mine)[0]
        == 200
    )
    assert (
        site("state", cookie=mine)[0] == 200
        and site("state", cookie=two)[0] == 401
        and site("account/in", {"email": "pat@example.com", "password": WORD})[0] == 409
        and site("account/in", {"email": "pat@example.com", "password": "four green lamps"})[0]
        == 200
    )
    assert site("account/password", {"old": WORD, "password": WORD}, key=OTHER)[0] == 401


def test_deleting_everything_deletes_the_account(site):
    add(site)
    site("account/up", {"email": "pat@example.com", "password": WORD})
    mine = site.held()
    assert site("erase", {}, cookie=mine)[0] == 200 and "Max-Age=0" in site.set
    assert (
        site("state", cookie=mine)[0] == 401
        and site("account/in", {"email": "pat@example.com", "password": WORD})[0] == 409
        and site("account/up", {"email": "pat@example.com", "password": WORD}, key=OTHER)[0] == 200
    )


@pytest.fixture
def post(tmp_path):
    a, sent, gone = accounts.Accounts(tmp_path), [], threading.Semaphore(0)

    def mail(method, path, body, timeout=0):
        sent.append((path, body))
        gone.release()

    def ask(email):
        a.forgot(email, mail, "marley@agentmail.to")
        return gone.acquire(timeout=1) and sent[-1][1]["text"][13:19]

    a.ask, a.out = ask, sent
    return a


def test_a_forgotten_password(post):
    old = post.make("pat@example.com", WORD, "h1")
    code = post.ask("Pat@example.com")
    assert post.out[0][1]["to"] == ["pat@example.com"] and code.isdigit()
    with pytest.raises(Refused):
        post.reset("pat@example.com", "x", "four green lamps")
    new = post.reset("pat@example.com", f" {code} ", "four green lamps")
    assert (
        post.home(new) == ("h1", "pat@example.com")
        and post.home(old) is None
        and post.enter("pat@example.com", "four green lamps")
    )
    with pytest.raises(Refused):
        post.reset("pat@example.com", code, "five red chairs")


def test_nobody_learns_who_has_an_account(post):
    assert not post.ask("nobody@example.com") and not post.out


def test_codes_run_out(post, monkeypatch):
    post.make("pat@example.com", WORD, "h1")
    code = post.ask("pat@example.com")
    for _n in range(5):
        with pytest.raises(Refused):
            post.reset("pat@example.com", "000000" if code != "000000" else "1", "four green lamps")
    with pytest.raises(Refused):
        post.reset("pat@example.com", code, "four green lamps")
    code = post.ask("pat@example.com")
    t = accounts.time.time()
    monkeypatch.setattr(accounts.time, "time", lambda: t + 901)
    with pytest.raises(Refused):
        post.reset("pat@example.com", code, "four green lamps")


def test_only_a_few_codes(post):
    post.make("pat@example.com", WORD, "h1")
    assert [bool(post.ask("pat@example.com")) for _ in range(4)] == [True, True, True, False]


def test_no_reset_without_email(post):
    with pytest.raises(Refused):
        post.forgot("pat@example.com", None, "")


def test_nothing_readable_on_disk(post, tmp_path):
    t = post.make("pat@example.com", WORD, "h1")
    code = post.ask("pat@example.com")
    raw = b"".join(f.read_bytes() for f in tmp_path.glob("accounts.db*"))
    assert (
        WORD.encode() not in raw
        and t.encode() not in raw
        and code.encode() not in raw
        and (tmp_path / "accounts.db").stat().st_mode & 0o077 == 0
    )


def test_a_home_with_an_account_is_never_swept(site):
    import os

    site("account/up", {"email": "pat@example.com", "password": WORD})
    d = next((site.root / "homes").iterdir())
    site.room.shut(f"homes/{d.name}")
    os.utime(d, (0, 0))
    site.room.sweep()
    assert d.exists()


def test_reminders_from_a_home_only_its_person_can_open(site, monkeypatch):
    from marley import left, mailbox
    from tests.test_mailbox import Post

    site("account/up", {"email": "pat@example.com", "password": WORD})
    k = {"key": OTHER, "cookie": site.held()}
    room, post = site.room, Post()
    (d,) = list((room.root / "homes").iterdir())
    name = f"homes/{d.name}"
    room.mail = post
    m = room.rooms[name]
    m.mail = post
    mailbox.open_box(m)
    mailbox.put(m, to="pat@example.com")
    soon = m.clock() + dt.timedelta(minutes=70)
    site(
        "do",
        {
            "op": "create",
            "target": "desk:task",
            "fields": {
                "title": "Take the pill",
                "due": f"{soon:%Y-%m-%d}",
                "time": f"{soon:%H:%M}",
            },
        },
        **k,
    )
    assert not (d / left.FILE).exists()
    assert site("account/only", {"on": True}, **k)[0] == 200 and not (d / left.FILE).exists()
    assert (
        site("account/leave", {"on": True}, **k)[0] == 200
        and (d / left.FILE).exists()
        and site("state", **k)[1]["leave"]
    )
    room.shut(name)
    assert not room.accounts.away(d.name)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 71 * 60)
    assert (
        room.left_out() == 1
        and [x["subject"] for x in post.sent] == ["Take the pill"]
        and name not in room.rooms
        and room.left_out() == 0
    )
    assert site("state", **k)[0] == 200 and room.rounds()["sent"] == 0 and len(post.sent) == 1
    assert site("account/only", {"on": False}, **k)[0] == 200 and not (d / left.FILE).exists()


class Shelf:
    def __init__(self):
        self.kept = {}

    def put_ring(self, by, ring):
        self.kept[by.tag("where")] = ring
        return by.tag("where")

    def ring(self, by):
        return self.kept.get(by.tag("where"))

    def drop_ring(self, where):
        self.dropped = where


def test_a_deleted_home_cant_be_signed_in_to_while_the_backup_catches_up(tmp_path):
    a = accounts.Accounts(tmp_path)
    a.rings = Shelf()
    key = Key.new()
    a._keep("h1", "away", a.master, key)
    a.make("pat@example.com", "three blue kettles", "h1", key)
    a.unring("h1", key)
    a.drop("h1")
    assert a.rings.kept
    with pytest.raises(Refused):
        a.enter("pat@example.com", "three blue kettles")


def test_a_backup_key_that_arrives_late_is_thrown_away(tmp_path):
    a = accounts.Accounts(tmp_path)
    a.rings = Shelf()
    key = Key.new()
    a.unring("h1", key)
    a.drop("h1")
    a.guest_ring("h1", "someone", key)
    assert a.rings.dropped in a.rings.kept
    assert not a._one("SELECT 1 FROM lock WHERE home = 'h1'")
