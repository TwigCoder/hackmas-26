from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .vault import Key, Wrong

GENESIS = "0" * 64


class Broken(RuntimeError):
    pass


def canon(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(prev: str, seq: int, at: float, kind: str, link: str, body: dict) -> str:
    return hashlib.sha256(canon([prev, seq, at, kind, link, body]).encode()).hexdigest()


class Journal:
    def __init__(self, path: Path | str, key: Key | None = None):
        self.path, self.key = str(path), key
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY, at REAL NOT NULL, kind TEXT NOT NULL, link TEXT NOT NULL,
                body TEXT NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS by_link ON events(link, seq);
            CREATE TABLE IF NOT EXISTS shelf (name TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        self.listeners: list = []
        self.known: dict[str, str] = {}
        self.seen = -1
        if key:
            self._lock_up()

    def _lock_up(self) -> None:
        with self.lock:
            old = self.db.execute(
                "SELECT * FROM events WHERE typeof(body) = 'text' ORDER BY seq"
            ).fetchall()
            shelf = self.db.execute("SELECT * FROM shelf WHERE typeof(value) = 'text'").fetchall()
            if not old and not shelf:
                return
            self.db.execute("BEGIN IMMEDIATE")
            try:
                for r in old:
                    e = {**dict(r), "body": json.loads(r["body"])}
                    self.db.execute("DELETE FROM events WHERE seq = ?", (r["seq"],))
                    self._insert(e)
                    back = self._event(
                        self.db.execute(
                            "SELECT * FROM events WHERE seq = ?", (r["seq"],)
                        ).fetchone()
                    )
                    if back != e:
                        raise Broken(f"Event {r['seq']} didn't survive being locked")
                for r in shelf:
                    self.db.execute("DELETE FROM shelf WHERE name = ?", (r["name"],))
                    name, value = self._put(r["name"], r["value"])
                    self.db.execute("INSERT OR REPLACE INTO shelf VALUES (?,?)", (name, value))
                    if self._take(name, value) != (r["name"], r["value"]):
                        raise Broken("Something on the shelf didn't survive being locked")
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            self.db.execute("VACUUM")
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def _put(self, name: str, value: str) -> tuple[str, str | bytes]:
        if not self.key:
            return name, value
        tag = self.key.tag(f"shelf/{name}")
        return tag, self.key.shut(canon([name, value]), tag)

    def _take(self, tag: str, value) -> tuple[str, str]:
        if not self.key:
            return tag, value
        name, value = json.loads(self.key.open(value, tag))
        return name, value

    def _names(self) -> dict[str, str]:
        now = self.db.execute("PRAGMA data_version").fetchone()[0]
        if now != self.seen:
            self.known = {
                self._take(r["name"], r["value"])[0]: ""
                for r in self.db.execute("SELECT * FROM shelf")
            }
            self.seen = now
        return self.known

    def head(self) -> tuple[int, str]:
        row = self.db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        return ((e := self._event(row))["seq"], e["hash"]) if row else (0, GENESIS)

    def append(self, kind: str, link: str, body: dict) -> dict:
        with self.lock:
            seq, prev = self.head()
            event = {
                "seq": seq + 1,
                "at": round(time.time(), 3),
                "kind": kind,
                "link": link,
                "body": body,
                "prev": prev,
            }
            event["hash"] = digest(prev, event["seq"], event["at"], kind, link, body)
            self._insert(event)
        for listener in self.listeners:
            listener(event)
        return event

    def _insert(self, e: dict) -> None:
        if self.key:
            return void(
                self.db.execute(
                    "INSERT INTO events VALUES (?,?,?,?,?,?,?)",
                    (
                        e["seq"],
                        0,
                        "",
                        self.key.tag(f"link/{e['link']}"),
                        self.key.shut(canon(e), f"event/{e['seq']}"),
                        "",
                        "",
                    ),
                )
            )
        self.db.execute(
            "INSERT INTO events VALUES (?,?,?,?,?,?,?)",
            (e["seq"], e["at"], e["kind"], e["link"], canon(e["body"]), e["prev"], e["hash"]),
        )
        return None

    def adopt(self, events: list[dict]) -> int:
        with self.lock:
            added = 0
            for e in events:
                seq, prev = self.head()
                if (
                    e["seq"] != seq + 1
                    or e["prev"] != prev
                    or e["hash"] != digest(prev, e["seq"], e["at"], e["kind"], e["link"], e["body"])
                ):
                    raise Broken(f"Event {e.get('seq')} does not continue the chain at {seq}")
                self._insert(e)
                added += 1
            return added

    def _event(self, row) -> dict:
        if self.key:
            try:
                return json.loads(self.key.open(row["body"], f"event/{row['seq']}"))
            except Wrong as e:
                raise Broken(f"Event {row['seq']} can't be read with this key") from e
        return {**dict(row), "body": json.loads(row["body"])}

    def events(self, after: int = 0, link: str | None = None) -> list[dict]:
        with self.lock:
            if link is None:
                rows = self.db.execute("SELECT * FROM events WHERE seq > ? ORDER BY seq", (after,))
            else:
                rows = self.db.execute(
                    "SELECT * FROM events WHERE link = ? AND seq > ? ORDER BY seq",
                    (self.key.tag(f"link/{link}") if self.key else link, after),
                )
            return [self._event(r) for r in rows]

    def verify(self) -> int:
        prev, count = GENESIS, 0
        for e in self.events():
            count += 1
            if (
                e["seq"] != count
                or e["prev"] != prev
                or e["hash"] != digest(prev, e["seq"], e["at"], e["kind"], e["link"], e["body"])
            ):
                raise Broken(f"The chain is broken at event {e['seq']}")
            prev = e["hash"]
        return count

    def links(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for e in self.events():
            if e["kind"] == "intended":
                out[e["link"]] = {
                    "id": e["link"],
                    "seq": e["seq"],
                    "at": e["at"],
                    "status": "intended",
                    "aliases": [],
                    **e["body"],
                }
            elif e["link"] in out:
                link = out[e["link"]]
                if e["kind"] in (
                    "done",
                    "undone",
                    "failed",
                    "unsure",
                    "undoing",
                    "rewound",
                    "conflict",
                    "stuck",
                ):
                    link["status"] = {
                        "undoing": "undoing",
                        "conflict": "done",
                        "stuck": "done",
                    }.get(e["kind"], e["kind"])
                    link["last"] = e["at"]
                    link.pop("error", None)
                    link.update(
                        {
                            k: v
                            for k, v in e["body"].items()
                            if k
                            in (
                                "ref",
                                "post",
                                "error",
                                "kept",
                                "restored",
                                "reason",
                                "trace",
                                "recreated",
                            )
                        }
                    )
        return out

    def get(self, name: str, default=None):
        tag = self.key.tag(f"shelf/{name}") if self.key else name
        with self.lock:
            row = self.db.execute("SELECT value FROM shelf WHERE name = ?", (tag,)).fetchone()
        return json.loads(self._take(tag, row["value"])[1]) if row else default

    def set(self, name: str, value) -> None:
        tag, box = self._put(name, canon(value))
        with self.lock:
            self.db.execute(
                "INSERT INTO shelf VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value = excluded.value",
                (tag, box),
            )
            if self.key and self.seen != -1:
                self.known[name] = ""

    def names(self, prefix: str) -> list[str]:
        with self.lock:
            if self.key:
                return sorted(n for n in self._names() if n.startswith(prefix))
            return [
                r["name"]
                for r in self.db.execute(
                    "SELECT name FROM shelf WHERE name >= ? AND name < ? ORDER BY name",
                    (prefix, prefix + "\uffff"),
                )
            ]

    def drop(self, name: str) -> None:
        with self.lock:
            self.db.execute(
                "DELETE FROM shelf WHERE name = ?",
                (self.key.tag(f"shelf/{name}") if self.key else name,),
            )
            self.known.pop(name, None)


def plain(path: Path | str) -> bool:
    db = sqlite3.connect(path)
    try:
        return any(
            db.execute(f"SELECT 1 FROM {t} WHERE typeof({c}) = 'text' LIMIT 1").fetchone()
            for t, c in (("events", "body"), ("shelf", "value"))
        )
    except sqlite3.OperationalError:
        return False
    finally:
        db.close()


def void(_) -> None:
    return None


def new_id(prefix: str) -> str:
    return f"{prefix}{uuid.uuid4().hex[:12]}"
