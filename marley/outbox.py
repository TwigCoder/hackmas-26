from __future__ import annotations

import re
import secrets
import threading
import time

from . import mailbox
from .apps.gateway import Unreachable
from .vault import SECRETS
from .world import Refused

HOLD, A_DAY, EVERYONE = 600, 5, 40
ADDRESS = re.compile(r"[^\s@<>,;\"]+@[^\s@<>,;\"]+\.[a-zA-Z]{2,}")
_out: list[float] = []
_guard = threading.Lock()


def rows(m) -> list[dict]:
    return m.journal.get("outbox") or []


def _keep(m, all_: list[dict]) -> None:
    m.journal.set("outbox", all_[-40:])


def _mark(m, id_: str, **k) -> None:
    _keep(m, [{**r, **k} if r["id"] == id_ else r for r in rows(m)])


def waiting(m) -> list[dict]:
    return [r for r in rows(m) if r["status"] == "waiting"]


def can(m) -> bool:
    return (
        bool(m.mail and mailbox.get(m).get("inbox") and mailbox.get(m).get("to"))
        and not m.made_up
        and not m.trial
    )


def state(m) -> dict:
    return {
        "can": can(m),
        "rows": [
            {k: r[k] for k in ("id", "to", "subject", "status", "at")}
            for r in rows(m)
            if r["status"] == "waiting" or r["at"] > time.time() - 7 * 86400
        ][::-1][:8],
    }


def add(m, to: str, subject: str, body: str) -> dict:
    to, subject, body = to.strip(), " ".join(subject.split())[:200], body.strip()[:8000]
    if not can(m):
        raise Refused(
            "Add your own email address in Settings, under Mail, before I send anything for you. You’ll be copied in on it."
        )
    if m.stopped:
        raise Refused("Marley is paused. Turn it back on in Settings first.")
    if not ADDRESS.fullmatch(to) or len(to) > 200:
        raise Refused("Type the email address this should go to.")
    if not subject or len(body) < 10:
        raise Refused("It needs a subject and something in it first.")
    if gap := re.search(r"\[[^\]\n]{1,80}\]", f"{subject}\n{body}"):
        raise Refused(f"Fill in {gap[0]} first.")
    if SECRETS.search(body):
        raise Refused("There’s a key or a secret code in that, so I won’t send it.")
    now, had = time.time(), rows(m)
    if any(
        r["to"].lower() == to.lower()
        and r["subject"] == subject
        and r["body"] == body
        and r["status"] in ("waiting", "sent")
        and r["at"] > now - 86400
        for r in had
    ):
        raise Refused("You’ve already told me to send that one.")
    if sum(r["status"] in ("waiting", "sent") and r["at"] > now - 86400 for r in had) >= A_DAY:
        raise Refused(
            f"I can send {A_DAY} a day for you. You can still open this one in your own email."
        )
    r = {
        "id": "o-" + secrets.token_hex(5),
        "to": to,
        "subject": subject,
        "body": body,
        "at": now + HOLD,
        "status": "waiting",
    }
    _keep(m, [*had, r])
    return r


def stop(m, id_: str) -> dict:
    with m.posting:
        r = next((r for r in rows(m) if r["id"] == id_), None)
        if not r or r["status"] != "waiting":
            raise Refused("That one has already gone.")
        _mark(m, id_, status="stopped")
        return r


def message(m, r: dict) -> dict:
    you = mailbox.get(m)["to"]
    me = m.journal.get("fullname") or m.journal.get("name") or you
    return {
        "to": [r["to"]],
        "cc": [you],
        "reply_to": [you],
        "subject": r["subject"],
        "text": f"{r['body']}\n\n--\nSent for {me} by Marley. Replies go to {you}.",
    }


def room_today() -> bool:
    with _guard:
        _out[:] = [t for t in _out if t > time.time() - 86400]
        if len(_out) >= EVERYONE:
            return False
        _out.append(time.time())
        return True


def tick(m) -> int:
    n = 0
    if m.stopped or not can(m):
        return 0
    for r in waiting(m):
        if r["at"] > time.time():
            continue
        with m.posting:
            if not any(x["id"] == r["id"] for x in waiting(m)):
                continue
            if not room_today():
                _mark(m, r["id"], status="failed")
                continue
            # Marked before sending, so a crash can never send it twice.
            _mark(m, r["id"], status="sent", at=time.time())
            try:
                mailbox._call(m, "POST", mailbox._at(m, "/messages/send"), message(m, r))
                n += 1
            except (Unreachable, Refused) as e:
                _mark(m, r["id"], status="failed")
                print(f"A letter wasn't sent: {str(e)[:120]}", flush=True)
    return n
