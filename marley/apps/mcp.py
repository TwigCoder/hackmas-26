from __future__ import annotations

import json

from ..world import PERMANENT, App, Refused


class Mcp(App):
    kinds = {"tool": {}, "call": {"create": PERMANENT}}

    def __init__(self, name: str, title: str, http, path: str = "/mcp"):
        self.name, self.title, self.http, self.path = name, title, http, path
        self.session, self._tools, self.n = {}, None, 0

    def rpc(self, method: str, params: dict | None = None, notify: bool = False):
        self.n += 1
        body = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            **({} if notify else {"id": self.n}),
        }
        text, headers = self.http(
            "POST",
            self.path,
            body,
            raw=True,
            headers={"Accept": "application/json, text/event-stream", **self.session},
        )
        sid = next((v for k, v in headers.items() if k.lower() == "mcp-session-id"), None)
        if sid:
            self.session["Mcp-Session-Id"] = sid
        if notify:
            return None
        rows = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")] or [
            text
        ]
        for row in rows:
            msg = json.loads(row)
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise Refused(f"{self.title}: {msg['error'].get('message', 'error')[:200]}")
                return msg["result"]
        raise Refused(f"{self.title} did not answer")

    @property
    def tools(self) -> dict[str, dict]:
        if self._tools is None:
            self.rpc(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "marley", "version": "2"},
                },
            )
            self.rpc("notifications/initialized", notify=True)
            self._tools, cursor = {}, None
            while True:
                page = self.rpc("tools/list", {"cursor": cursor} if cursor else {})
                self._tools.update({t["name"]: t for t in page["tools"]})
                cursor = page.get("nextCursor")
                if not cursor:
                    break
        return self._tools

    def reads(self, tool: str) -> bool:
        return bool(self.tools[tool].get("annotations", {}).get("readOnlyHint"))

    def call(self, tool: str, arguments: dict) -> str:
        out = self.rpc("tools/call", {"name": tool, "arguments": arguments})
        text = "\n".join(
            c.get("text", "") for c in out.get("content", []) if c.get("type") == "text"
        )
        if out.get("isError"):
            raise Refused(f"{self.title}: {text[:300]}")
        return text

    def list(self, kind, tool: str = "", **arguments):
        if not tool:
            return [
                {
                    "ref": self.ref("tool", n),
                    "name": n,
                    "text": t.get("description", "")[:300],
                    "reads": self.reads(n),
                    "input": t.get("inputSchema", {}),
                }
                for n, t in self.tools.items()
            ]
        if tool not in self.tools:
            raise Refused(f"{self.title} has no tool {tool}")
        if not self.reads(tool):
            raise Refused(
                f"{tool} may change something. Propose it as a create on {self.name}:call instead"
            )
        return [{"ref": self.ref("result", tool), "text": self.call(tool, arguments)[:20000]}]

    def read(self, ref):
        t = self.tools.get(self.tail(ref)[1])
        return {"name": t["name"], "text": t.get("description", "")} if t else None

    def create(self, kind, fields, key):
        if fields.get("tool") not in self.tools:
            raise Refused(f"{self.title} has no tool {fields.get('tool')}")
        self.call(fields["tool"], fields.get("arguments", {}))
        return self.ref("call", key)
