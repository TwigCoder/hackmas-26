from __future__ import annotations

import datetime as dt
import json

from ..world import CLEAN, TRACE, App, Refused
from .mcp import Mcp


class Served(App):
    def __init__(self, http, path: str, clock):
        self.mcp, self.clock = (
            Mcp(self.name, self.title, http, path),
            clock,
        )

    def call(self, tool: str, **arguments) -> dict:
        out = self.mcp.rpc("tools/call", {"name": tool, "arguments": arguments})
        text = "\n".join(
            c.get("text", "") for c in out.get("content", []) if c.get("type") == "text"
        )
        if out.get("isError"):
            if "not found" in text.lower() or "404" in text:
                raise KeyError(tool)
            raise Refused(f"{self.title}: {text[:200]}")
        if out.get("structuredContent") is not None:
            return out["structuredContent"]
        try:
            return json.loads(text) if text.strip() else {}
        except ValueError:
            return {}


class Calendar(Served):
    name, title = "calendar", "Calendar"
    kinds = {"event": {"create": CLEAN, "update": CLEAN, "remove": CLEAN}}
    NAMES = {
        "title": "summary",
        "start": "startTime",
        "end": "endTime",
        "place": "location",
        "notes": "description",
    }

    def _local(self, t: dict) -> str:
        if t.get("date"):
            return t["date"] + " 00:00"
        at = dt.datetime.fromisoformat(t["dateTime"].replace("Z", "+00:00"))
        if at.tzinfo and self.clock():
            at = at.astimezone(self.clock())
        return f"{at:%Y-%m-%d %H:%M}"

    def _fields(self, e: dict) -> dict:
        return {
            "title": e.get("summary") or "Busy",
            "start": self._local(e["start"]),
            "end": self._local(e["end"]),
            "place": e.get("location") or "",
            "notes": e.get("description") or "",
        }

    def _out(self, fields: dict) -> dict:
        bad = set(fields) - set(self.NAMES)
        if bad:
            raise Refused(f"A calendar event has no {', '.join(sorted(bad))}")
        out = {
            self.NAMES[k]: v.replace(" ", "T") + ":00" if k in ("start", "end") else v
            for k, v in fields.items()
        }
        return {
            **out,
            "notificationLevel": "NONE",
            **(
                {"timeZone": str(self.clock())}
                if self.clock() and ("start" in fields or "end" in fields)
                else {}
            ),
        }

    def list(self, kind, days: int = 45, **query):
        now = dt.datetime.now(self.clock()).replace(tzinfo=None)
        got = self.call(
            "list_events",
            startTime=f"{now:%Y-%m-%dT00:00:00}",
            endTime=f"{now + dt.timedelta(days=int(days)):%Y-%m-%dT00:00:00}",
            pageSize=100,
            orderBy="startTime",
            **({"timeZone": str(self.clock())} if self.clock() else {}),
        )
        return [
            {"ref": self.ref("event", e["id"]), **self._fields(e)}
            for e in got.get("events", [])
            if e.get("status") != "cancelled"
        ]

    def read(self, ref):
        try:
            e = self.call("get_event", eventId=self.tail(ref)[1])
        except KeyError:
            return None
        return None if not e or e.get("status") == "cancelled" else self._fields(e)

    def create(self, kind, fields, key):
        return self.ref(
            "event",
            self.call(
                "create_event",
                **self._out({k: v for k, v in fields.items() if v != "" and v != []}),
            )["id"],
        )

    def find(self, kind, fields, key):
        return next(
            (
                e["ref"]
                for e in self.list("event", 400)
                if e["title"] == fields["title"] and e["start"] == fields["start"]
            ),
            None,
        )

    def update(self, ref, fields):
        self.call("update_event", eventId=self.tail(ref)[1], **self._out(fields))

    def remove(self, ref):
        self.call("delete_event", eventId=self.tail(ref)[1], notificationLevel="NONE")


class Mail(Served):
    name, title = "mail", "Gmail"
    kinds = {"thread": {"update": CLEAN}, "draft": {"create": TRACE}}
    LABEL = {"inbox": "INBOX", "unread": "UNREAD", "starred": "STARRED"}
    drifts = ("text", "unread")

    def _fields(self, t: dict) -> dict:
        m = t["messages"][-1]
        labels = {item for x in t["messages"] for item in x.get("labelIds", [])}
        return {
            "title": t["messages"][0].get("subject") or "(no subject)",
            "from": m.get("sender", ""),
            "date": m.get("date", ""),
            "text": (m.get("plaintextBody") or m.get("snippet") or "")[:12000],
            **{k: v in labels for k, v in self.LABEL.items()},
        }

    def list(self, kind, query: str = "in:inbox", **more):
        if kind != "thread":
            raise Refused("Drafts are in Gmail")
        got = self.call("search_threads", query=query, pageSize=30)
        return [
            {"ref": self.ref("thread", t["id"]), **self._fields(t)}
            for t in got.get("threads", [])
            if t.get("messages")
        ]

    def read(self, ref):
        kind, n = self.tail(ref)[:2]
        try:
            if kind == "draft":
                d = self.call("get_draft", draftId=n)
                return {
                    "to": ", ".join(d.get("toRecipients", [])),
                    "title": d.get("subject", ""),
                    "text": d.get("plaintextBody", ""),
                }
            return self._fields(self.call("get_thread", threadId=n, messageFormat="PLAIN_TEXT"))
        except KeyError:
            return None

    def update(self, ref, fields):
        bad = set(fields) - set(self.LABEL)
        if bad:
            raise Refused("Mail can only be archived, starred or marked read")
        for tool, on in (("label_thread", True), ("unlabel_thread", False)):
            ids = [self.LABEL[k] for k, v in fields.items() if bool(v) is on]
            if ids:
                self.call(tool, threadId=self.tail(ref)[1], labelIds=ids)

    def create(self, kind, fields, key):
        to = [t.strip() for t in str(fields.get("to", "")).split(",") if t.strip()]
        return self.ref(
            "draft",
            self.call(
                "create_draft", to=to, subject=fields.get("title", ""), body=fields.get("text", "")
            )["id"],
        )

    def remove(self, ref):
        self.call(
            "trash_message",
            messageId=self.call("get_draft", draftId=self.tail(ref)[1])["messageId"],
        )
