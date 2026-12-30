from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import html
import json
import re
import secrets
import threading
import time
import urllib.request
from urllib.parse import quote, urlsplit

from . import ahead, alert, doorstep, meet, papers, reader, receipts, say, solve
from .apps.gateway import Unreachable
from .world import Refused

AHEAD, EVERY = 10, 60
FORWARD = re.compile(
    r"(?im)^[ >]*(?:-{2,}\s*(?:forwarded message|original message)\s*-{2,}|begin forwarded message:)\s*$"
)
HEAD = re.compile(r"(?im)^[ >*]*(from|subject|date|sent|to|cc|reply-to)\s*:\*?\s*(.*)$")


def get(m) -> dict:
    return m.journal.get("post") or {}


def put(m, **k) -> dict:
    d = {**get(m), **k}
    m.journal.set("post", d)
    return d


class Spare:
    def __init__(self, root):
        self.file, self.lock = root / "inbox", threading.Lock()

    def _read(self) -> tuple[str, str]:
        try:
            a, _, who = self.file.read_text().strip().partition(" ")
        except OSError:
            return "", ""
        return a, who

    def address(self) -> str:
        return self._read()[0]

    def take(self, who: str) -> str:
        with self.lock:
            a, had = self._read()
            if not a:
                raise Refused(
                    "The AgentMail key can’t make new addresses. Make a key with full access in AgentMail, then swap it in on Fly.io."
                )
            if had and had != who:
                raise Refused(
                    "Someone else here already has the email address. A key with full access would let everyone have their own."
                )
            self.file.write_text(f"{a} {who}")
            return a

    def give_back(self, who: str) -> None:
        with self.lock:
            a, had = self._read()
            if had == who:
                self.file.write_text(a)


def state(m) -> dict:
    p = get(m)
    return {
        "there": bool(m.mail),
        "url": m.setup.get("agentmail", ""),
        "inbox": p.get("inbox", ""),
        "to": p.get("to", ""),
        "brief": bool(p.get("brief")),
        "at": p.get("at", "07:30"),
        "asked": (p.get("code") or {}).get("to", ""),
        "gmail": p.get("gmail", ""),
        "trouble": p.get("trouble", ""),
        "last": p.get("last", 0),
        "count": p.get("count", 0),
    }


def _call(m, method: str, path: str, body=None):
    if not m.mail:
        raise Refused("Connect AgentMail first, so I can have an email address.")
    try:
        return m.mail(method, path, body, timeout=20)
    except Unreachable as e:
        if e.status == 403 and (x := re.search(r"'(\w+)' permission", str(e))):
            raise Refused(
                f"The AgentMail key isn’t allowed to do that ({x[1]}). Make a key with full access in AgentMail, then swap it in on Fly.io."
            ) from e
        if e.status in (401, 403) and "limit" not in str(e).lower():
            raise Refused("AgentMail turned down the key. Check the connection on Fly.io.") from e
        raise


def _at(m, tail: str) -> str:
    return f"/v0/inboxes/{quote(get(m)['inbox'], safe='')}{tail}"


def open_box(m) -> dict:
    if not get(m).get("inbox"):
        who = re.sub(r"[^a-z]+", "", m.journal.get("name", "").lower())[:14]
        mark = m.journal.get("post_mark") or secrets.token_hex(3)
        m.journal.set("post_mark", mark)
        try:
            got = _call(
                m,
                "POST",
                "/v0/inboxes",
                {
                    "username": f"marley-{who + '-' if who else ''}{mark}",
                    "display_name": "Marley",
                    "client_id": f"marley-{mark}",
                },
            )
        except Refused:
            if not m.spare:
                raise
            got = {"inbox_id": m.spare.take(m.root.name)}
            put(m, shared=True)
            _call(m, "GET", f"/v0/inboxes/{quote(got['inbox_id'], safe='')}/messages?limit=1")
        except Unreachable as e:
            raise Refused(
                "AgentMail has no room for another address on its current plan."
                if re.search("limit|exceed|quota", str(e), re.I)
                else "AgentMail didn’t answer. Try again in a minute."
            ) from e
        put(m, inbox=got.get("email") or got["inbox_id"], seen=[], count=0)
    return state(m)


def ask_email(m, to: str) -> dict:
    to = to.strip().lower()
    if not re.fullmatch(r"[^\s@<>,;\"]+@[^\s@<>,;\"]+\.[a-z]{2,}", to) or len(to) > 200:
        raise Refused("That doesn’t look like an email address.")
    open_box(m)
    p = get(m)
    sent = [t for t in p.get("sent", []) if t > time.time() - 3600]
    if len(sent) >= 3:
        raise Refused("I’ve sent a few codes already. Try again in an hour.")
    code = f"{secrets.randbelow(10**6):06d}"
    try:
        _call(
            m,
            "POST",
            _at(m, "/messages/send"),
            {
                "to": [to],
                "subject": f"{code} is your Marley code",
                "text": f"Your code is {code}. Type it into Marley to get your morning email here.\n\nIf you didn't ask for this, you can ignore it.",
            },
        )
    except Unreachable:
        raise Refused("I couldn’t send the code. Try again in a minute.") from None
    put(
        m,
        code={
            "to": to,
            "hash": hashlib.sha256(code.encode()).hexdigest(),
            "at": time.time(),
            "tries": 0,
        },
        sent=sent + [time.time()],
    )
    return state(m)


def confirm(m, code: str) -> dict:
    c = get(m).get("code")
    if not c or c["at"] < time.time() - 1200:
        raise Refused("That code has run out. Ask for a new one.")
    if c["tries"] >= 5:
        raise Refused("That’s too many tries. Ask for a new code.")
    if hashlib.sha256(re.sub(r"\D", "", code).encode()).hexdigest() != c["hash"]:
        put(m, code={**c, "tries": c["tries"] + 1})
        raise Refused("That isn’t the code I sent. Have another look.")
    put(m, to=c["to"], code=None, brief=True)
    plan(m, True)
    return state(m)


def brief(m, on: bool, at: str = "") -> dict:
    if at and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
        raise Refused("That isn’t a real time.")
    if on and not get(m).get("to"):
        raise Refused("Tell me your email address first.")
    put(m, brief=on, **({"at": at} if at else {}))
    plan(m, True)
    return state(m)


def _sure(full: dict) -> bool:
    v = (full.get("authentication_results") or {}).get("dmarc")
    return str(v.get("result") or v.get("status") if isinstance(v, dict) else v).lower() == "pass"


def write(m, day: dt.date) -> tuple[str, str] | None:
    """Write the morning email for one day."""
    desk, now, us, parts = m.apps["desk"], m.clock().date(), m.us, []
    first = day <= now + dt.timedelta(days=1)

    def when(d):
        return (
            "today"
            if d == day
            else "tomorrow"
            if d == day + dt.timedelta(days=1)
            else say.day(d.isoformat(), us)
        )

    def add(head, rows):
        rows and parts.append(head + "\n" + "\n".join(f"- {r}" for r in rows[:12]))

    ev = say.expand(desk.list("event"), day, day)
    add(
        "Today",
        [
            (
                f"{say.clock(e['start'][11:])} "
                if not e.get("allday") and e["start"][:10] == day.isoformat()
                else ""
            )
            + e["title"]
            + (f", {e['place']}" if e.get("place") else "")
            for e in ev
        ],
    )

    def date(x):
        return dt.date.fromisoformat(x["due"])

    todo = [
        t
        for t in desk.list("task")
        if not t["done"] and t["due"] and (date(t) == day or first and date(t) < day)
    ]
    add(
        "To do",
        [
            t["title"]
            + (f" at {say.clock(t['time'])}" if t["time"] else "")
            + (" (overdue)" if date(t) < day and date(t) < now else "")
            for t in sorted(todo, key=lambda t: (t["due"], t["time"] or "~"))
        ],
    )
    bills = [
        b
        for b in desk.list("bill")
        if not b["paid"]
        and b["due"]
        and (day <= date(b) <= day + dt.timedelta(days=2) or first and date(b) < day)
    ]
    add(
        "To pay",
        [
            f"{b['title']}, {b['currency']}{b['amount']:,.2f}, "
            + ("overdue" if date(b) < day else f"due {when(date(b))}")
            for b in sorted(bills, key=lambda b: b["due"])
        ],
    )
    born = []
    for p in desk.list("person"):
        for n in (0, 1, 7):
            d = day + dt.timedelta(days=n)
            if p["birthday"] and p["birthday"][-5:] == d.strftime("%m-%d"):
                born.append(f"{p['name']}’s birthday is {when(d)}")
    add("Birthdays", born)
    if first and (
        n := sum(1 for p in m.proposals() if p["status"] in ("waiting", "partly", "question"))
    ):
        parts.append(
            f"{'One thing is' if n == 1 else f'{n} things are'} waiting for you to check in Marley."
        )
    if not parts:
        return None
    if first and (sky := ahead.line(m, day)):
        parts.insert(0, "\n".join(sky))
    name = m.journal.get("name", "")
    head = next((e["title"] for e in ev), "") or next((t["title"] for t in todo), "")
    return (f"{day:%A}: {head}" if head else f"{day:%A}")[
        :120
    ], f"Good morning{', ' + name if name else ''}.\n\n" + "\n\n".join(
        parts
    ) + "\n\nReply to this email to add something, or forward me a letter.\nMarley"


def plan(m, now_: bool = False) -> None:
    with m.posting:
        _plan(m, now_)


def _plan(m, now_: bool) -> None:
    """Schedule the next few morning emails."""
    p = get(m)
    if not m.mail or not p.get("inbox"):
        return
    now, had, keep = m.clock(), dict(p.get("drafts") or {}), {}
    mark = [
        m.journal.head(),
        m.wakes,
        hashlib.sha256(
            json.dumps(
                [
                    (m.journal.get("sky") or {}).get("days", [])[:2],
                    (m.journal.get("sky") or {}).get("tips"),
                ]
            ).encode()
        ).hexdigest()[:8],
        now.date().isoformat(),
        p.get("at", "07:30"),
        p.get("to"),
        bool(p.get("brief")),
    ]
    if not now_ and (p.get("mark") == mark or time.time() < p.get("wait", 0)):
        return
    zone, h = m.zone() or dt.timezone.utc, p.get("at", "07:30")
    for n in range(AHEAD + 1):
        day = now.date() + dt.timedelta(days=n)
        at = dt.datetime.combine(day, dt.time.fromisoformat(h))
        if m.wakes or not p.get("brief") or not p.get("to") or at <= now + dt.timedelta(minutes=2):
            continue
        said, key = write(m, day), day.isoformat()
        if not said:
            continue
        send = at.replace(tzinfo=zone).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        body = {"to": [p["to"]], "subject": said[0], "text": said[1], "send_at": send}
        sig = hashlib.sha256(repr(sorted(body.items())).encode()).hexdigest()[:16]
        old = had.pop(key, None)
        if old and old["sig"] == sig:
            keep[key] = old
            continue
        try:
            if old:
                try:
                    _call(m, "PATCH", _at(m, f"/drafts/{quote(old['id'], safe='')}"), body)
                except Unreachable as e:
                    if e.status != 404:
                        raise
                    old = None
            if not old:
                nonce = (get(m).get("trying") or {}).get(key) or secrets.token_hex(6)
                put(m, trying={**(get(m).get("trying") or {}), key: nonce})
                old = {
                    "id": _call(
                        m, "POST", _at(m, "/drafts"), {**body, "client_id": f"morning-{nonce}"}
                    )["draft_id"]
                }
                put(m, trying={k: v for k, v in get(m)["trying"].items() if k != key})
            keep[key] = {"id": old["id"], "sig": sig}
        except (Unreachable, Refused) as e:
            if old:
                keep[key] = old
            put(
                m,
                drafts={**had, **keep},
                wait=time.time() + 300,
                trouble="Your morning email needs an AgentMail key that can schedule drafts. Everything else works."
                if "draft_create" in str(e)
                else "I couldn’t update your morning email. I’ll try again.",
            )
            return
    for key, old in had.items():
        if key < now.date().isoformat() or (key == now.date().isoformat() and h <= f"{now:%H:%M}"):
            continue
        try:
            _call(m, "DELETE", _at(m, f"/drafts/{quote(old['id'], safe='')}"))
        except (Unreachable, Refused) as e:
            if getattr(e, "status", 0) != 404:
                keep[key] = old
    put(m, drafts=keep, mark=mark, wait=0, trouble="")


def plain(full: dict) -> str:
    t = re.sub(r"\n--\s*\nSent via AgentMail\s*$", "", full.get("text") or "")
    if len(t.strip()) < 20 and full.get("html"):
        t = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", full["html"])
        t = html.unescape(
            re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</(?:p|div|tr|li|h\d)>", "\n", t))
        )
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", t.replace("\r", ""))).strip()


def unwrap(subject: str, text: str) -> tuple[str, str, str, bool]:
    subject = re.sub(r"^\s*((re|fwd?|fw|wg|tr)\s*:\s*)+", "", subject or "", flags=re.I).strip()
    f = FORWARD.search(text)
    if not f:
        return subject, text, "", False
    rest, who = text[f.end() :].lstrip("\n"), ""
    lines = rest.split("\n")
    n = 0
    while n < len(lines) and (HEAD.match(lines[n]) or not lines[n].strip()):
        if h := HEAD.match(lines[n]):
            if h[1].lower() == "from":
                who = h[2].strip()
            if h[1].lower() == "subject" and h[2].strip():
                subject = h[2].strip()
        elif n and any(HEAD.match(x) for x in lines[:n]):
            n += 1
            break
        n += 1
    return subject, re.sub(r"(?m)^> ?", "", "\n".join(lines[n:])).strip(), who, True


def _addr(s: str) -> str:
    x = re.search(r"<([^<>]+)>", s or "")
    return (x[1] if x else s or "").strip().lower()


def _files(m, full: dict) -> list[tuple[str, str]]:
    out = []
    for a in (full.get("attachments") or [])[:4]:
        if not re.search(
            r"pdf|word|text|csv|calendar|officedocument", a.get("content_type") or "", re.I
        ):
            continue
        try:
            got = _call(
                m,
                "GET",
                _at(
                    m,
                    f"/messages/{quote(full['message_id'], safe='')}/attachments/{quote(a['attachment_id'], safe='')}",
                ),
            )
            url = got.get("text_url") or (
                got.get("download_url") if re.match("text/", a.get("content_type") or "") else ""
            )
            if not url or urlsplit(url).scheme != "https":
                continue
            with urllib.request.urlopen(url, timeout=15) as r:
                out.append(
                    (a.get("filename") or "Attachment", r.read(400_000).decode("utf-8", "replace"))
                )
        except Exception:
            continue
    return out


def take(m, full: dict) -> str:
    """Sort one incoming email."""
    p, who, text = get(m), _addr(full.get("from", "")), plain(full)
    real = _sure(full)
    you = real and bool(p.get("to")) and who == p["to"]
    if (
        real
        and who.endswith("@google.com")
        and "forwarding" in who
        and (
            c := re.search(r"(?i)confirmation code[^\d]{0,20}(\d{6,12})", text)
            or re.search(r"\(#(\d{6,12})\)", full.get("subject", ""))
        )
    ):
        put(m, gmail=c[1])
        return "code"
    subject, words, first, sent_on = unwrap(full.get("subject", ""), text)
    if you and not sent_on and not full.get("attachments"):
        said = (full.get("extracted_text") or words).strip()
        said = re.split(r"(?m)^\s*(?:--\s*$|sent from my |on .{5,80} wrote:)", said, flags=re.I)[
            0
        ].strip()
        if (
            said
            and len(said) < 400
            and not (len(said) > 160 and reader.DATES.search(said) and "\n\n" in said)
        ):
            if re.match(r"auto(?:matic)?\b|out of office", full.get("subject") or "", re.I):
                return "away"
            return _asked(m, " ".join(said.split()), subject)
    sender = first if first and you else full.get("from", "")
    known = you or real and who in p.get("known", [])
    if (
        not sent_on
        and not you
        and reader.is_junk(sender, subject, words)
        and not doorstep.tell(sender, words)
    ):
        doorstep.aside(m, "advert", sender, subject, words, reader.selling(subject, words))
        return "advert"
    files = _files(m, full)
    apart = [f for f in files if re.search(r"\.(csv|tsv|ofx|qfx|qbo|ics)$", f[0], re.I)]
    whole = "\n\n".join(
        x for x in [words, *(t for n, t in files if (n, t) not in apart)] if len(x) > 15
    )
    found, got, kept_out = 0, [], False
    for name, body in ([(subject or "An email", whole)] if whole else []) + apart:
        if not known and (
            re.search(r"\.(?:csv|tsv|ofx|qfx|qbo)$", name, re.I) or receipts.looks(body)
        ):
            doorstep.aside(
                m,
                "file",
                sender,
                name,
                body,
                "It says what you’ve paid or bought, and it’s from someone new. I haven’t counted it.",
            )
            kept_out = True
            continue
        try:
            pr = m.give(
                name,
                body,
                first=None if known else False,
                mail=sender if "<" in sender else _addr(sender),
            )
        except Refused:
            continue
        if pr.get("scam"):
            m.dismiss(pr["id"]) if pr["status"] in ("waiting", "partly") else None
            doorstep.aside(
                m,
                "scam",
                sender,
                subject,
                body,
                (pr.get("letter") or {})
                .get("gist", "")
                .replace(" Don’t open the link, reply or pay.", ""),
            )
            if you:
                _reply(
                    m,
                    subject,
                    pr["letter"]["gist"]
                    if pr["letter"]["gist"].startswith("This looks")
                    else f"This looks like a scam. {pr['letter']['gist']}",
                )
            return "scam"
        found += len(pr["changes"])
        got.append(pr)
    if kept_out and not got:
        return "kept"
    if (
        not you
        and not any(g.get("settled") for g in got)
        and (whole or words)
        and (x := meet.consider(m, whole or words, sender, got, trusted=known))
    ):
        d = say.day(x["start"][:10], m.us)
        spots = f" at {x['place']}" if x["place"] else ""
        alert.ready(m) and alert.send(
            m,
            f"meet|{x['id']}",
            f"{' and '.join(x['who']) or 'Someone'} wants to meet up: I’ve got a plan",
            f"“{' '.join((whole or words).split())[:300]}”\n\n{'You’re free on' if x.get('wait') else 'I’ve held'} {d} at {say.clock(x['start'][11:])}{spots}{'. They’re new to me, so it isn’t in your calendar yet' if x.get('wait') else ' in your calendar'}.\n\n"
            + "\n".join(f"- {w}" for w in x["why"])
            + (
                "\n\nNot sure about:\n" + "\n".join(f"- {w}" for w in x["unsure"])
                if x["unsure"]
                else ""
            )
            + ("\n\nThe place was looked up on OpenStreetMap." if x["looked"] else "")
            + f"\n\nA reply you could send:\n{x['reply']}",
            x.get("ref", ""),
            wait=True,
        )
    elif not you and (whole or words):
        alert.mail(m, sender, subject, whole or words, got)
    return "sorted" if found else "kept"


def _asked(m, said: str, subject: str) -> str:
    if alert.reply(m, subject, said):
        return "asked"
    if re.search(r"\?\s*$", said) or re.match(
        r"(?i)(?:what|when|where|who|how|which|am i|do i|is there|did)\b", said
    ):
        got = solve.answer(m, said, [])
        back = (
            got.get("told")
            or (got["answers"][0]["said"] if got.get("answers") else "")
            or got.get("say")
            or "\n".join(
                f"{say.day(r['when'], m.us)}{' at ' + say.clock(r['time']) if r.get('time') else ''}: {r['title']}"
                for r in got.get("agenda") or []
            )
            or (f"Nothing {got['name']}." if "agenda" in got else "")
        )
        if back:
            _reply(m, subject, back)
            return "asked"
    pr, back = m.propose(goal=said, straight=True), ""
    if pr["status"] == "done" or pr["status"] == "empty" and pr.get("said"):
        back = pr["said"] or "Done."
    elif pr.get("sure"):
        m.commit(pr["id"], [c["n"] for c in pr["changes"]], pr["seal"], by="marley")
    elif pr["status"] == "ask" or pr["status"] == "unsure" and "?" in said:
        got = papers.ask(m, said)
        back = (
            got.get("told")
            or (got["answers"][0]["said"] if got.get("answers") else "")
            or "\n".join(
                f"{say.day(r['when'], m.us)}: {r['title']}" for r in got.get("agenda") or []
            )
        )
        back = back or "I don’t have anything about that yet." + (
            " It might be in: "
            + "; ".join(x["what"] for x in w)
            + ". Forward me any of those, and ask again."
            if (w := solve.needs(m, said))
            else " Forward me the letter it would be in, and ask again."
        )
    elif pr["status"] == "draft":
        back = f"Here’s a draft for you to send.\n\nSubject: {pr['draft']['subject']}\n\n{pr['draft']['body']}"
    elif pr["status"] == "unsure":
        m.do("create", "desk:task", {"title": said[:200]})
    if back:
        _reply(m, subject, back)
    return "asked"


def _reply(m, subject: str, text: str) -> None:
    today = m.clock().date().isoformat()
    n = (get(m).get("replies") or {}).get(today, 0)
    if n >= 20:
        return
    put(m, replies={today: n + 1})
    try:
        _call(
            m,
            "POST",
            _at(m, "/messages/send"),
            {
                "to": [get(m)["to"]],
                "subject": f"Re: {subject or 'your question'}",
                "text": f"{text}\n\nMarley",
            },
        )
    except (Unreachable, Refused):
        put(m, trouble="I couldn’t send you a reply just now.")


def check(m, wait: int = EVERY) -> int:
    if not m.posting.acquire(blocking=False):
        return 0
    try:
        return _check(m, wait)
    finally:
        m.posting.release()


def _check(m, wait: int) -> int:
    p = get(m)
    if not m.mail or not p.get("inbox") or time.time() - p.get("last", 0) < wait:
        return 0
    put(m, last=time.time())
    n, rows, page, seen = 0, [], "", list(p.get("seen") or [])
    try:
        for _ in range(5):
            got = _call(
                m,
                "GET",
                _at(
                    m,
                    "/messages?limit=50" + (f"&page_token={quote(page, safe='')}" if page else ""),
                ),
            )
            some = got.get("messages") or []
            rows += some
            page = got.get("next_page_token") or ""
            if not page or any(r["message_id"] in seen for r in some):
                break
    except (Unreachable, Refused):
        put(m, trouble="I couldn’t check your mail just now. I’ll keep trying.")
        return 0
    tries = dict(p.get("tries") or {})
    for r in reversed(rows):
        k = r["message_id"]
        if k in seen or "sent" in (r.get("labels") or []):
            continue
        try:
            full = _call(m, "GET", _at(m, f"/messages/{quote(k, safe='')}"))
        except (Unreachable, Refused):
            tries[k] = tries.get(k, 0) + 1
            put(m, tries=tries)
            if tries[k] < 5:
                break
            full = None
        seen.append(k)
        put(m, seen=seen[-1000:], tries={x: v for x, v in tries.items() if x != k})
        if not full:
            continue
        try:
            took = take(m, full)
        except Exception as e:
            print(f"An email couldn't be read: {type(e).__name__} {str(e)[:120]}", flush=True)
            continue
        n += 1
        put(m, count=get(m).get("count", 0) + (took != "code"))
        if n >= 10:
            put(m, last=0)
            break
    if get(m).get("trouble") and not tries:
        put(m, trouble="")
    return n


def tick(m) -> None:
    if not m.mail or not get(m).get("inbox") or m.stopped:
        return
    from . import outbox

    outbox.tick(m)
    check(m)
    plan(m)
    alert.tick(m)


def close(m) -> None:
    with m.posting:
        p = get(m)
        if not m.mail or not p.get("inbox"):
            return
        for path in [
            f"/drafts/{quote(d['id'], safe='')}" for d in (p.get("drafts") or {}).values()
        ] + ([] if p.get("shared") else [""]):
            with contextlib.suppress(Unreachable, Refused):
                _call(m, "DELETE", _at(m, path))
        put(m, inbox="", drafts={}, brief=False)
        if p.get("shared") and m.spare:
            m.spare.give_back(m.root.name)
