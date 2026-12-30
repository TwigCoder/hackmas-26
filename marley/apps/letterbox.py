from __future__ import annotations

from urllib.parse import quote

from ..world import PERMANENT, App, Refused


class Letterbox(App):
    name, title = "letterbox", "Letterbox"
    kinds = {"letter": {}, "email": {"create": PERMANENT}}

    def __init__(self, http):
        self.http, self._inbox = http, None

    @property
    def inbox(self) -> str:
        if self._inbox is None:
            rows = self.http("GET", "/v0/inboxes").get("inboxes", [])
            if not rows:
                raise Refused("Create an inbox in AgentMail first")
            self._inbox = rows[0]["inbox_id"]
        return self._inbox

    def _path(self, tail=""):
        return f"/v0/inboxes/{quote(self.inbox, safe='')}/messages{tail}"

    @staticmethod
    def _fields(m):
        return {
            "title": m.get("subject") or "(no subject)",
            "from": m.get("from", ""),
            "text": (m.get("text") or m.get("extracted_text") or m.get("preview") or "")[:12000],
            "unread": "unread" in m.get("labels", ["unread"]),
        }

    def list(self, kind, **query):
        return [
            {"ref": self.ref("letter", quote(m["message_id"], safe="")), **self._fields(m)}
            for m in self.http("GET", self._path("?limit=30")).get("messages", [])
            if "sent" not in m.get("labels", [])
        ]

    def read(self, ref):
        return self._fields(self.http("GET", self._path("/" + self.tail(ref)[1])))

    def create(self, kind, fields, key):
        to = [t.strip() for t in str(fields.get("to", "")).split(",") if t.strip()]
        if not to:
            raise Refused("Who is it to?")
        return self.ref(
            "email",
            quote(
                self.http(
                    "POST",
                    self._path("/send"),
                    {"to": to, "subject": fields.get("title", ""), "text": fields.get("text", "")},
                )["message_id"],
                safe="",
            ),
        )
