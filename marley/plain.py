"""Everyday requests that need no model: reminders, notes, appointments, issue chores.
Anything it isn't sure of is left for the model, or honestly declined."""
from __future__ import annotations

import datetime as dt
import re

from .world import Refused, Rehearsal

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DATE = re.compile(r"\b(?:(?:on|by|this|next)\s+)?(today|tonight|tomorrow|" + "|".join(DAYS) + r"|\d{4}-\d\d-\d\d|in (\d+) (day|week)s?)\b", re.I)
TIME = re.compile(r"\b(?:at\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)\b|\bat\s+(\d{1,2})(?::(\d\d))?\b|\b(\d{1,2}):(\d\d)\b|\b(?:at\s+)?(noon|midnight)\b", re.I)


def when(text: str, now: dt.datetime) -> tuple[str, str, str]:
    """(what is left of the text, date or '', time or '')"""
    day, clock = "", ""
    m = DATE.search(text)
    if m:
        w = m.group(1).lower()
        if w in ("today", "tonight"): d = now.date()
        elif w == "tomorrow": d = now.date() + dt.timedelta(days=1)
        elif w in DAYS: d = now.date() + dt.timedelta(days=(DAYS.index(w) - now.weekday() - 1) % 7 + 1)
        elif m.group(2): d = now.date() + dt.timedelta(days=int(m.group(2)) * (7 if m.group(3).lower() == "week" else 1))
        else:
            try: d = dt.date.fromisoformat(w)
            except ValueError: raise Refused(f"{w} isn't a real date")
        day, text = d.isoformat(), text[:m.start()] + " " + text[m.end():]
    m = TIME.search(text)
    if m:
        if m.group(8): h, mi = (12 if m.group(8).lower() == "noon" else 0), 0
        else:
            h = int(m.group(1) or m.group(4) or m.group(6))
            mi = int(m.group(2) or m.group(5) or m.group(7) or 0)
            half = (m.group(3) or "").lower()
            if half: h = h % 12 + (12 if half == "pm" else 0)
            elif m.group(4) and not m.group(5) and 1 <= h <= 7: h += 12  # "at 3" means the afternoon
        if h > 23 or mi > 59:
            raise Refused("That isn't a real time")
        clock, text = f"{h:02d}:{mi:02d}", text[:m.start()] + " " + text[m.end():]
    return re.sub(r"\s+", " ", text).strip(" ,.;-"), day, clock


def cap(t: str) -> str:
    return t[:1].upper() + t[1:]


def add_hour(clock: str) -> str:
    h, m = map(int, clock.split(":"))
    return f"{min(h + 1, 23):02d}:{m if h < 23 else 59:02d}"


def understand(goal: str, world: Rehearsal, now: dt.datetime | None = None) -> str | None:
    """Propose what was asked and say so, or return None if this isn't for us."""
    now, g = now or dt.datetime.now(), goal.strip().rstrip(".!")
    m = re.match(r"(?:please\s+)?(?:remind me (?:to|about)|remember to|to-?do:?|task:?|add (?:a )?task(?: to)?:?)\s+(.+)", g, re.I | re.S)
    if m:
        what, day, clock = when(m.group(1), now)
        if not what:
            return None
        world.change("create", "desk:task", {"title": cap(what), "due": day, "notes": f"At {clock}" if clock else ""}, "You asked for a reminder")
        return f"I'll put it on your desk{f' for {day}' if day else ''}{f' at {clock}' if clock else ''}."
    m = re.match(r"(?:please\s+)?(?:note(?: down)?:?|write down:?|jot down:?)\s+(.+)", g, re.I | re.S)
    if m:
        text = m.group(1).strip()
        world.change("create", "desk:note", {"title": cap(text.splitlines()[0][:70]), "text": text}, "You asked for a note")
        return "I'll keep a note."
    m = re.match(r"(?:please\s+)?(?:schedule|book|meet(?:ing)?(?: with)?|block(?: out)?|call with|lunch with|dinner with|coffee with)\s+(.+)", g, re.I | re.S)
    if m:
        what, day, clock = when(g if re.match(r"(meet|call|lunch|dinner|coffee)", g, re.I) else m.group(1), now)
        if not clock:
            return None
        day = day or (now.date() if clock > f"{now:%H:%M}" else now.date() + dt.timedelta(days=1)).isoformat()
        end = add_hour(clock)
        busy = [e for e in world.list("desk", "event") if e["start"] < f"{day} {end}" and e["end"] > f"{day} {clock}"]
        world.change("create", "desk:event", {"title": cap(what), "start": f"{day} {clock}", "end": f"{day} {end}"}, "You asked for it")
        return f"{cap(what)}, {day} from {clock} to {end}." + (f" It overlaps with {busy[0]['title']}." if busy else " You're free then.")
    m = re.match(r"(?:mark|tick off|finish|done:?|complete)\s+(.+?)(?:\s+(?:as )?done)?$", g, re.I)
    if m:
        want = m.group(1).lower()
        rows = [t for t in world.list("desk", "task") if not t["done"] and want in t["title"].lower()]
        if len(rows) != 1:
            return None
        world.change("update", rows[0]["ref"], {"done": True}, "You said it's done")
        return "Ticked off."
    m = re.match(r"(close|reopen|label|unlabel|assign)\s+(?:issue\s+)?#?(\d+)(?:\s+(?:as|to|with)?\s*(.+))?$", g, re.I)
    if m and "github" in world.apps:
        verb, number, rest = m.group(1).lower(), m.group(2), (m.group(3) or "").strip()
        rows = [i for i in world.list("github", "issue", state="all") if i["ref"].endswith("/" + number)]
        if len(rows) != 1:
            raise Refused(f"I found {len(rows) or 'no'} GitHub issues numbered {number}")
        issue = rows[0]
        if verb in ("close", "reopen"):
            fields = {"state": "closed" if verb == "close" else "open"}
        elif not rest:
            return None
        elif verb == "assign":
            fields = {"assignees": sorted({*issue["assignees"], rest.lstrip("@")})}
        else:
            tags = {t.strip() for t in re.split(r",| and ", rest) if t.strip()}
            fields = {"labels": sorted(set(issue["labels"]) | tags if verb == "label" else set(issue["labels"]) - tags)}
        world.change("update", issue["ref"], fields, "You asked for it")
        return f"“{issue['title']}”."
    return None
