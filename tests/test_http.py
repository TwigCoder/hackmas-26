import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def serve(tmp, port, **env):
    p = subprocess.Popen(
        [sys.executable, "-m", "marley", "serve"],
        cwd=ROOT,
        env={
            **os.environ,
            "PORT": str(port),
            "MARLEY_HOST": "127.0.0.1",
            "MARLEY_ROOT": str(tmp),
            "MARLEY_CHILD": "1",
            "MARLEY_MACHINE": "laptop",
            "MARLEY_CONNECTORS": '{"x":"http://127.0.0.1:1"}',
            **env,
        },
    )
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz")
            break
        except OSError:
            time.sleep(0.1)
    return p


def call(port, path, body=None, raw=None, **headers):
    r = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=raw if raw is not None else (json.dumps(body).encode() if body is not None else None),
        headers={k.replace("_", "-"): v for k, v in headers.items()},
    )
    try:
        with urllib.request.urlopen(r, timeout=20) as x:
            return x.status, x.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.fixture(scope="module")
def mine(tmp_path_factory):
    t = tmp_path_factory.mktemp("mine")
    p = serve(t, 8121)
    yield 8121, (t / "key").read_text(), t
    p.kill()


@pytest.fixture(scope="module")
def practice(tmp_path_factory):
    t = tmp_path_factory.mktemp("prac")
    p = serve(t, 8122, MARLEY_PRACTICE="1")
    yield 8122, t
    p.kill()


A, B = (
    {"X_Marley_Visitor": "a" * 32, "X_Marley_World": "pretend"},
    {"X_Marley_Visitor": "b" * 32, "X_Marley_World": "pretend"},
)


def test_yours_needs_the_key(mine):
    port, key, t = mine
    assert (t / "key").stat().st_mode & 0o77 == 0
    for h in ({}, {"X_Marley_Key": "nope"}, {"X_Marley_Key": "é"}, A):
        for path, body in (
            ("/api/state", None),
            ("/api/propose", {"commands": ["touch pwned"]}),
            ("/api/undo", {"ids": []}),
        ):
            assert call(port, path, body, **h)[0] == 401
    assert call(port, "/api/state", X_Marley_Key=key)[0] == 200


def test_yours_runs_commands_as_proposals(mine):
    port, key, t = mine
    code, out = call(port, "/api/propose", {"commands": ["echo hi > made"]}, X_Marley_Key=key)
    p = json.loads(out)
    assert (
        code == 200
        and p["changes"][0]["text"] == "Create the file made"
        and not (t / "marley/workspace/made").exists()
    )
    call(port, "/api/commit", {"id": p["id"]}, X_Marley_Key=key)
    assert (t / "marley/workspace/made").read_text() == "hi\n"


def test_visitors_cannot_run_commands(practice, tmp_path):
    port, t = practice
    flag = tmp_path / "pwned"
    for body in (
        {"commands": [f"touch {flag}"]},
        {"check": f"touch {flag}"},
        {"check": "x", "commands": [f"touch {flag}"], "folder": "/"},
        {"recipe": "day", "folder": f"$(touch {flag})"},
    ):
        code, out = call(port, "/api/propose", body, **A)
        assert code == 200 and json.loads(out)["race"]["check"] == "python3 manage.py report"
    assert not flag.exists()


def test_visitors_are_separate(practice):
    port, _ = practice
    p = json.loads(call(port, "/api/propose", {"goal": "note: only mine"}, **A)[1])
    assert call(port, "/api/commit", {"id": p["id"]}, **B)[0] == 409
    call(port, "/api/commit", {"id": p["id"]}, **A)
    texts = [
        [link["text"] for link in json.loads(call(port, "/api/state", **v)[1])["links"]]
        for v in (A, B)
    ]
    assert (
        "Create Home note: Only mine" in texts[0] and "Create Home note: Only mine" not in texts[1]
    )


def test_a_new_visitor_arrives_mid_morning(practice):
    s = json.loads(
        call(practice[0], "/api/state", X_Marley_Visitor="c" * 32, X_Marley_World="pretend")[1]
    )
    assert (
        {link["status"] for link in s["links"]} == {"done"}
        and {link["by"] for link in s["links"]} == {"marley"}
        and len(s["links"]) == 3
    )
    assert [p["goal"] for p in s["proposals"] if p["status"] == "partly"] == ["Morning mail"]


def test_giving_him_a_letter(practice):
    code, out = call(
        practice[0],
        "/api/give",
        {"name": "Pasted", "text": "Vet\nRex is booked in on 2027-03-04 at 10am."},
        **B,
    )
    assert code == 200 and json.loads(out)["goal"] == "Vet"
    assert (
        call(practice[0], "/api/give", {"name": "a.png", "data": "aGk=", "kind": "image/png"}, **B)[
            0
        ]
        == 409
    )
    assert call(practice[0], "/api/give", {"name": "x", "text": "y"})[0] == 401


def test_visitors_cannot_reach_outside_their_desk(practice):
    assert (
        call(
            practice[0],
            "/api/do",
            {"op": "create", "target": "files:file", "fields": {"path": "x", "content": "y"}},
            **A,
        )[0]
        == 409
    )
    assert (
        call(practice[0], "/api/trust", {"key": "files/file/create", "mode": "do"}, **A)[0] == 200
    )
    assert (
        call(practice[0], "/api/trust", {"key": "discord/message/create", "mode": "do"}, **A)[0]
        == 400
    )


@pytest.mark.parametrize(
    "path", ["/../marley/server.py", "/%2e%2e/key", "/key", "/app.js/../../key", "/.git/config"]
)
def test_no_stray_files(practice, path):
    assert call(practice[0], path)[0] == 404


@pytest.mark.parametrize("raw", [b"[]", b"{", b"null", b'{"id": 5}', b'{"id": {}}', b"\xff"])
def test_nonsense_is_refused_politely(practice, raw):
    for path in (
        "/api/commit",
        "/api/propose",
        "/api/undo",
        "/api/routines",
        "/api/recipes",
        "/api/rules",
        "/api/edit",
        "/api/answer",
        "/api/do",
        "/api/trust",
    ):
        assert call(practice[0], path, raw=raw, **A)[0] in (400, 409)


def test_bad_visitor_ids(practice):
    for v in ("", "../../etc", "A" * 32, "a" * 33):
        assert call(practice[0], "/api/state", X_Marley_Visitor=v)[0] == 401


def test_a_new_home_is_empty_lasting_and_yours(tmp_path):
    import hashlib

    H = {"X_Marley_Visitor": "e" * 32, "X_Marley_Lang": "en-GB", "X_Marley_Zone": "Europe/London"}

    def go(path, body=None, **k):
        code, out = call(8123, path, body, **(k or H))
        return code, json.loads(out)

    p = serve(tmp_path, 8123, MARLEY_PRACTICE="1")
    try:
        s = go("/api/state")[1]
        assert (
            not s["you"]["welcomed"]
            and not s["links"]
            and not s["proposals"]
            and not s["routines"]
            and not s["practice"]
            and s["home"]
        )
        assert go("/api/propose", {"commands": ["touch pwned"]})[0] == 409
        s = go(
            "/api/welcome",
            {
                "name": " Pat  Lee ",
                "people": [
                    {"name": "Leo", "birthday": "2018-05-04"},
                    {"name": "Gran", "birthday": "02-29"},
                    {"name": ""},
                ],
                "food": ["Vegan", "Nuts", "Lies"],
            },
        )[1]
        assert s["you"]["name"] == "Pat Lee" and sorted(x["name"] for x in s["desk"]["person"]) == [
            "Gran",
            "Leo",
        ]
        assert (
            s["desk"]["note"][0]["text"] == "We're vegan. Allergic to nuts."
            and not s["you"]["tour"]["over"]
        )
        assert go("/api/welcome", {"people": [{"name": "X", "birthday": "02-31"}]})[0] == 409
        assert not go("/api/state", X_Marley_Visitor="f" * 32)[1]["desk"]["person"]
        assert (
            not (tmp_path / "homes" / ("e" * 32)).exists()
            and (tmp_path / "homes" / hashlib.sha256(b"e" * 32).hexdigest()[:32]).exists()
        )
    finally:
        p.kill()
        p.wait()
    p = serve(tmp_path, 8123, MARLEY_PRACTICE="1")
    try:
        assert go("/api/state")[1]["you"]["name"] == "Pat Lee"
        saved = go("/api/export", {})[1]
        assert len(saved["person"]) == 2 and saved["history"]
        assert go("/api/erase", {})[0] == 200
        s = go("/api/state")[1]
        assert not s["you"]["welcomed"] and not s["desk"]["person"]
        codes = [call(8123, "/api/rules/drop", {"id": "x"}, **H)[0] for _ in range(125)]
        assert codes[0] != 429 and codes[-1] == 429
    finally:
        p.kill()


def test_a_crowd_at_the_door(tmp_path):
    import socket
    import time

    p = serve(tmp_path, 8124, MARLEY_PRACTICE="1")
    H = {"X_Marley_Visitor": "d" * 32}
    try:
        t, idle = time.time(), []
        for _ in range(150):
            c = socket.create_connection(("127.0.0.1", 8124))
            c.sendall(b"POST /api/do HTTP/1.1\r\nHost: x\r\nContent-Length: 1000\r\n\r\n{")
            idle.append(c)
        assert call(8124, "/api/state", **H)[0] == 200 and time.time() - t < 8
        for c in idle:
            c.close()
        assert call(8124, "/api/do", {"op": None, "target": None}, **H)[0] == 409
        assert (
            call(
                8124,
                "/api/do",
                {"op": "create", "target": "desk:task", "fields": {"title": "Buy\0 milk"}},
                **H,
            )[0]
            == 200
        )
        assert json.loads(call(8124, "/api/world", **H)[1])["desk"][0]["title"] == "Buy milk"
    finally:
        p.kill()


def test_the_page_for_judges(tmp_path):
    p = serve(tmp_path, 8125, MARLEY_PRACTICE="1")
    try:
        code, page = call(8125, "/overview.html")
        page = page.decode() if isinstance(page, bytes) else page
        assert code == 200 and 'href="/#tour"' in page and "Fly.io" in page and "Pinecone" in page
        for f in ("shot-letter.png", "shot-pinecone.png"):
            assert f in page and (ROOT / "web" / f).is_file()
        assert "overview.html" in (ROOT / "web" / "start.js").read_text()
    finally:
        p.kill()


def test_pinecone_stops_answering(tmp_path):
    import socket
    import time

    hole = socket.socket()
    hole.bind(("127.0.0.1", 0))
    hole.listen(50)
    at = hole.getsockname()[1]
    p = serve(
        tmp_path,
        8126,
        MARLEY_PRACTICE="1",
        MARLEY_CONNECTORS=json.dumps({"pinecone": f"http://127.0.0.1:{at}"}),
    )
    try:
        t = time.time()
        assert call(8126, "/api/state", X_Marley_Visitor="e" * 32)[0] == 200
        first = time.time() - t
        t = time.time()
        assert call(8126, "/api/state", X_Marley_Visitor="f" * 32)[0] == 200
        second = time.time() - t
        assert first < 15 and second < 2, (first, second)
    finally:
        p.kill()
        hole.close()
