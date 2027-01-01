from __future__ import annotations

import datetime as dt
import re

from ..journal import Journal
from ..money import GROUPS
from ..say import ALLOWED
from ..world import CLEAN, App, Refused

ALL = {"create": CLEAN, "update": CLEAN, "remove": CLEAN}
SHAPE = {
    "task": {
        "title": "",
        "done": False,
        "due": "",
        "time": "",
        "every": "",
        "until": "",
        "notes": "",
        "alert": "",
    },
    "event": {
        "title": "",
        "start": "",
        "end": "",
        "place": "",
        "notes": "",
        "with": [],
        "allday": False,
        "every": "",
        "until": "",
        "skip": [],
        "alert": "",
    },
    "note": {"title": "", "text": ""},
    "item": {"title": "", "got": False, "for": ""},
    "bill": {
        "title": "",
        "amount": 0,
        "currency": "",
        "due": "",
        "every": "",
        "paid": False,
        "alert": "",
    },
    "spend": {"title": "", "amount": 0, "currency": "", "date": "", "group": "Other"},
    "person": {"name": "", "birthday": "", "notes": ""},
}


def check(kind: str, fields: dict, whole: dict) -> None:

    def date(v, what="date"):
        try:
            return dt.date.fromisoformat(v)
        except (ValueError, TypeError):
            raise Refused(f"That isn't a real {what}.") from None

    main = "name" if kind == "person" else "title"
    if main in fields and not str(fields[main]).strip():
        raise Refused("Give it a name first.")
    if fields.get("due"):
        date(fields["due"])
    if kind == "spend" and "date" in fields:
        date(fields["date"])
    if kind == "spend" and "group" in fields and fields["group"] not in GROUPS:
        raise Refused("Choose a category.")
    if fields.get("until"):
        date(fields["until"])
    if fields.get("time") and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(fields["time"])):
        raise Refused("That isn't a real time.")
    if fields.get("alert") and not re.fullmatch(r"none|\d{1,5}", str(fields["alert"])):
        raise Refused("Choose when to be told.")
    if fields.get("every") and not ALLOWED.fullmatch(str(fields["every"])):
        raise Refused("I can't repeat something that often.")
    if (
        kind in ("bill", "spend")
        and "amount" in fields
        and not (isinstance(fields["amount"], (int, float)) and 0 <= fields["amount"] < 1e9)
    ):
        raise Refused("The amount should be a number.")
    if kind == "person" and fields.get("birthday"):
        if not re.fullmatch(r"(\d{4}-)?\d\d-\d\d", str(fields["birthday"])):
            raise Refused("That isn't a real birthday.")
        date(
            fields["birthday"] if len(fields["birthday"]) > 5 else "2028-" + fields["birthday"],
            "birthday",
        )
    if kind == "event" and ("start" in fields or "end" in fields):
        try:
            a, b = (dt.datetime.strptime(whole[k], "%Y-%m-%d %H:%M") for k in ("start", "end"))
        except (ValueError, TypeError):
            raise Refused("That isn't a real date and time.") from None
        if b < a:
            raise Refused("It can't end before it starts.")


class Desk(App):
    name, title = "desk", "Home"
    local = True
    kinds = {
        "task": ALL,
        "event": ALL,
        "note": ALL,
        "item": ALL,
        "bill": ALL,
        "spend": ALL,
        "person": ALL,
    }

    def __init__(self, journal: Journal):
        self.db = journal

    def _name(self, ref: str) -> str:
        return "desk/" + "/".join(self.tail(ref))

    def _shape(self, kind: str, fields: dict, base: dict) -> dict:
        extra = set(fields) - set(SHAPE[kind])
        if extra:
            raise Refused(
                f"A {kind} has no {', '.join(sorted(extra))}. It has: {', '.join(SHAPE[kind])}"
            )
        out = {**base, **fields}
        check(kind, fields, out)
        return out

    def list(self, kind, **query):
        rows = [
            {"ref": self.ref(kind, n.rsplit("/", 1)[1]), **self._whole(kind, self.db.get(n))}
            for n in self.db.names(f"desk/{kind}/")
        ]
        return [r for r in rows if all(r.get(k) == v for k, v in query.items())]

    @staticmethod
    def _whole(kind: str, row: dict | None) -> dict | None:
        return (
            None
            if row is None
            else {
                **{
                    k: list(v) if isinstance(v, list) else v for k, v in SHAPE.get(kind, {}).items()
                },
                **row,
            }
        )

    def read(self, ref):
        return self._whole(self.tail(ref)[0], self.db.get(self._name(ref)))

    def create(self, kind, fields, key):
        self.db.set(f"desk/{kind}/{key}", self._shape(kind, fields, SHAPE[kind]))
        return self.ref(kind, key)

    def find(self, kind, fields, key):
        return self.ref(kind, key) if self.db.get(f"desk/{kind}/{key}") is not None else None

    def update(self, ref, fields):
        self.db.set(self._name(ref), self._shape(self.tail(ref)[0], fields, self.read(ref)))

    def remove(self, ref):
        self.db.drop(self._name(ref))
