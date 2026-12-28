"""What gets kept out: scams and adverts that arrive by email.

A scam adds nothing to your calendar or bills, isn't kept with your letters, and never answers a question.
It goes on one short list with what gave it away, so a mistake is easy to spot and put right.
"""
from __future__ import annotations

import re
import secrets
import time

from . import reader
from .mind import similar

MOST = 40
# Names that scammers borrow. Only ones that aren't also a person's name.
BRANDS = re.compile(r"(?i)\b(usps|fedex|dhl|paypal|amazon|netflix|apple (?:id|support|pay|security)|microsoft|irs|internal revenue|wells fargo|bank of america|chase (?:bank|online|alerts?|security|support)|capital one|citibank|american express|venmo|zelle|cash app|coinbase|geek squad|social security|royal mail|hmrc|evri|barclays|lloyds|monzo)\b")
HOME = {"internal": "irs", "apple": "apple", "wells": "wellsfargo", "bank": "bankofamerica", "chase": "chase", "capital": "capitalone", "american": "americanexpress|aexp", "cash": "cash.app|square", "geek": "geeksquad|bestbuy", "social": "ssa.gov", "royal": "royalmail", "usps": "usps", "citibank": "citi"}
PUSH = re.compile(r"(?i)https?://|\b(?:click|call|reply|verify|confirm|log ?in|sign in|update)\b")


def imposter(sender: str, text: str) -> str:
    """A name everyone knows, on an address that isn't theirs."""
    x = re.match(r"\s*\"?([^<\"]*)\"?\s*<[^@<>]+@([^<>]+)>", sender or "")
    if not x or not (b := BRANDS.search(x[1])) or not PUSH.search(text): return ""
    host = x[2].lower().strip(); want = HOME.get(b[1].split()[0].lower(), b[1].split()[0].lower())
    # The real part of an address is its end: paypal.com.verify-now.top belongs to verify-now.top.
    base = ".".join(host.split(".")[-(3 if re.search(r"\.(?:co|gov|org|ac)\.\w\w$", host) else 2):])
    if re.fullmatch(rf"(?:[\w-]+\.)*(?:{want})(?:[a-z]{{0,12}})?(?:\.[a-z.]+)?", base) or base.endswith(".gov") and "gov" in want: return ""
    return f"It says it’s from {b[1]}, but it was sent from {base}."


def tell(sender: str, text: str) -> str:
    """What gives it away without any AI."""
    if x := imposter(sender, text): return x
    if re.search(r"(?i)gift ?cards?\b", text) and re.search(r"(?i)\b(?:scratch|codes?|photos? of|pictures? of|numbers? on)\b", text) and re.search(r"(?i)\b(?:urgent|asap|quick|favou?r|discreet|surprise|right away|can'?t talk|in a meeting)\b", text): return "It asks you to buy gift cards and send the codes, which only scammers do."
    return reader.fishy(text)


def rows(m) -> list[dict]: return m.journal.get("aside") or []


def aside(m, kind: str, sender: str, subject: str, text: str, why: str) -> dict:
    had = rows(m); like = ""
    if kind == "scam" and (past := [r for r in had if r["kind"] == "scam"]):
        near = similar(text[:1500], [r["text"] for r in past]); n = max(range(len(past)), key=lambda i: near[i])
        if near[n] > .45: like = past[n]["subject"]
    row = {"id": "as-" + secrets.token_hex(5), "at": time.time(), "from": " ".join(sender.split())[:120], "subject": subject[:140] or "No subject", "kind": kind, "why": why[:300], "like": like[:100], "text": text[:60_000 if kind == "file" else 12_000]}
    m.journal.set("aside", [*had, row][-MOST:]); return row


def state(m) -> list[dict]:
    return [{k: v for k, v in r.items() if k != "text"} for r in reversed(rows(m))]


def settle(m, _id: str, do: str) -> dict | None:
    """'real' reads it after all. 'seen' keeps it on the list but stops mentioning it. 'drop' deletes it."""
    had = rows(m)
    if do == "seen": m.journal.set("aside", [{**r, "seen": True} for r in had]); return None
    row = next((r for r in had if r["id"] == _id), None)
    if do == "clear": m.journal.set("aside", []); return None
    if not row: return None
    m.journal.set("aside", [r for r in had if r["id"] != _id])
    return m.give(row["subject"], row["text"], first=False, mail=row["from"], real=True) if do == "real" else None
