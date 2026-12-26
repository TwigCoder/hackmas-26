"""Marley: rehearse, review, commit, undo, learn."""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from pathlib import Path

from . import errors, guard, planner, recipes
from .apps import gateway
from .apps.desk import Desk
from .apps.discord import Discord
from .apps.files import Files, race, shell
from .apps.github import GitHub
from .apps.linear import Linear
from .apps.mcp import Mcp
from .journal import Journal, new_id
from .memory import Memory, MemoryError_
from .mind import Mind, similar
from .practice import Practice
from .world import Conflict, Live, Refused, Rehearsal, closure

MCP_PATHS = {"tavily_mcp": ("tavily", "Tavily", "/mcp")}


class Marley:
    def __init__(self, root: Path, practice: bool = False, connected: dict | None = None, cloud: Memory | None = None, scope: str = ""):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.journal = Journal(self.root / "journal.db")
        self.connected = gateway.connectors() if connected is None else connected
        self.practice = Practice(self.journal) if practice else None
        self.apps = {a.name: a for a in self._apps()}
        if cloud is None and "pinecone" in self.connected:
            cloud = Memory(self.connected["pinecone"]["gateway_base_url"])
        self.mind = Mind(self.journal, cloud, scope)
        self.live = Live(self.apps, self.journal)
        self.model = planner.pick(self.connected)
        self.lock = threading.RLock()

    def _apps(self):
        yield Desk(self.journal)
        yield Files(self.root / "workspace", self.root / "blobs")
        if self.practice:
            yield GitHub(self.practice.github, web=False)
            yield Linear(self.practice.linear)
            yield Discord(self.practice.discord, {"team": "1"})
            return
        http = {p: gateway.Http(c["gateway_base_url"]) for p, c in self.connected.items()}
        if "github" in http:
            repos = [r for r in os.environ.get("MARLEY_REPOS", "").split(",") if r]
            yield GitHub(http["github"], repos or None)
        if "linear" in http:
            yield Linear(http["linear"])
        if "discord" in http:
            channels = dict(c.split("=", 1) for c in os.environ.get("MARLEY_DISCORD", "").split(",") if "=" in c)
            yield Discord(http["discord"], channels)
        extra = {p: (n, n.title(), path) for p, n, path in (e.split(":", 2) for e in os.environ.get("MARLEY_MCP", "").split(",") if e.count(":") >= 2)}
        for provider, (name, title, path) in {**MCP_PATHS, **extra}.items():
            if provider in http:
                yield Mcp(name, title, http[provider], path)

    # -- starting up -------------------------------------------------------------------
    def start(self) -> None:
        self.live.recover()
        if self.mind.cloud:
            threading.Thread(target=self.mind.run, args=(self.after_rewind,), daemon=True).start()

    def after_rewind(self, events: list[dict]) -> None:
        """The disk went back in time; the outside world didn't. Sort out which is which."""
        first = events[0]["seq"]
        for l in self.journal.links().values():
            if l["seq"] >= first and l["status"] in ("done", "intended") and self.apps.get(l["app"]) and self.apps[l["app"]].local:
                self.journal.append("rewound", l["id"], {"reason": "The machine was rewound, and this went back with it"})
        self.journal.append("woke", "", {"recovered": len(events), "text": f"Woke after a rewind and recovered {len(events)} events from Pinecone"})
        self.live.recover()

    def seal(self) -> None:
        """Called before the whole machine is rewound."""
        if self.mind.online:
            self.mind.seal()
        elif any(not self.apps[l["app"]].local for l in self.journal.links().values() if l["app"] in self.apps):
            raise MemoryError_("Pinecone isn't connected, and a rewind would forget changes made to other apps")

    # -- rehearsing ----------------------------------------------------------------------
    def propose(self, goal: str = "", recipe: str = "", params: dict | None = None, commands: list[str] | None = None,
                check: str = "", folder: str = "", origin: str = "you") -> dict:
        world, extra, said = Rehearsal(self.apps, goal), {}, ""
        if check:
            goal = goal or f"Fix {check}"
            extra, said = self._fix(world, check, commands, folder)
        elif commands:
            goal = goal or commands[0]
            extra = {"shell": [{"command": c, **shell(world, c, folder)} for c in commands]}
        else:
            r = self.recipe(recipe) if recipe else self._match(goal)
            if r:
                goal = goal or r["name"]
                recipes.run(r, world, params)
                extra = {"recipe": r["id"]}
            elif self.model:
                box = planner.Toolbox(world, self.mind)
                notes = [x["text"] + (f" ({x['reason']})" if x.get("reason") else "") for k in ("regret", "note") for x in self.mind.all(k)[-12:]]
                self.model.run(goal, box, planner.system(world, notes))
                said, extra = box.summary or "", {"steps": box.steps, "model": self.model.name}
            else:
                names = ", ".join(x["name"].lower() for x in self.recipes())
                raise Refused(f"I need a model for that, and none is connected. Without one I can: {names}, or run a command.")
        guard.check(world.changes, self.mind, self.rules())
        p = {"id": new_id("p-"), "goal": goal, "at": time.time(), "origin": origin, "said": said, "changes": world.changes,
             "read": len(world.reads), "status": "waiting" if world.changes else "empty", **extra}
        self.journal.set(f"proposal/{p['id']}", p)
        return p

    def _match(self, goal: str) -> dict | None:
        """Without a model, plain words can still pick a recipe."""
        rows = self.recipes()
        scores = similar(goal, [f"{r['name']} {r.get('say', '')}" for r in rows]) if goal else []
        best = max(range(len(rows)), key=scores.__getitem__) if scores else None
        exact = next((r for r in rows if r["name"].lower() == goal.strip().lower()), None)
        return exact or (rows[best] if best is not None and not self.model and scores[best] > 0.3 else None)

    def _fix(self, world: Rehearsal, check: str, commands: list[str] | None, folder: str) -> tuple[dict, str]:
        first = shell(world, check, folder)
        if first["exit"] == 0:
            return {"race": {"check": check, "timelines": [], "winner": None}}, "It already works."
        error = errors.excerpt(first["output"])
        plan = [{"command": c} for c in commands or []]
        if not plan:
            seen = [{**r, "s": s} for r, s in zip(self.mind.all("remedy"), similar(error, [r["text"] for r in self.mind.all("remedy")])) if s > 0.35]
            known = {}
            for r in sorted(seen, key=lambda r: -r["s"]):
                command = errors.fill(r["remedy"], error)
                if command:
                    known.setdefault(command, {"command": command})
            if self.mind.online:
                try:
                    for r in self.mind.cloud.recall(error, folder or "workspace"):
                        known.setdefault(r["command"], {"command": r["command"]})
                except MemoryError_ as e:
                    self.mind.trouble = str(e)
            plan = list(known.values())[:6]
        if not plan:
            return {"race": {"check": check, "error": error, "timelines": [], "winner": None}}, "I don't know a remedy for this yet. Give me some to try."
        result = {**race(world, check, plan, folder), "error": error}
        for t in result["timelines"]:
            if t["status"] != "refused" and self.mind.online:
                try:
                    self.mind.cloud.learn(error=error, remedy=t["command"], project=folder or "workspace", command=check, trial=new_id("race-"), worked=t["status"] == "worked")
                except MemoryError_ as e:
                    self.mind.trouble = str(e)
        if result["winner"] is not None:
            won = plan[result["winner"]]["command"]
            template = errors.generalise(won, error)
            if not any(r["remedy"] == template and r["text"] == errors.signature(error) for r in self.mind.all("remedy")):
                self.mind.remember("remedy", errors.signature(error), remedy=template)
            return {"race": result}, f"Tried {len(plan)} at once. {won} works and changes the least."
        return {"race": result}, "None of them worked, and none of them touched your files."

    # -- making it real --------------------------------------------------------------------
    def proposal(self, pid: str) -> dict:
        p = self.journal.get(f"proposal/{pid}")
        if not p:
            raise Refused("No such proposal")
        return p

    def proposals(self) -> list[dict]:
        return sorted((self.journal.get(n) for n in self.journal.names("proposal/")), key=lambda p: -p["at"])

    def commit(self, pid: str, chosen: list[int] | None = None) -> dict:
        with self.lock:
            p = self.proposal(pid)
            if p["status"] != "waiting":
                raise Refused("That proposal has already been dealt with")
            pick = set(range(len(p["changes"]))) if chosen is None else set(chosen)
            pick = closure(p["changes"], pick)
            blocked = [p["changes"][n]["text"] for n in pick if guard.stopped(p["changes"][n])]
            if blocked:
                raise Refused(f"One of your rules forbids this: {blocked[0]}")
            p["status"] = "working"
            self.journal.set(f"proposal/{pid}", p)
            p["results"] = self.live.commit([c for c in p["changes"] if c["n"] in pick], pid, p["goal"])
            p["status"] = "done" if all(r["status"] == "done" for r in p["results"]) else "partly"
            self.journal.set(f"proposal/{pid}", p)
            return p

    def dismiss(self, pid: str) -> None:
        p = self.proposal(pid)
        if p["status"] == "waiting":
            self.journal.set(f"proposal/{pid}", {**p, "status": "dismissed"})

    # -- taking it back ----------------------------------------------------------------------
    def undo(self, ids: list[str], reason: str = "", force: bool = False) -> list[dict]:
        with self.lock:
            out = self.live.undo(ids, force, reason)
            for r in out:
                # Only what you pointed at is a lesson. What fell with it isn't.
                if r["id"] in ids and r["status"] == "undone":
                    self.mind.remember("regret", r["text"], reason=reason, link=r["id"])
            return out

    # -- rules, recipes and routines -------------------------------------------------------------
    def rules(self) -> list[dict]:
        return self.journal.get("rules", [])

    def add_rule(self, match: str, say: str, app: str = "", stop: bool = False) -> list[dict]:
        if len(match.strip()) < 2:
            raise Refused("A rule needs a word or phrase to look for")
        self.journal.set("rules", self.rules() + [{"id": new_id("r-"), "match": match.strip(), "say": say.strip() or match, "app": app, "stop": stop}])
        return self.rules()

    def drop_rule(self, rid: str) -> None:
        self.journal.set("rules", [r for r in self.rules() if r["id"] != rid])

    def recipes(self) -> list[dict]:
        return recipes.BUILT_IN + self.journal.get("recipes", [])

    def recipe(self, rid: str) -> dict:
        for r in self.recipes():
            if r["id"] == rid:
                return r
        raise Refused("No such recipe")

    def add_recipe(self, recipe: dict) -> dict:
        r = {**recipes.check(recipe), "id": new_id("q-")}
        self.journal.set("recipes", self.journal.get("recipes", []) + [r])
        return r

    def routines(self) -> list[dict]:
        return self.journal.get("routines", [])

    def add_routine(self, name: str, when: dict, recipe: str = "", goal: str = "", params: dict | None = None, alone: bool = False) -> dict:
        if recipe:
            self.recipe(recipe)
        elif not goal:
            raise Refused("A routine needs a recipe or a request")
        if "at" in when:
            dt.datetime.strptime(when["at"], "%H:%M")
        elif "minutes" in when:
            when = {"minutes": max(5, int(when["minutes"]))}
        elif not {"app", "kind"} <= set(when.get("new", {})):
            raise Refused("Say when: at a time, every so many minutes, or when something new appears")
        r = {"id": new_id("t-"), "name": name, "when": when, "recipe": recipe, "goal": goal, "params": params or {}, "alone": alone, "made": time.time(), "last": None}
        if "new" in when:
            r["seen"] = [x["ref"] for x in self.apps[when["new"]["app"]].list(when["new"]["kind"])]
        self.journal.set("routines", self.routines() + [r])
        return r

    def drop_routine(self, rid: str) -> None:
        self.journal.set("routines", [r for r in self.routines() if r["id"] != rid])

    def due(self, r: dict, now: dt.datetime) -> bool:
        last = dt.datetime.fromtimestamp(r["last"] or r["made"])
        w = r["when"]
        if "minutes" in w:
            return now - last >= dt.timedelta(minutes=w["minutes"])
        if "at" in w:
            # Also true if the time passed while the Sprite was asleep.
            slot = dt.datetime.combine(now.date(), dt.datetime.strptime(w["at"], "%H:%M").time())
            slot = slot if slot <= now else slot - dt.timedelta(days=1)
            return last < slot
        rows = [x["ref"] for x in self.apps[w["new"]["app"]].list(w["new"]["kind"])]
        fresh = set(rows) - set(r["seen"])
        r["seen"] = rows
        return bool(fresh)

    def tick(self, now: dt.datetime | None = None) -> list[dict]:
        """Run whatever is due. On its own, a routine only applies changes that nothing
        flagged and that can be undone; the rest waits for you."""
        now, out = now or dt.datetime.now(), []
        with self.lock:
            rows = self.routines()
            for r in rows:
                try:
                    if not self.due(r, now):
                        continue
                    r["last"], r["trouble"] = now.timestamp(), None
                    p = self.propose(goal=r["goal"] or r["name"], recipe=r["recipe"], params=r["params"], origin=r["name"])
                    if r["alone"] and guard.safe_alone(p["changes"]):
                        p = self.commit(p["id"])
                    out.append(p)
                except Exception as e:
                    r["trouble"] = str(e)[:300]
            latest = {x["id"] for x in self.routines()}
            self.journal.set("routines", [r for r in rows if r["id"] in latest])
        return out

    # -- telling ----------------------------------------------------------------------------------
    def state(self) -> dict:
        links = [{k: l.get(k) for k in ("id", "seq", "at", "run", "goal", "app", "kind", "op", "text", "why", "status", "undo", "needs", "kept", "error", "reason", "ref")}
                 for l in self.journal.links().values()][-150:]
        for l in links:
            app = self.apps.get(l["app"])
            l["url"] = app.link(l["ref"]) if app and l["ref"] and not self.practice else None
        return {"apps": [{"name": a.name, "title": a.title, "kinds": a.kinds, "local": a.local} for a in self.apps.values()],
                "practice": bool(self.practice), "model": self.model.name if self.model else None,
                "pinecone": {"connected": bool(self.mind.cloud), "online": self.mind.online, "copied": self.journal.get("copied", 0), "trouble": self.mind.trouble},
                "head": self.journal.head(), "links": links, "proposals": [p for p in self.proposals()[:12]],
                "recipes": [{k: r.get(k) for k in ("id", "name", "say", "ask")} for r in self.recipes()], "routines": [{k: v for k, v in r.items() if k != "seen"} for r in self.routines()],
                "rules": self.rules(), "regrets": self.mind.all("regret")[-20:]}
