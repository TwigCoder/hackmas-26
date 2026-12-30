"""When this computer was asleep.

A frozen Sprite can't take notes, so it's worked out afterwards: this looks at the clock every second, and if a lot more
than a second has gone by, the machine was asleep in between. The time is also written down now and then, because after a
long sleep the memory is gone and this starts afresh. The page for judges draws it.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .memory import MemoryError_
from .sealed import SEARCH, VAULT, Rings

ASLEEP, KEEP = 12, 200  # seconds that count as a sleep, and how many to remember


class Pulse:
    def __init__(self, root: Path, start: bool = True):
        self.file, self.lock, self.seen = root / "naps.json", threading.Lock(), (0.0, None)
        try: self.since, self.naps = (d := json.loads(self.file.read_text()))["since"], d["naps"]
        except (OSError, ValueError, KeyError, TypeError): d, self.since, self.naps = {}, time.time(), []
        self.last, self.wrote = d.get("last") or time.time(), 0.0; self.beat()
        if start: threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        while True: time.sleep(1); self.beat()

    def beat(self) -> None:
        with self.lock:
            now, was = time.time(), self.last; self.last = now
            if now - was >= ASLEEP: self.naps = (self.naps + [[round(was, 1), round(now, 1)]])[-KEEP:]
            elif now - self.wrote < 8: return
            self.wrote = now; part = self.file.with_suffix(".part")
            try: part.write_text(json.dumps({"since": self.since, "last": now, "naps": self.naps})); part.replace(self.file)
            except OSError: pass

    def pinecone(self, url: str | None) -> dict | None:
        """How much is kept there and how long it took to say so. Asked at most once a minute, however many are looking."""
        if not url: return None
        with self.lock:
            at, got = self.seen
            if time.time() - at < 60: return got
            self.seen = (time.time(), got)
        r, out = Rings(url), {"pieces": 0, "homes": 0}
        try:
            for index in (SEARCH, VAULT):
                spaces = r.call("POST", f"/indexes/{index}/describe_index_stats", {}).get("namespaces") or {}
                out["pieces"] += sum(int(n.get("vectorCount", 0)) for n in spaces.values())
                if index == SEARCH: out["homes"] = len([n for n in spaces if n.startswith("h")])
            out["ms"] = r.calls[-1]["ms"]
        except MemoryError_: out = {"trouble": True}
        self.seen = (time.time(), out); return out

    def show(self, sprite: bool, url: str | None, services: list[str]) -> dict:
        self.beat(); return {"sprite": sprite, "now": time.time(), "since": self.since, "naps": self.naps[-60:], "pinecone": self.pinecone(url), "connectors": services}
