from __future__ import annotations

import datetime as dt
import re

from . import home
from .world import Refused, Rehearsal

BUILT_IN = home.RECIPES + [
    {
        "id": "tidy",
        "needs": ["github"],
        "name": "Tidy stale issues",
        "say": "Label GitHub issues nobody has touched, and put a decision on my desk for each",
        "ask": {"days": 60},
        "steps": [
            {
                "for": "x",
                "in": {"app": "github", "kind": "issue"},
                "where": {"updated": {"older_than": "{days}"}, "labels": {"lacks": "keep"}},
                "do": [
                    {
                        "op": "update",
                        "target": "{x.ref}",
                        "fields": {"labels": {"add": ["stale"]}},
                        "why": "No activity since {x.updated}",
                        "as": "marked",
                    },
                    {
                        "op": "create",
                        "target": "desk:task",
                        "fields": {
                            "title": "Close or keep: {x.title}",
                            "due": "{today+7}",
                            "notes": "{x.url}",
                        },
                        "why": "So a person decides",
                        "uses": ["{x.ref}"],
                    },
                ],
            }
        ],
    },
    {
        "id": "day",
        "name": "Plan my day",
        "say": "Turn tasks that are due into blocks on today's calendar",
        "ask": {"start": "09:00", "minutes": 45},
        "steps": [
            {
                "for": "x",
                "in": {"app": "desk", "kind": "task"},
                "where": {"done": False, "due": {"by": "{today}"}},
                "do": [
                    {
                        "op": "create",
                        "target": "desk:event",
                        "fields": {
                            "title": "{x.title}",
                            "start": "{today} {start+i*minutes}",
                            "end": "{today} {start+i1*minutes}",
                        },
                        "why": "Due {x.due}",
                    }
                ],
            }
        ],
    },
    {
        "id": "handoff",
        "needs": ["linear"],
        "name": "Hand off before the holiday",
        "say": "Move urgent issues to Linear, leave a pointer on GitHub, write a note and tell the team",
        "ask": {"label": "urgent", "channel": "team"},
        "steps": [
            {
                "for": "x",
                "in": {"app": "github", "kind": "issue"},
                "where": {"labels": {"has": "{label}"}},
                "do": [
                    {
                        "op": "create",
                        "target": "linear:issue",
                        "fields": {
                            "title": "{x.title}",
                            "description": "From {x.url}\n\n{x.body}",
                            "priority": 1,
                        },
                        "why": "Urgent before the break",
                        "as": "moved",
                    },
                    {
                        "op": "create",
                        "target": "github:comment",
                        "fields": {"issue": "{x.ref}", "body": "Picked up in Linear: {moved.ref}"},
                        "why": "Leave a pointer",
                    },
                    {
                        "op": "update",
                        "target": "{x.ref}",
                        "fields": {"labels": {"add": ["handed-off"], "drop": ["{label}"]}},
                        "why": "Handed off",
                        "uses": ["{moved.ref}"],
                    },
                ],
            },
            {
                "gather": "list",
                "in": {"app": "github", "kind": "issue"},
                "where": {"labels": {"has": "handed-off"}},
                "line": "- {x.title}",
            },
            {
                "if": "list",
                "do": [
                    {
                        "op": "create",
                        "target": "desk:note",
                        "fields": {"title": "Handoff {today}", "text": "{list}"},
                        "why": "A record for January",
                    },
                    {
                        "op": "create",
                        "target": "discord:message",
                        "fields": {
                            "channel": "{channel}",
                            "text": "Handed off before the break:\n{list}",
                        },
                        "why": "Tell the team",
                    },
                ],
            },
        ],
    },
]
HOLE = re.compile(r"\{([^{}]+)\}")


class Env(dict):
    def text(self, value):
        if isinstance(value, str):
            whole = HOLE.fullmatch(value)
            if whole:
                return self.value(whole.group(1))
            return HOLE.sub(lambda m: str(self.value(m.group(1))), value)
        if isinstance(value, list):
            return [self.text(v) for v in value]
        if isinstance(value, dict):
            return {k: self.text(v) for k, v in value.items()}
        return value

    def value(self, name: str):
        m = re.fullmatch(r"today([+-]\d+)?", name)
        if m:
            return (self["_now"].date() + dt.timedelta(days=int(m.group(1) or 0))).isoformat()
        m = re.fullmatch(r"(\w+)\+(i1?)\*(\w+)", name)
        if m:
            start = dt.datetime.strptime(str(self[m.group(1)]), "%H:%M")
            return (
                start
                + dt.timedelta(minutes=(self["i"] + (m.group(2) == "i1")) * int(self[m.group(3)]))
            ).strftime("%H:%M")
        node = self
        for part in name.split("."):
            if not isinstance(node, dict) or part not in node:
                raise Refused(f"The recipe mentions {{{name}}}, which doesn't exist here")
            node = node[part]
        return node


def passes(value, test, env: Env) -> bool:
    if not isinstance(test, dict):
        return value == env.text(test)
    for op, want in test.items():
        want = env.text(want)
        if op == "has":
            ok = want in (value or [])
        elif op == "lacks":
            ok = want not in (value or [])
        elif op == "not":
            ok = value != want
        elif op == "contains":
            ok = str(want).lower() in str(value or "").lower()
        elif op == "older_than":
            ok = (
                bool(value)
                and str(value)[:10]
                < (env["_now"].date() - dt.timedelta(days=int(want))).isoformat()
            )
        elif op == "by":
            ok = bool(value) and str(value)[:10] <= str(want)
        elif op == "over":
            ok = value is not None and float(value) > float(want)
        elif op == "under":
            ok = value is not None and float(value) < float(want)
        else:
            raise Refused(f"Recipes don't know the test {op}")
        if not ok:
            return False
    return True


def run(
    recipe: dict,
    world: Rehearsal,
    params: dict | None = None,
    now: dt.datetime | None = None,
    us: bool = False,
) -> str:
    if recipe.get("job"):
        return home.JOBS[recipe["job"]](
            world, now or dt.datetime.now(), us=us, **{**recipe.get("ask", {}), **(params or {})}
        )
    env = Env({**recipe.get("ask", {}), **(params or {}), "_now": now or dt.datetime.now(), "i": 0})

    def pick(step):
        q = env.text(step["in"])
        app = world.app(q.pop("app"))
        rows = [
            {**r, "url": ("~" not in r["ref"] and app.link(r["ref"])) or r["ref"]}
            for r in world.list(app.name, q.pop("kind"), **q)
        ]
        return [
            r
            for r in rows
            if all(passes(r.get(f), t, env) for f, t in step.get("where", {}).items())
        ][: step.get("most", 200)]

    def act(actions):
        for a in actions:
            target, fields = env.text(a["target"]), env.text(a.get("fields", {}))
            for f, v in fields.items():
                if isinstance(v, dict) and set(v) <= {"add", "drop"}:
                    old = (world.read(target) or {}).get(f) or []
                    fields[f] = sorted((set(old) | set(v.get("add", []))) - set(v.get("drop", [])))
            got = world.change(
                a["op"], target, fields, env.text(a.get("why", "")), env.text(a.get("uses", []))
            )
            if a.get("as"):
                env[a["as"]] = got

    for step in recipe["steps"]:
        if "for" in step:
            for i, row in enumerate(pick(step)):
                env["i"], env[step["for"]] = i, row
                act(step["do"])
        elif "gather" in step:
            lines = []
            for row in pick(step):
                env["x"] = row
                lines.append(env.text(step["line"]))
            env[step["gather"]] = "\n".join(lines)
        elif "if" in step:
            if env.get(step["if"]):
                act(step["do"])
        else:
            raise Refused("A recipe step needs for, gather or if")
    return ""


def check(recipe: dict) -> dict:
    if (
        not isinstance(recipe, dict)
        or not recipe.get("name")
        or not isinstance(recipe.get("steps"), list)
        or not recipe["steps"]
    ):
        raise Refused("A recipe needs a name and at least one step")
    for s in recipe["steps"]:
        if not {"for", "gather", "if"} & set(s) or (
            "in" in s and not {"app", "kind"} <= set(s["in"])
        ):
            raise Refused("Each step needs for, gather or if, and an app and kind to read from")
        for a in s.get("do", []):
            if a.get("op") not in ("create", "update", "remove") or not a.get("target"):
                raise Refused("Each action needs an op (create, update or remove) and a target")
    return recipe
