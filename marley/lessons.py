from __future__ import annotations

import re
import time

from . import trust
from .ai import Away
from .world import Refused, new_id

KEEP = 60


def all_(m) -> list[dict]:
    return m.journal.get("lessons") or []


def about(m, link: dict) -> str:
    out = [link["text"], link.get("why") or ""]
    if link["kind"] in ("thread", "letter") and link.get("ref"):
        try:
            full = m.apps[link["app"]].read(link["ref"]) or {}
        except Exception:
            full = {}
        out += [f"From: {full.get('from', '')}", str(full.get("text", ""))[:600]]
    return "\n".join(x for x in out if x)


def _name(link: dict) -> str:
    who = re.search(r" from ([^“”]+)$", link["text"])
    return (
        who[1]
        if link["kind"] == "thread" and who
        else re.sub(r"^[A-Z][^:“]{0,60}: ", "", link["text"]).split(", ")[0]
    ).strip()


def _plain(link: dict) -> str:
    place = {
        "event": "the calendar",
        "task": "the to-dos",
        "bill": "the bills",
        "item": "the shopping list",
        "note": "the notes",
        "person": "the birthdays",
    }.get(link["kind"], "")
    if link["kind"] == "thread":
        return f"Leave emails from {_name(link)} in the inbox."
    return (
        f"Don’t add “{_name(link)}” to {place}."
        if link["op"] == "create" and place
        else f"Leave “{_name(link)}” alone."
    )


def _mark(kind: str, f: dict) -> list[str]:
    return [
        kind,
        str(f.get("title") or f.get("name") or "").lower(),
        str(f.get("due") or f.get("start") or ""),
    ]


def latest(m) -> str:
    done = [x for x in m.journal.links().values() if x["status"] == "done"]
    if not done:
        return "I haven’t done anything yet."
    last = str(done[-1].get("run") or "")
    run = [x for x in done if x.get("run") == last] if last.startswith("p-") else done[-1:]
    verb = {"create": "added", "update": "changed", "remove": "took off"}
    names: dict[str, list[str]] = {}
    for x in run:
        row = (m.apps["desk"].read(x["ref"]) or {}) if x["app"] == "desk" and x.get("ref") else {}
        now = row.get("title") or row.get("name")
        done_ = x["op"] == "update" and any(row.get(k) for k in ("got", "done", "paid"))
        names.setdefault("ticked off" if done_ else verb.get(x["op"], "changed"), []).append(
            now or _name(x)
        )
    said = [
        f"{v} {', '.join(n[:5][:-1]) + ' and ' + n[:5][-1] if len(n[:5]) > 1 else n[0]}"
        + (f", plus {len(n) - 5} more" if len(n) > 5 else "")
        for v, n in names.items()
    ]
    return f"Last, I {', and '.join(said)}. Say undo to take it back."


def amend(m, _id: str, why: str) -> dict:
    why = " ".join(why.split())[:400]
    if len(why) < 3:
        raise Refused("Tell me why first, so I know for next time.")
    link = m.journal.links().get(_id)
    if not link or link["status"] != "done":
        raise Refused("That’s already been undone.")
    text, fix = about(m, link), {}
    row = (
        m.apps["desk"].read(link["ref"])
        if link["app"] == "desk" and link["op"] == "create"
        else None
    )
    try:
        got = m.brain.lesson(text, why, {**row, "kind": link["kind"]} if row else None)
    except Away:
        got = {}
    fix = got.get("fix") or {}
    if fix:
        try:
            m.do("update", link["ref"], fix)
            said = "Fixed."
            m.journal.set(
                "corrected", [*(m.journal.get("corrected") or [])[-200:], _mark(link["kind"], row)]
            )
        except Refused:
            fix = {}
    if not fix:
        out = m.live.undo([_id], False, why)
        bad = next((r for r in out if r["id"] == _id and r["status"] != "undone"), None)
        if bad:
            raise Refused(
                "Someone else has changed that since, so I left it alone."
                if bad["status"] == "conflict"
                else "That couldn’t be undone."
            )
        said = "Undone."
    lesson = None
    if not (fix and not got.get("say")):
        lesson = {
            "id": new_id("le-"),
            "key": trust.key(link),
            "say": got.get("say") or _plain(link),
            "why": why,
            "about": got.get("about") or [_name(link)],
            "link": _id,
            "at": time.time(),
        }
        m.journal.set(
            "lessons",
            [x for x in all_(m) if x["say"].lower() != lesson["say"].lower()][-KEEP + 1 :]
            + [lesson],
        )
        m.mind.wake.set()
    return {"said": said + (f" I’ll remember: {lesson['say']}" if lesson else ""), "lesson": lesson}


def drop(m, _id: str) -> None:
    m.journal.set("lessons", [x for x in all_(m) if x["id"] != _id])
    m.mind.wake.set()


def heed(m, things: list[tuple[str, str]]) -> dict[int, dict]:
    keys = {k for k, _ in things}
    rules = [x for x in all_(m) if x["key"] in keys]
    if not rules or not things:
        return {}
    out = {
        n: r
        for n, (k, t) in enumerate(things)
        for r in rules
        if r["key"] == k and any(a.lower() in t.lower() for a in r["about"])
    }
    try:
        said = m.brain.heed(
            [f"{r['say']} (They said: {r['why']})" for r in rules], [t for _, t in things]
        )
    except Away:
        return out
    return {n: rules[r] for n, r in said.items() if rules[r]["key"] == things[n][0]}


def _renumber(changes: list[dict]) -> list[dict]:
    new = {c["n"]: i for i, c in enumerate(changes)}
    return [
        {**c, "n": new[c["n"]], "needs": [new[x] for x in c["needs"] if x in new]} for c in changes
    ]


def flag(m, changes: list[dict], alone: bool) -> list[dict]:
    old = m.journal.get("corrected") or []
    if old:
        changes = [
            c
            for c in changes
            if c["op"] != "create"
            or c["needs"]
            or _mark(c["kind"], c["fields"]) not in old
            or any(c["n"] in x["needs"] for x in changes)
        ]
        changes = _renumber(changes)
    hit = heed(m, [(trust.key(c), f"{c['text']}\n{c['why']}") for c in changes])
    if not hit:
        return changes
    gone = {changes[n]["n"] for n in hit}
    for c in changes:
        if any(x in gone for x in c["needs"]):
            gone.add(c["n"])
    if alone:
        return _renumber([c for c in changes if c["n"] not in gone])
    for n, r in hit.items():
        changes[n]["flags"].append({"kind": "lesson", "text": f"You told me: {r['say']}"})
    return changes
