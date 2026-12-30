from __future__ import annotations

import datetime as dt
import json
import random
import re

from . import money as cash
from .apps.gateway import Unreachable
from .journal import Journal, new_id

REPO = "northpole/workshop"
SEED = [
    (
        "Sleigh firmware loops when the altimeter reads zero",
        ["bug", "urgent"],
        2,
        "Happens on every rooftop. Restarting helps until the next one.",
    ),
    (
        "Gift tags print in the wrong time zone",
        ["bug", "urgent"],
        1,
        "Anything west of Greenland gets yesterday's date.",
    ),
    (
        "Move the letter scanner off the 2009 laptop",
        ["ops"],
        140,
        "It's the only machine with the driver.",
    ),
    ("Try a lighter wrapping paper", [], 97, "Samples are in the bottom drawer."),
    ("Grandma Claus's cookie recipe", ["keep"], 310, "Do not lose this again."),
    ("Reindeer rota for January", ["ops"], 4, "Dasher has asked for the first week off."),
    ("Replace the squeaky conveyor belt", ["ops"], 75, "Quote attached to the old ticket."),
]


class Practice:
    def __init__(self, journal: Journal, home: bool = False):
        self.journal, self.home = journal, home
        if journal.get("practice") is None:
            self.reset()

    @property
    def data(self):
        return self.journal.get("practice")

    def save(self, d):
        self.journal.set("practice", d)

    def reset(self):
        today = dt.date.today()
        self.save(
            {
                "n": 500,
                "comments": {},
                "messages": [],
                "linear": {},
                "issues": {
                    str(i): {
                        "number": i,
                        "title": t,
                        "body": b,
                        "state": "open",
                        "labels": [{"name": line} for line in labels],
                        "assignees": [],
                        "updated_at": f"{today - dt.timedelta(days=age)}T09:00:00Z",
                        "comments": 0,
                    }
                    for i, (t, labels, age, b) in enumerate(SEED, 41)
                },
            }
        )

    def furnish_home(self, m) -> None:
        """Fill the example household."""
        now, today = m.clock(), m.clock().date()

        def on(n, clock=""):
            return (today + dt.timedelta(days=n)).isoformat() + (f" {clock}" if clock else "")

        def say(n):
            d = today + dt.timedelta(days=n)
            return f"{d:%A}, {d:%B} {d.day}" if m.us else f"{d:%A} {d.day} {d:%B}"

        weekday = next(n for n in range(18, 26) if (today + dt.timedelta(days=n)).weekday() == 2)
        money = "$" if m.us else "£"
        mail = [
            (
                "Oakfield School <office@oakfield.example>",
                "Class trip to the aquarium",
                f"Dear parents,\n\nThe class will visit the aquarium on {say(weekday)}, leaving at 9:15am and returning at 3:30pm.\n\nPlease return the permission slip by {say(weekday - 9)}. Children should bring a packed lunch, a rain jacket and a water bottle.\n\nThank you,\nMs Bell",
            ),
            (
                "Northern Energy <bills@northern.example>",
                "Your energy bill is ready",
                f"Your latest bill is ready to view. {money}84.20 is payable by {say(11)}.\n\nYour usage went up 12% compared with last month.",
            ),
            (
                "Bright Smiles <hello@brightsmiles.example>",
                "Dental check-up",
                f"This is a reminder of your check-up on {say(4)} at 4:40pm. Please call us if you need to change it.",
            ),
            (
                "MegaShop <offers@megashop.example>",
                "Last chance: 40% off everything",
                "Our biggest sale ends tonight. Shop now.\n\nUnsubscribe | View in browser",
            ),
            (
                "Cosy Sofas <news@cosysofas.example>",
                "The January newsletter",
                "Don't miss these deals on corner sofas.\n\nManage your preferences or unsubscribe",
            ),
            (
                "Aunt Bea <bea@family.example>",
                "Lovely to see you all",
                "Thank you for a wonderful day. The children have grown so much! Speak soon, love Bea",
            ),
        ]
        events = [
            ("Swimming club", on(1, "17:00"), on(1, "18:00")),
            ("Soccer in the park", on(2, "16:00"), on(2, "17:30")),
            ("Parent-teacher meeting", on(3, "17:30"), on(3, "19:00")),
            ("Weekend away, cabin booked", on(12, "10:00"), on(14, "16:00")),
        ]
        self.save(
            {
                **self.data,
                "mail": {
                    f"t{i}": {
                        "id": f"t{i}",
                        "messages": [
                            {
                                "id": f"m{i}",
                                "sender": a,
                                "subject": s,
                                "plaintextBody": b,
                                "snippet": b[:80],
                                "date": f"{now:%Y-%m-%dT%H:%M:%S}",
                                "labelIds": ["INBOX", "UNREAD"],
                            }
                        ],
                    }
                    for i, (a, s, b) in enumerate(mail)
                },
                "events": {
                    f"e{i}": {
                        "id": f"e{i}",
                        "summary": t,
                        "start": {"dateTime": a.replace(" ", "T") + ":00"},
                        "end": {"dateTime": b.replace(" ", "T") + ":00"},
                    }
                    for i, (t, a, b) in enumerate(events)
                },
                "drafts": {},
            }
        )
        desk = m.apps["desk"]
        birthday = today + dt.timedelta(days=9)
        desk.create(
            "person",
            {
                "name": "Grandma",
                "birthday": f"{birthday.year - 80}-{birthday:%m-%d}"
                if birthday.day != 29
                else f"{birthday:%m-%d}",
                "notes": "likes crosswords and good tea",
            },
            new_id("k"),
        )
        desk.create("task", {"title": "Call the plumber", "due": on(0)}, new_id("k"))
        for t in ("Milk", "Dish soap"):
            desk.create("item", {"title": t}, new_id("k"))
        for t, n, e, v in (
            ("Rent", 6, "month", 1450),
            ("Internet", 13, "month", 59.99),
            ("Netflix", 17, "month", 15.49),
            ("Car insurance", 24, "month", 112),
        ):
            desk.create(
                "bill",
                {"title": t, "amount": v, "currency": money, "due": on(n), "every": e},
                new_id("k"),
            )
        for t, n in (
            ("Return library books", 2),
            ("Take the trash out", 3),
            ("Renew the car registration", 16),
        ):
            desk.create(
                "task",
                {"title": t, "due": on(n), "every": "week" if "trash" in t else ""},
                new_id("k"),
            )
        self.spend(m, today, money)
        from . import papers, welcome

        letter = welcome.service(now, m.us)
        papers.keep(m, letter["name"], welcome.words(letter))
        first = next(n for n in range(10, 17) if (today + dt.timedelta(days=n)).weekday() == 1)
        desk.create(
            "event",
            {"title": letter["name"], "start": on(first, "09:00"), "end": on(first, "13:00")},
            new_id("k"),
        )
        for k in ("mail/thread/update", "desk/bill/create"):
            m.trust.set(k, "do")
        m.add_routine("Morning mail", {"at": "07:30"}, recipe="post")
        m.propose(recipe="post", goal="Morning mail", origin="Morning mail")

    def spend(self, m, today, symbol) -> None:
        rng, rows = random.Random(7), []
        for n in range(
            (today - (today.replace(day=1) - dt.timedelta(days=100)).replace(day=1)).days, 0, -1
        ):
            d = today - dt.timedelta(days=n)

            def pay(what, low, high):
                rows.append((d, what, round(rng.uniform(low, high), 2)))

            if d.weekday() == 5:
                pay("Harvest Grocery", 78, 142)
            if d.weekday() == 2:
                pay("Corner Market", 14, 38)
            if d.weekday() == 4 and rng.random() < 0.8:
                pay(rng.choice(("Luna Pizza", "Thai Garden Restaurant", "Bluebird Diner")), 28, 74)
            if d.weekday() < 5 and rng.random() < 0.3:
                pay("Morning Star Coffee", 4, 9)
            for gap, what, low, high in (
                (11, "Riverside Gas Station", 34, 52),
                (23, "Maple Shoes", 25, 120),
                (29, "Swim School", 60, 60),
                (37, "Greenway Pharmacy", 9, 34),
                (31, "Odeon Cinema", 24, 46),
                (90, "Skyline Airlines", 210, 330),
            ):
                if n % gap == 0:
                    pay(what, low, high)
            for day, what, v in (
                (1, "Rent", 1450),
                (8, "Internet", 59.99),
                (12, "Netflix", 15.49),
                (19, "Car Insurance", 112),
            ):
                if d.day == day:
                    rows.append((d, what, v))
        cash.keep(m, "Everyday account.csv", rows, symbol)

    def _mcp(self, tools):
        def http(method, path, body=None, headers=None, raw=False):
            if body["method"] != "tools/call":
                result = {}
            else:
                try:
                    result = {
                        "structuredContent": tools(
                            body["params"]["name"], body["params"]["arguments"]
                        )
                    }
                except KeyError as e:
                    result = {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Not found: {e}"}],
                    }
            return json.dumps({"jsonrpc": "2.0", "id": body.get("id"), "result": result}), {}

        return http

    @property
    def calendar(self):
        def tools(name, a):
            d = self.data
            ev = d["events"]

            def zone(t):
                return {"dateTime": t}

            if name == "list_events":
                rows = [
                    e
                    for e in ev.values()
                    if e["end"]["dateTime"] > a["startTime"]
                    and e["start"]["dateTime"] < a["endTime"]
                ]
                return {"events": sorted(rows, key=lambda e: e["start"]["dateTime"])}
            if name == "get_event":
                return ev[a["eventId"]]
            if name == "delete_event":
                gone = ev.pop(a["eventId"])
                self.save(d)
                return {**gone, "status": "cancelled"}
            if name == "create_event":
                d["n"] += 1
                e = ev[f"e{d['n']}"] = {
                    "id": f"e{d['n']}",
                    "summary": a["summary"],
                    "start": zone(a["startTime"]),
                    "end": zone(a["endTime"]),
                    "location": a.get("location", ""),
                    "description": a.get("description", ""),
                }
            elif name == "update_event":
                e = ev[a["eventId"]]
                for theirs, ours in (
                    ("summary", "summary"),
                    ("location", "location"),
                    ("description", "description"),
                ):
                    if ours in a:
                        e[theirs] = a[ours]
                for k, f in (("start", "startTime"), ("end", "endTime")):
                    if f in a:
                        e[k] = zone(a[f])
            else:
                raise KeyError(name)
            assert a["notificationLevel"] == "NONE", "someone would have been emailed"
            self.save(d)
            return e

        return self._mcp(tools)

    @property
    def gmail(self):
        def tools(name, a):
            d = self.data
            if name == "search_threads":
                return {
                    "threads": [
                        t for t in d["mail"].values() if "INBOX" in t["messages"][0]["labelIds"]
                    ]
                }
            if name == "get_thread":
                return d["mail"][a["threadId"]]
            if name in ("label_thread", "unlabel_thread"):
                m = d["mail"][a["threadId"]]["messages"][0]
                m["labelIds"] = sorted(
                    set(m["labelIds"]) | set(a["labelIds"])
                    if name == "label_thread"
                    else set(m["labelIds"]) - set(a["labelIds"])
                )
                self.save(d)
                return {}
            if name == "create_draft":
                d["n"] += 1
                r = d["drafts"][f"d{d['n']}"] = {
                    "id": f"d{d['n']}",
                    "messageId": f"x{d['n']}",
                    "subject": a["subject"],
                    "toRecipients": a["to"],
                    "plaintextBody": a["body"],
                }
                self.save(d)
                return r
            if name == "get_draft":
                return d["drafts"][a["draftId"]]
            if name == "trash_message":
                hit = next(k for k, v in d["drafts"].items() if v["messageId"] == a["messageId"])
                del d["drafts"][hit]
                self.save(d)
                return {}
            raise KeyError(name)

        return self._mcp(tools)

    def meddle(self) -> str:
        d = self.data
        if self.home:
            e = max(d["events"].values(), key=lambda x: int(x["id"][1:]))
            e["location"] = "Meet at the main gate"
            self.save(d)
            return e["summary"]
        i = max(
            (x for x in d["issues"].values() if x["state"] == "open"), key=lambda x: x["updated_at"]
        )
        i["title"] = i["title"].removesuffix(" (checked by Holly)") + " (checked by Holly)"
        if not any(item["name"] == "seen" for item in i["labels"]):
            i["labels"].append({"name": "seen"})
        i["updated_at"] = f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
        self.save(d)
        return i["title"]

    def github(self, method, path, body=None, headers=None, raw=False):
        d, path, query = self.data, path.split("?")[0], path
        now = f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%dT%H:%M:%S.%fZ}"
        if path == "/user/repos":
            return [{"full_name": REPO}]
        m = re.fullmatch(
            r"/repos/[\w.-]+/[\w.-]+/issues(?:/(comments))?(?:/(\d+))?(/comments)?", path
        )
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
                i.update(
                    {
                        k: (
                            [{"name": n} for n in v]
                            if k == "labels"
                            else [{"login": n} for n in v]
                            if k == "assignees"
                            else v
                        )
                        for k, v in body.items()
                    }
                )
                i["updated_at"] = now
                self.save(d)
            return i
        if method == "POST":
            number = max(map(int, d["issues"])) + 1
            i = {
                "number": number,
                "title": body["title"],
                "body": body.get("body", ""),
                "state": "open",
                "comments": 0,
                "updated_at": now,
                "labels": [{"name": n} for n in body.get("labels", [])],
                "assignees": [{"login": n} for n in body.get("assignees", [])],
            }
            d["issues"][str(number)] = i
            self.save(d)
            return i
        rows = list(d["issues"].values())
        return rows if "state=all" in query else [i for i in rows if i["state"] == "open"]

    TEAM = {
        "id": "team-1",
        "key": "ELF",
        "states": {
            "nodes": [
                {"id": "s1", "name": "Todo"},
                {"id": "s2", "name": "In Progress"},
                {"id": "s3", "name": "Done"},
            ]
        },
    }

    def linear(self, method, path, body=None, headers=None, raw=False):
        q, v, d = body["query"], body["variables"], self.data
        states = {s["id"]: s["name"] for s in self.TEAM["states"]["nodes"]}

        def show(i):
            return {
                **i,
                "state": {"id": i["stateId"], "name": states[i["stateId"]]},
                "team": {"id": "team-1", "key": "ELF"},
            }

        if "teams {" in q:
            out = {"teams": {"nodes": [self.TEAM]}}
        elif "issueCreate" in q:
            i = v["input"]
            if i["id"] in d["linear"]:
                return {"errors": [{"message": "id already exists"}]}
            d["linear"][i["id"]] = {
                "id": i["id"],
                "identifier": f"ELF-{len(d['linear']) + 1}",
                "title": i["title"],
                "description": i.get("description", ""),
                "priority": i.get("priority", 0),
                "url": "",
                "trashed": False,
                "stateId": i.get("stateId", "s1"),
            }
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
        else:
            out = {"issues": {"nodes": [show(i) for i in d["linear"].values()]}}
        return {"data": out}

    def discord(self, method, path, body=None, headers=None, raw=False):
        d = self.data
        if method == "POST":
            d["n"] += 1
            d["messages"].append(
                {"id": str(d["n"]), "content": body["content"], "author": {"username": "marley"}}
            )
            self.save(d)
            return d["messages"][-1]
        tail = path.split("?")[0].rsplit("/", 1)[1]
        return (
            next(m for m in d["messages"] if m["id"] == tail)
            if tail.isdigit() and "messages/" in path
            else d["messages"][::-1]
        )
