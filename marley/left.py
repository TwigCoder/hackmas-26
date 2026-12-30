from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import quote

from . import alert, mailbox, outbox
from .apps.gateway import Unreachable
from .vault import Key, Wrong, canon
from .world import Refused

FILE = "left.box"


def _read(path: Path, by: Key) -> dict | None:
    try:
        return json.loads(by.open((path / FILE).read_bytes(), f"left/{path.name}"))
    except (OSError, Wrong, ValueError):
        return None


def _write(path: Path, by: Key, d: dict) -> None:
    new = path / (FILE + ".new")
    new.write_bytes(by.shut(canon(d), f"left/{path.name}"))
    os.chmod(new, 0o600)
    new.replace(path / FILE)


def drop(path: Path) -> None:
    (path / FILE).unlink(missing_ok=True)


def keep(m, path: Path, by: Key) -> None:
    if (
        not m.journal.get("leave")
        or not mailbox.get(m).get("inbox")
        or not mailbox.get(m).get("to")
        or m.stopped
    ):
        return drop(path)
    p, zone = mailbox.get(m), m.zone() or dt.timezone.utc

    def utc(t):
        return (t if t.tzinfo else t.replace(tzinfo=zone)).timestamp()

    out = (
        [
            {
                "at": utc(at),
                "key": hashlib.sha256(key.encode()).hexdigest()[:16],
                "mail": {
                    "to": [p["to"]],
                    "subject": subject,
                    "text": f"{words}\n\nOpen Marley to change it or tick it off.\nMarley",
                },
            }
            for at, key, subject, words, _ in alert.upcoming(m)[:200]
        ]
        if alert.ready(m)
        else []
    )
    out += [
        {"at": r["at"], "key": r["id"], "letter": True, "mail": outbox.message(m, r)}
        for r in outbox.waiting(m)
    ]
    d = {"inbox": p["inbox"], "rows": sorted(out, key=lambda r: r["at"]), "sent": {}}
    if _read(path, by) != d:
        _write(path, by, d)
    return None


def send(path: Path, by: Key, mail) -> tuple[int, float | None]:
    d = _read(path, by)
    if not d:
        return 0, None
    n, now = 0, time.time()
    for r in [r for r in d["rows"] if r["at"] <= now]:
        d["rows"].remove(r)
        late = not r.get("letter") and r["at"] < now - alert.GRACE.total_seconds()
        full = (
            sum(t > now - 86400 for t in d["sent"].values()) >= alert.MOST
            or r.get("letter")
            and not outbox.room_today()
        )
        if late or full:
            if r.get("letter"):
                d["sent"][r["key"]] = 0
            _write(path, by, d)
            continue
        d["sent"][r["key"]] = now
        _write(path, by, d)
        try:
            mail(
                "POST",
                f"/v0/inboxes/{quote(d['inbox'], safe='')}/messages/send",
                r["mail"],
                timeout=20,
            )
            n += 1
        except (Unreachable, Refused) as e:
            d["sent"][r["key"]] = 0
            print(f"Something left out wasn't sent: {str(e)[:120]}", flush=True)
            if not r.get("letter"):
                d["rows"].insert(0, r)
                del d["sent"][r["key"]]
            _write(path, by, d)
            break
    return n, min((r["at"] for r in d["rows"]), default=None)


def back(m, path: Path, by: Key) -> None:
    d = _read(path, by)
    if d and d["sent"]:
        a = alert.get(m)
        alert.put(
            m, sent={**a["sent"], **{k: t for k, t in d["sent"].items() if not k.startswith("o-")}}
        )
        for k, t in d["sent"].items():
            if k.startswith("o-"):
                outbox._mark(m, k, **({"status": "sent", "at": t} if t else {"status": "failed"}))
        _write(path, by, {**d, "sent": {}})


def now(room) -> dict:
    if hasattr(room, "put_out"):
        room.put_out()
    return {}
