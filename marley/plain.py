"""Everyday requests that need no model: reminders, notes, appointments, issue chores.
Anything it isn't sure of is left for the model, or honestly declined."""
from __future__ import annotations

import datetime as dt
import re

from . import say
from .reader import DATES, date_of
from .world import Refused, Rehearsal

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DATE = re.compile(r"\b(?:(?:on|by|this|next)\s+)?(today|tonight|tomorrow|" + "|".join(DAYS) + r"|\d{4}-\d\d-\d\d|in (\d+) (day|week)s?)\b", re.I)
TIME = re.compile(r"\b(?:at\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)\b|\bat\s+(\d{1,2})(?::(\d\d))?\b|\b(\d{1,2}):(\d\d)\b|\b(?:at\s+)?(noon|midnight)\b", re.I)


def when(text: str, now: dt.datetime, us: bool = False) -> tuple[str, str, str]:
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
    elif (m := DATES.search(text)) and (d := date_of(m, now.date(), us)):
        day, text = d.isoformat(), re.sub(r"\b(on|by|due|before)\s*$", "", text[:m.start()].rstrip()) + " " + text[m.end():]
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


def understand(goal: str, world: Rehearsal, now: dt.datetime | None = None, us: bool = False) -> str | None:
    """Propose what was asked and say so, or return None if this isn't for us."""
    now, g = now or dt.datetime.now(), goal.strip().rstrip(".!")
    calendar = "calendar" if "calendar" in world.apps else "desk"
    m = re.match(r"(?:please\s+)?(?:buy|get some|pick up|we need|we're out of|we are out of|shopping:?)\s+(.+)$|(?:please\s+)?(?:add|put)\s+(.+?)\s+(?:to|on)\s+(?:the\s+|my\s+|our\s+)?(?:shopping|grocery)(?: list)?$", g, re.I)
    if m:
        have = {i["title"].lower() for i in world.list("desk", "item") if not i["got"]}
        things = [cap(re.sub(r"^(a|an|the|some|more)\s+", "", t.strip(), flags=re.I)) for t in re.split(r",|\band\b|&", m.group(1) or m.group(2)) if t.strip()]
        for t in things:
            if t.lower() not in have:
                world.change("create", "desk:item", {"title": t}, "You asked for it")
        return "For your shopping list." if world.changes else "That's already on the list."
    m = re.match(r"(?:my|our|the)?\s*(.+?)\s+(?:expires?|runs? out|(?:is|are) (?:up|due) for renewal|needs? renewing|ends?)\s+(?:on\s+|in\s+)?(.+)$", g, re.I)
    if m and (d := DATES.search(m.group(2))) and (day := date_of(d, now.date(), us)) and day > now.date():
        what = m.group(1)
        early = 180 if re.search(r"passport|visa", what, re.I) else 30
        start = max(now.date(), day - dt.timedelta(days=early))
        world.change("create", "desk:task", {"title": f"Renew {what}", "due": start.isoformat(), "notes": f"Runs out on {say.day(day, us, year=True)}"}, "You told me when it runs out")
        return f"I'll remind you on {say.day(start, us, year=start.year != now.year)}, which leaves {'six months' if early == 180 else 'a month'} to sort it out." if start > now.date() else "That's close, so I've made it due today."
    if (again := say.repeats(g, now.date())) and not re.search(r"\bbill\b.*[£$€]|birthday", g, re.I):
        left, every, first, hint = again
        what, day, clock = when(re.sub(r"^(?:please\s+)?(?:remind me (?:to|about)|remember to|i need to)\s+", "", left, flags=re.I), now, us)
        if m := re.search(r"\bon the (\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?\b", what, re.I):
            n = int(m.group(1)); what = (what[:m.start()] + what[m.end():]).strip()
            first = say.following(now.date().replace(day=1) - dt.timedelta(days=1), "month", n) if 1 <= n <= 31 else None
            if first and first < now.date(): first = say.following(first, "month", n)
        what = re.sub(r"^(?:please\s+)?(?:remind me (?:to|about)|remember to|to)\s+", "", what, flags=re.I).strip(" ,")
        if len(what) > 2:
            clock = clock or hint
            due = day or (first or now.date()).isoformat()
            world.change("create", "desk:task", {"title": cap(what), "due": due, "time": clock, "every": every}, "You asked for a reminder")
            return f"I'll remind you {say.how_often(every)}{' at ' + say.clock(clock) if clock else ''}, starting {'today' if due == now.date().isoformat() else say.day(due, us)}."
    m = re.match(r"(.+?)(?:'s|s'|s’|’s)?\s+birthday\s*(?:is|:)?\s*(?:on\s+)?(.+)$", g, re.I)
    if m and (d := DATES.search(m.group(2))) and (day := date_of(d, now.date(), us)):
        who = cap(re.sub(r"^(my|our)\s+", "", m.group(1), flags=re.I))
        born = day.isoformat() if re.search(r"\b(19|20)\d\d\b", d.group(0)) and day.year < now.year else day.isoformat()[5:]
        world.change("create", "desk:person", {"name": who, "birthday": born}, "So I can remind you in good time")
        return f"I'll remember {who}'s birthday."
    m = re.match(r"(.+?\bbill)\b.*?([£$€])\s?([\d,]+(?:\.\d\d)?)(.*)$", g, re.I)
    if m:
        day = when(m.group(4), now, us)[1]
        world.change("create", "desk:bill", {"title": cap(m.group(1)), "amount": float(m.group(3).replace(",", "")), "currency": m.group(2), "due": day}, "You told me about it")
        return "I'll keep an eye on it. I never pay anything myself."
    m = re.match(r"(?:(?:my|our|a|the)\s+)?((?:holiday|vacation|trip|flight|dentist|doctor|hospital|vet|haircut|party|wedding|parents'? evening|appointment|interview|gym|class|match|game|concert)\b.*)$", g, re.I)
    if m and (DATE.search(g) or DATES.search(g)):
        dates = [x for x in (date_of(d, now.date(), us) for d in DATES.finditer(g)) if x]
        what, day, clock = when(m.group(1), now, us)
        clock, last = clock or "09:00", dates[1].isoformat() if len(dates) > 1 and dates[1] > dates[0] else ""
        if last:
            what = re.sub(r"\s*\b(from|to|until|till)\b.*$", "", what, flags=re.I)
        world.change("create", f"{calendar}:event", {"title": cap(what), "start": f"{day} {clock}", "end": f"{last or day} {add_hour(clock)}"}, "You told me about it")
        return f"{cap(what)}, {say.day(day, us)}{f' to {say.day(last, us)}' if last else ''}."
    m = re.match(r"(?:please\s+)?(?:remind me (?:to|about)|remember to|to-?do:?|task:?|add (?:a )?task(?: to)?:?)\s+(.+)", g, re.I | re.S)
    if m:
        what, day, clock = when(m.group(1), now, us)
        if not what:
            return None
        world.change("create", "desk:task", {"title": cap(what), "due": day, "time": clock}, "You asked for a reminder")
        return f"I'll remind you{f' for {say.day(day, us)}' if day else ''}{f' at {say.clock(clock)}' if clock else ''}."
    m = re.match(r"(?:please\s+)?(?:note(?: down)?:?|write down:?|jot down:?)\s+(.+)", g, re.I | re.S)
    if m:
        text = m.group(1).strip()
        world.change("create", "desk:note", {"title": cap(text.splitlines()[0][:70]), "text": text}, "You asked for a note")
        return "I'll keep a note."
    m = re.match(r"(?:please\s+)?(?:schedule|book|meet(?:ing)?(?: with)?|block(?: out)?|call with|lunch with|dinner with|coffee with)\s+(.+)", g, re.I | re.S)
    if m:
        what, day, clock = when(g if re.match(r"(meet|call|lunch|dinner|coffee)", g, re.I) else m.group(1), now, us)
        if not clock:
            return None
        day = day or (now.date() if clock > f"{now:%H:%M}" else now.date() + dt.timedelta(days=1)).isoformat()
        end = add_hour(clock)
        busy = [e for e in world.list(calendar, "event") if e["start"] < f"{day} {end}" and e["end"] > f"{day} {clock}"]
        world.change("create", f"{calendar}:event", {"title": cap(what), "start": f"{day} {clock}", "end": f"{day} {end}"}, "You asked for it")
        return f"{cap(what)}, {say.day(day, us)} from {say.clock(clock)} to {say.clock(end)}." + (f" It overlaps with {busy[0]['title']}." if busy else " You're free then.")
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
