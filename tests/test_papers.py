import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_http import call, serve

from marley import papers
from marley.core import Marley

LETTER = "Oakfield Primary\nDear parents\nScience Day is on Thursday 21 January from 9:15am to 3pm. Children should bring an old shirt and an empty plastic bottle.\nThe school gate closes at 9am, so please use the office entrance if you are late."


class Cloud:
    def __init__(self, rank):
        self.rank, self.asked = rank, 0

    def like(self, kind, q, n=14):
        return []

    def rerank(self, q, docs):
        self.asked += 1
        return self.rank(q, docs) if self.rank else None


@pytest.fixture
def m(tmp_path):
    m = Marley(tmp_path / "s", connected={})
    m.give("Pasted", LETTER)
    m.commit(m.propose("dentist on 9 March at 3pm")["id"])
    m.commit(m.propose("buy milk and eggs")["id"])
    return m


def test_answers_come_from_your_own_words(m):
    a = papers.ask(m, "Which entrance do we use if we're late?")
    assert (
        "office entrance" in a["answers"][0]["said"]
        and a["answers"][0]["title"] == "Oakfield Primary"
        and a["how"] == "words"
    )
    assert papers.ask(m, "when is the dentist?")["answers"][0]["kind"] == "date"
    assert papers.ask(m, "is milk on the list")["answers"][0]["kind"] == "list"
    for q in ("What is the capital of France?", "who is it?", "?", "x" * 5000):
        assert not papers.ask(m, q)["answers"], q


def test_the_reranker_decides_and_has_a_daily_limit(m, monkeypatch):
    c = Cloud(lambda q, docs: [0.9 if "Dentist" in d["error"] else 0.0 for d in docs])
    m.mind.cloud, m.mind.online = c, True
    a = papers.ask(m, "tooth person?")
    assert a["how"] == "meaning" and [x["title"] for x in a["answers"]] == ["Dentist"]
    c.rank = lambda q, docs: [0.001] * len(docs)
    assert not papers.ask(m, "capital of France")["answers"]
    monkeypatch.setattr(papers, "A_DAY", 2)
    assert papers.ask(m, "when is the dentist")["how"] == "words" and c.asked == 2


def test_forgetting_a_paper(m):
    m.give("Pasted", LETTER)
    assert len(papers.listed(m)) == 1
    papers.forget(m, papers.listed(m)[0]["id"])
    assert (
        not papers.listed(m)
        and not m.mind.all("paper")
        and not papers.ask(m, "Which entrance do we use?")["answers"]
    )


def test_a_lost_computer_comes_back_from_the_link(tmp_path):
    env = {"MARLEY_PRACTICE": "1", "MARLEY_CONNECTORS": '{"pinecone":"http://127.0.0.1:5199"}'}
    H = {"X_Marley_Visitor": "9" * 32, "X_Marley_Zone": "Europe/London", "X_Marley_Lang": "en-GB"}
    fake = subprocess.Popen(
        [sys.executable, str(Path(__file__).parent.parent / "scripts/fake_pinecone.py"), "5199"],
        env={**os.environ, "LAG": "0.1"},
    )
    time.sleep(1)

    def go(path, body=None, k=H):
        code, out = call(8127, path, body, **k)
        return code, json.loads(out)

    def synced():
        for _ in range(60):
            s = go("/api/state")[1]
            if s["pinecone"]["online"] and s["pinecone"]["copied"] >= s["head"][0]:
                break
            time.sleep(0.3)
        time.sleep(2.5)
        return s

    p = serve(tmp_path, 8127, **env)
    try:
        go("/api/welcome", {"name": "Pat", "people": [{"name": "Leo", "birthday": "05-04"}]})
        g = go("/api/give", {"name": "Pasted", "text": LETTER})[1]
        go("/api/commit", {"id": g["id"]})
        waiting = go("/api/propose", {"goal": "buy milk"})[1]
        before = synced()
        time.sleep(1)
        p.kill()
        p.wait()
        shutil.rmtree(tmp_path)
        tmp_path.mkdir()
        (tmp_path.parent / f".{tmp_path.name}-key").unlink()
        p = serve(tmp_path, 8127, **env)
        s = go("/api/state")[1]
        assert s["back"] and s["you"]["name"] == "Pat" and s["you"]["welcomed"]
        for k in before["desk"]:
            assert s["desk"][k] == before["desk"][k], k
        assert s["head"] == before["head"] and [x["title"] for x in s["papers"]] == [
            "Oakfield Primary"
        ]
        assert (
            waiting["id"] in [x["id"] for x in s["proposals"]]
            and go("/api/verify", {})[1]["events"] == before["head"][0]
        )
        assert (
            go("/api/undo", {"ids": [link["id"] for link in s["links"]]})[1]["results"][0]["status"]
            == "undone"
        )
        assert not go("/api/state", k={**H, "X_Marley_Visitor": "8" * 32})[1]["back"]
        synced()
        assert go("/api/erase", {})[0] == 200
        s = go("/api/state")[1]
        assert not s["you"]["welcomed"] and not s["back"]
        time.sleep(0.5)
        p.kill()
        p.wait()
        shutil.rmtree(tmp_path)
        tmp_path.mkdir()
        p = serve(tmp_path, 8127, **env)
        s = go("/api/state")[1]
        assert not s["you"]["welcomed"] and not s["papers"], "erased means erased everywhere"
    finally:
        p.kill()
        fake.kill()


def test_closing_a_home_while_it_connects_is_quiet(m):
    class Slow:
        def ensure_index(self):
            m.mind.cloud = None

    m.mind.cloud, m.mind.online = Slow(), False
    m.mind.run(lambda got: None)
    assert not m.mind.online


def test_whats_on_the_way_people_type_it(m):
    for q in (
        "whats on this week?",
        "what’s on this week",
        "What's due this week?",
        "am I free on Thursday?",
        "are we busy this weekend?",
        "anything on tomorrow?",
    ):
        assert "agenda" in papers.ask(m, q), q
    for q in (
        "am I allowed to bring the dog?",
        "what's on the shopping list?",
        "are we allowed to park there?",
    ):
        assert "agenda" not in papers.ask(m, q), q


def test_every_name_the_code_uses_exists():
    import builtins
    import pathlib
    import symtable

    for path in sorted((pathlib.Path(__file__).parent.parent / "marley").rglob("*.py")):
        source = path.read_text()
        top = symtable.symtable(source, str(path), "exec")
        known = (
            {s.get_name() for s in top.get_symbols() if s.is_assigned() or s.is_imported()}
            | set(dir(builtins))
            | {"__file__", "__name__", "__path__"}
        )

        def walk(t):
            for s in t.get_symbols():
                if s.is_global() and s.is_referenced() and not s.is_declared_global():
                    assert s.get_name() in known, f"{path.name}: {s.get_name()} in {t.get_name()}"
            for c in t.get_children():
                walk(c)

        for c in top.get_children():
            walk(c)
