from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import re
import threading
import time
import urllib.parse
import urllib.request

from . import know, money, remind, say, ties
from .world import Refused

FORECAST, PLACES = (
    "https://api.open-meteo.com/v1/forecast",
    "https://geocoding-api.open-meteo.com/v1/search",
)
WARN, FRESH = 3, 3600
OUT = re.compile(
    r"\b(parks?|zoo|soccer|football|baseball|softball|rugby|cricket|tennis|golf|hik(?:e|ing)|picnic|bbq|barbecue|cookout|beach|garden(?:ing)?|camp(?:ing)?|parade|fireworks|festival|fair|farmers.? market|playground|track meet|bike ride|cycling|cycle|sledding|ski(?:ing)?|fishing|boat(?:ing)?|outdoors?|open air|field (?:trip|day)|pumpkin patch|yard sale|car wash|running|\d+k|marathon|dog walk|walk)\b",
    re.I,
)
YOURS = re.compile(
    r"(?i)\b(?:picnic|bbq|barbecue|cookout|hike|hiking|beach|garden(?:ing)?|camp(?:ing)?|bike ride|walk|run|kayak\w*|stargazing)\b"
)
SEVERE = {"storm", "ice", "snow"}
KIND = {
    **dict.fromkeys((0, 1), "clear"),
    2: "cloud",
    3: "cloud",
    45: "fog",
    48: "fog",
    **dict.fromkeys((51, 53, 55, 61, 63, 65, 80, 81, 82), "rain"),
    **dict.fromkeys((56, 57, 66, 67), "ice"),
    **dict.fromkeys((71, 73, 75, 77, 85, 86), "snow"),
    **dict.fromkeys((95, 96, 99), "storm"),
}
STATES = dict(
    x.split(":")
    for x in "AL:Alabama AK:Alaska AZ:Arizona AR:Arkansas CA:California CO:Colorado CT:Connecticut DE:Delaware FL:Florida GA:Georgia HI:Hawaii ID:Idaho IL:Illinois IN:Indiana IA:Iowa KS:Kansas KY:Kentucky LA:Louisiana ME:Maine MD:Maryland MA:Massachusetts MI:Michigan MN:Minnesota MS:Mississippi MO:Missouri MT:Montana NE:Nebraska NV:Nevada NH:New_Hampshire NJ:New_Jersey NM:New_Mexico NY:New_York NC:North_Carolina ND:North_Dakota OH:Ohio OK:Oklahoma OR:Oregon PA:Pennsylvania RI:Rhode_Island SC:South_Carolina SD:South_Dakota TN:Tennessee TX:Texas UT:Utah VT:Vermont VA:Virginia WA:Washington WV:West_Virginia WI:Wisconsin WY:Wyoming UK:United_Kingdom".split()
)
_kept, _lock = {}, threading.Lock()


def _get(url: str, **q):
    with urllib.request.urlopen(
        urllib.request.Request(
            f"{url}?{urllib.parse.urlencode(q)}", headers={"User-Agent": "marley"}
        ),
        timeout=8,
    ) as r:
        return json.loads(r.read())


def places(name: str) -> list[dict]:
    name, _, area = (x.strip() for x in " ".join(name.split())[:80].partition(","))
    if len(name) < 2:
        raise Refused("Which town?")
    try:
        got = _get(PLACES, name=name, count=20, language="en").get("results") or []
    except (OSError, ValueError):
        raise Refused("I couldn’t look that up just now. Try again in a minute.") from None
    area = STATES.get(area.upper(), area).replace("_", " ").lower()
    if area:
        got = [
            g
            for g in got
            if area
            in f"{g.get('admin1', '')} {g.get('country', '')} {g.get('country_code', '')}".lower()
        ]
    out = [
        {
            "name": g["name"],
            "area": ", ".join(
                x
                for x in (
                    g.get("admin1"),
                    g.get("country") if g.get("country_code") != "US" else "",
                )
                if x and x != g["name"]
            ),
            "lat": round(g["latitude"], 2),
            "lon": round(g["longitude"], 2),
            "size": g.get("population") or 0,
        }
        for g in got
    ]
    if not out:
        raise Refused(
            "I can’t find that town. Try it with the state or country, like Austin, Texas."
        )
    return sorted(out, key=lambda p: -p["size"])[:5]


def set_town(m, name: str, pick: int | None = None) -> dict:
    if not name.strip():
        for k in ("town", "sky"):
            m.journal.drop(k)
        return {"town": None}
    got = places(name)
    if pick is None and len(got) > 1 and "," not in name and got[1]["size"] * 5 > got[0]["size"]:
        return {"choose": got}
    m.journal.set(
        "town", {k: got[min(pick or 0, len(got) - 1)][k] for k in ("name", "area", "lat", "lon")}
    )
    m.journal.drop("sky")
    with contextlib.suppress(OSError, ValueError, KeyError):
        look(m, True)
    return {"town": m.journal.get("town")}


def made_up(m) -> dict:
    t0 = dt.datetime.combine(m.clock().date(), dt.time())
    times = [t0 + dt.timedelta(hours=n) for n in range(168)]
    wet = [48 + 14 <= n <= 48 + 19 for n in range(168)]
    return {
        "time": [f"{t:%Y-%m-%dT%H:%M}" for t in times],
        "temperature_2m": [9 + 6 * (9 <= t.hour <= 18) for t in times],
        "apparent_temperature": [8 + 6 * (9 <= t.hour <= 18) for t in times],
        "precipitation_probability": [85 if w else 5 for w in wet],
        "precipitation": [1.6 if w else 0 for w in wet],
        "weather_code": [
            63 if w else 2 if t.day % 2 else 0 for w, t in zip(wet, times, strict=False)
        ],
        "wind_gusts_10m": [22] * 168,
    }


def hours(m) -> dict | None:
    if m.made_up:
        return made_up(m)
    t = m.journal.get("town")
    return hours_at(t["lat"], t["lon"]) if t else None


def hours_at(lat: float, lon: float) -> dict:
    k = (lat, lon)
    with _lock:
        had = _kept.get(k)
        if had and time.time() - had[0] < FRESH:
            return had[1]
        got = _get(
            FORECAST,
            latitude=lat,
            longitude=lon,
            hourly="temperature_2m,apparent_temperature,precipitation_probability,precipitation,weather_code,wind_gusts_10m",
            forecast_days=14,
            timezone="auto",
        )["hourly"]
        if len(_kept) > 500:
            _kept.clear()
        _kept[k] = (time.time(), got)
        return got


def deg(m, c: float) -> str:
    return f"{round(c * 9 / 5 + 32)}°F" if m.us else f"{round(c)}°C"


def between(h: dict, start: str, end: str) -> list[int]:
    a, b = start.replace(" ", "T")[:13] + ":00", end.replace(" ", "T")
    return [n for n, t in enumerate(h["time"]) if a <= t < b or t == a]


def sum_up(m, h: dict, at: list[int]) -> tuple[set, str]:
    def g(k):
        return [h[k][n] or 0 for n in at]

    if not at:
        return set(), ""
    odds, rain, codes, feels, gust = (
        max(g("precipitation_probability")),
        sum(g("precipitation")),
        {KIND.get(c, "") for c in g("weather_code")},
        g("apparent_temperature"),
        max(g("wind_gusts_10m")),
    )
    tags, out = set(), []
    if odds >= 50 and rain >= 0.3:
        k = next((k for k in ("storm", "ice", "snow") if k in codes), "wet")
        tags.add(k)
        out.append(
            f"{ {'storm': 'thunderstorms', 'ice': 'freezing rain', 'snow': 'snow', 'wet': 'heavy rain' if rain / len(at) > 3 else 'rain'}[k] } likely ({odds}% chance)"
        )
    if max(feels) >= 32:
        tags.add("hot")
        out.append(f"feels like {deg(m, max(feels))}")
    elif min(feels) <= -2:
        tags.add("cold")
        out.append(f"feels like {deg(m, min(feels))}")
    if gust >= 60:
        tags.add("wind")
        out.append(
            f"wind gusts up to {round(gust / 1.609)} mph"
            if m.us
            else f"wind gusts up to {round(gust)} km/h"
        )
    return tags, " and ".join(out[:2])


def days(m, h: dict, n: int = 8) -> list[dict]:
    out = []
    for d in sorted({t[:10] for t in h["time"]})[:n]:
        at = [
            n
            for n, t in enumerate(h["time"])
            if t.startswith(d) and h["temperature_2m"][n] is not None
        ]
        lit = [n for n in at if "08" <= h["time"][n][11:13] <= "20"] or at
        if not at:
            continue
        kinds = [KIND.get(h["weather_code"][n], "cloud") for n in lit]
        odds = max(h["precipitation_probability"][n] or 0 for n in lit)
        kind = next(
            (k for k in ("storm", "ice", "snow", "rain") if k in kinds and odds >= 40), None
        ) or max(("clear", "cloud", "fog"), key=lambda k: kinds.count(k))
        wet = next(
            (
                h["time"][n][11:]
                for n in lit
                if (h["precipitation_probability"][n] or 0) >= 50
                and (h["precipitation"][n] or 0) > 0
            ),
            "",
        )
        out.append(
            {
                "day": d,
                "kind": kind,
                "hi": deg(m, max(h["temperature_2m"][n] for n in at)),
                "lo": deg(m, min(h["temperature_2m"][n] for n in at)),
                "odds": odds,
                "wet": wet,
            }
        )
    return out


def plans(m, n: int) -> list[dict]:
    today = m.clock().date()
    rows = m.apps["desk"].list("event") + (
        (getattr(m, "seen_world", None) or (0, None))[1] or {}
    ).get("calendar", [])
    return [
        e
        for e in say.expand(rows, today, today + dt.timedelta(days=n))
        if e["start"][:10] >= today.isoformat() and (e["end"] > f"{m.clock():%Y-%m-%d %H:%M}")
    ]


def look(m, now_: bool = False) -> None:
    """Fetch the forecast and store it."""
    if not m.made_up and not m.journal.get("town"):
        return
    had, todo = (
        m.journal.get("sky") or {},
        [
            e
            for e in plans(m, 7)
            if (dt.date.fromisoformat(e["end"][:10]) - dt.date.fromisoformat(e["start"][:10])).days
            < 2
        ],
    )
    mark = hashlib.sha256(
        json.dumps(
            [[e["ref"], e["start"], e["end"], e["title"], e.get("place", "")] for e in todo]
            + [m.us]
        ).encode()
    ).hexdigest()[:12]
    if not now_ and had.get("mark") == mark and time.time() - had.get("at", 0) < FRESH:
        return
    if time.time() < getattr(m, "sky_rest", 0) and not now_:
        return
    m.sky_rest = time.time() + 300
    h = hours(m)
    found = []
    for e in todo:
        a, b = (
            (f"{e['start'][:10]} 08:00", f"{e['start'][:10]} 20:00")
            if e.get("allday")
            else (e["start"], e["end"])
        )
        tags, text = sum_up(m, h, between(h, a, b))
        far = e["start"][:10] > str(m.clock().date() + dt.timedelta(days=WARN))
        if tags and (
            not far or tags & {"wet", "storm", "snow", "ice"} and YOURS.search(e["title"])
        ):
            found.append((e, tags, text))
    kept = m.journal.get("sky_means") or {}

    def sig(e, tags):
        return hashlib.sha256(
            json.dumps([e["title"].lower(), e.get("place", ""), sorted(tags)]).encode()
        ).hexdigest()[:12]

    new = dict(
        list({sig(e, t): (e, t, x) for e, t, x in found if sig(e, t) not in kept}.items())[:12]
    )
    if new and m.brain.on and not m.made_up:
        try:
            kept = {
                **kept,
                **dict(
                    zip(
                        new,
                        m.brain.sky(
                            [
                                (e["title"], e.get("place", ""), e.get("notes", ""), x)
                                for e, _, x in new.values()
                            ]
                        ),
                        strict=False,
                    )
                ),
            }
            m.journal.set("sky_means", dict(list(kept.items())[-80:]))
        except Exception:
            pass
    tips = []
    for e, tags, text in found:
        k = kept.get(sig(e, tags)) or {
            "out": bool(OUT.search(f"{e['title']} {e.get('place', '')}")),
            "bring": [],
            "rethink": bool(tags & SEVERE),
        }
        if not k["out"] and not tags & SEVERE:
            continue
        bring = (
            (
                k["bring"]
                or [
                    x
                    for t, xs in (
                        ("wet", ["an umbrella", "a rain jacket"]),
                        ("storm", ["a rain jacket"]),
                        ("snow", ["a warm coat", "boots"]),
                        ("ice", ["boots"]),
                        ("cold", ["a warm coat", "gloves"]),
                        ("hot", ["water", "sunscreen", "a hat"]),
                        ("wind", ["an extra layer"]),
                    )
                    if t in tags
                    for x in xs
                ]
            )[:3]
            if k["out"]
            else []
        )
        tips.append(
            {
                "ref": e["ref"],
                "start": e["start"],
                "title": e["title"],
                "text": text,
                "tags": sorted(tags),
                "bring": bring,
                "rethink": bool(k["out"] and k["rethink"]),
            }
        )
    m.sky_rest = 0
    m.journal.set("sky", {"at": time.time(), "mark": mark, "days": days(m, h), "tips": tips})


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}" if xs else ""


def _low(s: str) -> str:
    return s[:1].lower() + s[1:] if s[1:2].islower() or len(s) == 1 else s


def _when(m, start: str, allday=False) -> str:
    n = (dt.date.fromisoformat(start[:10]) - m.clock().date()).days
    return (
        "today"
        if n == 0
        else "tomorrow"
        if n == 1
        else f"on {dt.date.fromisoformat(start[:10]):%A}"
    ) + ("" if allday else f" at {say.clock(start[11:])}")


def notes(m) -> list[dict]:
    """List everything worth warning about in the next few days."""
    desk, now, us = m.apps["desk"], m.clock(), m.us
    today, out = now.date(), []

    def add(kind, key, text, note="", do=(), ref="", rank=5, day=""):
        out.append(
            {
                "kind": kind,
                "key": hashlib.sha256(f"{kind}|{key}".encode()).hexdigest()[:16],
                "text": text,
                "note": note.strip(),
                "do": list(do),
                "ref": ref,
                "rank": rank,
                "day": day,
            }
        )

    soon = plans(m, 7)
    live = {(e["ref"], e["start"]): e for e in soon}
    for t in (m.journal.get("sky") or {}).get("tips", []):
        e = live.get((t["ref"], t["start"]))
        if not e:
            continue
        day, do = t["start"][:10], []
        if t["bring"]:
            do.append(
                {
                    "label": "Remind me to pack",
                    "add": "task",
                    "fields": {
                        "title": f"Pack {_and(t['bring'])} for {e['title']}",
                        "due": day,
                        "time": ""
                        if e.get("allday") or e["start"][11:] < "01:00"
                        else f"{int(e['start'][11:13]) - 1:02d}:{e['start'][14:]}",
                    },
                }
            )
        if t["rethink"]:
            do += [
                {
                    "label": "Ask if it’s still on",
                    "write": f"ask if {e['title']} {_when(m, t['start'], e.get('allday'))} is still on, because of the weather",
                },
                {"label": "Move it", "open": e["ref"]},
            ]
        if (
            set(t["tags"]) & {"wet", "storm", "snow", "ice"}
            and YOURS.search(e["title"])
            and (better := ties.drier(m, e, (m.journal.get("sky") or {}).get("days") or []))
        ):
            do = [*[d for d in do if d["label"] != "Move it"], better]
        add(
            "weather",
            f"{t['ref']}|{day}|{t['tags']}",
            f"{e['title']} {_when(m, t['start'], e.get('allday'))}: {t['text']}.",
            (
                f"Bring {_and(t['bring'])}. "
                if t["bring"]
                else "Allow extra time to get there. "
                if not t["rethink"]
                else ""
            )
            + ("You may want to check it’s still on." if t["rethink"] else ""),
            do,
            t["ref"],
            1,
            day,
        )
    timed = [e for e in soon if not e.get("allday") and e["start"][:10] == e["end"][:10]]
    for i, a in enumerate(timed):
        for b in timed[i + 1 :]:
            if (
                a["start"] < b["end"]
                and b["start"] < a["end"]
                and a["title"].lower() != b["title"].lower()
            ):
                mine = [x for x in (a, b) if x["ref"].startswith("desk:")]
                add(
                    "clash",
                    f"{a['ref']}|{b['ref']}|{a['start']}|{b['start']}",
                    f"{a['title']} and {b['title']} overlap {_when(m, a['start'], True)}.",
                    f"Both start at {say.clock(a['start'][11:])}."
                    if a["start"] == b["start"]
                    else f"One starts at {say.clock(a['start'][11:])} and the other at {say.clock(b['start'][11:])}.",
                    [{"label": f"Move {x['title']}"[:40], "open": x["ref"]} for x in mine[:2]],
                    "",
                    0,
                    a["start"][:10],
                )

    def flat(s):
        return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()

    items = [i for i in desk.list("item") if not i["got"] and i["for"]]
    for e in soon:
        if e["start"][:10] > (today + dt.timedelta(days=1)).isoformat():
            continue
        want = [
            i
            for i in items
            if len(flat(i["for"])) > 3
            and (flat(i["for"]) in flat(e["title"]) or flat(e["title"]) in flat(i["for"]))
        ]
        if want:
            add(
                "ready",
                f"{e['ref']}|{e['start']}",
                f"{e['title']} is {_when(m, e['start'], e.get('allday'))}. Is everything ready?",
                f"Still on your list: {_and([_low(i['title']) for i in want[:8]])}.",
                [{"label": "Got it all", "got": [i["ref"] for i in want]}],
                e["ref"],
                0,
                e["start"][:10],
            )
    held = ties.goes_with(m) if any(ties.EATS.search(f["said"]) for f in know.rows(m)) else None
    for e in plans(m, 14) if held is not None else []:
        if x := ties.wont_eat(m, e, held):
            add(
                "diet",
                f"{e['ref']}|{x[0]}|{x[2]}",
                f"{e['title']} has {x[2]} on the menu.",
                f"You told me about {x[0]}: {_low(x[1])}.",
                [{"label": "Change the menu", "open": e["ref"]}]
                if e["ref"].startswith("desk:")
                else [],
                e["ref"],
                1,
                e["start"][:10],
            )
    sorted_ = [
        t
        for x in desk.list("task") + desk.list("item") + desk.list("event")
        if re.search(
            r"\b(present|gift|card|birthday|party)\b", t := flat(f"{x['title']} {x.get('for', '')}")
        )
    ]
    for p in desk.list("person"):
        if not p["birthday"]:
            continue
        d = remind.birthday_on(p["birthday"], today)
        n = (d - today).days
        if 2 <= n <= 10 and not any(flat(p["name"]) in t for t in sorted_):
            add(
                "gift",
                f"{p['ref']}|{d}",
                f"{p['name']}’s birthday is in {say_n(n)} days.",
                f"You noted: {p['notes'][:90]}."
                if p.get("notes")
                else "There’s still time to get something.",
                [
                    {
                        "label": "Add a present to my list",
                        "add": "item",
                        "fields": {
                            "title": f"Present for {p['name']}",
                            "for": f"{p['name']}’s birthday",
                        },
                    }
                ],
                p["ref"],
                4,
                d.isoformat(),
            )
    pays, by = money.payments(m), {}
    for r in pays:
        if r["shop"] and r["group"] != money.MOVED:
            by.setdefault(r["shop"], []).append(r)
    recent = (today - dt.timedelta(days=45)).isoformat()
    for b in desk.list("bill"):
        rows = by.get(money.key_of(b["title"])) or []
        if (
            b["every"]
            and not b["paid"]
            and rows
            and rows[0]["date"] >= recent
            and b["amount"] * 1.03 < rows[0]["amount"] < b["amount"] * 1.7
            and rows[0]["group"] != "Bills"
        ):
            c = b["currency"]
            add(
                "price",
                f"{b['ref']}|{rows[0]['amount']}",
                f"{b['title']} went up from {c}{b['amount']:,.2f} to {c}{rows[0]['amount']:,.2f}.",
                f"You paid the new price on {say.day(rows[0]['date'], us)}.",
                [
                    {
                        "label": "Update the bill",
                        "set": b["ref"],
                        "fields": {"amount": rows[0]["amount"]},
                    },
                    {"label": "Write to cancel it", "cancel": b["title"]},
                ],
                "",
                3,
            )
    for shop, rows in by.items():
        rows = sorted(rows, key=lambda r: (r["date"], r["amount"]), reverse=True)
        twice = next(
            (
                r
                for r, q in zip(rows, rows[1:], strict=False)
                if r["date"] >= recent
                and (r["date"], r["amount"]) == (q["date"], q["amount"])
                and r["amount"] >= 10
            ),
            None,
        )
        if twice:
            add(
                "twice",
                f"{shop}|{twice['date']}|{twice['amount']}",
                f"{twice['title']} charged {twice['currency']}{twice['amount']:,.2f} twice on {say.day(twice['date'], us)}.",
                "It may be right, but it’s worth a look.",
                [
                    {
                        "label": "Write to them",
                        "refund": f"being charged {twice['currency']}{twice['amount']:,.2f} twice by {twice['title']} on {say.day(twice['date'], us)}",
                    }
                ],
                "",
                2,
            )
    s = money.summary(m)
    spent, cap = (s["months"].get(f"{today:%Y-%m}") or {}).get("total", 0), s["budget"]
    left = ((today.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - today).days - 1
    if cap and spent >= 0.9 * cap and left >= 4:
        add(
            "budget",
            f"{today:%Y-%m}|{spent > cap}",
            f"You’re {s['symbol']}{spent - cap:,.0f} over this month’s budget."
            if spent > cap
            else f"You’ve used {round(spent / cap * 100)}% of this month’s budget.",
            f"There are {say_n(left)} days to go.",
            [{"label": "See where it went", "go": "money"}],
            "",
            3,
        )
    if (
        not m.made_up
        and not m.journal.get("town")
        and (
            e := next(
                (e for e in plans(m, 7) if OUT.search(f"{e['title']} {e.get('place', '')}")), None
            )
        )
    ):
        add(
            "town",
            "ask",
            f"Shall I check the weather for {e['title']}?",
            "Tell me your town, and I’ll warn you when it could spoil your plans.",
            [{"label": "Set my town", "town": True}],
            "",
            6,
        )
    seen = m.journal.get("ahead_seen") or []
    return sorted((x for x in out if x["key"] not in seen), key=lambda x: (x["rank"], x["day"]))[:5]


def say_n(n: int) -> str:
    return (
        ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")[n]
        if 0 <= n <= 10
        else str(n)
    )


def seen(m, key: str) -> None:
    m.journal.set(
        "ahead_seen", [*[k for k in m.journal.get("ahead_seen") or [] if k != key], key][-300:]
    )


def state(m) -> dict:
    if m.made_up:
        tick(m)
    t = m.journal.get("town")
    return {
        "ahead": notes(m),
        "sky": (m.journal.get("sky") or {}).get("days", []),
        "town": t and {k: t[k] for k in ("name", "area")},
    }


def tick(m) -> None:
    with contextlib.suppress(OSError, ValueError, KeyError):
        look(m)


def line(m, day: dt.date) -> list[str]:
    sky = m.journal.get("sky") or {}
    if not m.journal.get("town") or time.time() - sky.get("at", 0) > 2 * 86400:
        return []
    d = next((x for x in sky["days"] if x["day"] == day.isoformat()), None)
    return ([f"Weather in {m.journal.get('town')['name']}: {described(d)}"] if d else []) + [
        f"{n['text']} {n['note']}".strip()
        for n in notes(m)
        if n["day"] == day.isoformat() and n["kind"] in ("weather", "clash", "ready")
    ]


def described(d: dict) -> str:
    what = {
        "clear": "clear",
        "cloud": "cloudy",
        "fog": "foggy",
        "rain": "rain",
        "ice": "freezing rain",
        "snow": "snow",
        "storm": "thunderstorms",
    }[d["kind"]]
    return (
        f"{d['lo']} to {d['hi']}, {what}"
        + (
            f" from {say.clock(d['wet'])}"
            if d["wet"] and d["kind"] in ("rain", "ice", "snow", "storm")
            else ""
        )
        + (f" ({d['odds']}% chance)" if d["kind"] in ("rain", "ice", "snow", "storm") else "")
        + "."
    )


ASKED = re.compile(
    r"\b(weather|forecast|temperature|umbrella|rain(?:ing|y|coat)?|snow(?:ing|y)?|sunny|windy|storm(?:s|y)?|(?:how|too|be|is it|get) (?:hot|cold|warm|wet)|(?:need|wear|take|bring) (?:a |my |the )?(?:rain ?)?(?:coat|jacket|raincoat|hat|gloves))\b",
    re.I,
)


def answer(m, q: str) -> dict | None:
    """Answer a question about the weather."""
    if not ASKED.search(q) or re.search(
        r"\b(letter|school say|permission|allowed)\b|^(?:did|does the|do they)\b", q, re.I
    ):
        return None
    from .plain import when

    def say_(t):
        return {
            "question": q,
            "answers": [{"said": t, "kind": "weather", "title": ""}],
            "papers": 0,
        }

    def flat(s):
        return set(re.findall(r"[a-z]{3,}", s.lower())) - {
            "the",
            "and",
            "for",
            "you",
            "are",
            "how",
            "hot",
            "wet",
            "cold",
            "warm",
            "get",
            "will",
            "does",
            "have",
            "should",
            "week",
            "weekend",
            "raincoat",
            "snow",
            "storm",
            "forecast",
            "day",
            "too",
            "out",
            "with",
            "our",
            "can",
            "wear",
            "any",
            "need",
            "outside",
            "weather",
            "rain",
            "take",
            "bring",
            "what",
            "today",
            "tomorrow",
            "umbrella",
            "coat",
            "jacket",
            "this",
            "like",
            "going",
        }

    e = next((e for e in plans(m, 7) if flat(e["title"]) & flat(q)), None)
    if not e and any(flat(x["title"]) & flat(q) for x in m.apps["desk"].list("event")):
        return None
    if not m.made_up and not m.journal.get("town"):
        return say_(
            "I don’t know where you live yet. Add your town in Settings and I can tell you."
        )
    try:
        h = hours(m)
    except (OSError, ValueError, KeyError):
        return say_("I couldn’t get the forecast just now. Try again in a minute.")
    now, all_ = m.clock(), {d["day"]: d for d in days(m, h)}
    name = (m.journal.get("town") or {"name": "your town"})["name"]
    if e and not e.get("allday"):
        at = between(h, e["start"], e["end"])
        if at:
            tags, text = sum_up(m, h, at)
            feels = [
                h["apparent_temperature"][n] for n in at if h["apparent_temperature"][n] is not None
            ]
            return say_(
                f"{e['title']} is {_when(m, e['start'])}. "
                + (
                    f"{text[:1].upper() + text[1:]}."
                    if text
                    else f"It looks dry, and should feel like {deg(m, max(feels))}."
                    if feels and max(h["precipitation_probability"][n] or 0 for n in at) < 40
                    else f"There’s a {max(h['precipitation_probability'][n] or 0 for n in at)}% chance of rain."
                )
            )
    if re.search(r"\b(week|next few days|coming days)\b", q, re.I) and not re.search(
        "weekend", q, re.I
    ):
        return say_(
            " ".join(
                f"{dt.date.fromisoformat(d['day']):%a}: {described(d)}"
                for d in list(all_.values())[:7]
            )
        )
    if re.search(r"weekend", q, re.I):
        want = [d for d in all_ if dt.date.fromisoformat(d).weekday() > 4][
            : 1 if now.weekday() == 6 else 2
        ]
    else:
        got = when(q, now, m.us)
        want = [got[1] if got[1] else now.date().isoformat()]
        if (
            want[0] == str(now.date() + dt.timedelta(days=7))
            and re.search(rf"\b{now:%A}\b", q, re.I)
            and not re.search(r"\bnext\b", q, re.I)
        ):
            want = [now.date().isoformat()]
    rows = [all_[d] for d in want if d in all_]
    if not rows:
        return say_("That’s too far ahead for a forecast. I can see about a week.")

    def label(d):
        return {0: "Today", 1: "Tomorrow"}.get(
            (dt.date.fromisoformat(d) - now.date()).days, f"{dt.date.fromisoformat(d):%A}"
        )

    return say_(" ".join(f"{label(d['day'])} in {name}: {described(d)}" for d in rows))
