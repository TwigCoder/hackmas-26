import json
import math
import random
import sqlite3

import pytest

from marley.journal import Broken, Journal
from marley.vault import Key, Wrong, from_word, master, stems


def raw(path):
    return b"".join(p.read_bytes() for p in path.parent.glob(path.name + "*"))


def test_a_box_only_opens_with_its_key_and_for_its_purpose():
    a, b = Key.new(), Key.new()
    box = a.shut_text("Leo is allergic to peanuts", "x")
    assert a.open_text(box, "x") == "Leo is allergic to peanuts" and "peanut" not in box
    for k, t, what in (
        (b, box, "x"),
        (a, box, "y"),
        (a, box[:-6] + "AAAAA=", "x"),
        (a, "nonsense", "x"),
        (a, "", "x"),
    ):
        with pytest.raises(Wrong):
            k.open_text(t, what)
    assert a.shut_text("same") != a.shut_text("same") and repr(a) == "Key(...)"


def test_turned_vectors_keep_their_distances_and_look_like_nothing():
    r = random.Random(1)
    a = [r.gauss(0, 1) for _ in range(1024)]
    b = [x + r.gauss(0, 0.6) for x in a]

    def cos(x, y):
        return sum(p * q for p, q in zip(x, y, strict=False)) / math.sqrt(
            sum(p * p for p in x) * sum(q * q for q in y)
        )

    k, j = Key.new(), Key.new()
    assert (
        abs(cos(a, b) - cos(k.turn(a), k.turn(b))) < 1e-5
        and abs(cos(a, k.turn(a))) < 0.15
        and abs(cos(k.turn(a), j.turn(a))) < 0.15
        and k.turn(a) == Key(k.raw).turn(a)
    )


def test_words_match_only_with_the_same_key():
    k, j = Key.new(), Key.new()
    assert k.words("The dentist's appointments") == k.words("dentist s appointment") and not set(
        k.words("milk eggs").split()
    ) & set(j.words("milk eggs").split())
    assert "ab-1234" in stems("Policy AB-1234") and "milk" not in k.words("milk")


def test_the_same_password_makes_the_same_key_anywhere():
    assert (
        from_word("A@b.co ", "three blue kettles").raw
        == from_word("a@b.co", "three blue kettles").raw
        != from_word("a@b.co", "three blue kettle").raw
    )


def test_nothing_readable_in_a_locked_journal(tmp_path):
    k = Key.new()
    j = Journal(tmp_path / "j.db", k)
    j.append("intended", "l-1", {"text": "Dentist for Leo"})
    j.append("done", "l-1", {"ref": "desk:event:1"})
    j.set("papers/peanut", {"text": "Peanut allergy"})
    j.set("papers/b", 2)
    j.set("name", "Pranav")
    assert (
        j.verify() == 2
        and j.names("papers/") == ["papers/b", "papers/peanut"]
        and j.links()["l-1"]["status"] == "done"
        and len(j.events(link="l-1")) == 2
    )
    seen = raw(tmp_path / "j.db")
    assert not any(
        w in seen for w in (b"Dentist", b"eanut", b"Pranav", b"papers", b"intended", b"l-1")
    )
    j.drop("papers/b")
    again = Journal(tmp_path / "j.db", k)
    assert (
        again.names("papers/") == ["papers/peanut"]
        and again.get("name") == "Pranav"
        and again.head() == j.head()
    )
    j.set("late", 1)
    assert "late" in again.names("")
    with pytest.raises((Broken, Wrong)):
        Journal(tmp_path / "j.db", Key.new()).get("name") or Journal(
            tmp_path / "j.db", Key.new()
        ).events()


def test_an_old_journal_is_locked_in_place_and_leaves_nothing_behind(tmp_path):
    p = tmp_path / "j.db"
    j = Journal(p)
    for n in range(60):
        j.append("intended", f"l-{n}", {"text": f"Secret dinner {n}", "x": "é" * 50})
        j.set(f"mind/fact/{n}", {"said": f"loves saffron {n}"})
    before, names = j.events(), j.names("")
    j.db.close()
    assert b"saffron" in raw(p)
    k = Key.new()
    j = Journal(p, k)
    assert (
        j.events() == before
        and j.names("") == names
        and j.verify() == 60
        and j.get("mind/fact/7") == {"said": "loves saffron 7"}
    )
    assert not any(w in raw(p) for w in (b"saffron", b"Secret dinner", b"mind/fact"))
    j.append("done", "l-1", {})
    assert Journal(p, k).verify() == 61


def test_a_journal_that_cant_be_locked_is_left_as_it_was(tmp_path, monkeypatch):
    p = tmp_path / "j.db"
    j = Journal(p)
    j.append("intended", "a", {"text": "x"})
    j.set("name", "Pat")
    j.db.close()
    monkeypatch.setattr(Journal, "_take", lambda *a: ("", ""))
    with pytest.raises(Broken):
        Journal(p, Key.new())
    monkeypatch.undo()
    j = Journal(p)
    assert j.get("name") == "Pat" and j.verify() == 1


def test_a_changed_event_is_noticed(tmp_path):
    k = Key.new()
    j = Journal(tmp_path / "j.db", k)
    [j.append("intended", f"l{n}", {"n": n}) for n in range(3)]
    j.db.execute("UPDATE events SET body = (SELECT body FROM events WHERE seq = 1) WHERE seq = 2")
    with pytest.raises(Broken):
        j.verify()


def test_the_servers_key_lives_outside_the_data(tmp_path, monkeypatch):
    monkeypatch.delenv("MARLEY_MASTER_KEY", raising=False)
    monkeypatch.delenv("MARLEY_KEY_FILE", raising=False)
    root = tmp_path / "state"
    root.mkdir()
    k = master(root)
    assert (
        master(root).raw == k.raw
        and not list(root.iterdir())
        and (tmp_path / ".state-key").stat().st_mode & 0o777 == 0o600
    )


def test_kept_vectors_are_blurred_but_still_line_up():
    r = random.Random(4)

    def cos(x, y):
        return sum(p * q for p, q in zip(x, y, strict=False)) / math.sqrt(
            sum(p * p for p in x) * sum(q * q for q in y)
        )

    def v():
        return [r.gauss(0, 1) for _ in range(1024)]

    a = v()
    k = Key.new()
    assert (
        k.turn(a, blur=True) != k.turn(a, blur=True)
        and 0.95 < cos(k.turn(a), k.turn(a, blur=True)) < 0.985
    )
    base = v()
    docs = [[x + y * s for x, y in zip(base, v(), strict=False)] for s in (0.4, 0.8, 1.2, 1.7, 2.4)]
    ask = k.turn(base)
    for _ in range(20):
        got = [cos(ask, k.turn(d, blur=True)) for d in docs]
        assert got == sorted(got, reverse=True)


def test_what_pinecones_models_dont_get_to_see():
    from marley.sealed import hidden

    assert (
        hidden(
            "Call (217) 555-0142 or write to pat@home.example about policy QX-48213, account 0012345678."
        )
        == "Call a number or write to an email address about policy a number, account a number."
    )
    same = "Rent is $1,450.00 on January 14, 2027 at 3:30pm, room 204, by 2027-01-14 or 01/14/2027. Bring 2 lunches."
    assert hidden(same) == same
