"""How much Marley may do alone, one kind of action at a time.

Everything starts at "ask". When you have approved a kind of action several times and
never taken it back, he offers to do it himself. Undo one, and it goes back to "ask".
Actions that can't be undone never leave "ask".
"""
from __future__ import annotations

from .journal import Journal
from .world import CLEAN, App

EARNED = 5
PLAIN = {"desk/task/create": "Add reminders and tasks", "desk/task/update": "Change or tick off tasks", "desk/task/remove": "Delete tasks", "desk/event/create": "Add dates", "desk/event/update": "Move or change dates", "desk/event/remove": "Delete dates",
         "desk/note/create": "Keep notes", "desk/note/update": "Change notes", "desk/note/remove": "Delete notes", "mail/thread/update": "File emails", "mail/draft/create": "Write drafts", "calendar/event/create": "Add to the calendar", "calendar/event/update": "Move or change events", "calendar/event/remove": "Delete events",
         "desk/item/create": "Add to the shopping list", "desk/item/update": "Tick off shopping", "desk/item/remove": "Take off the shopping list", "desk/person/create": "Remember birthdays", "desk/person/update": "Change birthdays",
         "desk/person/remove": "Forget birthdays", "desk/bill/create": "Note down bills", "desk/bill/update": "Change bills", "desk/bill/remove": "Delete bills", "desk/spend/create": "Record spending", "desk/spend/update": "Change spending", "desk/spend/remove": "Delete spending", "letterbox/email/create": "Send emails"}
WORDS = {"create": "Create", "update": "Edit", "remove": "Delete"}


def key(c: dict) -> str:
    return f"{c['app']}/{c['kind']}/{c['op']}"


class Trust:
    def __init__(self, journal: Journal, apps: dict[str, App]):
        self.journal, self.apps = journal, apps

    def modes(self) -> dict[str, str]:
        return self.journal.get("trust", {})

    def set(self, k: str, mode: str) -> None:
        app, kind, op = k.split("/")
        undo = self.apps[app].kinds[kind][op]
        if mode not in ("ask", "do"):
            raise ValueError("Choose ask or do")
        if mode == "do" and undo != CLEAN:
            raise ValueError("Marley always asks before something he can't fully undo")
        self.journal.set("trust", {**self.modes(), k: mode})
        self.journal.set("declined", [d for d in self.journal.get("declined", []) if d != k])

    def decline(self, k: str) -> None:
        self.journal.set("declined", sorted({*self.journal.get("declined", []), k}))

    def slipped(self, links: list[dict]) -> list[str]:
        """Called with what was just undone. Returns the kinds he now asks about again."""
        modes, down = self.modes(), []
        for l in links:
            k = key(l)
            if modes.get(k) == "do":
                modes[k] = "ask"
                down.append(k)
        if down:
            self.journal.set("trust", modes)
        return down

    def alone(self, changes: list[dict]) -> list[int]:
        """Which changes need no one: trusted, unflagged, undoable, and resting only on
        others that are too."""
        modes, ok = self.modes(), set()
        for c in changes:
            if modes.get(key(c)) == "do" and not c["flags"] and c["undo"] == CLEAN and all(n in ok for n in c["needs"]):
                ok.add(c["n"])
        return sorted(ok)

    def table(self, links: list[dict]) -> list[dict]:
        modes, declined, out = self.modes(), self.journal.get("declined", []), []
        tally, asked, last = {}, {}, {}
        def suggested(run: str) -> bool:
            # What you asked for outright, or did yourself, says nothing about what you'd want done unasked.
            if run not in asked: asked[run] = run != "you" and not (self.journal.get(f"proposal/{run}") or {}).get("sure")
            return asked[run]
        for l in links:
            t = tally.setdefault(key(l), [0, 0, 0])
            if l["status"] == "done": t[0] += 1
            elif l["status"] == "undone": t[1] += 1
            # Only what came after the last regret counts towards an offer.
            if l["status"] == "undone": t[2] = 0
            elif l["status"] == "done" and l.get("by") == "you" and last.get(key(l)) != l["run"] and suggested(l["run"]):  # one yes, however many things it covered
                t[2] += 1; last[key(l)] = l["run"]
        for app in self.apps.values():
            for kind, ops in app.kinds.items():
                for op, undo in ops.items():
                    k = f"{app.name}/{kind}/{op}"
                    kept, undone, run = tally.get(k, [0, 0, 0])
                    mode = modes.get(k, "ask")
                    out.append({"key": k, "app": app.name, "title": app.title, "label": PLAIN.get(k, f"{WORDS[op]} {kind}s"), "undo": undo, "mode": mode,
                                "kept": kept, "undone": undone, "offer": mode == "ask" and undo == CLEAN and run >= EARNED and k not in declined})
        return out
