import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from marley.server import GUEST, Homes
from tests.test_http import call, serve

DAY = 86400


@pytest.fixture
def site(tmp_path):
    p = serve(tmp_path, 8163, MARLEY_PRACTICE="1", MARLEY_GUEST_HOURS="24")
    yield tmp_path
    p.kill()


def api(who, path, body=None, **more):
    status, said = call(8163, f"/api/{path}", body, X_Marley_Visitor=who * 32, **more)
    assert status == 200, said
    return json.loads(said)


def add(who, what="buy candles"):
    p = api(who, "propose", {"goal": what})
    api(
        who,
        "commit",
        {"id": p["id"], "chosen": [c["n"] for c in p["changes"]], "seal": p["seal"]},
    ) if p["status"] == "waiting" else None


def items(who):
    return [x["title"] for x in api(who, "state")["desk"]["item"]]


def age(site, who, days):
    mark = site / "homes" / Homes.name(who * 32) / GUEST
    os.utime(mark, (time.time() - days * DAY,) * 2)


def test_a_guest_home_lasts_a_day_after_the_last_visit(site):
    add("a")
    assert api("a", "state")["account"]["guest"] == 24
    age(site, "a", 0.9)
    assert items("a") == ["Candles"]
    age(site, "a", 1.1)
    assert items("a") == []


def test_a_forgotten_guest_home_is_cleared_without_a_visit(site):
    add("b")
    home = site / "homes" / Homes.name("b" * 32)
    age(site, "b", 1.1)
    for _ in range(60):
        if not home.exists():
            break
        time.sleep(1)
    assert not home.exists()


def test_many_requests_at_once_on_an_old_home(site):
    add("e")
    age(site, "e", 2)
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: items("e"), range(16)))
    assert got == [[]] * 16


def test_an_account_keeps_everything(site):
    add("c")
    status, _ = call(
        8163,
        "/api/account/up",
        {"email": "c@example.com", "password": "long enough word"},
        X_Marley_Visitor="c" * 32,
    )
    assert status == 200
    home = site / "homes" / Homes.name("c" * 32)
    if (home / GUEST).exists():
        age(site, "c", 9)
    time.sleep(25)
    assert (home / "journal.db").exists()


def test_homes_from_before_are_kept(site):
    add("d")
    home = site / "homes" / Homes.name("d" * 32)
    (home / GUEST).unlink()
    assert api("d", "state")["account"]["guest"] == 0
    assert items("d") == ["Candles"]
