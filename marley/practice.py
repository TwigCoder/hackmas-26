"""A pretend GitHub, Linear and Discord. The real adapters talk to it, so what you see
in practice is the same code that runs against the real services."""
from __future__ import annotations

import datetime as dt
import re

from .apps.gateway import Unreachable
from .journal import Journal, new_id

REPO = "northpole/workshop"
SEED = [
    ("Sleigh firmware loops when the altimeter reads zero", ["bug", "urgent"], 2, "Happens on every rooftop. Restarting helps until the next one."),
    ("Gift tags print in the wrong time zone", ["bug", "urgent"], 1, "Anything west of Greenland gets yesterday's date."),
    ("Move the letter scanner off the 2009 laptop", ["ops"], 140, "It's the only machine with the driver."),
    ("Try a lighter wrapping paper", [], 97, "Samples are in the bottom drawer."),
    ("Grandma Claus's cookie recipe", ["keep"], 310, "Do not lose this again."),
    ("Reindeer rota for January", ["ops"], 4, "Dasher has asked for the first week off."),
    ("Replace the squeaky conveyor belt", ["ops"], 75, "Quote attached to the old ticket."),
]


class Practice:
    def __init__(self, journal: Journal):
        self.journal = journal
        if journal.get("practice") is None:
            self.reset()

    @property
    def data(self): return self.journal.get("practice")

    def save(self, d): self.journal.set("practice", d)

    def reset(self):
        today = dt.date.today()
        self.save({"n": 500, "comments": {}, "messages": [], "linear": {}, "issues": {str(i): {
            "number": i, "title": t, "body": b, "state": "open", "labels": [{"name": l} for l in labels], "assignees": [],
            "updated_at": f"{today - dt.timedelta(days=age)}T09:00:00Z", "comments": 0} for i, (t, labels, age, b) in enumerate(SEED, 41)}})

    @staticmethod
    def furnish(m) -> None:
        """Give a new visitor a morning that has already begun: one routine has run with
        what it's trusted to do, and one bigger job is waiting for a decision."""
        today = m.clock().date()
        day, later = today.isoformat(), (today + dt.timedelta(days=1)).isoformat()
        soon = min(m.clock().hour + 2, 22)
        for title in ("Ring the cocoa supplier", "Sign the January rota"):
            m.apps["desk"].create("task", {"title": title, "due": day}, new_id("k"))
        for d, title, a, b in ((day, "Cocoa tasting", f"{soon:02d}:00", f"{soon + 1:02d}:00"), (later, "Sleigh inspection with Dasher", "09:30", "10:30"), (later, "Rota meeting", "14:00", "14:30")):
            m.apps["desk"].create("event", {"title": title, "start": f"{d} {a}", "end": f"{d} {b}"}, new_id("k"))
        for k in ("github/issue/update", "desk/task/create"):
            m.trust.set(k, "do")
        m.add_routine("Morning tidy", {"at": "08:00"}, recipe="tidy")
        m.propose(recipe="tidy", goal="Morning tidy", origin="Morning tidy")
        m.propose(recipe="handoff", goal="Hand off before the holiday", origin="Holiday reminder")

    def meddle(self) -> str:
        """Someone else edits the most recently touched issue."""
        d = self.data
        i = max((x for x in d["issues"].values() if x["state"] == "open"), key=lambda x: x["updated_at"])
        i["title"] = i["title"].removesuffix(" (checked by Holly)") + " (checked by Holly)"
        if not any(l["name"] == "seen" for l in i["labels"]):
            i["labels"].append({"name": "seen"})
        i["updated_at"] = f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
        self.save(d)
        return i["title"]

    def github(self, method, path, body=None, headers=None, raw=False):
        d, path, query = self.data, path.split("?")[0], path
        now = f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%S.%fZ}"
        if path == "/user/repos":
            return [{"full_name": REPO}]
        m = re.fullmatch(r"/repos/[\w.-]+/[\w.-]+/issues(?:/(comments))?(?:/(\d+))?(/comments)?", path)
        if not m:
            raise Unreachable(f"{method} {path}", 404)
        is_comment, number, sub = m.groups()
        if is_comment:
            c = d["comments"].get(number)
            if not c:
                raise Unreachable("No such comment", 404)
            if method == "DELETE":
                del d["comments"][number]
                d["issues"][c["issue_url"].rsplit("/", 1)[1]]["comments"] -= 1
                return self.save(d)
            if method == "PATCH":
                c["body"] = body["body"]
                self.save(d)
            return c
        if sub:
            if method == "GET":
                return [c for c in d["comments"].values() if c["issue_url"].endswith("/" + number)]
            d["n"] += 1
            c = {"id": d["n"], "body": body["body"], "issue_url": f"https://api/issues/{number}"}
            d["comments"][str(d["n"])] = c
            d["issues"][number]["comments"] += 1
            d["issues"][number]["updated_at"] = now
            self.save(d)
            return c
        if number:
            if number not in d["issues"]:
                raise Unreachable("No such issue", 404)
            i = d["issues"][number]
            if method == "PATCH":
                i.update({k: ([{"name": n} for n in v] if k == "labels" else [{"login": n} for n in v] if k == "assignees" else v) for k, v in body.items()})
                i["updated_at"] = now
                self.save(d)
            return i
        if method == "POST":
            number = max(map(int, d["issues"])) + 1
            i = {"number": number, "title": body["title"], "body": body.get("body", ""), "state": "open", "comments": 0, "updated_at": now,
                 "labels": [{"name": n} for n in body.get("labels", [])], "assignees": [{"login": n} for n in body.get("assignees", [])]}
            d["issues"][str(number)] = i
            self.save(d)
            return i
        rows = list(d["issues"].values())
        return rows if "state=all" in query else [i for i in rows if i["state"] == "open"]

    TEAM = {"id": "team-1", "key": "ELF", "states": {"nodes": [{"id": "s1", "name": "Todo"}, {"id": "s2", "name": "In Progress"}, {"id": "s3", "name": "Done"}]}}

    def linear(self, method, path, body=None, headers=None, raw=False):
        q, v, d = body["query"], body["variables"], self.data
        states = {s["id"]: s["name"] for s in self.TEAM["states"]["nodes"]}
        show = lambda i: {**i, "state": {"id": i["stateId"], "name": states[i["stateId"]]}, "team": {"id": "team-1", "key": "ELF"}}
        if "teams {" in q: out = {"teams": {"nodes": [self.TEAM]}}
        elif "issueCreate" in q:
            i = v["input"]
            if i["id"] in d["linear"]:
                return {"errors": [{"message": "id already exists"}]}
            d["linear"][i["id"]] = {"id": i["id"], "identifier": f"ELF-{len(d['linear']) + 1}", "title": i["title"], "description": i.get("description", ""),
                                    "priority": i.get("priority", 0), "url": "", "trashed": False, "stateId": i.get("stateId", "s1")}
            self.save(d)
            out = {"issueCreate": {"issue": {"id": i["id"]}}}
        elif "issueUpdate" in q:
            d["linear"][v["id"]].update(v["input"])
            self.save(d)
            out = {"issueUpdate": {"success": True}}
        elif "issueDelete" in q:
            d["linear"][v["id"]]["trashed"] = True
            self.save(d)
            out = {"issueDelete": {"success": True}}
        elif "issue(id" in q:
            if v["id"] not in d["linear"]:
                return {"errors": [{"message": "Entity not found"}]}
            out = {"issue": show(d["linear"][v["id"]])}
        else: out = {"issues": {"nodes": [show(i) for i in d["linear"].values()]}}
        return {"data": out}

    def discord(self, method, path, body=None, headers=None, raw=False):
        d = self.data
        if method == "POST":
            d["n"] += 1
            d["messages"].append({"id": str(d["n"]), "content": body["content"], "author": {"username": "marley"}})
            self.save(d)
            return d["messages"][-1]
        tail = path.split("?")[0].rsplit("/", 1)[1]
        return next(m for m in d["messages"] if m["id"] == tail) if tail.isdigit() and "messages/" in path else d["messages"][::-1]
