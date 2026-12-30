from __future__ import annotations

import json
import os
import re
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
    if os.environ.get("MARLEY_CONNECTORS"):
        return {
            p: {"gateway_base_url": u}
            for p, u in json.loads(os.environ["MARLEY_CONNECTORS"]).items()
        }
    if not os.path.exists(ENV):
        return {}
    try:
        out = subprocess.run(
            [ENV, "connectors", "list"], capture_output=True, text=True, timeout=30
        ).stdout
        return {
            c["provider"]: c
            for c in json.loads(out).get("connections", [])
            if c.get("gateway_base_url")
        }
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return {}


def setup_links() -> dict[str, str]:
    if not hasattr(setup_links, "found"):
        setup_links.found = {}
        if os.path.exists(ENV) and not os.environ.get("MARLEY_CONNECTORS"):
            try:
                out = json.loads(
                    subprocess.run(
                        [ENV, "connectors", "list"], capture_output=True, text=True, timeout=30
                    ).stdout
                )
                rows = [(c["provider"], c.get("setup_url")) for c in out.get("available", [])] + [
                    (c["provider"], c.get("manage_url")) for c in out.get("restricted", [])
                ]
                setup_links.found = {p: u for p, u in rows if str(u).startswith("https://fly.io/")}
            except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
                pass
    return setup_links.found


def google_paths(connector: dict) -> dict[str, str]:
    found = {"calendar": "/calendar/mcp/v1", "mail": "/gmail/mcp/v1"}
    said = json.dumps(connector).replace("\\/", "/")
    base = connector.get("gateway_base_url", "").rstrip("/")
    for path in re.findall(re.escape(base) + r"(/[\w./-]*mcp[\w./-]*)", said) if base else []:
        if "gmail" in path or "calendar" in path:
            found["mail" if "gmail" in path else "calendar"] = path.rstrip("/.")
            other, swap = (
                ("calendar", ("gmail", "calendar"))
                if "gmail" in path
                else ("mail", ("calendar", "gmail"))
            )
            if not re.search(re.escape(base) + r"/[\w./-]*" + swap[1], said):
                found[other] = path.rstrip("/.").replace(*swap)
    found.update(
        x.split("=", 1) for x in os.environ.get("MARLEY_GOOGLE", "").split(",") if "=" in x
    )
    return found


class Http:
    def __init__(self, base: str, headers: dict | None = None):
        self.base, self.headers = base.rstrip("/"), headers or {}

    def __call__(
        self,
        method: str,
        path: str,
        body=None,
        headers: dict | None = None,
        raw: bool = False,
        timeout: int = 60,
    ):
        data = None if body is None else json.dumps(body).encode()
        safe = method in ("GET", "PUT", "PATCH", "DELETE")
        wait = 0.5
        for _attempt in range(4 if safe else 1):
            request = urllib.request.Request(
                self.base + path,
                data=data,
                method=method,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "marley",
                    **self.headers,
                    **(headers or {}),
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout) as r:
                    text = r.read().decode()
                    return (
                        (text, dict(r.headers))
                        if raw
                        else (json.loads(text) if text.strip() else None)
                    )
            except urllib.error.HTTPError as e:
                status, text = e.code, e.read().decode(errors="replace")
                if status not in (429, 500, 502, 503, 504):
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                status, text = 0, str(e)
            time.sleep(wait)
            wait *= 2
        raise Unreachable(f"{method} {path.split('?')[0]} answered {status}: {text[:200]}", status)
