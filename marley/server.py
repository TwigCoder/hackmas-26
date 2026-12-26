"""The always-on service: resumes after a rewind, takes jobs, serves the page.

The page can only start the three fixed demos. Commands of your own go through the
CLI, which leaves a file in the inbox, so nothing on the network can run a command.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import demos, errors
from .agent import Agent
from .memory import Memory
from .machine import here

ROOT = Path(os.environ.get("MARLEY_ROOT", Path.home() / "marley-state")).resolve()
WEB = Path(__file__).resolve().parent.parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".woff2": "font/woff2", ".css": "text/css", ".js": "text/javascript"}


class Service:
    def __init__(self, root: Path = ROOT):
        self.root = root
        self.inbox, self.workshop = root / "inbox", root / "workshop"
        for d in (self.inbox, self.workshop):
            d.mkdir(parents=True, exist_ok=True)
        self.memory = Memory()
        self.agent = Agent(root / "home", self.memory, here(root))
        self.born, self.ready, self.trouble = time.time(), False, None
        self.busy = threading.Lock()
        self._trials: tuple[float, list] = (0, [])
        self._searches: list[float] = []

    def work(self) -> None:
        while not self.ready:
            try:
                self.memory.ensure_index()
                self.ready, self.trouble = True, None
            except Exception as e:
                self.trouble = str(e)
                time.sleep(10)
        self.guard(self.agent.resume)
        while True:
            for job in sorted(self.inbox.glob("*.json")):
                try:
                    spec = json.loads(job.read_text())
                finally:
                    job.unlink()  # before the checkpoint, so a rewind can't replay it
                self.guard(lambda: self.start(spec))
            time.sleep(0.4)

    def start(self, spec: dict):
        if "demo" in spec:
            command, cwd = demos.prepare(spec["demo"], self.workshop)
            return self.agent.open(command, cwd, spec["demo"])
        return self.agent.open(spec["command"], spec["cwd"], spec.get("project"))

    def guard(self, fn) -> None:
        with self.busy:
            try:
                fn()
                self.trouble = None
            except Exception as e:
                traceback.print_exc()
                self.trouble = str(e)
                if self.agent.case():
                    # Keep the case: a restart resumes it. Retry here after a pause.
                    time.sleep(15)
                    threading.Thread(target=lambda: self.guard(self.agent.resume), daemon=True).start()

    def submit(self, spec: dict) -> bool:
        if self.busy.locked() or any(self.inbox.glob("*.json")) or self.agent.case() or not self.ready:
            return False
        tmp = self.inbox / f"{time.time_ns()}.tmp"
        tmp.write_text(json.dumps(spec))
        tmp.replace(tmp.with_suffix(".json"))
        return True

    def state(self) -> dict:
        case = self.agent.case()
        last = json.loads(self.agent.last_file.read_text()) if self.agent.last_file.exists() else None
        shown = case or last
        trials = []
        if case:
            at, trials = self._trials
            if time.time() - at > 0.8:
                try:
                    trials = self.agent.trials(case)
                    self._trials = (time.time(), trials)
                except Exception:
                    pass
            trials = [t for t in trials if t["case"] == case["id"]]
        elif last:
            trials = last.get("trials", [])
        return {"machine": self.agent.machine.name, "ready": self.ready, "trouble": self.trouble,
                "age": round(time.time() - self.born, 1), "working": bool(case) or self.busy.locked(),
                "journal": self.agent.journal(), "trials": trials,
                "case": shown and {k: shown.get(k) for k in ("id", "command", "project", "error", "plan", "outcome", "winner")},
                "stories": {k: v["title"] for k, v in demos.STORIES.items()}}

    def ask(self, text: str) -> list[dict] | None:
        now = time.time()
        self._searches = [t for t in self._searches if now - t < 60]
        if len(self._searches) >= 20:
            return None
        self._searches.append(now)
        return self.memory.recall(errors.redact(text[:2000]), "")


def handler(service: Service):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def send(self, status: int, body: bytes, kind: str = "application/json", cache: str = "no-store"):
            self.send_response(status)
            for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": cache,
                         "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                         "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'"}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def json(self, status: int, value):
            self.send(status, json.dumps(value).encode())

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/api/state":
                return self.json(200, service.state())
            if url.path == "/api/recall":
                q = parse_qs(url.query).get("q", [""])[0].strip()
                if not q:
                    return self.json(400, {"error": "Paste an error message first."})
                try:
                    found = service.ask(q)
                except Exception as e:
                    return self.json(502, {"error": str(e)})
                if found is None:
                    return self.json(429, {"error": "That's 20 searches this minute. Try again shortly."})
                return self.json(200, {"remedies": found})
            name = "index.html" if url.path == "/" else url.path.lstrip("/")
            if not re.fullmatch(r"[\w-]+\.(html|woff2|css|js)", name) or not (WEB / name).is_file():
                return self.json(404, {"error": "Not found"})
            path = WEB / name
            self.send(200, path.read_bytes(), TYPES[path.suffix], "no-store" if name == "index.html" else "max-age=86400")

        def do_POST(self):
            # A custom header can't be sent cross-site without a preflight, which we never answer.
            m = re.fullmatch(r"/api/demo/(\w+)", self.path)
            if self.headers.get("X-Marley") != "1" or not m or m.group(1) not in demos.STORIES:
                return self.json(404, {"error": "Not found"})
            if service.submit({"demo": m.group(1)}):
                return self.json(202, {"started": m.group(1)})
            self.json(409, {"error": "Marley is busy. One case at a time."})
    return Handler


def main() -> None:
    service = Service()
    threading.Thread(target=service.work, daemon=True).start()
    port = int(os.environ.get("PORT", "8080"))
    print(f"Marley is listening on port {port}", flush=True)
    ThreadingHTTPServer((os.environ.get("MARLEY_HOST", "0.0.0.0"), port), handler(service)).serve_forever()
