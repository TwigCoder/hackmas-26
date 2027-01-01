from __future__ import annotations

import contextlib
import json
import threading
import time
from pathlib import Path

from .memory import MemoryError_
from .sealed import SEARCH, VAULT, Indexes, Rings

ASLEEP, KEEP = 12, 200


class Pulse:
    def __init__(self, root: Path, start: bool = True, url: str | None = None):
        self.file, self.lock, self.seen = root / "naps.json", threading.Lock(), (0.0, None)
        try:
            self.since, self.naps = (d := json.loads(self.file.read_text()))["since"], d["naps"]
        except (OSError, ValueError, KeyError, TypeError):
            d, self.since, self.naps = {}, time.time(), []
        self.last, self.wrote, self.url = d.get("last") or time.time(), 0.0, url
        self.beat()
        if start:
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        self.warm()
        while True:
            time.sleep(1)
            if self.beat():
                self.warm()

    def warm(self) -> None:
        if self.url:
            threading.Thread(target=self._warm, daemon=True).start()

    def _warm(self) -> None:
        # Pinecone takes about 15 seconds to answer its first read after a quiet spell.
        for index in (VAULT, SEARCH):
            with contextlib.suppress(MemoryError_):
                Indexes(self.url, "keys").call(
                    "POST", f"/indexes/{index}/namespaces/keys/documents/fetch", {"ids": ["warm"]}
                )
        Indexes.down.pop(self.url, None)

    def beat(self) -> bool:
        with self.lock:
            now, was = time.time(), self.last
            self.last = now
            woke = now - was >= ASLEEP
            if woke:
                self.naps = (self.naps + [[round(was, 1), round(now, 1)]])[-KEEP:]
            elif now - self.wrote < 8:
                return False
            self.wrote = now
            part = self.file.with_suffix(".part")
            try:
                part.write_text(json.dumps({"since": self.since, "last": now, "naps": self.naps}))
                part.replace(self.file)
            except OSError:
                pass
            return woke

    def pinecone(self, url: str | None) -> dict | None:
        if not url:
            return None
        with self.lock:
            at, got = self.seen
            if time.time() - at < 60:
                return got
            self.seen = (time.time(), got)
        r, out = Rings(url), {"pieces": 0, "homes": 0}
        try:
            for index in (SEARCH, VAULT):
                spaces = (
                    r.call("POST", f"/indexes/{index}/describe_index_stats", {}).get("namespaces")
                    or {}
                )
                out["pieces"] += sum(int(n.get("vectorCount", 0)) for n in spaces.values())
                if index == SEARCH:
                    out["homes"] = len([n for n in spaces if n.startswith("h")])
            out["ms"] = r.calls[-1]["ms"]
        except MemoryError_:
            out = {"trouble": True}
        self.seen = (time.time(), out)
        return out

    def show(self, sprite: bool, url: str | None, services: list[str]) -> dict:
        self.beat()
        return {
            "sprite": sprite,
            "now": time.time(),
            "since": self.since,
            "naps": self.naps[-60:],
            "pinecone": self.pinecone(url),
            "connectors": services,
        }
