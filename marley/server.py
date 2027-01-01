from __future__ import annotations

import contextlib
import gzip
import hashlib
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

from . import (
    ahead,
    ai,
    alert,
    doorstep,
    family,
    fit,
    ics,
    know,
    left,
    lessons,
    letters,
    mailbox,
    meals,
    meet,
    money,
    outbox,
    ownai,
    papers,
    proof,
    receipts,
    remind,
    solve,
    wake,
    welcome,
)
from .accounts import COOKIE, LASTS, Accounts
from .apps.gateway import Http, connectors, setup_links
from .core import Marley
from .journal import Broken, Journal, plain
from .machine import here
from .memory import MemoryError_
from .pulse import Pulse
from .rewind import Agent
from .sealed import Rings, Sealed
from .vault import SECRETS, Key, Locked, from_secret
from .world import Refused

ROOT = Path(os.environ.get("MARLEY_ROOT", Path.home() / "marley-state")).resolve()
HOME = Path(__file__).resolve().parent.parent
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".woff2": "font/woff2",
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".mp4": "video/mp4",
    ".webmanifest": "application/manifest+json",
}
EXAMPLE = {
    "check": "python3 manage.py report",
    "commands": [
        "rm -f db.sqlite3 && python3 manage.py migrate",
        "python3 manage.py migrate",
        "python3 manage.py break",
    ],
}
VISITORS = 60
HOMES = 2000
GUEST = "guest"
READERS = HOME / "web" / "readers"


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
                self.marley.seal()
                back(comment)

            machine.rewind = rewind
            self.agent = Agent(root / "home", self.marley.mind.cloud, machine)
            threading.Thread(target=self.jobs, daemon=True).start()
        threading.Thread(target=self.clock, daemon=True).start()

    def jobs(self):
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
                    job.unlink()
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


class SignIn(Exception):
    pass


class Homes:
    practice = True

    def __init__(self, root: Path):
        self.root = root
        shutil.rmtree(root / "practice", ignore_errors=True)
        for name in ("practice", "homes"):
            (root / name).mkdir(parents=True, exist_ok=True)
        self.accounts = Accounts(root)
        self.rooms: OrderedDict[str, Marley] = OrderedDict()
        self.lock = threading.Lock()
        self.connected, self.looked = connectors(), time.time()
        self.engine, self.setup, self.mail = ai.engine(self.connected), setup_links(), self.post()
        self.url = self.connected.get("pinecone", {}).get("gateway_base_url")
        self.accounts.rings = Rings(self.url) if self.url else None
        self.here: dict[str, float] = {}
        self.met: set[str] = set()
        self.spare = mailbox.Spare(root)
        self.wake = wake.Wake(root, int(os.environ.get("PORT", "8080")))
        self.stir, self.quiet = threading.Event(), {}
        self.made: list[float] = []
        self.clearing = threading.Lock()
        self.hours = int(os.environ.get("MARLEY_GUEST_HOURS") or (24 if self.wake.can else 0))
        self.pulse = Pulse(root, url=self.url)
        self.erased: dict[str, float] = {}
        self.busy: dict[str, list[float]] = {}
        threading.Thread(target=self.clock, daemon=True).start()

    @staticmethod
    def name(who: str) -> str:
        return hashlib.sha256(who.encode()).hexdigest()[:32]

    @staticmethod
    def token(headers) -> str:
        got = re.search(rf"(?:^|;\s*){COOKIE}=([\w-]+)", headers.get("Cookie") or "")
        return got[1] if got and headers.get("X-Marley-Visitor") else ""

    def who(self, headers) -> tuple[str, str] | None:
        who, world = headers.get("X-Marley-Visitor") or "", headers.get("X-Marley-World")
        if token := self.token(headers):
            if not (got := self.accounts.home(token)):
                raise SignIn("You’ve been signed out. Sign in to carry on.")
            name = got[0]
        elif not re.fullmatch(r"[0-9a-f]{32}", who):
            return None
        elif self.accounts.taken(name := self.name(who)):
            raise SignIn("This has an account now. Sign in to open it.")
        return name, world if world in ("pretend", "tour") else ""

    def account(self, headers) -> dict:
        got = self.accounts.home(self.token(headers))
        return {
            "guest": 0 if got else self.guest(self.who(headers)[0]),
            "email": got[1] if got else "",
            "only": bool(got and self.accounts.locked(got[0]) and not self.accounts.away(got[0])),
            "devices": self.accounts.devices(got[1]) if got else 0,
            "resets": bool(self.mail and self.spare.address()),
        }

    def folder(self, who: str, world: str) -> str:
        return {"pretend": "practice/", "tour": "practice/t-"}.get(world, "homes/") + who

    def shut(self, name: str) -> None:
        old = self.rooms.pop(name, None)
        if old:
            old.mind.cloud = None
            old.mind.wake.set()
            if old.made_up:
                shutil.rmtree(old.root, ignore_errors=True)

    def cloud(self, key: Key | None) -> Sealed | None:
        return Sealed(self.url, key) if self.url and key else None

    def unlock(self, who: str, headers) -> tuple[Key, bool]:
        a, token, visitor = (
            self.accounts,
            self.token(headers),
            headers.get("X-Marley-Visitor") or "",
        )
        if a.locked(who):
            try:
                return a.key(who, token, "" if token else visitor), False
            except Locked:
                raise SignIn("Your home is locked. Sign in to open it.") from None
        if (
            not token
            and self.url
            and not (self.root / "homes" / who).exists()
            and time.time() - self.erased.get(f"homes/{who}", 0) > 900
            and (back := a.found(from_secret(visitor, "ring")))
            and back[0] == who
        ):
            return a.new_key(who, who=visitor, key=back[1]), True
        return a.new_key(who, token, "" if token else visitor), False

    def get(self, headers) -> Marley | None:
        """Open a visitor's home, creating it if needed."""
        asked = self.who(headers)
        if not asked:
            return None
        who, world = asked
        name, pretend, trial, spare = (
            self.folder(who, world),
            world == "pretend",
            world == "tour",
            bool(world),
        )
        own = (
            self.get(
                {
                    k: headers.get(k, "")
                    for k in ("X-Marley-Visitor", "Cookie", "X-Marley-Zone", "X-Marley-Lang")
                }
            )
            if trial and name not in self.rooms
            else None
        )
        if not world:
            self.clear_guest(who)
        with self.lock:
            self.here[name] = time.time()
            if not world:
                with contextlib.suppress(FileNotFoundError):
                    os.utime(self.root / name / GUEST)
            if name in self.rooms:
                self.rooms.move_to_end(name)
                if not spare:
                    self.greet(who, headers, self.rooms[name])
                return self.rooms[name]
            path = self.root / name
            if not path.exists():
                now = time.time()
                self.made = [t for t in self.made if t > now - 60] + [now]
                if len(self.made) > 30:
                    raise Refused("A lot of people have just arrived. Try again in a minute.")
                if not spare and len(list((self.root / "homes").iterdir())) >= HOMES:
                    self.sweep()
                    if len(list((self.root / "homes").iterdir())) >= HOMES:
                        raise Refused("There's no room for another home on this computer.")
            while len(self.rooms) >= VISITORS:
                self.shut(next(iter(self.rooms)))
            new = not path.exists()
            key = None if spare else self.unlock(who, headers)[0]
            cloud = self.cloud(key)
            path.mkdir(parents=True, exist_ok=True)
            if not spare:
                chain, shelf = "h-" + who, self.shelf(path, key)
                if shelf.get("chain") != chain:
                    shelf.set("chain", chain)
                    shelf.set("copied", 0)
            m = Marley(
                path,
                practice="home" if pretend else False,
                connected={},
                cloud=cloud,
                scope=f"{who[:12]}/",
                key=key,
            )
            m.model, m.private, m.trial = None, not pretend, trial
            m.brain.engine, m.setup, m.mail = self.engine, self.setup, None if spare else self.mail
            m.spare = None if spare else self.spare
            m.wakes = not spare and self.wake.can
            if new and cloud and time.time() - self.erased.get(name, 0) > 900:
                cloud.quick = True
                try:
                    m.back = m.mind.restore()
                except (MemoryError_, Broken, ValueError, KeyError) as e:
                    print(f"Couldn't look for a copy of this home: {str(e)[:160]}", flush=True)
                finally:
                    cloud.quick = False
            if new and not spare and self.hours and not getattr(m, "back", False):
                (path / GUEST).touch()
            m.set_zone(headers.get("X-Marley-Zone", ""))
            m.journal.set("lang", headers.get("X-Marley-Lang", "")[:12])
            if pretend:
                ws = m.root / "workspace"
                shutil.copy(HOME / "demos/gifts/manage.py", ws / "manage.py")
                subprocess.run(["python3", "manage.py", "break"], cwd=ws, check=True)
            m.start()
            if pretend:
                m.journal.set("name", "")
                m.journal.set("welcomed", time.time())
                m.practice.furnish_home(m)
            if trial:
                m.owner, m.brain.mine = (
                    own,
                    own.brain.mine,
                )
            if trial:
                family.start(
                    m,
                    own.journal.get("name", ""),
                    a
                    if (a := own.journal.get("ai")) is not None
                    else not own.journal.get("welcomed"),
                )
            if not spare:
                left.back(m, path, self.accounts.master)
            self.rooms[name] = m
            if not spare:
                self.greet(who, headers, m)
            return m

    def greet(self, who: str, headers, m: Marley) -> None:
        visitor, key = headers.get("X-Marley-Visitor") or "", m.journal.key
        if self.token(headers) or who in self.met or not key:
            return
        self.met.add(who)
        self.accounts.seat(who, visitor, key)
        if self.url and not self.accounts._where(who, key):
            threading.Thread(
                target=self.accounts.guest_ring, args=(who, visitor, key), daemon=True
            ).start()

    def shelf(self, path: Path, key: Key) -> Journal:
        old = (path / "journal.db").exists() and plain(path / "journal.db")
        j = Journal(path / "journal.db", key)
        if old:
            for k in ("regret", "remedy", "note", "paper", "fact"):
                for n in j.names(f"mind/{k}/"):
                    row = j.get(n)
                    j.set(f"sync/{row['id']}", row)
            j.set("copied", 0)
            j.drop("snap")
            j.set("moving", True)
        return j

    def own(self, folder: str) -> Marley:
        with self.lock:
            name = f"homes/{folder}"
            if name in self.rooms:
                return self.rooms[name]
            while len(self.rooms) >= VISITORS:
                self.shut(next(iter(self.rooms)))
            key = (
                self.accounts.key(folder)
                if self.accounts.locked(folder)
                else self.accounts.new_key(folder)
            )
            self.shelf(self.root / name, key).db.close()
            m = Marley(
                self.root / name,
                practice=False,
                connected={},
                cloud=self.cloud(key),
                scope=f"{folder[:12]}/",
                key=key,
            )
            m.model, m.private = None, True
            m.brain.engine, m.setup, m.mail, m.spare, m.wakes = (
                self.engine,
                self.setup,
                self.mail,
                self.spare,
                self.wake.can,
            )
            m.start()
            self.rooms[name] = m
            self.rooms.move_to_end(name, last=False)
            return m

    def written_to(self) -> list[Marley]:
        out = []
        for d in (self.root / "homes").iterdir():
            m = self.rooms.get(f"homes/{d.name}")
            when = max((f.stat().st_mtime for f in d.glob("journal.db*")), default=0)
            if not m and self.quiet.get(d.name) == when:
                continue
            try:
                if not m and not self.accounts.locked(d.name):
                    m = self.own(d.name)
                if not m and not self.accounts.away(d.name):
                    continue
                post = (
                    m.journal.get("post")
                    if m
                    else Journal(d / "journal.db", self.accounts.key(d.name)).get("post")
                    if (d / "journal.db").exists()
                    else None
                )
                if post and post.get("to") and post.get("inbox"):
                    out.append(m or self.own(d.name))
                elif not m:
                    self.quiet[d.name] = max(
                        (f.stat().st_mtime for f in d.glob("journal.db*")), default=0
                    )
            except Exception:
                traceback.print_exc()
        return out

    def rounds(self) -> dict:
        self.pulse.beat()
        homes, sent = self.written_to(), 0
        for m in homes:
            try:
                n = len(alert.get(m)["log"])
                m.tick()
                ahead.tick(m)
                mailbox.check(m, 0)
                alert.tick(m)
                alert.put(m, woke=time.time())
                sent += max(0, len(alert.get(m)["log"]) - n)
            except Exception:
                traceback.print_exc()
            try:
                outbox.tick(m)
            except Exception:
                traceback.print_exc()
        sent += self.left_out()
        self.wake.set(homes, self.next_left)
        print(
            f"A round: {len(homes)} home{'s' * (len(homes) != 1)}, {sent} sent. Next: {(self.wake.had or {}).get(wake.NEXT, 'nothing due')}",
            flush=True,
        )
        return {"homes": len(homes), "sent": sent, "alarms": self.wake.had}

    next_left: tuple = ()

    def put_out(self) -> None:
        for name, m in list(self.rooms.items()):
            if name.startswith("homes/") and self.accounts.locked(name[6:]):
                try:
                    left.drop(self.root / name) if self.accounts.away(name[6:]) else left.keep(
                        m, self.root / name, self.accounts.master
                    )
                except Exception:
                    traceback.print_exc()

    def left_out(self) -> int:
        n, times = 0, []
        for f in (self.root / "homes").glob(f"*/{left.FILE}"):
            if not self.mail:
                break
            if f"homes/{f.parent.name}" in self.rooms:
                d = left._read(f.parent, self.accounts.master)
                times += [r["at"] for r in (d or {}).get("rows", [])[:1]]
                continue
            k, t = left.send(f.parent, self.accounts.master, self.mail)
            n += k
            times += [t] if t else []
        self.next_left = tuple(times)
        return n

    def slow_down(self, headers) -> bool:
        who, now = (
            self.token(headers) or str(headers.get("X-Marley-Visitor") or "")[:64],
            time.time(),
        )
        with self.lock:
            if len(self.busy) > 5000:
                self.busy.clear()
            self.busy[who] = [t for t in self.busy.get(who, []) if t > now - 60] + [now]
            return len(self.busy[who]) > 120

    def guest(self, who: str) -> int:
        """Hours a home without an account is kept after its last visit, or 0 for good."""
        mark, m = self.root / "homes" / who / GUEST, self.rooms.get(f"homes/{who}")
        if not mark.exists():
            return 0
        if self.accounts.taken(who) or (m and mailbox.get(m).get("to")):
            mark.unlink(missing_ok=True)
            return 0
        return self.hours

    def stale(self, who: str) -> bool:
        try:
            seen = (self.root / "homes" / who / GUEST).stat().st_mtime
        except FileNotFoundError:
            return False
        old = time.time() - seen > self.hours * 3600
        return bool(self.hours and old and self.accounts.away(who))

    def clear_guests(self) -> None:
        for d in list((self.root / "homes").iterdir()):
            self.clear_guest(d.name)

    def clear_guest(self, who: str) -> None:
        if not self.stale(who):
            return
        with self.clearing:
            if self.stale(who):
                m = self.own(who)
                if self.guest(who):
                    self.remove(f"homes/{who}", m)

    def erase(self, headers) -> None:
        self.remove(self.folder(*self.who(headers)), self.get(headers))

    def remove(self, name: str, m: Marley) -> None:
        mailbox.close(m)
        with self.lock:
            m = self.rooms.get(name)
            if m and m.mind.cloud:
                m.mind.forget_all()
            self.shut(name)
            self.met.discard(name[6:])
            self.erased[name] = time.time()
            if name.startswith("homes/") and m:
                self.accounts.unring(name[6:], m.journal.key)
            shutil.rmtree(self.root / name, ignore_errors=True)
            self.accounts.drop(name.rsplit("/", 1)[1]) if name.startswith("homes/") else None

    def post(self):
        c = next((c for p, c in self.connected.items() if "agentmail" in p), None)
        return Http(c["gateway_base_url"]) if c else None

    def look(self) -> None:
        if time.time() - self.looked < 2:
            return
        self.looked, self.connected = time.time(), connectors() or self.connected
        self.mail = self.post()
        self.engine, url = (
            ai.engine(self.connected),
            self.connected.get("pinecone", {}).get("gateway_base_url"),
        )
        with self.lock:
            for m in self.rooms.values():
                m.brain.engine = self.engine
                if not m.made_up:
                    m.mail = self.mail
            if url != self.url:
                self.url = url
                self.pulse.url = url
                self.accounts.rings = Rings(url) if url else None
                for name in [n for n in self.rooms if n.startswith("homes/")]:
                    self.shut(name)

    def sweep(self) -> None:
        for d in (self.root / "homes").iterdir():
            if (
                f"homes/{d.name}" not in self.rooms
                and time.time() - d.stat().st_mtime > 86400
                and not self.accounts.taken(d.name)
                and self.accounts.away(d.name)
                and not Journal(d / "journal.db", self.accounts.key(d.name)).get("welcomed")
            ):
                shutil.rmtree(d, ignore_errors=True)
                self.accounts.drop(d.name)

    def doze(self) -> None:
        with self.lock:
            for name in [
                n
                for n in self.rooms
                if n.startswith("homes/")
                and time.time() - self.here.get(n, 0) > 900
                and self.accounts.locked(n[6:])
                and not self.accounts.away(n[6:])
            ]:
                self.shut(name)

    def clock(self):
        while True:
            self.stir.wait(20)
            self.stir.clear()
            time.sleep(1)
            if time.time() - self.looked > (600 if self.engine and self.url and self.mail else 120):
                self.look()
            for name, m in list(self.rooms.items()):
                try:
                    if name.startswith("homes/"):
                        m.tick()
                        ahead.tick(m)
                        mailbox.tick(m)
                except Exception:
                    traceback.print_exc()
            try:
                self.put_out()
                self.left_out()
                self.doze()
                self.clear_guests()
                self.wake.set(self.written_to(), self.next_left)
            except Exception:
                traceback.print_exc()


def answer(m: Marley, room, method: str, path: str, b: dict):
    """Route an API request."""
    if method == "GET" and path == "/api/state":
        return 200, {
            **m.state(),
            "home": room.practice,
            "back": bool(getattr(m, "back", False)),
            "readers": (READERS / "ready").exists(),
        }
    if method == "GET" and path == "/api/world":
        fresh = getattr(m, "seen_world", (0, None))
        if not room.practice and time.time() - fresh[0] < 60:
            return 200, fresh[1]
        out = {}
        for app, kind in (
            ("calendar", "event"),
            ("mail", "thread"),
            ("letterbox", "letter"),
            ("github", "issue"),
            ("linear", "issue"),
            ("discord", "message"),
            ("desk", "task"),
            ("desk", "event"),
            ("desk", "note"),
        ):
            if app in m.apps:
                try:
                    out.setdefault(app, []).extend(
                        {**r, "kind": kind} for r in m.apps[app].list(kind)[:60]
                    )
                except Exception as e:
                    out.setdefault("trouble", {})[app] = str(e)[:200]
        m.seen_world = (time.time(), out)
        return 200, out
    if method == "GET" and path == "/api/sealed":
        return 200, proof.show(m)
    if method != "POST":
        return 404, {"error": "Not found"}
    if path != "/api/ai/own" and any(
        isinstance(v := b.get(k), str) and SECRETS.search(v)
        for k in ("goal", "text", "question", "said", "why", "q")
    ):
        raise Refused(
            "That has a key or a secret code in it, so I haven’t kept it or sent it anywhere. If it’s your own Gemini key, add it in Settings."
        )
    if path == "/api/ai/own":
        if m.trial and b.get("key"):
            got = ownai.save(m.owner, b["key"])
            m.brain.mine = m.owner.brain.mine
            m.journal.set("ai", True)
            return 200, got
        if m.made_up:
            raise Refused("Do that in your own home.")
        return 200, ownai.save(m, b.get("key")) if b.get("key") else ownai.drop(m)
    if path == "/api/propose":
        allowed = {
            k: b[k] for k in ("goal", "recipe", "params", "commands", "check", "folder") if b.get(k)
        }
        if room.practice and ("commands" in allowed or "check" in allowed or "folder" in allowed):
            if not m.practice:
                raise Refused("That isn't something I do here")
            allowed = EXAMPLE
        return 200, m.propose(**allowed)
    if path == "/api/give":
        return 200, m.give(
            str(b.get("name", ""))[:200],
            str(b.get("text", ""))[:400_000],
            str(b.get("data", "")),
            str(b.get("kind", ""))[:80],
            first=False if b.get("doubt") else None,
            real=bool(b.get("real")),
        )
    if path == "/api/welcome":
        m.seen_world = (0, None)
        wrong = ""
        if str(b.get("town") or "").strip():
            try:
                ahead.set_town(m, str(b["town"])[:80], 0)
            except Refused as e:
                wrong = str(e)
        got = welcome.welcome(
            m,
            b.get("name", ""),
            [p for p in b.get("people") or [] if isinstance(p, dict)],
            list(b.get("food") or []),
        )
        got["townWrong"] = wrong
        return 200, got
    if path == "/api/trial":
        m.seen_world = (0, None)
        return 200, family.step(m, str(b.get("what", "")), str(b.get("part", "")))
    if path == "/api/tour":
        m.seen_world = (0, None)
        return 200, welcome.tour(m, str(b.get("what", "")))
    if path == "/api/hear":
        sound = str(b.get("sound", ""))
        if not re.fullmatch(r"UklGR[A-Za-z0-9+/]+={0,2}", sound):
            raise Refused("I couldn’t use that recording. Try typing it.")
        try:
            return 200, {"said": m.brain.hear(sound)}
        except ai.Away:
            raise Refused(
                "I couldn’t listen just now. Try again in a minute, or type it."
            ) from None
    if path == "/api/look":
        picture, kind = str(b.get("data", "")), str(b.get("kind", ""))
        if kind not in (
            "image/jpeg",
            "image/png",
            "image/webp",
            "application/pdf",
        ) or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", picture):
            raise Refused("I couldn’t use that picture. Try another photo.")
        try:
            words = m.brain.look(picture, kind)
        except ai.Away:
            raise Refused(
                "The AI couldn’t look at that just now. Try again in a minute."
                if m.brain.on
                else "Turn the AI on in Settings first."
            ) from None
        if not words:
            raise Refused(
                "The AI couldn’t find any words in that. Try again closer up, in good light."
            )
        return 200, {"text": words}
    if path == "/api/ask":
        return 200, solve.answer(m, str(b["question"])[:900], [])
    if path == "/api/solve":
        return 200, solve.ask(
            m,
            str(b.get("question", ""))[:900],
            [f for f in b.get("files") or [] if isinstance(f, dict)],
        )
    if path == "/api/plan":
        a = {str(k)[:100]: str(v)[:300] for k, v in (b.get("answers") or {}).items()}
        m.seen_world = (0, None)
        goal = str(b.get("goal", ""))[:600]
        if b.get("instead"):
            m.start_over()
        if b.get("what") == "meals":
            return 200, meals.answered(
                m,
                goal,
                {**a, "meal": str(b.get("meal", "dinner")), "from": b.get("from") or 0},
                bool(b.get("remember")),
            )
        if b.get("what") in ("scheme", "meet"):
            a = {k: v for k, v in a.items() if v}
            if t := a.pop("Which town are you in?", ""):
                ahead.set_town(m, t, 0)
            full = goal + "\n\nDetails:\n" + "\n".join(f"- {k}: {v}" for k, v in a.items())
            if b["what"] == "scheme" and b.get("remember"):
                m.journal.set(
                    "prefs/plans",
                    dict(list({**(m.journal.get("prefs/plans") or {}), **a}.items())[-24:]),
                )
            return 200, m.propose(goal=full, straight=True) if b[
                "what"
            ] == "scheme" else meet.answered(m, goal, a)
        return 200, m.revise(". ".join(f"{k} {v}" for k, v in a.items() if v))
    if path == "/api/revise":
        m.seen_world = (0, None)
        return 200, m.revise(str(b.get("say", "")))
    if path == "/api/plan/undo":
        m.seen_world = (0, None)
        m.start_over()
        return 200, {}
    if path == "/api/plan/close":
        m.journal.drop("plan")
        return 200, {}
    if path == "/api/meet":
        m.seen_world = (0, None)
        return 200, meet.change(
            m,
            str(b.get("id", "")),
            str(b.get("start", "")),
            str(b.get("place", "")),
            str(b.get("do", "")),
        )
    if path == "/api/receipt/drop":
        receipts.forget(m, str(b.get("id", "")))
        return 200, {}
    if path == "/api/facts/add":
        if not (got := know.add(m, str(b.get("who", "")), str(b.get("said", "")))):
            raise Refused("I know that already.")
        return 200, got
    if path == "/api/facts/drop":
        m.mind.forget("fact", str(b.get("id", ""))[:40])
        return 200, {}
    if path == "/api/aside":
        return 200, doorstep.settle(m, str(b.get("id", "")), str(b.get("do", ""))) or {}
    if path == "/api/reminded":
        remind.told(m, [str(k) for k in list(b.get("keys") or [])[:200]], bool(b.get("later")))
        return 200, {"reminders": remind.due(m)}
    if path == "/api/money":
        return 200, {"rows": money.month(m, str(b.get("month", "")))}
    if path == "/api/money/group":
        money.regroup(m, str(b.get("shop", "")), str(b.get("group", "")))
        m.mind.wake.set()
        return 200, money.summary(m)
    if path == "/api/money/budget":
        money.budget(m, b.get("amount"))
        m.mind.wake.set()
        return 200, money.summary(m)
    if path == "/api/money/drop":
        m.journal.drop(f"money/{str(b.get('id', ''))[:40]}")
        m.mind.wake.set()
        return 200, money.summary(m)
    if path == "/api/connect":
        return 200, m.state()
    if path == "/api/ai":
        m.journal.set("ai", bool(b.get("on")))
        return 200, {}
    if path == "/api/rewrite":
        return 200, letters.revise(
            m,
            str(b.get("subject", ""))[:200],
            str(b.get("body", ""))[:8000],
            str(b.get("change", ""))[:300],
        )
    if path == "/api/send":
        return 200, {
            "at": (
                r := outbox.add(
                    m, str(b.get("to", "")), str(b.get("subject", "")), str(b.get("body", ""))
                )
            )["at"],
            "id": r["id"],
            "wait": outbox.HOLD,
            **left.now(room),
        }
    if path == "/api/unsend":
        outbox.stop(m, str(b.get("id", "")))
        return 200, left.now(room)
    if path == "/api/contact":
        return 200, letters.contact(m, str(b.get("name", "")), str(b.get("paper", ""))[:60])
    if path == "/api/fullname":
        m.journal.set("fullname", " ".join(str(b.get("name", "")).split())[:80])
        return 200, {}
    if path == "/api/draft" and b.get("kind") == "other":
        if not (d := letters.free(m, str(b.get("about", ""))[:1500])):
            raise Refused(
                "I couldn't write that one just now. Try again in a minute, or start from one of the others."
            )
        return 200, d
    if path == "/api/draft":
        if b.get("kind") not in letters.KINDS:
            raise Refused("I don't know that kind of letter")
        return 200, letters.draft(m, b["kind"], str(b.get("about", "")) or "this")
    if path == "/api/paper":
        return 200, m.journal.get(f"papers/{b['id']}") or {
            "title": "Gone",
            "text": "This letter has been deleted.",
        }
    if path == "/api/paper/drop":
        papers.forget(m, str(b["id"]))
        return 200, {}
    if path == "/api/calendar":
        text, n = ics.calendar(
            {k: m.apps["desk"].list(k) for k in ("event", "task", "bill", "person")}, m.clock()
        )
        return 200, {"text": text, "count": n}
    if path == "/api/export":
        return 200, welcome.export(m)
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
        m.seen_world = (0, None)
        return 200, m.do(str(b["op"]), str(b["target"]), dict(b.get("fields") or {}))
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
        return 200, {
            "results": m.undo(b["ids"], str(b.get("reason", ""))[:300], bool(b.get("force")))
        }
    if path == "/api/town":
        return 200, ahead.set_town(
            m, str(b.get("name", "")), int(b["pick"]) if str(b.get("pick", "")).isdigit() else None
        )
    if path == "/api/clash":
        return 200, fit.clash(
            m, str(b.get("start", "")), str(b.get("end", "")), str(b.get("ref", ""))
        )
    if path == "/api/ahead/seen":
        ahead.seen(m, str(b.get("key", ""))[:20])
        return 200, {}
    if path == "/api/first":
        m.journal.set("first", bool(b.get("on")))
        return 200, {}
    if path.startswith("/api/post/"):
        do = path.rsplit("/", 1)[1]
        if do == "open" and room.practice:
            room.look()
        if do == "open":
            return 200, mailbox.open_box(m)
        if do == "email":
            return 200, mailbox.ask_email(m, str(b.get("to", "")))
        if do == "code":
            return 200, mailbox.confirm(m, str(b.get("code", "")))
        if do == "brief":
            return 200, mailbox.brief(m, bool(b.get("on")), str(b.get("at", "")))
        if do == "check":
            mailbox.check(m, 5)
            return 200, mailbox.state(m)
        if do == "alerts":
            alert.put(
                m,
                **{
                    k: (
                        int(b[k])
                        if k == "lead" and str(b[k]).isdigit() and int(b[k]) <= 1440
                        else bool(b[k])
                    )
                    for k in ("on", "urgent", "lead")
                    if k in b
                },
            )
            return 200, {}
        if do == "watch":
            said = alert.wants(
                m,
                f"message me {s}"
                if re.match(
                    r"(?i)(?:if|when|about|as soon as)\b", s := str(b.get("say", ""))[:220].strip()
                )
                else f"message me if {s}",
            )
            if not said:
                raise Refused("Tell me what to look out for, like “my landlord writes”.")
            return 200, {"said": said}
        if do == "unwatch":
            alert.put(m, watch=[w for w in alert.get(m)["watch"] if w["id"] != str(b.get("id"))])
            return 200, {}
        if do == "gmail":
            mailbox.put(m, gmail="")
            return 200, {}
    if path == "/api/amend":
        m.seen_world = (0, None)
        return 200, lessons.amend(m, str(b["id"]), str(b.get("why", "")))
    if path == "/api/lessons/drop":
        lessons.drop(m, str(b["id"]))
        return 200, {}
    if path == "/api/rules":
        return 200, {
            "rules": m.add_rule(b["match"], b.get("say", ""), b.get("app", ""), bool(b.get("stop")))
        }
    if path == "/api/rules/drop":
        m.drop_rule(b["id"])
        return 200, {}
    if path == "/api/regrets/drop":
        m.mind.forget("regret", b["id"])
        return 200, {}
    if path == "/api/routines":
        return 200, m.add_routine(
            b["name"], b["when"], b.get("recipe", ""), b.get("goal", ""), b.get("params")
        )
    if path == "/api/routines/drop":
        m.drop_routine(b["id"])
        return 200, {}
    if path == "/api/recipes":
        return 200, m.add_recipe(b)
    if path == "/api/verify":
        return 200, {"events": m.journal.verify()}
    if m.practice and path == "/api/meddle":
        return 200, {"title": m.practice.meddle()}
    return 404, {"error": "Not found"}


def account(room: Homes, headers, do: str, b: dict) -> tuple[dict, str | None]:
    a, token = room.accounts, room.token(headers)
    here = a.home(token)
    if do == "up":
        if here:
            raise Refused("You already have an account.")
        if not (who := room.who({k: headers.get(k) or "" for k in ("X-Marley-Visitor", "Cookie")})):
            raise Refused("Reload the page and try again.")
        m = room.get(
            {
                k: headers.get(k) or ""
                for k in ("X-Marley-Visitor", "Cookie", "X-Marley-Zone", "X-Marley-Lang")
            }
        )
        key = m.journal.key
        return {}, a.make(b.get("email"), b.get("password"), who[0], key)
    if do == "in":
        return {}, a.enter(b.get("email"), b.get("password"))
    if do == "out":
        a.leave(token)
        return {}, ""
    if do == "forgot":
        a.forgot(b.get("email"), room.mail, room.spare.address())
        return {}, None
    if do == "reset":
        return {}, a.reset(b.get("email"), b.get("code"), b.get("password"), b.get("spare") or "")
    if not here:
        raise SignIn("Sign in first.")
    if do == "password":
        a.change(token, b.get("old"), b.get("password"))
        return {}, None
    if do == "only":
        on = b.get("on") is True
        room.get(headers)
        code = a.only_me(token, on)
        m = room.get(headers)
        m.journal.set("leave", on and b.get("leave") is True)
        room.put_out()
        return {"code": code}, None
    if do == "leave":
        m = room.get(headers)
        m.journal.set("leave", b.get("on") is True)
        room.put_out()
        return {}, None
    if do == "others":
        a.leave_others(token)
        return {}, None
    raise Refused("I don’t know how to do that.")


def tidy(v):
    return (
        v.replace("\0", "")
        if isinstance(v, str)
        else {k: tidy(x) for k, x in v.items()}
        if isinstance(v, dict)
        else [tidy(x) for x in v]
        if isinstance(v, list)
        else v
    )


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256


def handler(room):
    """Build the HTTP request handler."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 90

        def log_message(self, *a):
            pass

        def send(
            self,
            status: int,
            body: bytes,
            kind: str = "application/json",
            cache: str = "no-store",
            zipped: bool = False,
            hold: str | None = None,
        ):
            self.send_response(status)
            if hold is not None:
                safe = (
                    "; Secure" if "https" in (self.headers.get("X-Forwarded-Proto") or "") else ""
                )
                self.send_header(
                    "Set-Cookie",
                    f"{COOKIE}={hold}; Path=/; Max-Age={LASTS if hold else 0}; HttpOnly; SameSite=Lax{safe}",
                )
            for k, v in {
                "Content-Type": kind,
                "Content-Length": str(len(body)),
                "Cache-Control": cache,
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            }.items():
                self.send_header(k, v)
            if zipped:
                self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            self.wfile.write(body)

        def json(self, status: int, value, hold: str | None = None):
            body = json.dumps(value).encode()
            small = len(body) > 2000 and "gzip" in (self.headers.get("Accept-Encoding") or "")
            self.send(status, gzip.compress(body, 3) if small else body, zipped=small, hold=hold)

        def api(self, method: str, path: str):
            """Handle one API call, from limits to response."""
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if size > (
                    9_000_000
                    if path in ("/api/give", "/api/look")
                    else 2_000_000
                    if path in ("/api/solve", "/api/hear")
                    else 200_000
                ):
                    self.close_connection = True
                    return self.json(413, {"error": "That's too long."})
                raw = self.rfile.read(size) if size else b"{}"
                if room.practice and method == "POST" and room.slow_down(self.headers):
                    return self.json(429, {"error": "That's a lot at once. Try again in a minute."})
                if room.practice and method == "POST" and path.startswith("/api/account/"):
                    said, hold = account(
                        room,
                        self.headers,
                        path.rsplit("/", 1)[1],
                        b if isinstance(b := json.loads(raw), dict) else {},
                    )
                    return self.json(200, said, hold)
                if (
                    room.practice
                    and path == "/api/erase"
                    and method == "POST"
                    and room.who(self.headers)
                ):
                    room.erase(self.headers)
                    return self.json(200, {}, "")
                if room.practice and path == "/api/rounds" and method == "POST":
                    if not (k := room.wake.key()) or not hmac.compare_digest(
                        self.headers.get("X-Marley-Rounds", "").encode(), k.encode()
                    ):
                        return self.json(401, {"error": "Not for you."})
                    return self.json(200, room.rounds())
                if room.practice and path == "/api/connect" and method == "POST":
                    room.look()
                m = room.get(self.headers)
                if m is None:
                    return self.json(401, {"error": "Open the link that marley key prints."})
                m.set_zone(self.headers.get("X-Marley-Zone", ""))
                lang = self.headers.get("X-Marley-Lang", "")[:12]
                if lang and lang != m.journal.get("lang"):
                    m.journal.set("lang", lang)
                body = tidy(json.loads(raw))
                if not isinstance(body, dict):
                    raise Refused("Send an object")
                status, value = answer(m, room, method, path, body)
                if (
                    room.practice
                    and isinstance(value, dict)
                    and "links" in value
                    and "you" in value
                ):
                    value = {**value, "account": room.account(self.headers)}
                self.json(status, value)
                if room.practice and method == "POST":
                    room.stir.set()
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except SignIn as e:
                self.json(401, {"error": str(e), "signin": True})
            except (Refused, MemoryError_, Broken) as e:
                self.json(409, {"error": str(e)})
            except (KeyError, TypeError, ValueError, RecursionError) as e:
                self.json(400, {"error": f"That request doesn't make sense: {e}"})
            except Exception as e:
                traceback.print_exc()
                self.json(500, {"error": f"Something broke: {type(e).__name__}"})

        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/healthz":
                return self.json(200, {"ok": True})
            if path == "/api/live" and room.practice:
                return self.json(
                    200, room.pulse.show(room.wake.can, room.url, sorted(room.connected))
                )
            if path.startswith("/api/"):
                return self.api("GET", path)
            if (
                re.fullmatch(r"/readers/[\w-]+(\.[\w-]+)+", path)
                and (READERS / path.rsplit("/", 1)[1]).is_file()
            ):
                f = READERS / path.rsplit("/", 1)[1]
                script, small = f.suffix in (".js", ".mjs"), f.with_name(f.name + ".gz")
                zipped = (
                    script and small.is_file() and "gzip" in self.headers.get("Accept-Encoding", "")
                )
                return self.send(
                    200,
                    (small if zipped else f).read_bytes(),
                    "text/javascript" if script else "application/octet-stream",
                    "max-age=604800",
                    zipped,
                )
            name = "index.html" if path == "/" else path.lstrip("/")
            if (
                not re.fullmatch(r"[\w-]+\.(html|woff2|js|css|svg|png|mp4|webmanifest)", name)
                or not (HOME / "web" / name).is_file()
            ):
                return self.json(404, {"error": "Not found"})
            f = HOME / "web" / name
            if f.suffix == ".mp4":
                return self.film(f)
            self.send(
                200,
                f.read_bytes(),
                TYPES[f.suffix],
                "max-age=86400" if f.suffix == ".woff2" else "no-store",
            )
            return None

        def film(self, f):
            size = f.stat().st_size
            r = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            a, b = 0, size - 1
            if r and (r[1] or r[2]):
                a, b = (
                    (int(r[1]), min(int(r[2] or b), b)) if r[1] else (max(0, size - int(r[2])), b)
                )
                if a > b:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
            else:
                r = None
            self.send_response(206 if r else 200)
            for k, v in {
                "Content-Type": "video/mp4",
                "Content-Length": str(b - a + 1),
                "Accept-Ranges": "bytes",
                "Cache-Control": "max-age=3600",
                **({"Content-Range": f"bytes {a}-{b}/{size}"} if r else {}),
            }.items():
                self.send_header(k, v)
            self.end_headers()
            with f.open("rb") as x:
                x.seek(a)
                left = b - a + 1
                try:
                    while left > 0 and (part := x.read(min(left, 1 << 18))):
                        self.wfile.write(part)
                        left -= len(part)
                except OSError:
                    self.close_connection = True

        def do_POST(self):
            self.api("POST", urlparse(self.path).path)

    return Handler


def main() -> None:
    room = (Homes if os.environ.get("MARLEY_PRACTICE") == "1" else Yours)(ROOT)
    port = int(os.environ.get("PORT", "8080"))
    print(f"Marley is listening on port {port}" + (" (homes)" if room.practice else ""), flush=True)
    Server((os.environ.get("MARLEY_HOST", "0.0.0.0"), port), handler(room)).serve_forever()
