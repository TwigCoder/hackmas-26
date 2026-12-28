"""What goes with what, so one change carries through.

A plan's to-dos and shopping belong to its event: they move when it moves and go when it goes. A receipt ticks off the
shopping list. A payment on a statement ticks off the bill it paid. Everything here is an ordinary change in the same
batch as the one that caused it, so one Undo takes it all back.
"""
from __future__ import annotations

import datetime as dt
import re

from . import know, money, say
from .world import Rehearsal

_d = lambda s: dt.date.fromisoformat(s[:10])
_flat = lambda s: re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def goes_with(m) -> dict[str, list[str]]:
    """{event: the to-dos and shopping made for it}. A plan with one event owns everything in it; with several, each owns what names it."""
    runs: dict[str, dict] = {}
    for l in m.journal.links().values():
        if l["op"] == "create" and l["status"] == "done" and l["app"] == "desk" and l["run"] != "you" and l["kind"] in ("event", "task", "item"): runs.setdefault(l["run"], {}).setdefault(l["kind"], []).append(l)
    desk, out = m.apps["desk"], {}
    for kinds in runs.values():
        events, rest = [l for l in kinds.get("event", []) if desk.read(l["ref"])], [l for l in kinds.get("task", []) + kinds.get("item", []) if desk.read(l["ref"])]
        if not events or not rest: continue
        for l in rest:
            row = desk.read(l["ref"]); about = _flat(f"{row.get('for', '')} {row.get('title', '')}")
            mine = [events[0]] if len(kinds["event"]) == 1 else [e for e in events if (t := _flat(re.sub(r"^\w+: ", "", desk.read(e["ref"])["title"]))) and len(t) > 3 and t in about]
            if len(mine) == 1: out.setdefault(mine[0]["ref"], []).append(l["ref"])
    return out


def anchors(m) -> dict[str, list[str]]:
    """{event: to-dos set for some days before it}: "remind me 2 days before my flight" follows the flight."""
    desk, out = m.apps["desk"], {}; events = [e for e in desk.list("event") if not e.get("every") and e["end"][:10] >= str(m.clock().date())]
    for l in m.journal.links().values():
        if l["op"] != "create" or l["status"] != "done" or l["kind"] != "task" or l["run"] == "you" or not (x := re.search(r"(?i)\b(?:before|after)\s+(?:my|the|our)\s+([\w' ]{3,40})", l.get("goal") or "")) or not desk.read(l["ref"]): continue
        words = set(_flat(x[1]).split()); hits = [e for e in events if words & set(_flat(e["title"]).split()) - {"the", "to", "with", "a", "my"}]
        if len(hits) == 1: out.setdefault(hits[0]["ref"], []).append(l["ref"])
    return out


def _n(items: int, tasks: int) -> str: return " and ".join(x for x in (f"{tasks} to-do{'s' * (tasks != 1)}" if tasks else "", f"{items} thing{'s' * (items != 1)} to buy" if items else "") if x)


def follow(m, world: Rehearsal) -> str:
    """Adds what should move or go along with the events being changed. Returns what to say about it."""
    moved = [c for c in world.changes if c["app"] == "desk" and c["kind"] == "event" and c["before"] and not c["before"].get("every") and (c["op"] == "remove" or c["op"] == "update" and c["fields"].get("start", c["before"]["start"])[:10] != c["before"]["start"][:10])]
    if not moved: return ""
    near = anchors(m)
    ties, desk, today, out = goes_with(m), m.apps["desk"], m.clock().date(), []; touched = {c["ref"] for c in world.changes}
    for c in moved:
        was, name = c["before"], c["before"]["title"]; rows = [(r, desk.read(r)) for r in [*ties.get(c["ref"], []), *([] if c["op"] == "remove" else near.get(c["ref"], []))] if r not in touched]; tasks = items = 0
        if c["op"] == "remove" and was["end"][:10] < str(today): continue  # it's over, and what you bought for it is yours
        for ref, row in rows:
            task = ref.startswith("desk:task/")
            if row.get("done") or row.get("got") or row.get("every"): continue
            if c["op"] == "remove": world.change("remove", ref, {}, f"It was for {name}")
            elif not task or not row.get("due"): continue
            else:
                due = max(today, _d(row["due"]) + (_d(c["fields"]["start"]) - _d(was["start"])))
                if str(due) == row["due"]: continue
                world.change("update", ref, {"due": str(due)}, f"It goes with {name}")
            tasks, items = tasks + task, items + (not task)
        if tasks or items: out.append(f"{_n(items, tasks)} for it {'went' if c['op'] == 'remove' else 'moved'} too.")
    return " ".join(out)


# -- receipts and the shopping list
WRAP = set("loaf bag pack packet package bottle carton jar box bunch can tin tub head bulb lb oz kg g pound dozen each large small medium organic fresh whole sliced of the and a some large ct pk gal gallon great value brand store count percent reduced fat low skim dz".split())


def _core(s: str) -> list[str]: return [re.sub(r"(?:(?<=[^aeiou]o)es|(?<=ch)es|(?<=s)es|(?<=[^s])s)$", "", w) for w in re.findall(r"[a-z]{2,}", re.split(r"[,(]", s.lower())[0]) if w not in WRAP]


def bought(m, names: list[str]) -> list[dict]:
    """Things on the shopping list that this receipt shows you've got. The last word has to be the same thing: apple juice isn't apples."""
    got = [c for n in names if (c := _core(n))]; out = []
    for i in m.apps["desk"].list("item"):
        want = _core(i["title"])
        if not i["got"] and want and any(g[-1] == want[-1] and (set(g) <= set(want) or set(want) <= set(g)) for g in got): out.append(i)
    return out


def _batch(m, changes: list[tuple], goal: str) -> list[dict]:
    with m.lock:
        w = Rehearsal(m.apps)
        for op, ref, fields, why in changes: w.change(op, ref, fields, why)
        return m.live.commit(w.changes, "you", goal) if w.changes else []


def tick_off(m, r: dict) -> str:
    rows = bought(m, [i["name"] for i in r["items"]])
    if not rows: return ""
    _batch(m, [("update", i["ref"], {"got": True}, f"It’s on your {r['shop']} receipt") for i in rows], f"{r['shop']} receipt")
    names = [re.split(r"[,(]", i["title"])[0] for i in rows]
    return f" I ticked {', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]} off your shopping list." if len(names) < 5 else f" I ticked {len(names)} things off your shopping list."


# -- payments and bills
def settle_bills(m) -> str:
    """Ticks off a bill when its payment is on a statement: the same amount, about when it was due, to a name that matches."""
    bank, used, done = money.banked(m), set(), []; words = lambda s: {w for w in re.findall(r"[a-z]{3,}", s.lower())} - {"bill", "payment", "the", "monthly", "inc", "llc", "com"}
    for b in m.apps["desk"].list("bill"):
        if b["paid"] or not b["due"] or not b["amount"]: continue
        for n, p in enumerate(bank):
            gap = (_d(p["date"]) - _d(b["due"])).days
            if n in used or not -12 <= gap <= 12 or abs(p["amount"] - b["amount"]) > .01 or not words(b["title"]) & words(f"{p['title']} {p['shop']}"): continue
            used.add(n); done.append((b, p)); break
    if not done: return ""
    _batch(m, [("update", b["ref"], {"due": say.next_due(b["due"], b["every"], _d(b["due"]))} if b.get("every") else {"paid": True}, f"It’s on your statement, {say.day(p['date'], m.us)}") for b, p in done], "Bank statement")
    names = [b["title"] for b, _ in done]; return f" {', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else names[0]} {'are' if len(names) > 1 else 'is'} paid, so I ticked {'them' if len(names) > 1 else 'it'} off."


# -- the weather and what you know about people, against plans already made
def drier(m, e: dict, days: list[dict]) -> dict | None:
    """The next dry day with the same time free, for something the rain would spoil."""
    from . import fit
    if e.get("every") or not e["ref"].startswith("desk:"): return None
    ev, today = m.apps["desk"].list("event"), str(m.clock().date())
    for d in days:
        if d["day"] <= max(today, e["start"][:10]) or d["kind"] in ("rain", "storm", "ice", "snow") or d["odds"] >= 30: continue
        if fit.on(ev, d["day"], e["start"][11:], e["end"][11:], e["ref"]): continue
        return {"label": f"Move it to {_d(d['day']):%A}, it looks dry", "set": e["ref"], "fields": {"start": d["day"] + e["start"][10:], "end": str(_d(d["day"]) + (_d(e["end"]) - _d(e["start"]))) + e["end"][10:]}}
    return None


EATS = re.compile(r"(?i)\b(?:(?P<diet>vegan|vegetarian)|(?:allergic to|can['’]t eat|doesn['’]t eat|does not eat) (?P<no>[a-z ,]{3,40}))")


def wont_eat(m, e: dict, ties: dict | None = None) -> tuple[str, str, str] | None:
    """(who, what they can't have, what's on the menu or bought for it) for an event that names them."""
    from . import meals
    text = f" {_flat(e['title'])} {_flat(e.get('notes', ''))} "; menu = _flat(e.get("notes", "") + " . " + " . ".join(r["title"] for ref in (goes_with(m) if ties is None else ties).get(e["ref"], []) if (r := m.apps["desk"].read(ref)) and not r.get("done")))
    for r in know.rows(m):
        first = r["who"].split()[0].lower(); x = EATS.search(r["said"])
        if r["who"] == know.YOU or not x or f" {first} " not in text and f" {first} s " not in text: continue
        for w in sorted(meals._bad(x["diet"] or x["no"])):
            if len(w) > 2 and re.search(rf"\b{re.escape(w)}(?:e?s)?\b(?! free)", menu) and not re.search(rf"\b(?:no|without|vegan|vegetarian|veggie|plant based) {re.escape(w)}", menu) and w not in ("vegan", "vegetarian"): return r["who"], r["said"], w
    return None


# -- a friend changes something you've planned together
OFF = re.compile(r"(?i)\b(?:can['’]?t|cannot|can not|won['’]?t be able to|not (?:going to|gonna) be able to|unable to) (?:make|do|come|attend|join)\b|\b(?:have|need|got) to (?:cancel|bail|skip|drop out|postpone)\b|\bcancel(?:l?ing|led)?\b|\bcall(?:ing)? (?:it )?off\b|\brain ?check\b|\bnot coming\b")
SHIFT = re.compile(r"(?i)\b(?:instead|resched\w+|postpone|push (?:it|this|that)|move (?:it|this|that|the|our)|make it|(?:can|could|shall|should) (?:we|you) (?:do|make|move|meet|push|say)|how about|what about|works better|would .{0,20}work)\b")
SAYS = re.compile(r"^\s*(?:from:?\s+)?([A-Z][a-zà-ÿ'’-]+)(?: [A-Z][\w'’-]+)?\s*(?::|(?:just )?(?:said|says|texted|messaged|wrote|asked)\b)")
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def changed_by(m, text: str, sender: str = "") -> dict | None:
    """{who, event, day, time} when someone calls off or moves something that's in your calendar with them. No day means it's off."""
    from . import plain
    if len(text) > 1500 or not (off := OFF.search(text)) and not SHIFT.search(text): return None
    x = SAYS.search(text); who = (re.sub(r"[\"<].*", "", sender).split() or [""])[0] or (x[1] if x else "")
    if len(who) < 2: return None
    now, low = m.clock(), text.lower(); today = now.date()
    rows = [e for e in m.apps["desk"].list("event") if not e.get("every") and e["end"][:10] >= str(today) and re.search(rf"\b{re.escape(who.lower())}\b", _flat(e["title"]))]
    if len(rows) > 1:
        said = set(_flat(text).split()) - {who.lower(), "with", "the"}; score = lambda e: len(said & set(_flat(e["title"]).split())) + (f"{_d(e['start']):%A}".lower() in low); best = max(map(score, rows)); rows = [e for e in rows if score(e) == best and best]
    if len(rows) != 1: return None
    e, day, at = rows[0], "", ""; held = _d(e["start"])
    for part in re.split(r"[.?!;,\n]|\bbut\b|\b(?=(?:can|could|shall|should) (?:we|you)\b)|\b(?=(?:how|what) about\b)|\b(?=let['’]?s\b)", re.sub(SAYS, "", text, count=1)):
        if OFF.search(part) and not SHIFT.search(part): continue
        w = next((n for n, d in enumerate(DAYS) if re.search(rf"\b{d[:3]}(?:{d[3:]}|\b)", part.lower())), None)
        try: _, d, t = plain.when(plain.tidy(part), now, m.us)
        except Exception: d = t = ""
        if w is not None: near = [held + dt.timedelta(days=n) for n in range(-6, 8)]; d = str(min((x for x in near if x.weekday() == w and x >= today), key=lambda x: abs((x - held).days), default=held))
        if d and d != str(held): day = day or d
        if not t and e["start"][11:] and (h := re.search(r"(?i)\b(?:do|at|make it|say|till|until|to|about|around|for)\s+(\d{1,2})(?::([0-5]\d))?\b(?!\s*(?:th|st|nd|rd|people|of us|days?|weeks?|hours?|min))", part)) and 1 <= int(h[1]) <= 12: n = int(h[1]) % 12 + 12 * (e["start"][11:13] >= "12" or int(h[1]) < 8); t = f"{n:02d}:{h[2] or '00'}"  # "can we do 8" about dinner is 8pm
        if t and t != e["start"][11:]: at = at or t
    if not day and not at and not off: return None
    return {"who": who, "event": e, "day": day or (str(held) if at else ""), "time": at}


def rearrange(m, x: dict, world: Rehearsal) -> str:
    """Makes that change to your calendar, and says how it fits."""
    from . import fit
    e, who = x["event"], x["who"]
    if not x["day"]: world.change("remove", e["ref"], {}, f"{who} called it off"); return f"{who} can’t make it, so {e['title']} comes off your calendar."
    whole, long = e.get("allday"), dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"]); start = dt.datetime.fromisoformat(f"{x['day']} {x['time'] or e['start'][11:]}")
    f = {"start": f"{start:%Y-%m-%d %H:%M}", "end": f"{start + long:%Y-%m-%d %H:%M}", **({"allday": False} if whole and x["time"] else {})}; world.change("update", e["ref"], f, f"{who} asked for {say.day(x['day'], m.us)}")
    hits = [] if whole else fit.on(m.apps["desk"].list("event"), x["day"], f["start"][11:], f["end"][11:], e["ref"]); when = say.day(x["day"], m.us) + ("" if whole else f" at {say.clock(f['start'][11:])}")
    other = fit.free(m.apps["desk"].list("event"), x["day"], f["start"][11:], int(long.total_seconds() // 60), m.clock(), e["ref"]) if hits else ""
    return f"{who} asked to move {e['title']} to {when}. " + (f"You have {hits[0]['title']} then" + (f", but you’re free at {say.clock(other)}." if other else ".") if hits else "You’re free then.")


# -- the same bill twice
def same_bill(m, world: Rehearsal, text: str = "") -> str:
    """A letter about a bill you already have changes that one instead of adding another."""
    out, words = [], lambda s: set(_flat(s).split()) - {"bill", "payment", "the", "your", "my", "monthly", "invoice", "statement", "account"}
    for c in [c for c in world.changes if c["op"] == "create" and c["kind"] == "bill"]:
        f = c["fields"]; had = [b for b in m.apps["desk"].list("bill") if not b["paid"] and f.get("due") and (not b["due"] or abs((_d(b["due"]) - _d(f["due"])).days) <= 5) and (words(b["title"]) & words(f["title"]) or words(b["title"]) and words(b["title"]) <= set(_flat(text).split()))]
        if len(had) != 1 or any(c["n"] in x["needs"] for x in world.changes): continue
        b, n = had[0], c["n"]; world.changes.remove(c)
        for x in world.changes: x["n"] -= x["n"] > n; x["needs"] = [k - (k > n) for k in x["needs"]]
        new = {k: v for k, v in (("amount", f.get("amount")), ("due", f["due"])) if v and v != b[k]}
        if new: world.change("update", b["ref"], new, c["why"])
        out.append(f"It’s your {b['title']}: " + (f"{b['currency']}{f['amount']:,.2f} this time, not {b['currency']}{b['amount']:,.2f}, so I’ve changed it." if "amount" in new else f"due {say.day(f['due'], m.us)} now, so I’ve changed it." if new else "you already have it."))
    return " ".join(out)
