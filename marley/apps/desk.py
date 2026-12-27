"""Marley's own desk: tasks, events, notes, shopping, bills and birthdays. Works with nothing connected."""
from __future__ import annotations

from ..journal import Journal
from ..world import CLEAN, App, Refused

ALL = {"create": CLEAN, "update": CLEAN, "remove": CLEAN}
SHAPE = {"task": {"title": "", "done": False, "due": "", "notes": ""},
         "event": {"title": "", "start": "", "end": "", "place": "", "notes": "", "with": []},
         "note": {"title": "", "text": ""},
         "item": {"title": "", "got": False, "for": ""},
         "bill": {"title": "", "amount": 0, "currency": "", "due": "", "every": "", "paid": False},
         "person": {"name": "", "birthday": "", "notes": ""}}


class Desk(App):
    name, title = "desk", "Home"
    local = True
    kinds = {"task": ALL, "event": ALL, "note": ALL, "item": ALL, "bill": ALL, "person": ALL}

    def __init__(self, journal: Journal):
        self.db = journal

    def _name(self, ref: str) -> str:
        return "desk/" + "/".join(self.tail(ref))

    def _shape(self, kind: str, fields: dict, base: dict) -> dict:
        extra = set(fields) - set(SHAPE[kind])
        if extra:
            raise Refused(f"A {kind} has no {', '.join(sorted(extra))}. It has: {', '.join(SHAPE[kind])}")
        return {**base, **fields}

    def list(self, kind, **query):
        rows = [{"ref": self.ref(kind, n.rsplit("/", 1)[1]), **self.db.get(n)} for n in self.db.names(f"desk/{kind}/")]
        return [r for r in rows if all(r.get(k) == v for k, v in query.items())]

    def read(self, ref):
        return self.db.get(self._name(ref))

    def create(self, kind, fields, key):
        self.db.set(f"desk/{kind}/{key}", self._shape(kind, fields, SHAPE[kind]))
        return self.ref(kind, key)

    def find(self, kind, fields, key):
        return self.ref(kind, key) if self.db.get(f"desk/{kind}/{key}") is not None else None

    def update(self, ref, fields):
        self.db.set(self._name(ref), self._shape(self.tail(ref)[0], fields, self.read(ref)))

    def remove(self, ref):
        self.db.drop(self._name(ref))
