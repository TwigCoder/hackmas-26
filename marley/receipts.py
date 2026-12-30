from __future__ import annotations

import contextlib
import datetime as dt
import difflib
import hashlib
import re

from . import ai, money, reader, say, ties
from .ai import Away

PRICE = re.compile(
    r"^(?P<what>.*?[A-Za-z].*?)[\s.:]*(?:[£$€]\s?)?(?P<v>-?\d{1,5}[.,]\d\d)\s*[A-Z*]{0,2}$"
)
SKIP = re.compile(
    r"(?i)\b(?:sub ?-?total|total|tax|vat|change|cash|visa|master ?card|amex|debit|credit|card|tend(?:er)?|balance|amount|paid|payment|tip|gratuity|savings?|you saved|discount|coupon|points|rounding|auth|approval|ref|invoice|order (?:no|number|#))\b"
)
TOTAL = re.compile(
    r"(?im)^\s*(?:grand |order |purchase )?(?:total|amount (?:paid|due|charged)|balance due)\b(?! (?:savings|items|tax|discount))[^\d\n£$€-]*[£$€]?\s?(\d{1,5}(?:,\d{3})*[.,]\d\d)"
)
TILL = re.compile(
    r"(?i)\b(?:receipt|sub ?-?total|sales? tax|vat|change due|cash(?:ier)?|visa|master ?card|debit|auth(?:orization)?|approval|thank you for (?:shopping|your (?:order|purchase))|order total|items? sold)\b"
)


SIGNS = [
    re.compile(x, re.I)
    for x in (
        r"\bchange\b|\br\w{1,3}ckgeld",
        r"\bcashier\b|\bkasse\b|\bregister\b|\bterminal\b|\bterm(?:inal)? ?id\b",
        r"\bqty\b|\bitems?\s*(?:count|sold|\(s\))|\bitems?\s*:",
        r"\bcash\b|\bbar\b|\btender",
        r"\bvisa\b|master ?card|\bamex\b|\bdebit\b|\bcredit\b|card no",
        r"\brounding\b",
        r"come again|thank you for (?:shopping|your (?:order|purchase))|vielen dank|wir danken|ihren einkauf|diesen einkauf",
        r"tax invoice|\breceipt\b|\bbon-?nr|\bslip no|\btrans(?:action)?\b",
        r"\bgst\b|\bvat\b|\bmwst\b|\bsteuer\b|sales tax|\btax\b",
        r"\bsub ?-?total\b|\bgrand total\b|\bsumme\b|total sales",
        r"\b(?:exchanges?|returns?|refunds?)\b",
    )
]
SUM = re.compile(
    r"(?i)^\W*(?:\w{1,3}\W+)?(?P<w>(?:grand |order |purchase |net )?\w?otal\b.*?|amount (?:paid|due|charged)\b.*?|balance due\b.*?|s\s?u\s?m\s?m\s?\w?\s?e\b.*?|(?:zu zahlen|gesamt)\b.*?|\w?ounding\b.*?)[\s:.]*(?:RM|RH|EUR|USD|GBP)?[\s£$€]*(?P<v>\d{1,3}(?:,\d{3})+\.\d\d|\d{1,5}\s?[.,]\s?\d\d)\W*\w?\W*$"
)
NOT = re.compile(
    r"(?i)\b(?:savings?|saved|saving|items?|qty|discount|coupon|points|adj\w*|excl\w*|excluding|promotional)\b|otal (?:sales )?(?:tax|gst|vat|mwst)\b"
)
_V = r"(\d{1,5}\s?[.,:]\s?\d\d)"
EVERY = re.compile(r"(?<![\d.,:/-])(\d{1,5}[.,]\s?\d\d)(?![\d%:/-])")
GAVE = re.compile(rf"(?i)\b(?:cash(?!ier)|bar|tender(?:ed)?|geg\.?|payment)\b[^\d\n]*{_V}")
BACK = re.compile(rf"(?i)\b(?:change|r\w{{1,3}}ckgeld)\b[^\d\n]*{_V}")
CARD = re.compile(
    rf"(?i)\b(?:visa|master ?card|amex|debit|credit|ec-?cash|girocard)\b[^\d\n]*{_V}\W*$", re.M
)


def _n(v: str) -> float:
    v = re.sub(r"\s", "", v).replace(":", ".")
    return round(float(v.replace(",", "") if re.search(r",\d{3}\.", v) else v.replace(",", ".")), 2)


def total_of(text: str) -> float:
    seen, subs = [], []
    for line in text.splitlines():
        if (
            (x := SUM.match(line := " ".join(line.split())))
            and not NOT.search(x["w"])
            and (v := _n(x["v"])) > 0
        ):
            (subs if re.match(r"(?i)\W*sub", line) else seen).append((x["w"].lower(), v))
    every, gave, back, card = (
        [_n(v) for v in EVERY.findall(text)],
        [_n(v) for v in GAVE.findall(text)],
        [_n(v) for v in BACK.findall(text)],
        [_n(v) for v in CARD.findall(text)],
    )
    if hit := next(
        (
            v
            for _, v in reversed(seen)
            if v in card or any(abs(g - b - v) < 0.005 for g in gave for b in back)
        ),
        0,
    ):
        return hit

    def round_(w):
        return re.match(r"\w?ounding", w)

    named = [(w, v) for w, v in seen if not round_(w)]
    if near := [v for w, v in seen if round_(w) and named and abs(v - named[-1][1]) <= 0.05]:
        return near[-1]
    fits = {round(g - b, 2) for g in gave for b in back if g - b > 0}
    if any(abs(a[1] - b[1]) <= 0.05 for n, a in enumerate(named) for b in named[n + 1 :]):
        fits = set()
    if named and any(0 < abs(v - named[-1][1]) <= 0.05 for v in every):
        fits = set()
    if len(fits) == 1 and (
        not named
        or sum(
            a != b for a, b in zip(f"{named[-1][1]:.2f}", f"{next(iter(fits)):.2f}", strict=False)
        )
        == 1
    ):
        return next(iter(fits))
    if not named and (
        x := {v for v in every for b in back if b > 0 and round(v + b, 2) in every and v != b}
    ):
        return max(x)
    return next(
        (v for w, v in named if w.startswith(("grand", "amount")) or re.match(r"s\s?u", w)),
        named[-1][1] if named else card[-1] if card else subs[-1][1] if subs else 0,
    )


def day_of(text: str, today: dt.date, us: bool) -> list[dt.date]:
    out = [d for g in reader.DATES.finditer(text) if (d := reader.date_of(g, today, us))]
    for x in re.finditer(r"(?<![\d./-])(\d{1,2})([-./])(\d{1,2})\2(\d{2}|\d{4})(?![\d./-])", text):
        for d, m_ in ((x[3], x[1]), (x[1], x[3])) if us else ((x[1], x[3]), (x[3], x[1])):
            with contextlib.suppress(ValueError):
                out.append(dt.date(int(x[4]) + 2000 * (len(x[4]) == 2), int(m_), int(d)))
    return [
        d
        for d in dict.fromkeys(out)
        if today - dt.timedelta(days=800) < d <= today + dt.timedelta(days=1)
    ]


def _rows(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = PRICE.match(" ".join(line.split()))
        if (
            not m
            or SKIP.search(m["what"])
            or SUM.match(line := " ".join(line.split()))
            or any(x.search(line) for x in (GAVE, BACK, CARD, NOT))
            or re.search(
                r"(?i)\b\w?isc\b|\bincl\b|^[\d.,\s]*(?:kg|g|lb|oz|stk)\b|\b(?:EUR|EURO)\s*$|\bmwst\b|\bsteuer\b|\bges\w*betrag|\baverage\b|\bgst\b|%",
                m["what"],
            )
            or not re.search(r"[1-9]", m["v"])
        ):
            continue
        what = re.sub(r"^\d{4,}\s*|\s+\d{6,}\b|\s*@.*$", "", m["what"]).strip(" .-:*")
        n = re.match(r"(\d{1,2})\s*[xX]?\s+(?=[A-Za-z])", what)
        if len(re.sub(r"[^A-Za-z]", "", what)) > 1:
            out.append(
                {
                    "name": (what[n.end() :] if n else what)[:60],
                    "price": round(float(m["v"].replace(",", ".")), 2),
                    "n": int(n[1]) if n else 1,
                }
            )
    return out


def looks(text: str) -> bool:
    return (
        bool(
            TOTAL.search(text)
            and TILL.search(text)
            and _rows(text)
            or sum(bool(x.search(text)) for x in SIGNS) >= 3
            and len(re.findall(r"(?<![\d.,])\d{1,5}[.,]\d\d(?!\d)", text)) >= 2
        )
        and not re.search(
            r"(?i)\b(?:amount due by|due date|payment due|please pay|statement balance|minimum payment)\b",
            text,
        )
        and len(text) < 12_000
    )


def _checks(text: str, v: float) -> bool:
    return v > 0 and (
        v in [_n(x) for x in CARD.findall(text)]
        or any(
            abs(_n(g) - _n(b) - v) < 0.005 for g in GAVE.findall(text) for b in BACK.findall(text)
        )
    )


def _by_total(text: str, v: float) -> bool:
    return bool(
        re.search(
            rf"(?is)\b(?:total|summe|paid|charged)\b[^\d]{{0,40}}{int(v)}\s?[.,]\s?{round(v % 1 * 100):02d}\b",
            text,
        )
    )


def _on_it(name: str, text: str) -> bool:
    words = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    flat = re.sub(r"[^a-z0-9]", "", text.lower())
    mine = [
        w
        for w in re.findall(r"[a-z0-9]{2,}", name.lower())
        if w not in ("the", "store", "shop", "market")
    ]
    return re.sub(r"[^a-z0-9]", "", name.lower()) in flat or any(
        len(w) > 3 and difflib.get_close_matches(w, words, 1, 0.7) or w in words for w in mine
    )


def read(m, text: str) -> dict | None:
    """Parse the store, items and total from a receipt."""
    today = m.clock().date()
    items = _rows(text)
    figures = ai.numbers(text)
    shop = next(
        (
            line.strip(" *-=")
            for line in text.splitlines()
            if len(re.sub(r"[^A-Za-z]", "", line)) > 2
            and not re.fullmatch(
                r"(?i)\W*(?:(?:simplified )?tax invoice|(?:sales )?receipt|welcome(?: to)?)\W*",
                line,
            )
        ),
        "Receipt",
    )[:50]
    dates = day_of(text, today, m.us)
    total = total_of(text)
    if m.brain.on:
        try:
            got = m.brain.receipt(text)

            def real(v):
                return (
                    isinstance(v, (int, float))
                    and f"{abs(v):.2f}".rstrip("0").rstrip(".") in figures
                )

            if (
                real(got.get("total"))
                and not _checks(text, total)
                and (total or _by_total(text, float(got["total"])))
            ):
                total = round(float(got["total"]), 2)
            shop = name if (name := ai._clean(got.get("shop"), 50)) and _on_it(name, text) else shop
            day = ai._date(got.get("date"))
            nums = {int(x) for x in re.findall(r"\d+", text) if len(x) < 5}
            dates = (
                [day]
                if day
                and (
                    day in dates
                    or not dates
                    and day.day in nums
                    and nums & {day.year, day.year % 100}
                )
                and day <= today + dt.timedelta(days=1)
                else dates
            )
            if good := [
                {
                    "name": n,
                    "price": round(float(i["price"]), 2),
                    "n": max(1, min(99, i.get("n") if isinstance(i.get("n"), int) else 1)),
                }
                for i in got.get("items") or []
                if isinstance(i, dict)
                and (n := ai._clean(i.get("name"), 60))
                and real(i.get("price"))
            ]:
                items = good
        except Away:
            pass
    if total <= 0:
        return None
    return {
        "shop": shop.title() if shop.isupper() else shop,
        "date": str(dates[0] if dates else today),
        "guess": not dates,
        "total": round(total, 2),
        "currency": say.symbol_in(text, text) or money.symbol(m),
        "items": items[:80],
        "cash": bool(re.search(r"(?i)\bcash\b(?!ier)", text))
        and not re.search(r"(?i)\b(?:visa|master ?card|debit|amex|credit)\b", text),
    }


def all_(m) -> list[dict]:
    return sorted(
        (m.journal.get(n) for n in m.journal.names("receipt/")),
        key=lambda r: r["date"],
        reverse=True,
    )


def pair(m, bank: list[dict]) -> dict[str, dict]:
    out, used = {}, set()

    def words(s):
        return set(re.findall(r"[a-z]{3,}", s.lower())) - {
            "the",
            "store",
            "shop",
            "inc",
            "llc",
            "com",
            "market",
        }

    for r in sorted(all_(m), key=lambda r: r["date"]):
        day = dt.date.fromisoformat(r["date"])
        fits = []
        for n, p in enumerate(bank):
            gap = (dt.date.fromisoformat(p["date"]) - day).days
            if n in used or abs(p["amount"] - r["total"]) > 0.005 or not -1 <= gap <= 6:
                continue
            fits.append(
                (not words(r["shop"]) & words(p["title"] + " " + p.get("shop", "")), abs(gap), n)
            )
        if fits and not r.get("cash") and (not min(fits)[0] or len(fits) == 1):
            n = min(fits)[2]
            used.add(n)
            out[r["id"]] = bank[n]
    return out


def keep(m, text: str) -> dict | None:
    r = read(m, text)
    if not r:
        return None
    got = _file(m, r)
    return {
        **got,
        "said": got["said"] + ("" if got["said"].startswith("I already") else ties.tick_off(m, r)),
    }


def _file(m, r: dict) -> dict:
    r["id"] = (
        "rc-"
        + hashlib.sha256(
            f"{r['shop'].lower()}|{r['date']}|{r['total']}|{len(r['items'])}".encode()
        ).hexdigest()[:12]
    )
    f = f"{r['currency']}{r['total']:,.2f}"
    day = say.day(r["date"], m.us)
    if m.journal.get(f"receipt/{r['id']}"):
        return {"id": r["id"], "said": f"I already have that {r['shop']} receipt."}
    m.journal.set(f"receipt/{r['id']}", r)
    bank = pair(m, money.banked(m)).get(r["id"])
    things = f"{len(r['items'])} thing{'s' * (len(r['items']) != 1)}, {f}" if r["items"] else f
    if bank:
        return {
            "id": r["id"],
            "said": f"Kept your {r['shop']} receipt: {things}. It’s the {day} payment on your bank statement, so it’s counted once.",
        }
    had = next(
        (
            s
            for s in m.apps["desk"].list("spend")
            if abs(s["amount"] - r["total"]) < 0.005
            and abs((dt.date.fromisoformat(s["date"]) - dt.date.fromisoformat(r["date"])).days) <= 1
            and s["ref"] not in {x.get("spend") for x in all_(m)}
        ),
        None,
    )
    if had:
        m.journal.set(f"receipt/{r['id']}", {**r, "spend": had["ref"]})
        return {
            "id": r["id"],
            "said": f"Kept your {r['shop']} receipt: {things}. You’d already told me about it, so it’s counted once.",
        }
    d = m.do(
        "create",
        "desk:spend",
        {
            "title": r["shop"],
            "amount": r["total"],
            "currency": r["currency"],
            "date": r["date"],
            "group": money.group_of(r["shop"] + " " + " ".join(i["name"] for i in r["items"][:12])),
        },
    )
    ref = d.get("ref") or (m.journal.links().get(d.get("link", "")) or {}).get("ref", "")
    m.journal.set(f"receipt/{r['id']}", {**r, "spend": ref})
    return {
        "id": r["id"],
        "said": f"Kept your {r['shop']} receipt: {things}, on {day}."
        + (" I couldn’t see a date, so I used today." if r["guess"] else "")
        + " If it turns up on a bank statement later, I’ll match them.",
        "link": d.get("link", ""),
    }


def forget(m, _id: str) -> None:
    r = m.journal.get(f"receipt/{_id}")
    if (
        r
        and r.get("spend")
        and m.apps["desk"].read(r["spend"])
        and _id not in pair(m, money.banked(m))
    ):
        m.do("remove", r["spend"], {})
    m.journal.drop(f"receipt/{_id}")


def state(m) -> list[dict]:
    got = pair(m, money.banked(m))
    return [
        {
            "id": r["id"],
            "shop": r["shop"],
            "date": r["date"],
            "total": r["total"],
            "currency": r["currency"],
            "items": r["items"],
            "bank": got[r["id"]]["title"] if r["id"] in got else "",
        }
        for r in all_(m)[:60]
    ]


BUY = re.compile(
    r"(?i)^(?:what (?:did|have) (?:i|we) (?:buy|bought|get|got)(?: (?:at|from|in) (?P<shop>.+?))?(?: (?P<when>last time|last week|this week|this month|last month|recently|yesterday|today))?|(?:how much (?:was|were|is|are|did (?:i|we) (?:pay|spend) (?:for|on))|when did (?:i|we) last (?:buy|get)) (?:the |my |our |some )?(?P<item>.+?)(?: (?:last time|this month|last month))?)\??$"
)


def answer(m, q: str) -> dict | None:
    x = BUY.match(q.strip())
    rows = all_(m)
    if not x or not rows:
        return None

    def say_(t):
        return {
            "question": q,
            "answers": [{"said": t, "kind": "money", "title": "Receipts", "ref": ""}],
            "related": [],
            "how": "yours",
            "papers": 1,
        }

    def price(r, v):
        return f"{r['currency']}{v:,.2f}"

    if x["item"]:
        w = [t.rstrip("s") for t in re.findall(r"[a-z]{3,}", x["item"].lower())]
        hits = [
            (r, i) for r in rows for i in r["items"] if w and all(t in i["name"].lower() for t in w)
        ]
        if not hits:
            return None
        r, i = hits[0]
        total = sum(i["price"] for _, i in hits)
        return say_(
            f"{i['name']}: {price(r, i['price'])} at {r['shop']} on {say.day(r['date'], m.us)}."
            + (
                f" You’ve bought it {len(hits)} times, {price(r, total)} in all."
                if len(hits) > 1
                else ""
            )
        )
    if x["shop"]:
        rows = [
            r
            for r in rows
            if re.sub(r"[^a-z]", "", x["shop"].lower()) in re.sub(r"[^a-z]", "", r["shop"].lower())
        ]
    today = m.clock().date()
    w = (x["when"] or "").lower()
    since = {
        "today": 0,
        "yesterday": 1,
        "this week": 7,
        "last week": 14,
        "recently": 14,
        "this month": today.day - 1,
        "last month": 62,
    }.get(w)
    if since is not None:
        rows = [r for r in rows if r["date"] >= str(today - dt.timedelta(days=since))]
    if not rows:
        return None
    return say_(
        " ".join(
            f"{r['shop']}, {say.day(r['date'], m.us)}: {', '.join(i['name'] + ' ' + price(r, i['price']) for i in r['items'][:12]) or 'no items listed'}. {price(r, r['total'])} in all."
            for r in rows[: 1 if not w or w == "last time" else 3]
        )
    )
