"""The page and its API.

Two modes, and they never mix:
  yours     needs the key that `marley key` prints, whatever the Sprite's URL setting is.
  practice  open to anyone. Every visitor gets their own pretend apps and can run nothing
            but the bundled example, so it is safe to make public.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import traceback
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .apps.gateway import connectors
from .core import Marley
from .journal import Broken
from .machine import here
from .memory import Memory, MemoryError_
from .rewind import Agent
from .world import Refused

ROOT = Path(os.environ.get("MARLEY_ROOT", Path.home() / "marley-state")).resolve()
HOME = Path(__file__).resolve().parent.parent
TYPES = {".html": "text/html; charset=utf-8", ".woff2": "font/woff2", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
EXAMPLE = {"check": "python3 manage.py report", "commands": [
    "rm -f db.sqlite3 && python3 manage.py migrate", "python3 manage.py migrate", "python3 manage.py break"]}
VISITORS = 60


def key(root: Path = ROOT) -> str:
    path = root / "key"
    if not path.exists():
        root.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(24))
    return path.read_text().strip()


class Yours:
    practice = False

    def __init__(self, root: Path):
        self.root, self.key = root, key(root)
        (root / "inbox").mkdir(parents=True, exist_ok=True)
        self.marley = Marley(root / "marley")
        self.marley.start()
        if self.marley.mind.cloud:
            machine = here(root)
            back = machine.rewind
            def rewind(comment):
                self.marley.seal()  # the outside world won't rewind, so its record must survive
                back(comment)
            machine.rewind = rewind
            self.agent = Agent(root / "home", self.marley.mind.cloud, machine)
            threading.Thread(target=self.jobs, daemon=True).start()
        threading.Thread(target=self.clock, daemon=True).start()

    def jobs(self):
        """Whole-machine repairs, handed over by `marley do`."""
        while not self.marley.mind.online:
            time.sleep(1)
        waiting = True
        while True:
            try:
                if waiting:
                    self.agent.resume()
                    waiting = False
                for job in sorted((self.root / "inbox").glob("*.json")):
                    spec = json.loads(job.read_text())
                    job.unlink()  # before the checkpoint, so a rewind can't replay it
                    self.agent.open(spec["command"], spec["cwd"], spec.get("project"))
            except Exception:
                traceback.print_exc()
                waiting = True
                time.sleep(15)
            time.sleep(0.5)

    def clock(self):
        while True:
            time.sleep(20)
            try:
                self.marley.tick()
            except Exception:
                traceback.print_exc()

    def get(self, headers) -> Marley | None:
        given = headers.get("X-Marley-Key", "")
        return self.marley if hmac.compare_digest(given.encode(), self.key.encode()) else None


class PracticeRoom:
    practice = True

    def __init__(self, root: Path):
        self.root = root / "practice"
        shutil.rmtree(self.root, ignore_errors=True)
        self.root.mkdir(parents=True)
        self.rooms: OrderedDict[str, Marley] = OrderedDict()
        self.lock = threading.Lock()
        self.connected = connectors()
        self.url = self.connected.get("pinecone", {}).get("gateway_base_url")

    def get(self, headers) -> Marley | None:
        who = headers.get("X-Marley-Visitor", "")
        if not re.fullmatch(r"[0-9a-f]{32}", who):
            return None
        with self.lock:
            if who in self.rooms:
                self.rooms.move_to_end(who)
                return self.rooms[who]
            while len(self.rooms) >= VISITORS:
                _, old = self.rooms.popitem(last=False)
                old.mind.cloud = None
                old.mind.wake.set()
                shutil.rmtree(old.root, ignore_errors=True)
            cloud = Memory(self.url, "practice") if self.url else None
            m = Marley(self.root / who, practice="home", connected={}, cloud=cloud, scope=f"{who[:12]}/")
            m.model = None
            ws = m.root / "workspace"
            shutil.copy(HOME / "demos/gifts/manage.py", ws / "manage.py")
            subprocess.run(["python3", "manage.py", "break"], cwd=ws, check=True)
            m.set_zone(headers.get("X-Marley-Zone", ""))
            m.journal.set("lang", headers.get("X-Marley-Lang", "")[:12])
            m.start()
            m.practice.furnish_home(m)
            self.rooms[who] = m
            return m


def answer(m: Marley, room, method: str, path: str, b: dict):
    """One small route table. Returns (status, value)."""
    if method == "GET" and path == "/api/state":
        return 200, {**m.state(), "example": EXAMPLE if room.practice else None}
    if method == "GET" and path == "/api/world":
        fresh = getattr(m, "seen_world", (0, None))
        if not room.practice and time.time() - fresh[0] < 60:
            return 200, fresh[1]
        out = {}
        for app, kind in (("calendar", "event"), ("mail", "thread"), ("letterbox", "letter"), ("github", "issue"), ("linear", "issue"), ("discord", "message"), ("desk", "task"), ("desk", "event"), ("desk", "note")):
            if app in m.apps:
                try:
                    out.setdefault(app, []).extend({**r, "kind": kind} for r in m.apps[app].list(kind)[:60])
                except Exception as e:
                    out.setdefault("trouble", {})[app] = str(e)[:200]
        m.seen_world = (time.time(), out)
        return 200, out
    if method != "POST":
        return 404, {"error": "Not found"}
    if path == "/api/propose":
        allowed = {k: b[k] for k in ("goal", "recipe", "params", "commands", "check", "folder") if b.get(k)}
        if room.practice and ("commands" in allowed or "check" in allowed or "folder" in allowed):
            allowed = EXAMPLE  # visitors choose to run the example, never what it runs
        return 200, m.propose(**allowed)
    if path == "/api/give":
        return 200, m.give(str(b.get("name", ""))[:200], str(b.get("text", ""))[:400_000], str(b.get("data", "")), str(b.get("kind", ""))[:80])
    if path == "/api/commit":
        m.seen_world = (0, None)
        return 200, m.commit(b["id"], b.get("chosen"), str(b.get("seal", "")))
    if path == "/api/edit":
        return 200, m.edit(b["id"], int(b["n"]), dict(b["fields"]))
    if path == "/api/answer":
        return 200, m.answer(b["id"], str(b["answer"]))
    if path == "/api/stop":
        m.stop()
        return 200, {}
    if path == "/api/go":
        m.go()
        return 200, {}
    if path == "/api/do":
        return 200, m.do(b["op"], b["target"], dict(b.get("fields") or {}))
    if path == "/api/trust":
        m.trust.decline(b["key"]) if b["mode"] == "later" else m.trust.set(b["key"], b["mode"])
        return 200, {}
    if path == "/api/dismiss":
        m.dismiss(b["id"])
        return 200, {}
    if path == "/api/undo/plan":
        return 200, m.live.undo_plan(b["ids"])
    if path == "/api/undo":
        m.seen_world = (0, None)
        return 200, {"results": m.undo(b["ids"], str(b.get("reason", ""))[:300], bool(b.get("force")))}
    if path == "/api/rules":
        return 200, {"rules": m.add_rule(b["match"], b.get("say", ""), b.get("app", ""), bool(b.get("stop")))}
    if path == "/api/rules/drop":
        m.drop_rule(b["id"])
        return 200, {}
    if path == "/api/regrets/drop":
        m.mind.forget("regret", b["id"])
        return 200, {}
    if path == "/api/routines":
        return 200, m.add_routine(b["name"], b["when"], b.get("recipe", ""), b.get("goal", ""), b.get("params"))
    if path == "/api/routines/drop":
        m.drop_routine(b["id"])
        return 200, {}
    if path == "/api/recipes":
        return 200, m.add_recipe(b)
    if path == "/api/verify":
        return 200, {"events": m.journal.verify()}
    if room.practice and path == "/api/meddle":
        return 200, {"title": m.practice.meddle()}
    return 404, {"error": "Not found"}


def handler(room):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a): pass

        def send(self, status: int, body: bytes, kind: str = "application/json", cache: str = "no-store"):
            self.send_response(status)
            for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": cache, "X-Content-Type-Options": "nosniff",
                         "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                         "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def json(self, status: int, value):
            self.send(status, json.dumps(value).encode())

        def api(self, method: str, path: str):
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if size > (9_000_000 if path == "/api/give" else 200_000):
                    self.close_connection = True
                    return self.json(413, {"error": "That's too long."})
                raw = self.rfile.read(size) if size else b"{}"
                m = room.get(self.headers)
                if m is None:
                    return self.json(401, {"error": "Open the link that marley key prints."})
                m.set_zone(self.headers.get("X-Marley-Zone", ""))
                lang = self.headers.get("X-Marley-Lang", "")[:12]
                if lang and lang != m.journal.get("lang"):
                    m.journal.set("lang", lang)
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise Refused("Send an object")
                self.json(*answer(m, room, method, path, body))
            except (Refused, MemoryError_, Broken) as e:
                self.json(409, {"error": str(e)})
            except (KeyError, TypeError, ValueError) as e:
                self.json(400, {"error": f"That request doesn't make sense: {e}"})
            except Exception as e:
                traceback.print_exc()
                self.json(500, {"error": f"Something broke: {type(e).__name__}"})

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/healthz":
                return self.json(200, {"ok": True})
            if path.startswith("/api/"):
                return self.api("GET", path)
            name = "index.html" if path == "/" else path.lstrip("/")
            if not re.fullmatch(r"[\w-]+\.(html|woff2|js|css|svg)", name) or not (HOME / "web" / name).is_file():
                return self.json(404, {"error": "Not found"})
            f = HOME / "web" / name
            self.send(200, f.read_bytes(), TYPES[f.suffix], "max-age=86400" if f.suffix == ".woff2" else "no-store")

        def do_POST(self):
            self.api("POST", urlparse(self.path).path)
    return Handler


def main() -> None:
    room = (PracticeRoom if os.environ.get("MARLEY_PRACTICE") == "1" else Yours)(ROOT)
    port = int(os.environ.get("PORT", "8080"))
    print(f"Marley is listening on port {port}" + (" (practice)" if room.practice else ""), flush=True)
    server = ThreadingHTTPServer((os.environ.get("MARLEY_HOST", "0.0.0.0"), port), handler(room))
    server.daemon_threads = True
    server.serve_forever()
