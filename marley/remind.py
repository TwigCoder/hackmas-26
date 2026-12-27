"""What to tell you when you come back.

Nothing here is a copy that could go stale. Reminders are worked out from your dates, to-dos,
bills and birthdays each time you look, and each has an id hashed from the item, its date and
its time. "Got it" is remembered against that id. So if you rename something the reminder says
the new name, if you move it the id changes and it will remind you again, and if you delete it
the reminder is gone too.
"""
from __future__ import annotations

import datetime as dt
import hashlib

from . import say

AHEAD = {"person": 7, "bill": 3, "event": 1}  # days of warning, as well as on the day
LATE = {"person": 3, "bill": 60, "task": 60, "event": 0}  # how long a missed one is still worth saying


def key_of(ref: str, day: str, time: str, stage: str) -> str:
    return hashlib.sha256("|".join((ref, day, time, stage)).encode()).hexdigest()[:16]


def birthday_on(birthday: str, near: dt.date) -> dt.date:
    """This year's or next year's, whichever we're closer to being about."""
    mo, d = int(birthday[-5:-3]), int(birthday[-2:])
    def on(y):
        try: return dt.date(y, mo, d)
        except ValueError: return dt.date(y, 2, 28)
    return next(x for x in (on(near.year - 1), on(near.year), on(near.year + 1)) if x >= near - dt.timedelta(days=LATE["person"]))


def items(m) -> list[tuple]:
    """(kind, row, day, time)"""
    desk, today, out = m.apps["desk"], m.clock().date(), []
    out += [("person", p, birthday_on(p["birthday"], today).isoformat(), "") for p in desk.list("person") if p["birthday"]]
    out += [("task", t, t["due"], t["time"]) for t in desk.list("task") if not t["done"] and t["due"]]
    out += [("bill", b, b["due"], "") for b in desk.list("bill") if not b["paid"] and b["due"]]
    events = desk.list("event") + ((getattr(m, "seen_world", None) or (0, None))[1] or {}).get("calendar", [])
    return out + [("event", e, e["start"][:10], "" if e.get("allday") else e["start"][11:]) for e in say.expand(events, today, today + dt.timedelta(days=AHEAD["event"])) if e["start"][:10] >= today.isoformat()]


def tell(m, kind: str, x: dict, day: dt.date, time: str, today: dt.date) -> str:
    n = (day - today).days
    when = "today" if n == 0 else "tomorrow" if n == 1 else "yesterday" if n == -1 else f"on {say.day(day, m.us)}" if n > 6 or n < 0 else f"on {day:%A}"
    at = f" at {say.clock(time)}" if time else ""
    if kind == "person":
        age = day.year - int(x["birthday"][:4]) if len(x["birthday"]) > 5 else 0
        turn = f" {x['name']} {'turned' if n < 0 else 'turns'} {age}." if 0 < age < 120 else ""
        return f"It's {x['name']}'s birthday today.{turn}" if n == 0 else f"{x['name']}'s birthday {'was' if n < 0 else 'is'} {when}.{turn}"
    if kind == "bill":
        cost = f"{x['currency']}{x['amount']:,.2f}"
        return f"{x['title']}, {cost}, {'was' if n < 0 else 'is'} due {when}."
    if kind == "event": return f"{x['title']} is {when}{at}."
    return f"{x['title']}: {'was due' if n < 0 else 'due'} {when}{at}."


def due(m) -> list[dict]:
    now = m.clock(); today = now.date()
    seen, touched = m.journal.get("reminded") or {}, {}
    for l in m.journal.links().values():
        if l.get("ref") and l["status"] == "done": touched[l["ref"]] = max(l["at"], touched.get(l["ref"], 0))
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    out = []
    for kind, x, day, time in items(m):
        d = dt.date.fromisoformat(day); n = (d - today).days
        if not -LATE[kind] <= n <= AHEAD.get(kind, 0): continue
        stage = "day" if n == 0 else "soon" if n > 0 else "late"
        # You added or changed it today, so you know. A birthday today is worth saying anyway.
        if touched.get(x["ref"], 0) >= midnight and not (kind == "person" and n == 0) and not (time and n == 0 and time <= f"{now:%H:%M}"): continue
        if kind == "event" and n == 0 and x["end"] < f"{now:%Y-%m-%d %H:%M}": continue
        if kind == "person" and stage == "late" and key_of(x["ref"], day, time, "day") in seen: continue  # you knew on the day
        k = key_of(x["ref"], day, time, stage)
        until = seen.get(k)
        if until is not None and (until == "" or until > today.isoformat()): continue
        out.append({"key": k, "kind": kind, "ref": x["ref"], "stage": stage, "day": day, "time": time, "text": tell(m, kind, x, d, time, today), "note": x.get("notes", "") if kind == "person" else x.get("place", "")})
    order = {"day": 0, "late": 1, "soon": 2}
    return sorted(out, key=lambda r: (order[r["stage"]], r["kind"] != "person", r["day"], r["time"] or "~"))


def told(m, keys: list, later: bool = False) -> None:
    """You've seen it. `later` brings it back tomorrow."""
    today = m.clock().date()
    live = {r["key"] for r in due(m)}
    seen = m.journal.get("reminded") or {}
    for k in keys:
        if k in live: seen[k] = (today + dt.timedelta(days=1)).isoformat() if later else ""
    m.journal.set("reminded", dict(list(seen.items())[-400:]))
    m.mind.wake.set()
