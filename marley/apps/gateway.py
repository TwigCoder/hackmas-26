"""HTTP through the Sprites gateway. Keys stay in Fly; this code never sees one."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request

ENV = "/.sprite/bin/sprite-env"


class Unreachable(RuntimeError):
    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


def connectors() -> dict[str, dict]:
    """Which connectors this Sprite may use, by provider."""
    if os.environ.get("MARLEY_CONNECTORS"):  # development: {"github": "http://..."}
        return {p: {"gateway_base_url": u} for p, u in json.loads(os.environ["MARLEY_CONNECTORS"]).items()}
    if not os.path.exists(ENV):
        return {}
    try:
        out = subprocess.run([ENV, "connectors", "list"], capture_output=True, text=True, timeout=30).stdout
        return {c["provider"]: c for c in json.loads(out).get("connections", []) if c.get("gateway_base_url")}
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return {}


class Http:
    """Callable as http(method, path, body). Only reads and idempotent writes retry."""

    def __init__(self, base: str, headers: dict | None = None):
        self.base, self.headers = base.rstrip("/"), headers or {}

    def __call__(self, method: str, path: str, body=None, headers: dict | None = None, raw: bool = False):
        data = None if body is None else json.dumps(body).encode()
        safe = method in ("GET", "PUT", "PATCH", "DELETE")
        wait = 0.5
        for attempt in range(4 if safe else 1):
            request = urllib.request.Request(self.base + path, data=data, method=method, headers={
                "Content-Type": "application/json", "User-Agent": "marley", **self.headers, **(headers or {})})
            try:
                with urllib.request.urlopen(request, timeout=60) as r:
                    text = r.read().decode()
                    return (text, dict(r.headers)) if raw else (json.loads(text) if text.strip() else None)
            except urllib.error.HTTPError as e:
                status, text = e.code, e.read().decode(errors="replace")
                if status not in (429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                status, text = 0, str(e)
            time.sleep(wait)
            wait *= 2
        raise Unreachable(f"{method} {path.split('?')[0]} answered {status}: {text[:200]}", status)
