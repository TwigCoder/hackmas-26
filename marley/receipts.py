"""Receipts: what was bought, not just where. Matched to the bank, so nothing is counted twice.

A receipt and a line on a statement are the same purchase when the amount is the same and the days are close.
The match is worked out each time it's needed, so it doesn't matter which one you add first.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re

from . import ai, money, reader, say, ties
from .ai import Away

PRICE = re.compile(r"^(?P<what>.*?[A-Za-z].*?)[\s.:]*(?:[£$€]\s?)?(?P<v>-?\d{1,5}[.,]\d\d)\s*[A-Z*]{0,2}$")
SKIP = re.compile(r"(?i)\b(?:sub ?-?total|total|tax|vat|change|cash|visa|master ?card|amex|debit|credit|card|tend(?:er)?|balance|amount|paid|payment|tip|gratuity|savings?|you saved|discount|coupon|points|rounding|auth|approval|ref|invoice|order (?:no|number|#))\b")
TOTAL = re.compile(r"(?im)^\s*(?:grand |order |purchase )?(?:total|amount (?:paid|due|charged)|balance due)\b(?! (?:savings|items|tax|discount))[^\d\n£$€-]*[£$€]?\s?(\d{1,5}(?:,\d{3})*[.,]\d\d)")
TILL = re.compile(r"(?i)\b(?:receipt|sub ?-?total|sales? tax|vat|change due|cash(?:ier)?|visa|master ?card|debit|auth(?:orization)?|approval|thank you for (?:shopping|your (?:order|purchase))|order total|items? sold)\b")


def _rows(text: str) -> list[dict]:
    out = []
    for l in text.splitlines():
        m = PRICE.match(" ".join(l.split()))
        if not m or SKIP.search(m["what"]): continue
        what = re.sub(r"^\d{4,}\s*|\s+\d{6,}\b|\s*@.*$", "", m["what"]).strip(" .-:*"); n = re.match(r"(\d{1,2})\s*[xX]?\s+(?=[A-Za-z])", what)
        if len(re.sub(r"[^A-Za-z]", "", what)) > 1: out.append({"name": (what[n.end():] if n else what)[:60], "price": round(float(m["v"].replace(",", ".")), 2), "n": int(n[1]) if n else 1})
    return out


def looks(text: str) -> bool:
    """A till receipt or an order, not a bill or a letter that mentions a price."""
    return bool(TOTAL.search(text) and TILL.search(text) and _rows(text)) and not re.search(r"(?i)\b(?:amount due by|due date|payment due|please pay|statement balance|minimum payment)\b", text) and len(text) < 12_000


def read(m, text: str) -> dict | None:
    """{shop, date, total, items}, every figure of it on the receipt."""
    today = m.clock().date(); x = TOTAL.search(text); items = _rows(text); figures = ai.numbers(text); shop = next((l.strip(" *-=") for l in text.splitlines() if len(re.sub(r"[^A-Za-z]", "", l)) > 2), "Receipt")[:50]
    dates = [d for g in reader.DATES.finditer(text) if (d := reader.date_of(g, today, m.us)) and today - dt.timedelta(days=800) < d <= today + dt.timedelta(days=1)]; total = float(x[1].replace(",", "") if re.search(r",\d{3}", x[1]) or "." in x[1] else x[1].replace(",", ".")) if x else 0
    if m.brain.on:
        try:
            got = m.brain.receipt(text); real = lambda v: isinstance(v, (int, float)) and f"{abs(v):.2f}".rstrip("0").rstrip(".") in figures
            if real(got.get("total")): total = round(float(got["total"]), 2)
            shop = ai._clean(got.get("shop"), 50) or shop; day = ai._date(got.get("date")); dates = [day] if day and (not dates or day in dates) and day <= today + dt.timedelta(days=1) else dates
            if good := [{"name": n, "price": round(float(i["price"]), 2), "n": max(1, min(99, i.get("n") if isinstance(i.get("n"), int) else 1))} for i in got.get("items") or [] if isinstance(i, dict) and (n := ai._clean(i.get("name"), 60)) and real(i.get("price"))]: items = good
        except Away: pass
    if total <= 0: return None
    return {"shop": shop.title() if shop.isupper() else shop, "date": str(dates[0] if dates else today), "guess": not dates, "total": round(total, 2), "currency": say.symbol_in(text, text) or money.symbol(m), "items": items[:80], "cash": bool(re.search(r"(?i)\bcash\b(?!ier)", text)) and not re.search(r"(?i)\b(?:visa|master ?card|debit|amex|credit)\b", text)}


def all_(m) -> list[dict]: return sorted((m.journal.get(n) for n in m.journal.names("receipt/")), key=lambda r: r["date"], reverse=True)


def pair(m, bank: list[dict]) -> dict[str, dict]:
    """{receipt id: the bank payment it is}. The same amount, a few days either side, and each payment used once."""
    out, used = {}, set()
    words = lambda s: {w for w in re.findall(r"[a-z]{3,}", s.lower())} - {"the", "store", "shop", "inc", "llc", "com", "market"}
    for r in sorted(all_(m), key=lambda r: r["date"]):
        day = dt.date.fromisoformat(r["date"]); fits = []
        for n, p in enumerate(bank):
            gap = (dt.date.fromisoformat(p["date"]) - day).days
            if n in used or abs(p["amount"] - r["total"]) > .005 or not -1 <= gap <= 6: continue
            fits.append((not words(r["shop"]) & words(p["title"] + " " + p.get("shop", "")), abs(gap), n))
        if fits and not r.get("cash") and (not min(fits)[0] or len(fits) == 1): n = min(fits)[2]; used.add(n); out[r["id"]] = bank[n]
    return out


def keep(m, text: str) -> dict | None:
    """Reads one, files it, and ticks off what was on the shopping list. Returns what to say."""
    r = read(m, text)
    if not r: return None
    got = _file(m, r)
    return {**got, "said": got["said"] + ("" if got["said"].startswith("I already") else ties.tick_off(m, r))}


def _file(m, r: dict) -> dict:
    r["id"] = "rc-" + hashlib.sha256(f"{r['shop'].lower()}|{r['date']}|{r['total']}|{len(r['items'])}".encode()).hexdigest()[:12]; f = f"{r['currency']}{r['total']:,.2f}"; day = say.day(r["date"], m.us)
    if m.journal.get(f"receipt/{r['id']}"): return {"id": r["id"], "said": f"I already have that {r['shop']} receipt."}
    m.journal.set(f"receipt/{r['id']}", r); bank = pair(m, money.banked(m)).get(r["id"]); things = f"{len(r['items'])} thing{'s' * (len(r['items']) != 1)}, {f}" if r["items"] else f
    if bank: return {"id": r["id"], "said": f"Kept your {r['shop']} receipt: {things}. It’s the {day} payment on your bank statement, so it’s counted once."}
    # Something you already told me about, or a new one.
    had = next((s for s in m.apps["desk"].list("spend") if abs(s["amount"] - r["total"]) < .005 and abs((dt.date.fromisoformat(s["date"]) - dt.date.fromisoformat(r["date"])).days) <= 1 and s["ref"] not in {x.get("spend") for x in all_(m)}), None)
    if had: m.journal.set(f"receipt/{r['id']}", {**r, "spend": had["ref"]}); return {"id": r["id"], "said": f"Kept your {r['shop']} receipt: {things}. You’d already told me about it, so it’s counted once."}
    d = m.do("create", "desk:spend", {"title": r["shop"], "amount": r["total"], "currency": r["currency"], "date": r["date"], "group": money.group_of(r["shop"] + " " + " ".join(i["name"] for i in r["items"][:12]))}); ref = d.get("ref") or (m.journal.links().get(d.get("link", "")) or {}).get("ref", "")
    m.journal.set(f"receipt/{r['id']}", {**r, "spend": ref}); return {"id": r["id"], "said": f"Kept your {r['shop']} receipt: {things}, on {day}." + (" I couldn’t see a date, so I used today." if r["guess"] else "") + " If it turns up on a bank statement later, I’ll match them.", "link": d.get("link", "")}


def forget(m, _id: str) -> None:
    r = m.journal.get(f"receipt/{_id}")
    if r and r.get("spend") and m.apps["desk"].read(r["spend"]) and _id not in pair(m, money.banked(m)): m.do("remove", r["spend"], {})
    m.journal.drop(f"receipt/{_id}")


def state(m) -> list[dict]:
    got = pair(m, money.banked(m)); return [{"id": r["id"], "shop": r["shop"], "date": r["date"], "total": r["total"], "currency": r["currency"], "items": r["items"], "bank": got[r["id"]]["title"] if r["id"] in got else ""} for r in all_(m)[:60]]


BUY = re.compile(r"(?i)^(?:what (?:did|have) (?:i|we) (?:buy|bought|get|got)(?: (?:at|from|in) (?P<shop>.+?))?(?: (?P<when>last time|last week|this week|this month|last month|recently|yesterday|today))?|(?:how much (?:was|were|is|are|did (?:i|we) (?:pay|spend) (?:for|on))|when did (?:i|we) last (?:buy|get)) (?:the |my |our |some )?(?P<item>.+?)(?: (?:last time|this month|last month))?)\??$")


def answer(m, q: str) -> dict | None:
    """"What did I buy at Target?" and "how much was the coffee?\""""
    x = BUY.match(q.strip()); rows = all_(m)
    if not x or not rows: return None
    say_ = lambda t: {"question": q, "answers": [{"said": t, "kind": "money", "title": "Receipts", "ref": ""}], "related": [], "how": "yours", "papers": 1}
    price = lambda r, v: f"{r['currency']}{v:,.2f}"
    if x["item"]:
        w = [t.rstrip("s") for t in re.findall(r"[a-z]{3,}", x["item"].lower())]
        hits = [(r, i) for r in rows for i in r["items"] if w and all(t in i["name"].lower() for t in w)]
        if not hits: return None
        r, i = hits[0]; total = sum(i["price"] for _, i in hits)
        return say_(f"{i['name']}: {price(r, i['price'])} at {r['shop']} on {say.day(r['date'], m.us)}." + (f" You’ve bought it {len(hits)} times, {price(r, total)} in all." if len(hits) > 1 else ""))
    if x["shop"]: rows = [r for r in rows if re.sub(r"[^a-z]", "", x["shop"].lower()) in re.sub(r"[^a-z]", "", r["shop"].lower())]
    today = m.clock().date(); w = (x["when"] or "").lower(); since = {"today": 0, "yesterday": 1, "this week": 7, "last week": 14, "recently": 14, "this month": today.day - 1, "last month": 62}.get(w)
    if since is not None: rows = [r for r in rows if r["date"] >= str(today - dt.timedelta(days=since))]
    if not rows: return None
    return say_(" ".join(f"{r['shop']}, {say.day(r['date'], m.us)}: {', '.join(i['name'] + ' ' + price(r, i['price']) for i in r['items'][:12]) or 'no items listed'}. {price(r, r['total'])} in all." for r in rows[:1 if not w or w == "last time" else 3]))
