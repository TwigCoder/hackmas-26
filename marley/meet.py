"""When a friend says "let's eat out", the whole evening gets worked out: when you're both likely free, somewhere
you'd both eat, what you usually spend, and the reply. It goes in your calendar as a hold, and nothing is sent to anyone.
"""
from __future__ import annotations

import datetime as dt
import re
import secrets
import time

from . import know, money, outside, say
from .ai import Away
from .world import Refused, Rehearsal

ASKS = re.compile(r"(?i)\b(?:let'?s|let’s|lets|wanna|want to|we should|are (?:you|u) (?:free|around|down)|r u free|how about|do (?:you|u) want|you (?:free|down|around)|fancy|up for|down for|come (?:to|over|with)|join (?:us|me)|meet ?up|hang(?:ing)?(?: ?out)?|catch ?up|(?:get|grab|have) (?:some )?(?:dinner|lunch|brunch|food|coffee|drinks|ramen|pizza|sushi)|eat out|go out)\b")
WITH = re.compile(r"(?i)\b(?P<what>dinner|lunch|brunch|breakfast|coffee|drinks?|eat(?:ing)? out|food|movie|bowling|hang(?:ing)? ?out|catch(?:ing)? ?up|meet(?:ing)? ?up|something|museum|board games|games night)\b[^.?!\n]{0,30}?\bwith (?P<who>(?-i:[A-Z][a-z]+)(?:(?:,| and) (?-i:[A-Z][a-z]+))*|my \w+)")
DOES = re.compile(r"(?i)\b(?:plan|arrange|organi[sz]e|set up|find (?:a |me a |us a )?(?:time|place|somewhere)|sort out|figure out|where (?:should|can)|suggest)\b")
WHAT = {"eat": ("Dinner", "18:30", 120), "lunch": ("Lunch", "12:15", 90), "coffee": ("Coffee", "15:00", 75), "drinks": ("Drinks", "20:00", 120), "movie": ("Movie", "19:00", 180), "bowling": ("Bowling", "18:30", 120), "games": ("Games", "18:00", 180), "museum": ("Museum", "13:00", 150), "park": ("Walk", "14:00", 90), "skating": ("Skating", "15:00", 120)}
DIETS = {"vegan": "vegan", "vegetarian": "vegetarian", "halal": "halal", "kosher": "kosher", "gluten": "gluten"}


def _kind(what: str) -> str:
    w = what.lower()
    return next((k for k, p in (("lunch", "lunch|brunch"), ("coffee", "coffee|cafe|tea\\b|breakfast"), ("drinks", "drink|bar\\b|pub|beer"), ("movie", "movie|film|cinema"), ("bowling", "bowl"), ("games", "game|arcade|escape"), ("museum", "museum|gallery|exhibit"), ("skating", "skat"), ("park", "walk|park|hike"), ("eat", "dinner|eat|food|ramen|pizza|sushi|restaurant")) if re.search(p, w)), "eat")


def rows(m) -> list[dict]: return [x for x in m.journal.get("meets") or [] if x["at"] > time.time() - 21 * 86400]
def _put(m, x: dict) -> dict: m.journal.set("meets", ([r for r in rows(m) if r["id"] != x["id"]] + [x])[-6:]); return x


def state(m) -> list[dict]: return [x for x in reversed(rows(m)) if not x.get("closed")]


def slots(m, first: dt.date, last: dt.date, at: str, mins: int, most: int = 4) -> list[dict]:
    """Days when nothing's on then. A little room either side, and never late the night before an early start."""
    now = m.clock(); events = say.expand(m.apps["desk"].list("event") + ((getattr(m, "seen_world", None) or (0, None))[1] or {}).get("calendar", []), first, last + dt.timedelta(days=1)); out = []
    for n in range((last - first).days + 1):
        d = first + dt.timedelta(days=n); a = dt.datetime.combine(d, dt.time.fromisoformat(at)); z = a + dt.timedelta(minutes=mins)
        if a < now + dt.timedelta(hours=2): continue
        near = [e for e in events if not e.get("allday") and e["start"] < f"{z + dt.timedelta(minutes=30):%Y-%m-%d %H:%M}" and e["end"] > f"{a - dt.timedelta(minutes=30):%Y-%m-%d %H:%M}" and not re.match(r"(?i)(?:dinner|lunch|breakfast): ", e["title"])]
        whole = [e for e in events if e.get("allday") and e["start"][:10] <= str(d) <= e["end"][:10] and re.search(r"(?i)\b(trip|away|holiday|vacation|travel|flight|out of town)\b", e["title"])]
        if near or whole: continue
        early = next((e for e in events if e["start"][:10] == str(d + dt.timedelta(days=1)) and not e.get("allday") and e["start"][11:] < "08:30"), None)
        out.append({"start": f"{a:%Y-%m-%d %H:%M}", "end": f"{z:%Y-%m-%d %H:%M}", "note": f"{early['title']} is at {say.clock(early['start'][11:])} the next morning" if early else ""})
    out.sort(key=lambda s: (bool(s["note"]), s["start"])); return out[:most]


def cost(m, kind: str) -> str:
    """What it's likely to come to, from what you've really spent before."""
    rows_ = [r for r in money.payments(m) if r["group"] == "Eating out"][:40]; s = money.symbol(m); out = ""
    if kind in ("eat", "lunch", "coffee", "drinks") and len(rows_) >= 3: out = f"You usually spend about {s}{sum(r['amount'] for r in rows_) / len(rows_):,.0f} eating out."
    x = money.summary(m); now = f"{m.clock():%Y-%m}"
    if x["budget"] and now in x["months"]: left = x["budget"] - x["months"][now]["total"]; out += f" You have {s}{left:,.0f} of this month’s budget left." if left > 0 else f" You’re {s}{-left:,.0f} over this month’s budget."
    return out.strip()


def build(m, who: list[str], what: str, words: str, day: dt.date | None = None, at: str = "", place: str = "", last: dt.date | None = None, source: str = "") -> dict:
    """The plan itself. Says what it used, and what it had to guess."""
    kind = _kind(what); name, usual, mins = WHAT[kind]; today = m.clock().date(); first = day or today + dt.timedelta(days=1)
    friends = [w for w in who if w.lower() not in ("friend", "friends", "")][:4]; fact = {w: [r for r in know.rows(m) if r["who"].lower().split()[0] == w.lower().split()[0]] for w in friends}; mine = [r for r in know.rows(m) if r["who"] == know.YOU]
    if m.mind.cloud and len(know.rows(m)) > know.FEW: fact = {w: rs or [r for r in know.about(m, f"{w} food", [w]) if r["who"].lower() == w.lower()] for w, rs in fact.items()}
    all_ = [r for rs in fact.values() for r in rs] + mine; needs = {v for k, v in DIETS.items() if any(re.search(rf"(?i)\b{k}", r["said"]) for r in all_)}
    # Meat-free covers both: somewhere with vegan food is somewhere a vegetarian can eat.
    if "vegan" in needs: needs -= {"vegetarian"}
    good = lambda rs: " ".join(re.sub(r"(?i)^(?:really |only )*(?:prefers|likes|loves|enjoys|into)\s+|\b(?:food|cuisine|for dinner|for lunch)\b", "", r["said"]) for r in rs if re.match(r"(?i)(?:really |only )*(?:prefers|likes|loves|enjoys|into)", r["said"]))
    bad = " ".join(re.sub(r"(?i)^(?:hates|dislikes|avoids|doesn’t (?:like|eat)|can['’]?t (?:stand|eat|have)|allergic to)\s+", "", r["said"]) for r in all_ if re.match(r"(?i)(?:hates|dislikes|avoids|doesn|can|allergic)", r["said"]))
    free = slots(m, first, last or (day if day else first + dt.timedelta(days=9)), at or usual, mins); why, unsure, spots = [], [], []
    if not free and day: clash = next((e for e in say.expand(m.apps["desk"].list("event"), day, day) if not e.get("allday")), None); unsure.append(f"You have {clash['title']} on {say.day(day, m.us)}, so these are other days." if clash else f"{say.day(day, m.us)} doesn’t work, so these are other days."); free = slots(m, today + dt.timedelta(days=1), today + dt.timedelta(days=12), at or usual, mins)
    if not free: raise Refused("You don’t have a free evening in the next two weeks. Move something, and ask me again.")
    pick = free[0]; town = m.journal.get("town"); when = dt.datetime.strptime(pick["start"], "%Y-%m-%d %H:%M")
    if place: spots = [{"name": place, "why": ["they suggested it"], "unsure": [], "street": "", "hours": "", "phone": "", "site": "", "miles": 0, "cuisine": ""}]
    elif town:
        try: spots = outside.choose(outside.places(town, {"lunch": "eat"}.get(kind, kind)), when, f"{what} {good(all_)}", needs if kind in ("eat", "lunch", "coffee") else set(), bad)
        except (OSError, ValueError, KeyError): unsure.append("I couldn’t look up places just now, so choose one.")
    else: unsure.append("I don’t know your town, so I couldn’t look for a place. Add it in Settings.")
    looked = bool(spots and not place)
    for w, rs in fact.items():
        if rs: why.append(f"{w}: {', '.join(r['said'][:1].lower() + r['said'][1:] for r in rs[:4])}.")
        elif kind in ("eat", "lunch"): unsure.append(f"I don’t know what {w} likes or can’t eat yet.")
    if tight := next((w for w, rs in fact.items() if any(re.search(r"(?i)\b(?:cheap|broke|budget|expensive|afford)", r["said"]) for r in rs)), ""): unsure.insert(0, f"{tight} needs somewhere cheap, and the map doesn’t give prices.")
    if mine: why.append("You: " + ", ".join(r["said"][:1].lower() + r["said"][1:] for r in mine[:4]) + ".")
    if c := cost(m, kind): why.append(c)
    elif kind in ("eat", "lunch") and not tight: unsure.append("I don’t know the prices there.")
    if pick["note"]: unsure.append(pick["note"] + ".")
    unsure.append(f"I only know when you’re free, not {friends[0] if friends else 'them'}.")
    x = {"id": "me-" + secrets.token_hex(5), "at": time.time(), "who": friends, "kind": kind, "name": name, "words": words[:300], "times": free, "places": spots, "start": pick["start"], "end": pick["end"], "place": spots[0]["name"] if spots else "", "why": why, "unsure": unsure[:4], "looked": looked, "source": source}
    return hold(m, x)


def reply(m, x: dict) -> str:
    """Ready to send, in plain words. It goes nowhere until you send it."""
    d = dt.datetime.strptime(x["start"], "%Y-%m-%d %H:%M"); other = next((t for t in x["times"] if t["start"] != x["start"]), None); spot = next((p for p in x["places"] if p["name"] == x["place"]), None)
    veg = next((w for w in (spot or {}).get("why") or [] if w.startswith("has ")), ""); hi = f"Hey {' and '.join(x['who'])}! " if x["who"] else "Hey! "
    return hi + f"I'd love to. How about {d:%A} at {say.clock(x['start'][11:])}" + (f" at {x['place']}" if x["place"] else "") + "?" + (f" It {veg}." if veg else "") + (f" {dt.datetime.strptime(other['start'], '%Y-%m-%d %H:%M'):%A} works for me too." if other else "")


def hold(m, x: dict) -> dict:
    """In your calendar, marked as not agreed yet."""
    w = Rehearsal(m.apps, x["words"]); spot = next((p for p in x["places"] if p["name"] == x["place"]), {}); title = f"{x['name']}{' with ' + ' and '.join(x['who']) if x['who'] else ''}"
    f = {"title": title, "start": x["start"], "end": x["end"], "place": ", ".join(s for s in (x["place"], spot.get("street", "")) if s), "notes": "Not agreed yet."}
    if x.get("ref") and m.apps["desk"].read(x["ref"]): m.do("update", x["ref"], f)
    else:
        w.change("create", "desk:event", f, "A hold, so nothing else goes there"); p = m.settle(w, title, "", {"plain": True, "guess": True}); d = m.commit(p["id"], None, p["seal"]); x["ref"] = next((m.journal.links()[r["link"]]["ref"] for r in d["results"] if r["status"] == "done"), "")
    x["reply"] = reply(m, x); return _put(m, x)


def change(m, _id: str, start: str = "", place: str = "", do: str = "") -> dict:
    """A different time or place, or settling it."""
    x = next((r for r in rows(m) if r["id"] == _id), None)
    if not x: raise Refused("That one’s gone.")
    if do == "agreed": x["ref"] and m.apps["desk"].read(x["ref"]) and m.do("update", x["ref"], {"notes": ""}); return _put(m, {**x, "closed": True})
    if do == "drop": x.get("ref") and m.apps["desk"].read(x["ref"]) and m.do("remove", x["ref"], {}); return _put(m, {**x, "closed": True})
    if start and (t := next((t for t in x["times"] if t["start"] == start), None)): x = {**x, "start": t["start"], "end": t["end"]}
    if place and any(p["name"] == place for p in x["places"]): x = {**x, "place": place}
    return hold(m, dict(x))


def consider(m, text: str, sender: str = "", read: list[dict] | None = None) -> dict | None:
    """Whether a message is somebody asking to do something together. If so, it's planned."""
    if m.made_up or not m.brain.on or m.stopped or len(text) > 3000 or not ASKS.search(text): return None
    try: got = m.brain.invite(text, sender, know.people(m))
    except Away: return None
    if got.get("invite") is not True: return None
    from .ai import _clean, _date, _time
    who = [w for w in (_clean(x, 30) for x in got.get("who") or []) if w and w.lower() != (m.journal.get("name") or "").split(" ")[0].lower()]
    day, last, place = _date(got.get("date")), _date(got.get("until")), _clean(got.get("place"), 80)
    if day and day < m.clock().date(): day = None
    if place and place.lower() not in text.lower(): place = ""
    who = [w[:1].upper() + w[1:] for w in who]; at = _time(got.get("time"))
    for w, f in m.heard_from(got, text): know.add(m, w[:1].upper() + w[1:], f, "message")
    # "Come over Sunday at 6" is already settled. The reading has put it in the calendar, and there's nothing to work out.
    if day and at and (place or re.search(r"(?i)\bcome (?:over|round|to)\b|\b(?:my|our) (?:place|house|flat|apartment)\b|\bat (?:mine|ours)\b", text)): return None
    for p in read or []:  # one evening, not a bare date and a plan for it
        mine_ = [c["n"] for c in p.get("changes") or [] if c["kind"] == "event"]; done = [r["link"] for r in p.get("results") or [] if r["n"] in mine_ and r["status"] == "done"]
        if done:
            with m.lock: m.live.undo(done, False, "")
        if p.get("id") and p["status"] in ("waiting", "partly"): m.dismiss(p["id"])
    try: return build(m, who, _clean(got.get("what"), 60) or "eat out", text, day, at, place, last if last and day and last >= day else None, "message")
    except Refused: return None


def asked(m, typed: str) -> dict | None:
    """"Plan dinner with Priya this week.\""""
    x = WITH.search(typed)
    if not x or not (DOES.search(typed) or re.search(r"(?i)\b(?:this|next) (?:week|weekend)\b|\bsometime\b|\bsoon\b", typed)) or m.made_up: return None
    from . import plain
    who = [re.sub(r"(?i)^my ", "", w).strip().capitalize() for w in re.split(r",| and ", x["who"]) if w.strip()]; today = m.clock().date(); low = typed.lower(); day = last = None; at = ""
    if "weekend" in low: day = today + dt.timedelta(days=(5 - today.weekday()) % 7 + (7 if "next weekend" in low else 0)); last = day + dt.timedelta(days=1)
    elif "next week" in low: day = today + dt.timedelta(days=7 - today.weekday()); last = day + dt.timedelta(days=6)
    elif "this week" in low: last = today + dt.timedelta(days=6)
    else:
        try: _, d, at = plain.when(plain.tidy(typed), m.clock(), m.us); day = dt.date.fromisoformat(d) if d else None
        except Refused: pass
    return build(m, who, x["what"] if not re.search(r"(?i)\b(ramen|pizza|sushi|tacos?|thai|indian|chinese|italian|korean|mexican|japanese)\b", typed) else f"{x['what']} {re.search(r'(?i)(ramen|pizza|sushi|tacos?|thai|indian|chinese|italian|korean|mexican|japanese)', typed)[0]}", typed, day, at, "", last, "typed")
