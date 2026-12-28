"""Somebody's own Gemini key. It's tried once before it's kept, encrypted with their home's key, never copied to Pinecone,
and never shown again beyond its last four characters."""
from __future__ import annotations

import re
import time

from .ai import Gemini
from .apps.gateway import Http, Unreachable
from .world import Refused

WHERE, NAME = "https://generativelanguage.googleapis.com", "secret/gemini"


class Own(Gemini):
    name = "your own Gemini key"


def _engine(key: str) -> Own: return Own(Http(WHERE, {"x-goog-api-key": key}))


def load(m) -> None:
    got = m.journal.get(NAME); m.brain.mine = _engine(got["key"]) if got else None


def state(m) -> dict:
    got = m.journal.get(NAME); return {"end": got["key"][-4:] if got else ""}


def save(m, key) -> dict:
    key = str(key).strip()
    if not re.fullmatch(r"[\w.-]{30,120}", key): raise Refused("That doesn’t look like a Gemini key. Copy the whole key from Google’s page.")
    e = _engine(key)
    try: e.http("GET", "/v1beta/models?pageSize=1", timeout=10)
    except Unreachable as x: raise Refused("Google turned that key down. Check you copied all of it." if x.status in (400, 401, 403) else "I couldn’t reach Google to try that key. Try again in a minute.") from None
    m.journal.set(NAME, {"key": key, "at": time.time()}); m.brain.mine = e; m.journal.drop("ai_trouble"); m.journal.set("ai", True)
    return state(m)


def drop(m) -> dict:
    m.journal.drop(NAME); m.brain.mine = None; return state(m)
