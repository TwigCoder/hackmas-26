from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections import Counter, defaultdict

from . import say
from .world import Refused

GROUPS = (
    "Groceries",
    "Eating out",
    "Home",
    "Bills",
    "Getting around",
    "Shopping",
    "Health",
    "Kids",
    "Subscriptions",
    "Fun",
    "Travel",
    "Other",
)
MOVED = "Not spending"
KNOWN = [
    (g, re.compile(rf"\b(?:{p})", re.I))
    for g, p in (
        (
            MOVED,
            r"transfer|(?:credit )?card payment|payment thank you|autopay payment|savings|epay|payment received|zelle to self",
        ),
        (
            "Subscriptions",
            r"netflix|spotify|hulu|disney|hbo|max\b|prime video|amazon prime|audible|youtube|apple\.?com|apple (?:music|tv|services)|icloud|paramount|peacock|adobe|dropbox|patreon|substack|playstation|xbox|nytimes|new york times|google (?:one|storage)|openai|chatgpt|claude|membership|subscription",
        ),
        (
            "Groceries",
            r"grocer|supermarket|market\b|trader joe|whole foods|safeway|kroger|albertsons|publix|aldi|lidl|tesco|sainsbury|asda|morrisons|waitrose|co-?op\b|ocado|wegmans|h-?e-?b\b|costco|instacart|food lion|stop ?& ?shop|sprouts|schnucks|meijer|jewel|hy-?vee|county market|food 4 less|winco|ralphs|vons|harris teeter|piggly|winn-?dixie|giant (?:food|eagle)|shoprite|market basket|hannaford|fresh thyme|save-?a-?lot|sam'?s club|bj'?s whole|h mart|99 ranch|iceland|milk|bread|food shop",
        ),
        (
            "Eating out",
            r"restaurant|cafe|café|coffee|starbucks|dunkin|mcdonald|chipotle|subway\b|pizza|taco|burger|sushi|grill|diner|bakery|bar\b|pub\b|doordash|uber ?eats|grubhub|deliveroo|just ?eat|nando|pret\b|greggs|lunch|dinner|breakfast|brunch|takeout|takeaway|drinks|kitchen|thai|bistro|panera|chick-?fil|wendy|taco bell|domino|papa john|panda express|five guys|culver|dairy queen|jimmy john|popeyes|kfc|arby|ihop|denny|noodles|potbelly|raising cane|sonic drive|boba|ramen|bbq|steak",
        ),
        (
            "Getting around",
            r"uber|lyft|taxi|gas station|shell|chevron|exxon|mobil\b|bp\b|esso|texaco|fuel|petrol|parking|transit|metro|mta|bart|tfl|train|rail|bus\b|toll|car wash|speedway|casey'?s|circle k|marathon petro|sunoco|citgo|conoco|phillips 66|valero|quiktrip|wawa|amtrak|e-?zpass|i-?pass|zipcar|jiffy lube|auto|tires?|mechanic|dmv|gas for|gas$",
        ),
        (
            "Bills",
            r"electric|energy|gas\b|water|power|internet|broadband|comcast|xfinity|verizon|at&t|t-?mobile|vodafone|phone|mobile|insurance|council tax|tax|utility|utilities|trash|sewer",
        ),
        (
            "Home",
            r"rent\b|mortgage|landlord|home depot|lowe'?s|ikea|hardware|furniture|garden|plumber|electrician|cleaning|b&q|wayfair|repair",
        ),
        (
            "Health",
            r"pharmacy|cvs|walgreens|boots\b|doctor|dentist|dental|hospital|clinic|medical|optic|vision|gym|fitness|yoga|vet\b|therapy|prescription|medicine",
        ),
        (
            "Kids",
            r"school|daycare|nursery|childcare|camp\b|tuition|toys?|babysit|kids|swim|soccer|scouts",
        ),
        (
            "Travel",
            r"airline|airways|delta|united air|southwest|jetblue|easyjet|ryanair|hotel|airbnb|booking\.com|expedia|marriott|hilton|flight|hostel",
        ),
        (
            "Fun",
            r"cinema|movie|amc\b|theat(?:er|re)|ticketmaster|concert|steam\b|game|museum|bowling|zoo|book(?:s|shop|store)?\b|party|gift|present",
        ),
        (
            "Shopping",
            r"amazon|amzn|kohl|marshalls|ross\b|dollar (?:tree|general)|five below|costume|michaels|hobby lobby|uniqlo|shein|temu|target|walmart|ebay|etsy|best buy|macy|nordstrom|gap\b|old navy|nike|h&m|zara|primark|tj ?maxx|sephora|clothes|shoes|shop|store",
        ),
    )
]


def key_of(what: str) -> str:
    name = re.sub(
        r"\b(card payment( to)?|direct debit|dd|pos|purchase|payment to|recurring|visa|debit card)\b|[*#]\S*|\b\d{2,}\S*|\.com\b.*",
        " ",
        what,
        flags=re.I,
    )
    return re.sub(r"[^a-z& ]+", " ", name.lower()).strip()[:24].strip()


def group_of(what: str) -> str:
    exact = next((g for g in GROUPS if g.lower() == what.strip().lower()), None)
    return exact or next((g for g, p in KNOWN if p.search(what)), "Other")


def keep(m, name: str, rows: list, symbol: str) -> int:
    have = Counter()
    for f in files(m):
        have.update(tuple(r) for r in f["rows"])
    fresh = []
    for d, what, v in rows:
        r = (d.isoformat(), what[:60], round(v, 2))
        if have[r] > 0:
            have[r] -= 1
        else:
            fresh.append(list(r))
    if fresh:
        fresh = sorted(fresh)[-3000:]
        _id = "mo-" + hashlib.sha256(repr(fresh).encode()).hexdigest()[:12]
        m.journal.set(
            f"money/{_id}",
            {
                "id": _id,
                "name": re.sub(r"\.(csv|tsv)$", "", name, flags=re.I)[:60] or "Bank statement",
                "symbol": symbol,
                "from": min(d for d, *_ in rows).isoformat(),
                "to": max(d for d, *_ in rows).isoformat(),
                "rows": fresh,
            },
        )
    return len(fresh)


def files(m) -> list[dict]:
    return [m.journal.get(n) for n in m.journal.names("money/")]


def banked(m) -> list[dict]:
    return [
        {
            "date": d,
            "title": " ".join(w.capitalize() for w in key_of(what).split()) or what,
            "amount": v,
            "shop": key_of(what),
        }
        for f in files(m)
        for d, what, v in f["rows"]
    ]


def payments(m) -> list[dict]:
    own, out, covered = m.journal.get("groups") or {}, [], []
    for f in files(m):
        covered.append((f["from"], f["to"]))
        for d, what, v in f["rows"]:
            k = key_of(what)
            out.append(
                {
                    "date": d,
                    "title": " ".join(w.capitalize() for w in k.split()) or what,
                    "amount": v,
                    "currency": f["symbol"],
                    "group": own.get(k) or group_of(what),
                    "shop": k,
                }
            )
    from . import receipts

    kept = receipts.all_(m)
    got = receipts.pair(m, out) if kept else {}
    by = {r["spend"]: r for r in kept if r.get("spend")}
    for r in kept:
        if r["id"] in got:
            got[r["id"]] |= {"items": r["items"], "receipt": r["id"]}
    for s in m.apps["desk"].list("spend"):
        if r := by.get(s["ref"]):
            if r["id"] not in got:
                out.append({**s, "shop": "", "items": r["items"], "receipt": r["id"]})
        elif not any(a <= s["date"] <= b for a, b in covered):
            out.append({**s, "shop": ""})
    return sorted(out, key=lambda r: r["date"], reverse=True)


def summary(m) -> dict:
    today, months, before = (
        m.clock().date(),
        defaultdict(lambda: {"total": 0.0, "count": 0, "groups": defaultdict(float)}),
        0.0,
    )
    last = f"{today.replace(day=1) - dt.timedelta(days=1):%Y-%m}"
    rows = payments(m)
    for r in rows:
        if r["group"] == MOVED:
            continue
        x = months[r["date"][:7]]
        x["total"] += r["amount"]
        x["count"] += 1
        x["groups"][r["group"]] += r["amount"]
        if r["date"][:7] == last and int(r["date"][8:]) <= today.day:
            before += r["amount"]
    keep_ = sorted(months)[-12:]
    return {
        "months": {
            k: {
                "total": round(months[k]["total"], 2),
                "count": months[k]["count"],
                "groups": {g: round(v, 2) for g, v in months[k]["groups"].items()},
            }
            for k in keep_
        },
        "before": round(before, 2),
        "budget": m.journal.get("budget") or 0,
        "symbol": symbol(m, rows),
        "groups": [*GROUPS, MOVED],
        "receipts": _receipts(m),
        "files": [{k: f[k] for k in ("id", "name", "from", "to")} for f in files(m)],
    }


def _receipts(m) -> list[dict]:
    from . import receipts

    return receipts.state(m)


def symbol(m, rows=None) -> str:
    return next(
        (r["currency"] for r in (rows if rows is not None else payments(m)) if r["currency"]), ""
    ) or next(
        (b["currency"] for b in m.apps["desk"].list("bill") if b["currency"]), "$" if m.us else "£"
    )


def month(m, which: str) -> list[dict]:
    if not re.fullmatch(r"\d{4}-\d\d", which):
        raise Refused("Which month?")
    return [r for r in payments(m) if r["date"].startswith(which)][:2000]


def regroup(m, shop: str, group: str) -> None:
    if group not in (*GROUPS, MOVED) or not shop:
        raise Refused("Choose a category.")
    m.journal.set("groups", {**(m.journal.get("groups") or {}), shop[:40]: group})


def budget(m, amount) -> float:
    try:
        v = round(float(amount or 0), 2)
    except (TypeError, ValueError):
        raise Refused("The budget should be a number.") from None
    if not 0 <= v < 1e8:
        raise Refused("The budget should be a number.")
    m.journal.set("budget", v)
    return v


def paid(world, row: dict, today: dt.date) -> None:
    world.change(
        "create",
        "desk:spend",
        {
            "title": row["title"],
            "amount": row["amount"],
            "currency": row["currency"],
            "date": today.isoformat(),
            "group": "Home"
            if group_of(row["title"]) == "Home"
            else group_of(row["title"])
            if group_of(row["title"]) != "Other"
            else "Bills",
        },
        "You paid it",
        uses=[row["ref"]],
    )


ASK = re.compile(
    r"\b(?:spen[dt]|spending)\b|\bwhere (?:does|did|is) (?:all )?(?:my|our) money\b", re.I
)
MONTHS = (
    "january february march april may june july august september october november december".split()
)


WAS = re.compile(
    r"(?i)^how much (?:was|were|did i pay for|have i paid for|on) (.+?) (?:in \w+|last (?:month|week)|this (?:month|week|year))\W*$"
)
ROSE = re.compile(
    r"(?i)^(?:did|has|is) (?:my |our |the )?(.+?) (?:go(?:ne)? up|going up|increased?|get(?:ting)? more expensive|rise|risen|cost(?:ing)? more)\b"
)


def rose(m, q: str) -> dict | None:
    hit = ROSE.match(q.strip())
    what = hit[1].lower() if hit else ""
    rows = [r for r in payments(m) if what and what in r["title"].lower()][::-1]
    if len({r["date"][:7] for r in rows}) < 2:
        return None
    s, last = symbol(m), rows[-1]
    before = next((r for r in reversed(rows) if r["amount"] != last["amount"]), None)
    name = last["title"]

    def month_(r):
        return f"{dt.date.fromisoformat(r['date']):%B}"

    if not before:
        said = f"No. {name} has been {s}{last['amount']:,.2f} every time since {month_(rows[0])}."
    else:
        new = next(r for r in rows if r["date"] > before["date"])
        up = last["amount"] > before["amount"]
        said = f"{'Yes' if up else 'No, it went down'}. {name} went from {s}{before['amount']:,.2f} in {month_(before)} to {s}{last['amount']:,.2f} in {month_(new)}."
    return {
        "question": q,
        "answers": [{"said": said, "kind": "money", "title": "Spending", "ref": "", "score": 1}],
        "related": [],
        "how": "yours",
        "papers": 1,
    }


def answer(m, q: str) -> dict | None:
    """Answer a question about spending."""
    if got := rose(m, q):
        return got
    if re.search(r"(?i)\bbudget\b", q) and not re.search(
        r"(?i)\b(?:can i|should|afford|for (?:the|my|our|a))\b", q
    ):
        s = summary(m)
        cap, c, today = s["budget"], s["symbol"], m.clock().date()
        spent = (s["months"].get(f"{today:%Y-%m}") or {}).get("total", 0)

        def f(v):
            return f"{c}{v:,.2f}".replace(".00", "")

        if not cap:
            said = "You haven’t set a budget yet. Say “my budget is $600 a month”."
        else:
            end = say.following(today.replace(day=1), "month")
            left = (end - today).days - 1
            owed = [
                b
                for b in m.apps["desk"].list("bill")
                if not b["paid"] and b["due"] and b["due"] < str(end)
            ]
            said = (
                f"You’ve spent {f(spent)} of {f(cap)} this month, so {f(cap - spent) + ' is left' if spent <= cap else f(spent - cap) + ' over'}"
                + (
                    f", with {left} day{'s' * (left != 1)} to go."
                    if left
                    else ". It’s the last day of the month."
                )
                + (
                    f" Still to pay this month: {', '.join(b['title'] + ' ' + f(b['amount']) for b in owed[:4])}."
                    if owed
                    else ""
                )
            )
        return {
            "question": q,
            "answers": [{"said": said, "kind": "money", "title": "Budget", "ref": ""}],
            "related": [],
            "how": "yours",
            "papers": 1,
        }
    was = WAS.match(q.strip())
    if not (ASK.search(q) or was) or re.search(
        r"\b(?:can|should|spend (?:time|the day|the night|christmas))\b", q, re.I
    ):
        return None
    today, low = m.clock().date(), q.lower()
    this = today.replace(day=1)
    if "last month" in low:
        which, name = (this - dt.timedelta(days=1)), "last month"
    elif hit := next(
        (
            i
            for i, w in enumerate(MONTHS, 1)
            if re.search(rf"\b{w}\b", low) and (w != "may" or "in may" in low)
        ),
        None,
    ):
        which = dt.date(today.year if hit <= today.month else today.year - 1, hit, 1)
        name = f"in {MONTHS[hit - 1].capitalize()}"
    else:
        which, name = this, "this month"
    a, b = (
        which.replace(day=1).isoformat(),
        say.following(which.replace(day=1), "month").isoformat(),
    )
    if re.search(r"\bthis week\b|\blast week\b", low):
        d = today - dt.timedelta(days=today.weekday() + (7 if "last week" in low else 0))
        a, b, name = (
            d.isoformat(),
            (d + dt.timedelta(days=7)).isoformat(),
            "last week" if "last week" in low else "this week",
        )
    elif "this year" in low:
        a, b, name = f"{today.year}-01-01", f"{today.year + 1}-01-01", "this year"
    rows = [r for r in payments(m) if a <= r["date"] < b and r["group"] != MOVED]
    s = symbol(m)
    of = re.search(
        r"\b(?:on|at|for|was|were)\s+(?!average)(.+?)(?:\s+(?:in|last|this|so far)\b.*)?[?.!]*$",
        q,
        re.I,
    )
    if of and not re.match(r"(?:this|last|average)\b", of.group(1), re.I):
        want = re.sub(r"^(?:my|our|the)\s+", "", of.group(1).lower()).strip()
        group = next(
            (g for g in GROUPS if g.lower() == want or want.rstrip("s") == g.lower().rstrip("s")),
            None,
        ) or next(
            (
                g
                for g, p in KNOWN
                if g in GROUPS
                and p.search(want)
                and want
                in ("food", "restaurants", "coffee", "gas", "transport", "clothes", "takeout")
                and g
            ),
            None,
        )
        named = [r for r in rows if want in r["title"].lower()]
        if want == "food":
            rows, want = [r for r in rows if r["group"] in ("Groceries", "Eating out")], "food"
        elif named:
            rows, want = named, named[0]["title"] if len({r["title"] for r in named}) == 1 else want
        elif group:
            rows, want = [r for r in rows if r["group"] == group], group.lower()
        else:
            rows = []
        if was and not ASK.search(q) and not rows and not group:
            return None
        text = (
            f"You spent {s}{sum(r['amount'] for r in rows):,.2f} on {want} {name}."
            if rows
            else f"I don't have any spending on {want} {name}."
        )
    elif rows:
        by = Counter()
        for r in rows:
            by[r["group"]] += r["amount"]
        top = ", ".join(f"{g.lower()} {s}{v:,.0f}" for g, v in by.most_common(3))
        text = f"You spent {s}{sum(by.values()):,.2f} {name}. Most of it: {top}."
    else:
        text = f"I don't have any spending {name}. Add a bank statement, or tell me what you spend."
    return {
        "question": q,
        "answers": [{"said": text, "kind": "money", "title": "Spending", "ref": "", "score": 1}],
        "related": [],
        "how": "yours",
        "papers": 1,
    }
