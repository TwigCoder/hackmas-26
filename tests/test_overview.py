import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from marley import journal, memory, pulse, say
from marley.vault import Key, stems
from tests.test_http import serve

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "web/overview.html").read_text()


def test_everything_it_points_at_exists():
    for name in re.findall(r"blob/main/([\w/.]+)", PAGE):
        assert (ROOT / name).is_file(), name
    for name in re.findall(r'(?:src|poster)="([\w.-]+)"', PAGE):
        assert (ROOT / "web" / name).is_file(), name
    for name in re.findall(r'href="#([\w-]+)"', PAGE):
        assert f'id="{name}"' in PAGE, name
    assert 'href="/#tour"' in PAGE


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_its_lock_and_its_history_are_the_real_ones():
    raw, text = (
        bytes(range(32)),
        "Leo’s class is now nut-free, so no peanut butter on 01/15. Café costs $18.",
    )
    js = """const fs = require('fs'); global.window = global; global.document = { addEventListener() {} }; eval(fs.readFileSync('web/overview.js', 'utf8'));
      (async () => { const p = window.marleyParts, r = await p.lock(Uint8Array.from(Array(32).keys()), process.argv[1], 'line-1');
      const e = { prev: '0'.repeat(64), seq: 1, at: 1799900000.5, kind: 'intended', link: 'l-1', body: { z: 1, text: 'Grandma’s visit', a: [2, { d: 1, c: 2 }] } };
      console.log(JSON.stringify({ tag: r.tag, box: r.box, words: r.words, hash: await p.digest(e) })); })();"""
    got = json.loads(
        subprocess.run(
            ["node", "-e", js, text], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
    )
    k = Key(raw)
    assert got["tag"] == k.tag("line-1") and k.open_text(got["box"], got["tag"]) == text
    assert [t for _, t in got["words"] if t] == k.words(text).split() and len(stems(text)) > 8
    assert got["hash"] == journal.digest(
        "0" * 64,
        1,
        1799900000.5,
        "intended",
        "l-1",
        {"text": "Grandma’s visit", "a": [2, {"c": 2, "d": 1}], "z": 1},
    )


def test_a_sleep_is_noticed_afterwards(tmp_path, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(pulse.time, "time", lambda: now[0])
    p = pulse.Pulse(tmp_path, start=False)
    for _ in range(20):
        now[0] += 1
        p.beat()
    assert p.naps == []
    now[0] += 254.8
    p.beat()
    assert p.naps == [[1020.0, 1274.8]]
    now[0] += 3600
    assert pulse.Pulse(tmp_path, start=False).naps[-1] == [
        1274.8,
        4874.8,
    ]


def test_live_and_the_film(tmp_path):
    p = serve(tmp_path, 8129, MARLEY_PRACTICE="1")
    U = "http://127.0.0.1:8129"
    try:
        d = json.load(urllib.request.urlopen(U + "/api/live"))
        assert (
            set(d) == {"sprite", "now", "since", "naps", "pinecone", "connectors"}
            and d["naps"] == []
        )
        r = urllib.request.urlopen(
            urllib.request.Request(U + "/film.mp4", headers={"Range": "bytes=100-199"})
        )
        size = (ROOT / "web/film.mp4").stat().st_size
        assert (
            r.status == 206
            and len(r.read()) == 100
            and r.headers["Content-Range"] == f"bytes 100-199/{size}"
        )
        r = urllib.request.urlopen(U + "/film.mp4")
        assert r.status == 200 and len(r.read()) == size
        with pytest.raises(urllib.error.HTTPError, match="416"):
            urllib.request.urlopen(
                urllib.request.Request(U + "/film.mp4", headers={"Range": f"bytes={size}-"})
            )
    finally:
        p.kill()


def test_pinecone_is_warmed_when_the_sprite_wakes(tmp_path):
    p = pulse.Pulse(tmp_path, start=False, url="http://pinecone")
    assert not p.beat()
    p.last -= pulse.ASLEEP + 5
    assert p.beat()


def test_a_slow_pinecone_holds_up_a_new_home_once(monkeypatch):
    tries = []

    def slow(*a, **k):
        tries.append(k["timeout"])
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", slow)
    m = memory.Memory("http://slow", "x")
    m.quick = True
    for _ in range(2):
        with pytest.raises(memory.MemoryError_):
            m.call("GET", "/")
    assert tries == [3]
    memory.Memory.down.pop("http://slow")


def test_costs_keep_their_currency():
    assert say.symbol_in("El coste es de 15 euros") == "€"
    assert say.symbol_in("lift 20 pounds of sand for $5", "for $5") == "$"
    assert say.costs("Museum trip cost", "€", 15) == "Museum trip costs €15.00"
