"""Marley's own email address: what comes in, and one morning email out.

Forward him a letter, or have your mail do it for you, and it's sorted like anything you'd paste.
The Sprite sleeps when nobody's using it, so the morning emails are written ahead and left with
AgentMail, which sends them at the right time. They're rewritten whenever something changes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import re
import secrets
import time
import urllib.request
from urllib.parse import quote, urlsplit

from . import ahead, reader, say
from .apps.gateway import Unreachable
from .world import Refused

AHEAD, EVERY = 10, 60
FORWARD = re.compile(r"(?im)^[ >]*(?:-{2,}\s*(?:forwarded message|original message)\s*-{2,}|begin forwarded message:)\s*$")
HEAD = re.compile(r"(?im)^[ >*]*(from|subject|date|sent|to|cc|reply-to)\s*:\*?\s*(.*)$")


def get(m) -> dict: return m.journal.get("post") or {}
def put(m, **k) -> dict: d = {**get(m), **k}; m.journal.set("post", d); return d


def state(m) -> dict:
    p = get(m)
    return {"there": bool(m.mail), "url": m.setup.get("agentmail", ""), "inbox": p.get("inbox", ""), "to": p.get("to", ""), "brief": bool(p.get("brief")), "at": p.get("at", "07:30"),
            "asked": (p.get("code") or {}).get("to", ""), "gmail": p.get("gmail", ""), "trouble": p.get("trouble", ""), "last": p.get("last", 0), "count": p.get("count", 0)}


def _call(m, method: str, path: str, body=None):
    if not m.mail: raise Refused("Connect AgentMail first, so I can have an email address.")
    try: return m.mail(method, path, body, timeout=20)
    except Unreachable as e:
        if e.status == 403 and (x := re.search(r"'(\w+)' permission", str(e))): raise Refused(f"The AgentMail key isn’t allowed to do that ({x[1]}). Make a key with full access in AgentMail, then swap it in on Fly.io.")
        if e.status in (401, 403) and "limit" not in str(e).lower(): raise Refused("AgentMail turned down the key. Check the connection on Fly.io.")
        raise


def _at(m, tail: str) -> str: return f"/v0/inboxes/{quote(get(m)['inbox'], safe='')}{tail}"


def open_box(m) -> dict:
    if not get(m).get("inbox"):
        who = re.sub(r"[^a-z]+", "", m.journal.get("name", "").lower())[:14]
        mark = m.journal.get("post_mark") or secrets.token_hex(3)
        m.journal.set("post_mark", mark)  # the same try twice makes one address, not two
        try: got = _call(m, "POST", "/v0/inboxes", {"username": f"marley-{who + '-' if who else ''}{mark}", "display_name": "Marley", "client_id": f"marley-{mark}"})
        except Unreachable as e: raise Refused("AgentMail has no room for another address on its current plan." if re.search("limit|exceed|quota", str(e), re.I) else "AgentMail didn’t answer. Try again in a minute.")
        put(m, inbox=got.get("email") or got["inbox_id"], seen=[], count=0)
    return state(m)


# -- your address, so the morning email only ever goes to you --------------------------------
def ask_email(m, to: str) -> dict:
    to = to.strip().lower()
    if not re.fullmatch(r"[^\s@<>,;\"]+@[^\s@<>,;\"]+\.[a-z]{2,}", to) or len(to) > 200: raise Refused("That doesn’t look like an email address.")
    open_box(m); p = get(m)
    sent = [t for t in p.get("sent", []) if t > time.time() - 3600]
    if len(sent) >= 3: raise Refused("I’ve sent a few codes already. Try again in an hour.")
    code = f"{secrets.randbelow(10**6):06d}"
    try: _call(m, "POST", _at(m, "/messages/send"), {"to": [to], "subject": f"{code} is your Marley code", "text": f"Your code is {code}. Type it into Marley to get your morning email here.\n\nIf you didn't ask for this, you can ignore it."})
    except Unreachable: raise Refused("I couldn’t send the code. Try again in a minute.")
    put(m, code={"to": to, "hash": hashlib.sha256(code.encode()).hexdigest(), "at": time.time(), "tries": 0}, sent=sent + [time.time()])
    return state(m)


def confirm(m, code: str) -> dict:
    c = get(m).get("code")
    if not c or c["at"] < time.time() - 1200: raise Refused("That code has run out. Ask for a new one.")
    if c["tries"] >= 5: raise Refused("That’s too many tries. Ask for a new code.")
    if hashlib.sha256(re.sub(r"\D", "", code).encode()).hexdigest() != c["hash"]:
        put(m, code={**c, "tries": c["tries"] + 1}); raise Refused("That isn’t the code I sent. Have another look.")
    put(m, to=c["to"], code=None, brief=True); plan(m, True)
    return state(m)


def brief(m, on: bool, at: str = "") -> dict:
    if at and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at): raise Refused("That isn’t a real time.")
    if on and not get(m).get("to"): raise Refused("Tell me your email address first.")
    put(m, brief=on, **({"at": at} if at else {})); plan(m, True)
    return state(m)


# -- the morning email -------------------------------------------------------------------------
def write(m, day: dt.date) -> tuple[str, str] | None:
    """One day, in a few lines. Nothing to say means no email."""
    desk, now, us, parts = m.apps["desk"], m.clock().date(), m.us, []
    first = day <= now + dt.timedelta(days=1)
    when = lambda d: "today" if d == day else "tomorrow" if d == day + dt.timedelta(days=1) else say.day(d.isoformat(), us)
    def add(head, rows): rows and parts.append(head + "\n" + "\n".join(f"- {r}" for r in rows[:12]))
    ev = say.expand(desk.list("event"), day, day)
    add("Today", [(f"{say.clock(e['start'][11:])} " if not e.get("allday") and e["start"][:10] == day.isoformat() else "") + e["title"] + (f", {e['place']}" if e.get("place") else "") for e in ev])
    date = lambda x: dt.date.fromisoformat(x["due"])
    todo = [t for t in desk.list("task") if not t["done"] and t["due"] and (date(t) == day or first and date(t) < day)]
    add("To do", [t["title"] + (f" at {say.clock(t['time'])}" if t["time"] else "") + (" (overdue)" if date(t) < day and date(t) < now else "") for t in sorted(todo, key=lambda t: (t["due"], t["time"] or "~"))])
    bills = [b for b in desk.list("bill") if not b["paid"] and b["due"] and (day <= date(b) <= day + dt.timedelta(days=2) or first and date(b) < day)]
    add("To pay", [f"{b['title']}, {b['currency']}{b['amount']:,.2f}, " + ("overdue" if date(b) < day else f"due {when(date(b))}") for b in sorted(bills, key=lambda b: b["due"])])
    born = []
    for p in desk.list("person"):
        for n in (0, 1, 7):
            d = day + dt.timedelta(days=n)
            if p["birthday"] and p["birthday"][-5:] == d.strftime("%m-%d"): born.append(f"{p['name']}’s birthday is {when(d)}")
    add("Birthdays", born)
    if first and (n := sum(1 for p in m.proposals() if p["status"] in ("waiting", "partly", "question"))): parts.append(f"{'One thing is' if n == 1 else f'{n} things are'} waiting for you to check in Marley.")
    if not parts: return None
    if first and (sky := ahead.line(m, day)): parts.insert(0, "\n".join(sky))
    name = m.journal.get("name", "")
    head = next((e["title"] for e in ev), "") or next((t["title"] for t in todo), "")
    return (f"{day:%A}: {head}" if head else f"{day:%A}")[:120], f"Good morning{', ' + name if name else ''}.\n\n" + "\n\n".join(parts) + "\n\nReply to this email to add something, or forward me a letter.\nMarley"


def plan(m, now_: bool = False) -> None:
    """Keeps the next few mornings' emails written and waiting at AgentMail."""
    with m.posting: _plan(m, now_)  # one at a time, or a morning could get two


def _plan(m, now_: bool) -> None:
    p = get(m)
    if not m.mail or not p.get("inbox"): return
    now, had, keep = m.clock(), dict(p.get("drafts") or {}), {}
    mark = [m.journal.head(), hashlib.sha256(json.dumps([(m.journal.get("sky") or {}).get("days", [])[:2], (m.journal.get("sky") or {}).get("tips")]).encode()).hexdigest()[:8], now.date().isoformat(), p.get("at", "07:30"), p.get("to"), bool(p.get("brief"))]
    if not now_ and p.get("mark") == mark: return
    zone, h = m.zone() or dt.timezone.utc, p.get("at", "07:30")
    for n in range(AHEAD + 1):
        day = now.date() + dt.timedelta(days=n); at = dt.datetime.combine(day, dt.time.fromisoformat(h))
        if not p.get("brief") or not p.get("to") or at <= now + dt.timedelta(minutes=2): continue
        said, key = write(m, day), day.isoformat()
        if not said: continue
        send = at.replace(tzinfo=zone).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        body = {"to": [p["to"]], "subject": said[0], "text": said[1], "send_at": send}
        sig = hashlib.sha256(repr(sorted(body.items())).encode()).hexdigest()[:16]
        old = had.pop(key, None)
        if old and old["sig"] == sig: keep[key] = old; continue
        try:
            if old: _call(m, "PATCH", _at(m, f"/drafts/{quote(old['id'], safe='')}"), body); keep[key] = {"id": old["id"], "sig": sig}
            else: keep[key] = {"id": _call(m, "POST", _at(m, "/drafts"), body)["draft_id"], "sig": sig}
        except Unreachable as e:
            if old and e.status == 404: continue
            if old: keep[key] = old
            put(m, drafts={**had, **keep}, trouble="I couldn’t update your morning email. I’ll try again."); return
    for key, old in had.items():
        if key < now.date().isoformat() or (key == now.date().isoformat() and h <= f"{now:%H:%M}"): continue  # gone out already
        try: _call(m, "DELETE", _at(m, f"/drafts/{quote(old['id'], safe='')}"))
        except Unreachable as e:
            if e.status != 404: keep[key] = old
    put(m, drafts=keep, mark=mark, trouble="")


# -- what comes in -----------------------------------------------------------------------------
def plain(full: dict) -> str:
    """The words of an email. Not the 'new text only' version, which loses whatever was forwarded."""
    t = full.get("text") or ""
    if len(t.strip()) < 20 and full.get("html"):
        t = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", full["html"])
        t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h\d)>", "\n", t)))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", t.replace("\r", ""))).strip()


def unwrap(subject: str, text: str) -> tuple[str, str, str, bool]:
    """(subject, words, who first sent it, whether it was forwarded)"""
    subject = re.sub(r"^\s*((re|fwd?|fw|wg|tr)\s*:\s*)+", "", subject or "", flags=re.I).strip()
    f = FORWARD.search(text)
    if not f: return subject, text, "", False
    rest, who = text[f.end():].lstrip("\n"), ""
    lines = rest.split("\n"); n = 0
    while n < len(lines) and (HEAD.match(lines[n]) or not lines[n].strip()):
        if h := HEAD.match(lines[n]):
            if h[1].lower() == "from": who = h[2].strip()
            if h[1].lower() == "subject" and h[2].strip(): subject = h[2].strip()
        elif n and any(HEAD.match(x) for x in lines[:n]): n += 1; break
        n += 1
    return subject, re.sub(r"(?m)^> ?", "", "\n".join(lines[n:])).strip(), who, True


def _addr(s: str) -> str:
    x = re.search(r"<([^<>]+)>", s or ""); return (x[1] if x else s or "").strip().lower()


def _files(m, full: dict) -> list[tuple[str, str]]:
    """The words in what was attached, when AgentMail could read them."""
    out = []
    for a in (full.get("attachments") or [])[:4]:
        if not re.search(r"pdf|word|text|csv|calendar|officedocument", a.get("content_type") or "", re.I): continue
        try:
            got = _call(m, "GET", _at(m, f"/messages/{quote(full['message_id'], safe='')}/attachments/{quote(a['attachment_id'], safe='')}"))
            url = got.get("text_url") or (got.get("download_url") if re.match("text/", a.get("content_type") or "") else "")
            if not url or urlsplit(url).scheme != "https": continue
            with urllib.request.urlopen(url, timeout=15) as r: out.append((a.get("filename") or "Attachment", r.read(400_000).decode("utf-8", "replace")))
        except Exception: continue  # the email itself still counts
    return out


def take(m, full: dict) -> str:
    """One email, sorted. Says what became of it."""
    p, who, text = get(m), _addr(full.get("from", "")), plain(full)
    ok = full.get("authentication_results") or {}
    you = bool(p.get("to")) and who == p["to"] and "pass" in (str(ok.get("dmarc", "")).lower(), str(ok.get("dkim", "")).lower())
    if who.endswith("@google.com") and "forwarding" in who and (c := re.search(r"(?i)confirmation code[^\d]{0,20}(\d{6,12})", text) or re.search(r"\(#(\d{6,12})\)", full.get("subject", ""))):
        put(m, gmail=c[1]); return "code"
    subject, words, first, sent_on = unwrap(full.get("subject", ""), text)
    if you and not sent_on and not full.get("attachments"):
        said = (full.get("extracted_text") or words).strip()
        said = re.split(r"(?m)^\s*(?:--\s*$|sent from my |on .{5,80} wrote:)", said, flags=re.I)[0].strip()
        if said and len(said) < 400 and not (len(said) > 160 and reader.DATES.search(said) and "\n\n" in said):
            pr = m.propose(goal=" ".join(said.split()), origin="you")
            if pr.get("sure"): m.commit(pr["id"], [c["n"] for c in pr["changes"]], pr["seal"], by="marley")
            return "asked"
    sender = first or full.get("from", "")
    known = you or _addr(sender) in p.get("known", [])
    if not sent_on and not you and reader.is_junk(sender, subject, words): return "advert"
    found = 0
    for name, body in ([(subject or "An email", words)] if len(words) > 15 else []) + _files(m, full):
        try: pr = m.give(name, body, first=None if known else False, mail=_addr(sender))
        except Refused: continue
        found += len(pr["changes"])
    return "sorted" if found else "kept"


def check(m, wait: int = EVERY) -> int:
    if not m.posting.acquire(blocking=False): return 0  # already looking
    try: return _check(m, wait)
    finally: m.posting.release()


def _check(m, wait: int) -> int:
    p = get(m)
    if not m.mail or not p.get("inbox") or time.time() - p.get("last", 0) < wait: return 0
    put(m, last=time.time()); n = 0
    try: rows = _call(m, "GET", _at(m, "/messages?limit=30")).get("messages", [])
    except (Unreachable, Refused) as e: put(m, trouble="I couldn’t check your mail just now. I’ll keep trying."); return 0
    seen = list(p.get("seen") or [])
    for r in reversed(rows):
        if r["message_id"] in seen or "sent" in (r.get("labels") or []): continue
        seen.append(r["message_id"]); put(m, seen=seen[-400:])  # first, so one bad email can't be tried for ever
        try: took = take(m, _call(m, "GET", _at(m, f"/messages/{quote(r['message_id'], safe='')}")))
        except Exception as e: print(f"An email couldn't be read: {type(e).__name__} {str(e)[:120]}", flush=True); continue
        n += 1; put(m, count=get(m).get("count", 0) + (took != "code"))
        if n >= 10: break
    if get(m).get("trouble"): put(m, trouble="")
    return n


def tick(m) -> None:
    if not m.mail or not get(m).get("inbox") or m.stopped: return
    check(m); plan(m)


def close(m) -> None:
    """Stops the morning emails and gives the address back. Used when someone deletes everything."""
    if not m.mail or not get(m).get("inbox"): return
    for d in (get(m).get("drafts") or {}).values():
        try: _call(m, "DELETE", _at(m, f"/drafts/{quote(d['id'], safe='')}"))
        except (Unreachable, Refused): pass
    try: _call(m, "DELETE", _at(m, ""))
    except (Unreachable, Refused): pass
