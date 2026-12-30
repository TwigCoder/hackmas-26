from __future__ import annotations

from ..world import PERMANENT, App


class Discord(App):
    name, title = "discord", "Discord"
    kinds = {"message": {"create": PERMANENT}}

    def __init__(self, http, channels: dict[str, str]):
        self.http, self.channels = http, channels

    def _id(self, channel):
        return self.channels.get(str(channel).lstrip("#"), channel)

    def list(self, kind, channel="", **query):
        out = []
        for name in [channel.lstrip("#")] if channel else self.channels:
            for m in self.http("GET", f"/api/v10/channels/{self._id(name)}/messages?limit=30"):
                out.append(
                    {
                        "ref": self.ref("message", self._id(name), m["id"]),
                        "channel": name,
                        "text": m["content"],
                        "from": m["author"]["username"],
                    }
                )
        return out

    def read(self, ref):
        _, channel, n = self.tail(ref)
        m = self.http("GET", f"/api/v10/channels/{channel}/messages/{n}")
        return {"channel": channel, "text": m["content"]}

    def create(self, kind, fields, key):
        channel = self._id(fields["channel"])
        m = self.http(
            "POST",
            f"/api/v10/channels/{channel}/messages",
            {
                "content": fields["text"][:2000],
                "nonce": key[:25],
                "enforce_nonce": True,
                "allowed_mentions": {"parse": []},
            },
        )
        return self.ref("message", channel, m["id"])
