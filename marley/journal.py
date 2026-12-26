"""The chain: an append-only, hash-linked record of everything Marley meant to do and did.

Nothing here is ever edited. What a link looks like now (done, undone, held) is worked
out by replaying its events, so a crash can lose at most the event being written.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

GENESIS = "0" * 64


class Broken(RuntimeError):
    """The journal does not match its own hashes."""


def canon(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(prev: str, seq: int, at: float, kind: str, link: str, body: dict) -> str:
    return hashlib.sha256(canon([prev, seq, at, kind, link, body]).encode()).hexdigest()


class Journal:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY, at REAL NOT NULL, kind TEXT NOT NULL, link TEXT NOT NULL,
                body TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS by_link ON events(link, seq);
            CREATE TABLE IF NOT EXISTS shelf (name TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        self.listeners: list = []

    # -- writing ------------------------------------------------------------------
    def head(self) -> tuple[int, str]:
        row = self.db.execute("SELECT seq, hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return (row["seq"], row["hash"]) if row else (0, GENESIS)

    def append(self, kind: str, link: str, body: dict) -> dict:
        with self.lock:
            seq, prev = self.head()
            event = {"seq": seq + 1, "at": round(time.time(), 3), "kind": kind, "link": link, "body": body, "prev": prev}
            event["hash"] = digest(prev, event["seq"], event["at"], kind, link, body)
            self._insert(event)
        for listener in self.listeners:
            listener(event)
        return event

    def _insert(self, e: dict) -> None:
        self.db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                        (e["seq"], e["at"], e["kind"], e["link"], canon(e["body"]), e["prev"], e["hash"]))

    def adopt(self, events: list[dict]) -> int:
        """Take back events this disk has lost. Each must continue the chain exactly."""
        with self.lock:
            added = 0
            for e in events:
                seq, prev = self.head()
                if e["seq"] != seq + 1 or e["prev"] != prev or e["hash"] != digest(
                        prev, e["seq"], e["at"], e["kind"], e["link"], e["body"]):
                    raise Broken(f"Event {e.get('seq')} does not continue the chain at {seq}")
                self._insert(e)
                added += 1
            return added

    # -- reading -------------------------------------------------------------------
    @staticmethod
    def _event(row) -> dict:
        return {**dict(row), "body": json.loads(row["body"])}

    def events(self, after: int = 0, link: str | None = None) -> list[dict]:
        with self.lock:
            if link is None:
                rows = self.db.execute("SELECT * FROM events WHERE seq > ? ORDER BY seq", (after,))
            else:
                rows = self.db.execute("SELECT * FROM events WHERE link = ? AND seq > ? ORDER BY seq", (link, after))
            return [self._event(r) for r in rows]

    def verify(self) -> int:
        prev, count = GENESIS, 0
        for e in self.events():
            count += 1
            if e["seq"] != count or e["prev"] != prev or e["hash"] != digest(prev, e["seq"], e["at"], e["kind"], e["link"], e["body"]):
                raise Broken(f"The chain is broken at event {e['seq']}")
            prev = e["hash"]
        return count

    def links(self) -> dict[str, dict]:
        """Every action, folded from its events."""
        out: dict[str, dict] = {}
        for e in self.events():
            if e["kind"] == "intended":
                out[e["link"]] = {"id": e["link"], "seq": e["seq"], "at": e["at"], "status": "intended",
                                  "aliases": [], **e["body"]}
            elif e["link"] in out:
                link = out[e["link"]]
                if e["kind"] in ("done", "undone", "failed", "unsure", "undoing", "rewound", "conflict", "stuck"):
                    link["status"] = {"undoing": "undoing", "conflict": "done", "stuck": "done"}.get(e["kind"], e["kind"])
                    link["last"] = e["at"]
                    link.pop("error", None)
                    link.update({k: v for k, v in e["body"].items() if k in ("ref", "post", "error", "kept", "restored", "reason", "trace", "recreated")})
        return out

    # -- small settings that are not history ------------------------------------------
    def get(self, name: str, default=None):
        with self.lock:
            row = self.db.execute("SELECT value FROM shelf WHERE name = ?", (name,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set(self, name: str, value) -> None:
        with self.lock:
            self.db.execute("INSERT INTO shelf VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                            (name, canon(value)))

    def names(self, prefix: str) -> list[str]:
        with self.lock:
            return [r["name"] for r in self.db.execute(
                "SELECT name FROM shelf WHERE name >= ? AND name < ? ORDER BY name", (prefix, prefix + "\uffff"))]

    def drop(self, name: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM shelf WHERE name = ?", (name,))


def new_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"
