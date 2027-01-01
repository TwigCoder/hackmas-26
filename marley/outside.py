from __future__ import annotations

import datetime as dt
import json
import math
import re
import threading
import time
import urllib.parse
import urllib.request

from .lookup import UA

MAP, WIKI = "https://overpass-api.de/api/interpreter", "https://en.wikipedia.org/w/api.php"
KINDS = {
    "eat": '["amenity"~"^(restaurant|fast_food|food_court)$"]',
    "coffee": '["amenity"="cafe"]',
    "drinks": '["amenity"~"^(bar|pub|biergarten)$"]',
    "movie": '["amenity"="cinema"]',
    "bowling": '["leisure"="bowling_alley"]',
    "games": '["leisure"~"^(amusement_arcade|escape_game|adult_gaming_centre)$"]',
    "museum": '["tourism"~"^(museum|gallery)$"]',
    "park": '["leisure"~"^(park|nature_reserve)$"]',
    "skating": '["leisure"="ice_rink"]',
}
_kept, _lock = {}, threading.Lock()


def _get(url: str, data: dict | None = None, wait: int = 14):
    r = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(data).encode() if data else None,
        headers={"User-Agent": UA},
    )
    with urllib.request.urlopen(r, timeout=wait) as f:
        return json.loads(f.read(4_000_000))


def open_at(hours: str, when: dt.datetime) -> bool | None:
    if not hours:
        return None
    if hours.strip() == "24/7":
        return True
    names, hit = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"], None
    d, t = when.weekday(), when.hour * 60 + when.minute
    for rule in re.split(r";\s*", hours.strip()):
        m = re.fullmatch(
            r"((?:(?:Mo|Tu|We|Th|Fr|Sa|Su)(?:-(?:Mo|Tu|We|Th|Fr|Sa|Su))?(?:,\s*)?)*)\s*(off|closed|[\d:,\s+-]+)",
            rule.strip(),
        )
        if not m:
            return None
        days = set()
        for a, b in re.findall(r"(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?", m[1]):
            i, j = names.index(a), names.index(b or a)
            days |= set(range(i, j + 1)) if i <= j else set(range(i, 7)) | set(range(j + 1))
        if m[1].strip() and d not in days:
            continue
        if m[2] in ("off", "closed"):
            hit = False
            continue
        hit = False
        for a, am, b, bm in re.findall(r"(\d{1,2}):(\d\d)\s*-\s*(\d{1,2}):(\d\d)", m[2]):
            x, y = int(a) * 60 + int(am), int(b) * 60 + int(bm)
            y += 1440 if y <= x else 0
            if x <= t <= y - 45:
                hit = True
    return hit


def places(town: dict, kind: str, get=None) -> list[dict]:
    k = (round(town["lat"], 2), round(town["lon"], 2), kind)
    with _lock:
        had = _kept.get(k)
        if had and time.time() - had[0] < 7 * 86400:
            return had[1]
        got = (get or _get)(
            MAP,
            {
                "data": f'[out:json][timeout:12];nwr{KINDS[kind]}["name"](around:6000,{town["lat"]},{town["lon"]});out tags center 250;'
            },
        )
        out = []
        for x in got.get("elements") or []:
            t = x.get("tags") or {}
            lat, lon = (
                x.get("lat") or (x.get("center") or {}).get("lat"),
                x.get("lon") or (x.get("center") or {}).get("lon"),
            )
            if not t.get("name") or lat is None or t.get("access") == "private":
                continue
            far = (
                math.hypot(lat - town["lat"], (lon - town["lon"]) * math.cos(math.radians(lat)))
                * 69
            )
            out.append(
                {
                    "name": t["name"][:80],
                    "cuisine": re.sub(r"[_;]", " ", t.get("cuisine", ""))[:80],
                    "vegetarian": t.get("diet:vegetarian", ""),
                    "vegan": t.get("diet:vegan", ""),
                    "halal": t.get("diet:halal", ""),
                    "kosher": t.get("diet:kosher", ""),
                    "gluten": t.get("diet:gluten_free", ""),
                    "hours": t.get("opening_hours", "")[:200],
                    "phone": t.get("phone") or t.get("contact:phone") or "",
                    "site": t.get("website") or t.get("contact:website") or "",
                    "street": " ".join(
                        x for x in (t.get("addr:housenumber", ""), t.get("addr:street", "")) if x
                    ),
                    "chain": bool(t.get("brand")),
                    "quick": t.get("amenity") in ("fast_food", "food_court"),
                    "miles": round(far, 1),
                }
            )
        out.sort(key=lambda r: r["miles"])
        if len(_kept) > 200:
            _kept.clear()
        _kept[k] = (time.time(), out)
        return out


def choose(
    rows: list[dict],
    when: dt.datetime,
    likes: str,
    needs: set[str],
    avoid: str = "",
    spend: str = "",
) -> list[dict]:
    """Rank places by distance and what people can eat."""
    want, out = set(re.findall(r"[a-z]{4,}", likes.lower())), []
    KIN = {
        "ramen": "japanese noodle",
        "sushi": "japanese",
        "noodles": "noodle chinese japanese vietnamese",
        "curry": "indian thai",
        "tacos": "mexican",
        "pasta": "italian",
        "dumplings": "chinese",
        "dim": "chinese",
        "pho": "vietnamese",
        "burgers": "burger american",
        "barbecue": "bbq barbecue korean",
        "falafel": "middle eastern lebanese",
        "kebab": "turkish middle eastern",
    }
    want |= {x for w in set(want) for x in KIN.get(w, "").split()}
    no = set(re.findall(r"[a-z]{4,}", avoid.lower()))
    EASY = {
        "vegetarian": "indian thai vegetarian vegan italian pizza mexican middle_eastern middle mediterranean ethiopian",
        "vegan": "vegan indian thai ethiopian",
    }
    for r in rows:
        low, s, why, unsure = f"{r['cuisine']} {r['name']}".lower(), 0.0, [], []
        if open_at(r["hours"], when) is False or any(w in low for w in no):
            continue
        if hit := next((w for w in sorted(want, key=len, reverse=True) if w in low), ""):
            s += 4
            why.append(
                f"{r['cuisine'].split(' ')[0] or hit} food"
                if hit in r["cuisine"].lower()
                else f"“{hit}” is in the name"
            )
        for n in needs:
            if r.get(n) in ("yes", "only"):
                s += 5
                why.append(f"has {n} food")
            elif r.get(n) == "no":
                s -= 20
            elif any(w in low for w in EASY.get(n, n).split()):
                s += 2
                unsure.append(f"check it has {n} food")
            else:
                s -= 2
                unsure.append(f"check it has {n} food")
        if open_at(r["hours"], when):
            s += 1.5
            why.append("open then")
        else:
            unsure.append("check it’s open")
        if "cheap" in spend.lower() and r.get("quick"):
            s += 2.5
            why.append("quick and usually cheap")
        if "nice" in spend.lower() and (r.get("quick") or r["chain"]):
            s -= 4
        s -= r["miles"] * 0.35 + r["chain"] * (0 if "cheap" in spend.lower() else 1.5)
        out.append((s, {**r, "why": why[:3], "unsure": unsure[:2]}))
    out.sort(key=lambda x: -x[0])
    seen, best = set(), []
    for s, r in out:
        if r["name"] in seen or s < -8:
            continue
        seen.add(r["name"])
        best.append(r)
        if len(best) == 3:
            break
    return best


NEAR = re.compile(
    r"(?i)^(?:can you |please |help me )?(?:find|where(?:'s|’s| is| are| can i| should (?:i|we))|recommend|suggest|any|show me|is there|what(?:'s|’s| is| are))\b.*?\b(?P<what>eat|food|restaurants?|lunch|dinner|brunch|coffee|cafes?|bars?|pubs?|drinks|cinemas?|movie theat(?:er|re)s?|bowling|arcades?|museums?|parks?|ice rinks?|ramen|pizza|sushi|tacos?|burgers?|chinese|indian|thai|italian|mexican|korean|japanese|vietnamese)\b.*?\b(?:near(?:by| me| here)?|around here|in town|close by|to eat|open (?:now|tonight))\b"
)


def nearby(m, q: str) -> dict | None:
    """Find places near the user."""
    x = NEAR.search(q)
    town = m.journal.get("town")
    if not x or m.made_up:
        return None

    def say_(t):
        return {
            "question": q,
            "answers": [{"said": t, "kind": "none", "title": "", "ref": ""}],
            "related": [],
            "how": "outside",
            "papers": 0,
        }

    if not town:
        return say_("I don’t know your town yet. Add it in Settings and I can look nearby.")
    from . import know

    w = x["what"].lower()
    kind = next(
        (
            k
            for k, p in (
                ("coffee", "coffee|cafe"),
                ("drinks", "bar|pub|drink"),
                ("movie", "cinema|movie"),
                ("bowling", "bowl"),
                ("games", "arcade"),
                ("museum", "museum"),
                ("park", "park"),
                ("skating", "rink"),
            )
            if re.search(p, w)
        ),
        "eat",
    )
    mine = [r["said"] for r in know.rows(m) if r["who"] == know.YOU]
    needs = (
        {
            d
            for d in ("vegan", "vegetarian", "halal", "kosher", "gluten")
            if any(d in s.lower() for s in mine)
        }
        if kind in ("eat", "coffee")
        else set()
    )
    try:
        rows = choose(
            places(town, kind),
            m.clock(),
            q
            if w in q.lower()
            and w not in ("eat", "food", "restaurant", "restaurants", "lunch", "dinner")
            else " ".join(s for s in mine if re.match("(?i)prefers|likes|loves", s)),
            needs,
            "",
            "cheap"
            if re.search(r"(?i)cheap|budget|inexpensive|broke", q)
            else "nice"
            if re.search(r"(?i)nice|fancy|date|special", q)
            else "",
        )
    except (OSError, ValueError, KeyError):
        return say_("I couldn’t look nearby just now. Try again in a minute.")
    if not rows:
        return say_("I couldn’t find anywhere like that nearby.")
    return {
        "question": q,
        "answers": [],
        "related": [],
        "how": "outside",
        "papers": 0,
        "nearby": rows,
        "town": town["name"],
    }


def wiki(subject: str, get=None) -> list[dict]:
    q = " ".join(re.findall(r"[\w'’.-]+", subject))[:100]
    if len(q) < 2:
        return []
    got = (get or _get)(
        f"{WIKI}?"
        + urllib.parse.urlencode(
            {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrlimit": 4,
                "prop": "extracts|info",
                "inprop": "url",
                "exintro": 1,
                "explaintext": 1,
                "exchars": 1200,
                "exlimit": 4,
                "gsrsearch": q,
            }
        ),
        None,
        9,
    )
    rows = sorted(
        (got.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 9)
    )
    return [
        {"title": p["title"], "url": p["fullurl"], "text": p.get("extract", "")[:1200]}
        for p in rows
        if p.get("extract")
    ]


ASKED = re.compile(
    r"(?i)^(?:how (?:tall|big|old|far|long|deep|high|heavy|many|much|fast)|what|who|when|where|which)\s+(?:is|are|was|were|did|does|do)?\s*(?:the\s+)?"
)


def answer(m, q: str) -> dict | None:
    if m.made_up or not m.brain.on:
        return None
    from .ai import Away

    try:
        ask = m.brain.subject(q)
        if not ask:
            return None
        rows = wiki(ask)
        got = m.brain.from_outside(q, rows) if rows else None
        if not got and (plain := ASKED.sub("", q).strip(" ?")) and plain.lower() != ask.lower():
            rows = wiki(plain)
            got = m.brain.from_outside(q, rows) if rows else None
    except (Away, OSError, ValueError, KeyError):
        return None
    if not got:
        return None
    p = rows[got["page"]]
    return {
        "question": q,
        "answers": [],
        "related": [],
        "how": "outside",
        "papers": 0,
        "outside": {
            "said": got["said"],
            "from": "Wikipedia",
            "title": p["title"],
            "url": p["url"],
            "searched": ask,
        },
    }
