import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from test_accounts import GUEST, OTHER, WORD, Site, tasks

from marley import know, papers, proof, server
from marley.core import Marley
from marley.memory import MemoryError_
from marley.sealed import SEARCH, VAULT, Rings, Sealed
from marley.vault import Key
from marley.world import Refused

PORT = 5207
URL = f"http://127.0.0.1:{PORT}"
LETTER = "Oakfield Primary\n\nLeo's peanut allergy plan: no peanut butter in any lunch box. His policy number is QX-48213.\nThe plumber comes to unblock the sink on Tuesday.\nSports day is on 12 June."


@pytest.fixture(scope="module")
def pine():
    p = subprocess.Popen(
        [sys.executable, str(Path(__file__).parent.parent / "scripts/fake_pinecone.py"), str(PORT)],
        env={**os.environ, "LAG": "0"},
    )
    time.sleep(1)
    yield URL
    p.kill()


@pytest.fixture
def site(pine, tmp_path, monkeypatch):
    root = tmp_path / "s"
    root.mkdir()
    s = Site(root, monkeypatch, json.dumps({"pinecone": pine}))
    assert s.room.url
    urllib.request.urlopen(pine + "/clear")
    yield s
    s.web.shutdown()


def home(pine, tmp_path, key=None):
    key = key or Key.new()
    m = Marley(tmp_path / "h", connected={}, cloud=Sealed(pine, key), scope="x/", key=key)
    m.journal.set("lang", "en-US")
    m.mind.connect()
    return m


def sent(pine):
    return json.dumps(
        [
            b
            for p, b in json.load(urllib.request.urlopen(pine + "/history"))["history"]
            if p.endswith("/upsert")
        ]
    )


def test_nothing_readable_is_kept_there(pine, tmp_path):
    m = home(pine, tmp_path)
    papers.keep(m, "Oakfield Primary", LETTER)
    m.do(
        "create",
        "desk:event",
        {"title": "Orthodontist", "start": "2027-01-04 09:00", "end": "2027-01-04 10:00"},
    )
    know.learn(m, "Leo", "hates broccoli") if hasattr(know, "learn") else m.mind.remember(
        "fact", "Leo: hates broccoli", said="hates broccoli", who="Leo", source="you"
    )
    m.mind.push()
    kept = sent(pine).lower()
    assert (
        not any(
            w in kept
            for w in (
                "peanut",
                "oakfield",
                "allergy",
                "broccoli",
                "orthodontist",
                "qx-48213",
                "2027-01-04",
                m.mind.chain.lower(),
            )
        )
        and len(kept) > 5000
    )


def test_it_still_finds_by_meaning_words_and_exact_codes(pine, tmp_path):
    m = home(pine, tmp_path)
    papers.keep(m, "Oakfield Primary", LETTER)
    m.mind.push()
    got = m.mind.find("paper", "peanut butter in lunch boxes")
    assert "peanut" in got[0]["error"] and got[0]["_id"].startswith("m-") and got[0]["by"]
    code = m.mind.find("paper", "whose policy is QX-48213")
    assert (
        "QX-48213" in code[0]["error"]
        and code[0]["by"] == "code"
        and all("48213" in x["error"] for x in code)
    )
    m.do(
        "create",
        "desk:event",
        {"title": "Orthodontist", "start": "2027-01-04 09:00", "end": "2027-01-04 10:00"},
    )
    m.mind.push()
    assert m.mind.find("thing", "orthodontist appointment")[0]["ref"].startswith("desk/event/")
    ref = m.apps["desk"].list("event")[0]["ref"]
    m.do("remove", ref, {})
    m.mind.push()
    assert not m.mind.find("thing", "orthodontist appointment")


def test_another_homes_key_opens_and_finds_nothing(pine, tmp_path):
    a = home(pine, tmp_path / "a")
    papers.keep(a, "Oakfield Primary", LETTER)
    a.mind.push()
    b = Sealed(pine, Key.new())
    b.namespace = a.mind.cloud.namespace
    assert (
        b.every("x/paper") == []
        and b.like("x/paper", "peanut") == []
        and b.fetch([a.mind.all("paper")[0]["id"]]) == {}
    )
    d = a.mind.cloud.as_stored(a.mind.all("paper")[0]["id"])
    assert b._open(d) is None and "Oakfield" in a.mind.cloud._open(d)["error"]


def test_something_changed_in_pinecone_isnt_believed(pine, tmp_path):
    m = home(pine, tmp_path)
    papers.keep(m, "Oakfield Primary", LETTER)
    m.mind.push()
    c = m.mind.cloud
    rows = (
        [c.as_stored(r["id"]) for r in m.mind.all("paper")[:2]]
        if len(m.mind.all("paper")) > 1
        else []
    )
    if rows:
        c.at(SEARCH, "upsert", {"documents": [{**rows[0], "box": rows[1]["box"]}]})
        assert m.mind.all("paper")[0]["id"] not in [x["_id"] for x in c.every("x/paper")]


def test_forgetting_a_letter_and_a_whole_home(pine, tmp_path):
    m = home(pine, tmp_path)
    papers.keep(m, "Oakfield Primary", LETTER)
    papers.keep(m, "Gym", "Your gym contract ends on 3 March. Bring your towel.")
    m.mind.push()
    n = m.mind.cloud.count()
    first = next(p for p in papers.listed(m) if p["title"] == "Gym")
    papers.forget(m, first["id"])
    left = m.mind.cloud.every("x/paper")
    assert left and not any("towel" in x["error"] for x in left) and m.mind.cloud.count() < n
    c = m.mind.cloud
    m.mind.forget_all()
    assert c.count() == 0


def test_the_history_comes_back_with_the_key(pine, tmp_path):
    key = Key.new()
    m = home(pine, tmp_path / "a", key)
    m.do("create", "desk:task", {"title": "Call Sam"})
    m.journal.set("secret/gemini", {"key": "zzz"})
    m.mind.push()
    chain = m.mind.chain
    n = Marley(tmp_path / "b", connected={}, cloud=Sealed(pine, key), scope="x/", key=key)
    n.journal.set("chain", chain)
    n.mind.chain = chain
    assert (
        n.mind.restore()
        and [t["title"] for t in n.apps["desk"].list("task")] == ["Call Sam"]
        and n.journal.verify() == m.journal.verify()
        and n.journal.get("secret/gemini") is None
    )


def test_what_the_person_is_shown(pine, tmp_path):
    m = home(pine, tmp_path)
    with pytest.raises(Refused):
        proof.show(m)
    papers.keep(m, "Oakfield Primary", LETTER)
    m.mind.push()
    got = proof.show(m)
    assert (
        got["yours"]
        and got["mine"]
        and not got["other"]
        and "peanut" not in got["box"] + got["words"]
        and len(got["meaning"]) == 5
        and got["count"] > 1
    )


def wait(site, **k):
    for _ in range(80):
        s = site("state", **k)[1]
        if s["pinecone"]["online"] and s["pinecone"]["copied"] >= s["head"][0]:
            break
        time.sleep(0.1)
    time.sleep(1)
    return s


def add(site, title="Call Sam", **k):
    assert (
        site("do", {"op": "create", "target": "desk:task", "fields": {"title": title}}, **k)[0]
        == 200
    )


def test_only_a_password_brings_it_back_on_a_new_computer(site, tmp_path, monkeypatch):
    add(site)
    assert site("account/up", {"email": "pat@example.com", "password": WORD})[0] == 200
    mine = site.held()
    wait(site, cookie=mine)
    site.web.shutdown()
    new = tmp_path / "new"
    new.mkdir()
    there = Site(new, monkeypatch, json.dumps({"pinecone": URL}))
    try:
        assert (
            there.room.accounts.master.raw != site.room.accounts.master.raw
            and there(
                "account/in", {"email": "pat@example.com", "password": "three blue cats"}, key=OTHER
            )[0]
            == 409
        )
        assert (
            there("account/in", {"email": "pat@example.com", "password": WORD}, key=OTHER)[0] == 200
        )
        cookie = there.held()
        assert (
            tasks(there, key=OTHER, cookie=cookie) == ["Call Sam"]
            and there("state", key=OTHER, cookie=cookie)[1]["account"]["email"] == "pat@example.com"
        )
        assert (
            there(
                "account/password",
                {"old": WORD, "password": "a new long password"},
                key=OTHER,
                cookie=cookie,
            )[0]
            == 200
        )
        r = Rings(URL)
        from marley.vault import from_word

        assert (
            r.ring(from_word("pat@example.com", WORD)) is None
            and r.ring(from_word("pat@example.com", "a new long password"))["home"]
        )
        assert (
            there("erase", {}, key=OTHER, cookie=cookie)[0] == 200
            and r.ring(from_word("pat@example.com", "a new long password")) is None
        )
    finally:
        there.web.shutdown()


def test_a_home_only_its_person_can_open(site, monkeypatch):
    add(site)
    site("account/up", {"email": "pat@example.com", "password": WORD})
    mine = site.held()
    k = {"key": OTHER, "cookie": mine}
    folder = site.room.accounts.home(mine)[0]
    a = site.room.accounts
    code, got = site("account/only", {"on": True}, **k)
    assert code == 200 and len(got["code"]) == 23 and site("state", **k)[1]["account"]["only"]
    from marley.vault import Locked

    site.room.shut(f"homes/{folder}")
    with pytest.raises(Locked):
        a.key(folder)
    assert site.room.written_to() == [] and tasks(site, **k) == ["Call Sam"]
    site.room.here[f"homes/{folder}"] = 1
    site.room.doze()
    assert not site.room.rooms
    assert site("account/in", {"email": "pat@example.com", "password": WORD})[0] == 200 and tasks(
        site, key=OTHER, cookie=site.held()
    ) == ["Call Sam"]
    sent_ = []
    a.forgot("pat@example.com", lambda *x, **y: sent_.append(x[2]["text"]), "box")
    time.sleep(0.3)
    six = sent_[0].split("code is ")[1][:6]
    r = site(
        "account/reset", {"email": "pat@example.com", "code": six, "password": "another long one"}
    )
    assert r[0] == 409 and "recovery code" in r[1]["error"]
    assert (
        site(
            "account/reset",
            {
                "email": "pat@example.com",
                "code": six,
                "password": "another long one",
                "spare": "AAAAA-AAAAA-AAAAA-AAAAA",
            },
        )[0]
        == 409
    )
    assert (
        site(
            "account/reset",
            {
                "email": "pat@example.com",
                "code": six,
                "password": "another long one",
                "spare": got["code"].lower().replace("-", " "),
            },
        )[0]
        == 200
    )
    new = site.held()
    assert tasks(site, key=OTHER, cookie=new) == ["Call Sam"] and site("state", **k)[0] == 401
    assert site("account/only", {"on": False}, key=OTHER, cookie=new)[1]["code"] == "" and a.key(
        folder
    )


def test_a_home_from_before_is_locked_and_its_readable_copy_goes(site, pine):
    from marley.memory import Memory
    from marley.vault import from_secret

    folder = site.room.name(GUEST)
    old = Marley(
        site.root / "homes" / folder,
        practice=False,
        connected={},
        cloud=Memory(pine, "homes"),
        scope=f"{folder[:12]}/",
    )
    old.journal.set("chain", "h-" + folder)
    old.mind.chain = "h-" + folder
    old.mind.connect()
    papers.keep(old, "Oakfield Primary", LETTER)
    old.do("create", "desk:task", {"title": "Call Sam"})
    old.mind.push()
    ids = [r["id"] for r in old.mind.all("paper")]
    assert Memory(pine, "homes").fetch(ids)
    old.journal.db.close()
    assert tasks(site) == ["Call Sam"]
    wait(site)
    m = site.room.rooms[f"homes/{folder}"]
    for _ in range(50):
        if not m.journal.get("moving"):
            break
        time.sleep(0.1)
    left = Memory(pine, "homes").fetch(
        [*ids, f"ev-h-{folder}-1-0", f"snap-h-{folder}-0-0", f"snap-h-{folder}-1-0"]
    )
    assert (
        left == {}
        and m.mind.find("paper", "peanut butter")
        and b"Sam" not in (site.root / "homes" / folder / "journal.db").read_bytes()
    )


def test_a_key_typed_by_mistake_goes_nowhere(site):
    k = "AIza" + "x" * 35
    c, r = site("propose", {"goal": f"remember my key {k}"})
    assert c == 409 and "Settings" in r["error"] and k not in json.dumps(site("state")[1])


def test_your_own_gemini_key(site, monkeypatch):
    from marley import ownai
    from marley.apps.gateway import Unreachable

    seen = []

    class Http:
        def __init__(self, base, headers):
            self.key = headers["x-goog-api-key"]

        def __call__(self, method, path, body=None, timeout=0):
            seen.append(self.key)
            if "bad" in self.key:
                raise Unreachable("no", 400)
            return {"models": []}

    monkeypatch.setattr(ownai, "Http", Http)
    good = "AIza" + "g" * 35
    assert (
        site("ai/own", {"key": "hello"})[0] == 409
        and site("ai/own", {"key": "bad" + "x" * 35})[0] == 409
        and seen == ["bad" + "x" * 35]
    )
    assert site("ai/own", {"key": good})[1] == {"end": "gggg"}
    s = site("state")[1]
    assert (
        s["ai"]["own"]["end"] == "gggg"
        and good not in json.dumps(s)
        and s["ai"]["name"] == "your own Gemini key"
    )
    raw = b"".join(p.read_bytes() for p in site.root.rglob("journal.db*"))
    assert good.encode() not in raw
    wait(site)
    assert good not in sent(URL)
    folder = site.room.name(GUEST)
    site.room.shut(f"homes/{folder}")
    assert (
        site("state")[1]["ai"]["own"]["end"] == "gggg"
        and site("ai/own", {})[1] == {"end": ""}
        and not site("state")[1]["ai"]["there"]
    )


def test_a_key_typed_in_the_tour_is_kept_at_home(site, monkeypatch):
    from marley import ownai

    monkeypatch.setattr(ownai, "Http", lambda base, headers: lambda *a, **k: {"models": []})
    good = "AIza" + "t" * 35
    tour = {"X-Marley-World": "tour"}
    assert not site("state", **tour)[1]["ai"]["there"] and site(
        "ai/own", {"key": good}, **tour
    ) == (200, {"end": "tttt"})
    s = site("state", **tour)[1]["ai"]
    assert (
        s["there"]
        and s["on"]
        and not s["own"]["end"]
        and site("state")[1]["ai"]["own"]["end"] == "tttt"
    )


def test_the_wrong_word_still_finds_the_right_thing_and_asks_first(pine, tmp_path):
    m = home(pine, tmp_path)
    m.do(
        "create",
        "desk:event",
        {"title": "Orthodontist", "start": "2027-01-04 09:00", "end": "2027-01-04 10:00"},
    )
    ref = m.apps["desk"].list("event")[0]["ref"]
    m.mind.things_like = lambda t: [(0.52, ref), (0.2, "desk:task:x")]
    m.mind.online = True
    p = m.propose("cancel the braces appointment")
    assert (
        p["status"] == "waiting"
        and not p["sure"]
        and p["said"].startswith("I think you mean Orthodontist.")
        and p["changes"][0]["op"] == "remove"
    )
    m.mind.things_like = lambda t: [(0.1, ref)]
    assert not m.propose("cancel the braces appointment")["changes"]


def test_an_old_home_is_locked_even_if_nobody_comes_back(site):
    folder = site.room.name(GUEST)
    old = Marley(site.root / "homes" / folder, practice=False, connected={})
    old.do("create", "desk:task", {"title": "Call Sam"})
    old.journal.db.close()
    site.room.written_to()
    assert (
        site.room.accounts.locked(folder)
        and b"Call Sam"
        not in b"".join(p.read_bytes() for p in (site.root / "homes" / folder).glob("journal.db*"))
        and tasks(site) == ["Call Sam"]
    )
    assert (
        site.room.accounts._one(
            "SELECT count(*) FROM lock WHERE home = ? AND by LIKE 'seat/%'", folder
        )[0]
        == 1
    )


def test_losing_the_servers_key_doesnt_lock_anyone_out(site, monkeypatch):
    add(site)
    site("account/up", {"email": "pat@example.com", "password": WORD})
    wait(site, cookie=site.held())
    site.web.shutdown()
    (site.root.parent / f".{site.root.name}-key").unlink()
    s = Site(site.root, monkeypatch, json.dumps({"pinecone": URL}))
    try:
        assert s("account/in", {"email": "pat@example.com", "password": WORD}, key=OTHER)[
            0
        ] == 200 and tasks(s, key=OTHER, cookie=s.held()) == ["Call Sam"]
    finally:
        s.web.shutdown()
