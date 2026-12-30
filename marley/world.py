from __future__ import annotations

import copy
import re
import threading
from collections import defaultdict

from .journal import Journal, canon, new_id

CLEAN, TRACE, PERMANENT = "clean", "trace", "permanent"
PROVISIONAL = re.compile(r"[a-z][\w-]*:[a-z]+/(?:[^\s\"'<>()\[\],]*/)?~\d+")


class Refused(ValueError):
    pass


class Conflict(RuntimeError):
    def __init__(self, message: str, fields: dict):
        super().__init__(message)
        self.fields = fields


class App:
    name = "app"
    title = "App"
    kinds: dict[str, dict[str, str]] = {}
    drifts: tuple = ()
    local = False

    def list(self, kind: str, **query) -> list[dict]:
        raise Refused(f"{self.title} can't list {kind}")

    def read(self, ref: str) -> dict | None:
        raise NotImplementedError

    def create(self, kind: str, fields: dict, key: str) -> str:
        raise NotImplementedError

    def update(self, ref: str, fields: dict) -> None:
        raise NotImplementedError

    def remove(self, ref: str) -> None:
        raise NotImplementedError

    def find(self, kind: str, fields: dict, key: str) -> str | None:
        return None

    def pack(self, fields: dict | None) -> dict | None:
        return fields

    def unpack(self, fields: dict | None) -> dict | None:
        return fields

    def gone(self, fields: dict | None) -> bool:
        return fields is None

    def link(self, ref: str) -> str | None:
        return None

    def ref(self, *parts) -> str:
        return f"{self.name}:" + "/".join(str(p) for p in parts)

    def tail(self, ref: str) -> list[str]:
        return ref.split(":", 1)[1].split("/")


def app_of(ref: str) -> str:
    if not isinstance(ref, str) or ":" not in ref:
        raise Refused(f"{ref!r} is not a reference like github:issue/owner/repo/12")
    return ref.split(":", 1)[0]


def kind_of(ref: str) -> str:
    return ref.split(":", 1)[1].split("/", 1)[0]


def summary(fields: dict | None) -> str:
    fields = fields or {}
    if "path" in fields:
        return fields["path"]
    for name in ("title", "name", "tool", "text", "body"):
        if fields.get(name):
            return re.sub(r"\s+", " ", str(fields[name]))[:90]
    return ""


def describe(change: dict) -> str:
    app, op = change.get("title", change["app"]), change["op"]
    before, after = change.get("before") or {}, change.get("after") or {}
    kind = {"item": "shopping item"}.get(change["kind"], change["kind"])
    if change["app"] == "files":
        return {"create": "Create", "remove": "Delete", "update": "Edit"}[
            op
        ] + f" the file {(before or after).get('path')}"
    what = summary(before) or summary(after) or change.get("ref", "")
    if change["kind"] == "person" and op == "create":
        return f"Remember {what}'s birthday"
    if change["app"] == "mail" and change["kind"] == "thread":
        f = change["fields"]
        verb = (
            "Archive"
            if f.get("inbox") is False
            else "Bring back"
            if f.get("inbox")
            else "Star"
            if f.get("starred")
            else "Unstar"
            if "starred" in f
            else "Mark as read:"
            if f.get("unread") is False
            else "Mark as unread:"
        )
        return (
            f"{verb} the email “{what}” from {re.sub(r'<.*?>', '', before.get('from', '')).strip()}"
        )
    if op == "create":
        extra = f" to {after['channel']}" if after.get("channel") else ""
        if change["kind"] == "bill":
            cost = after.get("amount") or 0
            what += (
                f", {after.get('currency', '')}{cost:.2f}" if isinstance(cost, (int, float)) else ""
            )
        return f"Create {app} {kind}{extra}: {what}"
    if op == "remove":
        return f"Remove {app} {kind}: {what}"
    parts = []
    for f in change["fields"]:
        old, new = before.get(f), after.get(f)
        if f == "content":
            parts.append("edit its contents")
            continue
        if isinstance(new, list):
            add, gone = (
                [x for x in new if x not in (old or [])],
                [x for x in old or [] if x not in new],
            )
            parts += ([f"add {', '.join(map(str, add))}"] if add else []) + (
                [f"drop {', '.join(map(str, gone))}"] if gone else []
            )
        else:
            parts.append(f"set {f} to {str(new)[:60]}")
    tags = f" [{', '.join(before['labels'])}]" if before.get("labels") else ""
    return f"Change {app} {kind} “{what}”{tags}: {'; '.join(parts)}"


class Rehearsal:
    def __init__(self, apps: dict[str, App], goal: str = ""):
        self.apps, self.goal = apps, goal
        self.seen: dict[str, dict | None] = {}
        self.overlay: dict[str, dict | None] = {}
        self.writer: dict[str, list[int]] = defaultdict(list)
        self.changes: list[dict] = []
        self.reads: list[str] = []
        self.count = 0
        self.lock = threading.RLock()

    def app(self, name: str) -> App:
        if name not in self.apps:
            raise Refused(f"No app called {name}. Connected: {', '.join(sorted(self.apps))}")
        return self.apps[name]

    def read(self, ref: str) -> dict | None:
        with self.lock:
            if ref in self.overlay:
                return copy.deepcopy(self.overlay[ref])
            if "~" in ref:
                raise Refused(f"{ref} was never created in this rehearsal")
            if ref not in self.seen:
                self.seen[ref] = self.app(app_of(ref)).read(ref)
                self.reads.append(ref)
            return copy.deepcopy(self.seen[ref])

    def list(self, app: str, kind: str, **query) -> list[dict]:
        a = self.app(app)
        if kind not in a.kinds:
            raise Refused(f"{a.title} has no {kind}. It has: {', '.join(a.kinds)}")
        with self.lock:
            rows = {}
            for row in a.list(kind, **query):
                self.seen.setdefault(row["ref"], {k: v for k, v in row.items() if k != "ref"})
                rows[row["ref"]] = self.seen[row["ref"]]
            for ref, fields in self.overlay.items():
                if app_of(ref) == app and kind_of(ref) == kind and (ref in rows or "~" in ref):
                    rows[ref] = fields
            return [{"ref": r, **copy.deepcopy(f)} for r, f in rows.items() if f is not None]

    def change(
        self,
        op: str,
        target: str,
        fields: dict | None = None,
        why: str = "",
        uses: list[str] | None = None,
    ) -> dict:
        fields = copy.deepcopy(fields or {})
        app, kind = self.app(app_of(target)), kind_of(target)
        if kind not in app.kinds:
            raise Refused(f"{app.title} has no {kind}. It has: {', '.join(app.kinds)}")
        if op not in app.kinds[kind]:
            raise Refused(f"{app.title} can't {op} a {kind}")
        with self.lock:
            n = len(self.changes)
            if op == "create":
                self.count += 1
                scope = target.split(":", 1)[1].split("/", 1)
                ref = (
                    f"{app.name}:{kind}/"
                    + (scope[1].rstrip("/") + "/" if len(scope) > 1 and scope[1] else "")
                    + f"~{self.count}"
                )
                before, after = None, fields
            else:
                ref, before = target, self.read(target)
                if before is None:
                    raise Refused(f"{target} does not exist")
                if op == "update":
                    fields = {k: v for k, v in fields.items() if before.get(k) != v}
                    if not fields:
                        return {"ref": ref, "unchanged": True}
                    after = {**before, **fields}
                else:
                    after = None
            needs = set(self.writer[ref][-1:])
            text = canon(fields)
            for other in list(self.writer):
                if other in text or other in (uses or []):
                    needs.update(self.writer[other][-1:])
            row = {
                "n": n,
                "op": op,
                "app": app.name,
                "title": app.title,
                "kind": kind,
                "ref": ref,
                "target": target,
                "fields": fields,
                "before": before,
                "after": copy.deepcopy(after),
                "why": why,
                "needs": sorted(needs),
                "undo": app.kinds[kind][op],
                "base": self.seen.get(ref) if ref in self.seen else None,
            }
            row["text"] = PROVISIONAL.sub(
                lambda m: f"“{summary(self.overlay.get(m.group(0))) or 'the new one'}”",
                describe(row),
            )
            self.changes.append(row)
            self.overlay[ref] = after
            self.writer[ref].append(n)
            return {"ref": ref}


def closure(rows: list[dict], chosen: set, key: str = "n", down: bool = False) -> set:
    needs = {r[key]: set(r["needs"]) for r in rows}
    out, todo = set(), list(chosen)
    while todo:
        n = todo.pop()
        if n in out:
            continue
        out.add(n)
        todo += (
            [m for m, deps in needs.items() if n in deps]
            if down
            else [m for m in needs.get(n, ()) if m in needs]
        )
    return out


class Live:
    def __init__(self, apps: dict[str, App], journal: Journal):
        self.apps, self.journal = apps, journal
        self.lock = threading.RLock()

    def commit(
        self,
        changes: list[dict],
        run: str,
        goal: str = "",
        past: dict | None = None,
        stop=lambda: False,
        by: str = "you",
    ) -> list[dict]:
        """Apply approved changes in dependency order."""
        past = {} if past is None else past
        real: dict[str, str] = past.setdefault("real", {})
        made: dict[str, str] = past.setdefault("made", {})
        results = []
        with self.lock:
            for c in changes:
                if stop():
                    results.append(
                        {
                            "n": c["n"],
                            "status": "stopped",
                            "error": "You stopped Marley before this one",
                        }
                    )
                    continue
                missing = [n for n in c["needs"] if str(n) not in made]
                if missing:
                    results.append(
                        {
                            "n": c["n"],
                            "status": "skipped",
                            "error": "Something it needs did not happen",
                        }
                    )
                    continue
                link = new_id("l-")
                ref = real.get(c["ref"], c["ref"])
                fields = self._swap(c["fields"], real)
                app = self.apps[c["app"]]
                try:
                    pre = None
                    if c["op"] != "create":
                        pre = app.read(ref)
                        self._still_true(c, pre, touched_before=c["ref"] in real, drifts=app.drifts)
                    target = "/".join(real.get(c["target"], c["target"]).split("/"))
                    self.journal.append(
                        "intended",
                        link,
                        {
                            "run": run,
                            "goal": goal,
                            "op": c["op"],
                            "app": c["app"],
                            "kind": c["kind"],
                            "target": target,
                            "ref": None if c["op"] == "create" else ref,
                            "fields": app.pack(fields),
                            "pre": app.pack(pre),
                            "why": c["why"],
                            "text": self._swap(c["text"], real),
                            "undo": c["undo"],
                            "needs": [made[str(n)] for n in c["needs"] if str(n) in made],
                            "by": by,
                        },
                    )
                    ref, post = self._do(link, c["op"], app, c["kind"], target, ref, fields)
                    self.journal.append("done", link, {"ref": ref, "post": app.pack(post)})
                    real[c["ref"]], made[str(c["n"])] = ref, link
                    results.append({"n": c["n"], "status": "done", "link": link, "ref": ref})
                except Exception as e:
                    if self.journal.events(link=link):
                        self.journal.append("failed", link, {"error": str(e)[:500]})
                    results.append(
                        {
                            "n": c["n"],
                            "status": "conflict" if isinstance(e, Conflict) else "failed",
                            "error": str(e)[:500],
                        }
                    )
        return results

    def _do(self, link, op, app, kind, target, ref, fields):
        if op == "create":
            scope = target.split(":", 1)[1].split("/", 1)
            ref = app.create(kind if len(scope) < 2 else f"{kind}/{scope[1]}", fields, link)
            return ref, (app.read(ref) if app.kinds[kind]["create"] != PERMANENT else fields)
        if op == "update":
            app.update(ref, fields)
            return ref, app.read(ref)
        app.remove(ref)
        return ref, app.read(ref)

    def _swap(self, value, real: dict[str, str]):
        if isinstance(value, str):
            if value in real:
                return real[value]

            def sub(m):
                got = real.get(m.group(0))
                return (self.apps[app_of(got)].link(got) or got) if got else m.group(0)

            return PROVISIONAL.sub(sub, value)
        if isinstance(value, list):
            return [self._swap(v, real) for v in value]
        if isinstance(value, dict):
            return {k: self._swap(v, real) for k, v in value.items()}
        return value

    @staticmethod
    def _still_true(c: dict, now: dict | None, touched_before: bool, drifts: tuple = ()) -> None:
        if now is None:
            raise Conflict("It no longer exists", {})
        if touched_before or c.get("base") is None:
            return
        names = c["fields"] if c["op"] == "update" else set(now) - set(drifts)
        moved = {f: now.get(f) for f in names if now.get(f) != c["base"].get(f)}
        if moved:
            raise Conflict(f"Someone changed {', '.join(moved)} after the rehearsal", moved)

    def undo_plan(self, ids: list[str]) -> dict:
        links = self.journal.links()
        for i in ids:
            if i not in links:
                raise Refused(f"No link {i}")
        live = [link for link in links.values() if link["status"] in ("done", "undoing")]
        wanted = [i for i in ids if links[i]["status"] in ("done", "undoing")]
        for link in live:
            link["needs"] = link["needs"] + [
                e["id"]
                for e in live
                if e["seq"] < link["seq"]
                and e["ref"] == link["ref"]
                and (e["op"] != "update" or set(e["fields"]) & set(link["fields"]))
            ]
        ids_ = closure(live, set(wanted), "id", down=True)
        rows = sorted((link for link in live if link["id"] in ids_), key=lambda link: -link["seq"])
        return {
            "links": [
                {
                    "id": link["id"],
                    "text": link["text"],
                    "app": link["app"],
                    "undo": link["undo"],
                    "asked": link["id"] in wanted,
                }
                for link in rows
            ],
            "permanent": [link["id"] for link in rows if link["undo"] == PERMANENT],
        }

    def undo(self, ids: list[str], force: bool = False, reason: str = "") -> list[dict]:
        with self.lock:
            order = [r["id"] for r in self.undo_plan(ids)["links"]]
            return [self._undo_one(i, force, reason) for i in order]

    def _undo_one(self, link_id: str, force: bool, reason: str) -> dict:
        """Undo one change unless it was edited since."""
        link = self.journal.links()[link_id]
        if link["undo"] == PERMANENT:
            return {
                "id": link_id,
                "text": link["text"],
                "status": "permanent",
                "note": "This can't be taken back.",
            }
        app, moved = self.apps.get(link["app"]), self.journal.get("moved", {})
        if app is None:
            return {
                "id": link_id,
                "text": link["text"],
                "status": "failed",
                "note": f"{link['app']} is not connected.",
            }
        link = {**link, **{f: app.unpack(link.get(f)) for f in ("fields", "pre", "post")}}
        ref = link["ref"]
        while ref in moved:
            ref = moved[ref]
        try:
            self.journal.append("undoing", link_id, {"reason": reason})
            now, kept, out = app.read(ref), {}, {}
            if link["op"] == "update":
                if now is None:
                    kept = {"*": "It was deleted by someone else"}
                else:
                    back = {}
                    for f in link["fields"]:
                        was, made, cur = (
                            (link["pre"] or {}).get(f),
                            (link["post"] or {}).get(f),
                            now.get(f),
                        )
                        value, theirs = merge(was, made, cur)
                        if theirs is not None and force:
                            value, theirs = was, None
                        if theirs is not None:
                            kept[f] = theirs
                        if value != cur:
                            back[f] = value
                    if back:
                        app.update(ref, back)
                    out["restored"] = app.pack(back)
            elif link["op"] == "create":
                post = link["post"] or {}
                edits = (
                    {}
                    if app.gone(now)
                    else {
                        f: v
                        for f, v in now.items()
                        if f not in app.drifts
                        and (
                            v != post[f]
                            if f in post
                            else v not in (None, "", 0, False, "Other") and v != []
                        )
                    }
                )
                if edits and not force:
                    kept = edits
                elif not app.gone(now):
                    app.remove(ref)
            else:
                if now is None or link["undo"] == TRACE:
                    if now is None:
                        new = app.create(self._scope(link["ref"]), link["pre"], link_id + "-back")
                        if new != ref:
                            self.journal.set("moved", {**moved, ref: new})
                            out["recreated"] = new
                    else:
                        app.update(ref, {f: v for f, v in link["pre"].items() if now.get(f) != v})
            if kept and not out.get("restored"):
                self.journal.append("conflict", link_id, {"kept": app.pack(kept)})
                return {
                    "id": link_id,
                    "text": link["text"],
                    "status": "conflict",
                    "kept": kept,
                    "note": "Someone has changed this since. Left as it is.",
                }
            self.journal.append(
                "undone",
                link_id,
                {"kept": app.pack(kept), "trace": link["undo"] == TRACE, "reason": reason, **out},
            )
            return {
                "id": link_id,
                "text": link["text"],
                "status": "undone",
                "kept": kept,
                **(
                    {"note": "Undone, but the app still shows that it happened."}
                    if link["undo"] == TRACE
                    else {}
                ),
            }
        except Exception as e:
            self.journal.append("stuck", link_id, {"error": f"Couldn't undo this: {str(e)[:300]}"})
            return {"id": link_id, "text": link["text"], "status": "failed", "note": str(e)[:300]}

    @staticmethod
    def _scope(ref: str) -> str:
        body = ref.split(":", 1)[1]
        return body.rsplit("/", 1)[0] if body.count("/") > 1 else kind_of(ref)

    def recover(self) -> list[dict]:
        out = []
        for link in self.journal.links().values():
            if link["status"] == "undoing":
                out.append(self._undo_one(link["id"], False, link.get("reason", "")))
                continue
            if link["status"] != "intended":
                continue
            app = self.apps.get(link["app"])
            try:
                if app is None:
                    raise Refused(f"{link['app']} is not connected")
                link = {**link, "fields": app.unpack(link["fields"])}
                if link["op"] == "create":
                    ref = app.find(
                        link["kind"]
                        if "/" not in link["target"]
                        else link["target"].split(":", 1)[1],
                        link["fields"],
                        link["id"],
                    )
                    if ref is None and link["undo"] == PERMANENT:
                        self.journal.append(
                            "unsure",
                            link["id"],
                            {"error": "It may or may not have been sent. Not sending it twice."},
                        )
                        out.append({"id": link["id"], "status": "unsure"})
                        continue
                    if ref is None:
                        ref, post = self._do(
                            link["id"],
                            "create",
                            app,
                            link["kind"],
                            link["target"],
                            None,
                            link["fields"],
                        )
                    else:
                        post = app.read(ref)
                else:
                    ref, now = link["ref"], app.read(link["ref"])
                    done = (
                        now is None
                        if link["op"] == "remove"
                        else now is not None
                        and all(now.get(f) == v for f, v in link["fields"].items())
                    )
                    post = (
                        now
                        if done
                        else self._do(
                            link["id"],
                            link["op"],
                            app,
                            link["kind"],
                            link["target"],
                            ref,
                            link["fields"],
                        )[1]
                    )
                self.journal.append("done", link["id"], {"ref": ref, "post": app.pack(post)})
                out.append({"id": link["id"], "status": "done"})
            except Exception as e:
                self.journal.append("failed", link["id"], {"error": str(e)[:500]})
                out.append({"id": link["id"], "status": "failed", "error": str(e)[:300]})
        return out


def merge(was, made, now):
    if now == made:
        return was, None
    if now == was:
        return now, None
    if isinstance(made, list) and isinstance(now, list) and isinstance(was or [], list):
        added, gone = (
            [x for x in made if x not in (was or [])],
            [x for x in was or [] if x not in made],
        )
        return [x for x in now if x not in added] + [x for x in gone if x not in now], None
    return now, now
