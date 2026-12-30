from __future__ import annotations

import datetime as dt
import hashlib
import re
import secrets
import threading
import time

from . import ahead, ai, mailbox, say
from .ai import Away
from .apps.gateway import Unreachable
from .world import Refused

MOST, WATCHES, GRACE = 12, 20, dt.timedelta(minutes=45)
DAY, NIGHT = "07:00", "22:00"
HAPPENS = r"comes?|arrives?|e?mails?|writes?|repl(?:y|ies)|sends?|gets?|goes|asks?|says?|cancels?|chang(?:es?|ed)|moves?|messages?|contacts?|mentions?|urgent|important|anything|anyone|someone|something|more than|less than|over|above|below|rains?|snows?|clash\w*"
WANTS = re.compile(
    rf"(?is)^(?:please |pls |can you |could you |i want you to )?(?:(?:message|e-?mail|text|alert|notify|ping) me\b|(?:let me know|tell me|warn me)\b(?=.*\b(?:{HAPPENS})\b))\s*(?:right away |straight away |immediately |asap )?(?P<how>if|when(?:ever)?|as soon as|about|before|every time|any ?time|(?P<n>\d+|an?|half an) (?P<unit>min(?:ute)?s?|hours?|hrs?) before)\b\s*(?P<what>.*)$"
)
LATER = re.compile(
    r"(?i)^(?:please )?(?:message|e-?mail|text|alert|notify|ping) me (?=(?:at|on|in|tomorrow|tonight|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday|every|to)\b)"
)
PRESSING = re.compile(
    r"(?i)\b(?:urgent\w*|asap|immediately|right away|emergency|final notice|last chance to (?:respond|reply|accept)|by (?:today|tonight|tomorrow|midnight|end of (?:the )?day)|due (?:today|tonight|tomorrow)|cancell?ed today|call (?:me|us) (?:back )?(?:now|today))\b"
)
SMALL = set(
    "the and for from with that this any anything anyone someone something about comes come arrives arrive gets get email emails mail writes write sends send says say asks ask replies reply message messages if when ever whenever over more than above there theres has have was are its his her their our you your not new one gets goes contacts contact mentions mention changes change".split()
)


def get(m) -> dict:
    return {
        "on": True,
        "urgent": True,
        "lead": 60,
        "watch": [],
        "log": [],
        "sent": {},
        "refs": {},
        "held": [],
        **(m.journal.get("alerts") or {}),
    }


def put(m, **k) -> dict:
    d = {**get(m), **k}
    m.journal.set("alerts", d)
    return d


def to(m) -> str:
    return mailbox.get(m).get("to", "") if m.mail and mailbox.get(m).get("inbox") else ""


def ready(m) -> bool:
    return bool(to(m)) and get(m)["on"] and not m.stopped and not m.made_up


def state(m) -> dict:
    a = get(m)
    n = upcoming(m)[:1] if ready(m) else []
    return {
        **{k: a[k] for k in ("on", "urgent", "lead", "watch")},
        "log": a["log"][-8:][::-1],
        "wakes": bool(getattr(m, "wakes", False)),
        "woke": a.get("woke", 0),
        "next": n[0][0].isoformat(timespec="minutes") if n else "",
    }


def wants(m, typed: str) -> str | None:
    if one := single(m, typed):
        return one
    x = WANTS.match(" ".join(typed.split()).rstrip(".!"))
    if not x:
        return None
    reach = (
        ""
        if to(m)
        else " First, add your email address in Settings, under Mail, so I can reach you."
    )
    if x["n"]:
        n = {"a": 1, "an": 1, "half an": 0.5}.get(x["n"].lower()) or int(x["n"])
        mins = int(n * (60 if x["unit"].lower().startswith("h") else 1))
        if not 5 <= mins <= 1440:
            return "Choose somewhere between 5 minutes and a day before."
        put(m, lead=mins, on=True)
        return f"I’ll email you {ago(mins)} before things on your calendar.{reach}"
    what = x["what"].strip(" ,")
    if len(what) < 3:
        return "What should I look out for? For example, “message me if my landlord writes”."
    how = {"every time": "whenever", "any time": "whenever", "anytime": "whenever"}.get(
        x["how"].lower(), x["how"].lower()
    )
    a = get(m)
    if how == "before":
        put(m, lead=a["lead"] or 60, on=True)
        return f"I’ll email you {ago(a['lead'] or 60)} before things on your calendar.{reach}"
    rule = f"{how} {what}"[:200]
    if rule.lower() not in [w["say"].lower() for w in a["watch"]]:
        if len(a["watch"]) >= WATCHES:
            return "That’s as many as I can look out for. Remove one in Settings first."
        put(
            m,
            on=True,
            watch=a["watch"]
            + [{"id": "w-" + secrets.token_hex(4), "say": rule, "at": time.time()}],
        )
    return f"I’ll email you {mine(rule)}.{reach}"


ONE = re.compile(
    r"(?i)^(?:please |can you |could you )?(?:(?:message|e-?mail|text|alert|notify|ping|remind|warn|tell) me|let me know|(?:set|add) (?:an? |up )?(?:an? )?(?:alert|reminder)s?(?: for)?)\s+(?:(?P<n>\d+|an?|one|two|three|half an) (?P<unit>min(?:ute)?s?|hours?|hrs?|days?|weeks?) (?:before|ahead of)|(?P<w>the day before|the night before|the morning of|on the day of|on the morning of))\s+(?:the |my |our )?(?P<what>.+?)(?: (?:is due|starts|begins|is))?$"
)
ANY = re.compile(
    r"(?i)^(?:everything|anything|every (?:event|thing|appointment)|all .*|things?\b.*|events?|appointments?|calendar.*|.*\bon (?:my )?calendar)$"
)


def single(m, typed: str) -> str | None:
    x = ONE.match(" ".join(typed.split()).rstrip(".!"))
    if not x or ANY.match(x["what"]):
        return None
    if x["n"]:
        n = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "half an": 0.5}.get(
            x["n"].lower()
        ) or int(x["n"])
        mins = int(n * {"m": 1, "h": 60, "d": 1440, "w": 10080}[x["unit"][0].lower()])
    else:
        mins = 1440 if "before" in x["w"].lower() else 0
    want = {w.rstrip("s") for w in re.findall(r"[a-z0-9]{3,}", x["what"].lower())} - {
        "with",
        "bill",
        "due",
        "appointment",
    }
    today = str(m.clock().date())
    fits = []
    for k in ("event", "task", "bill"):
        for r in m.apps["desk"].list(k):
            day = (r.get("start") or r.get("due") or "")[:10]
            have = {w.rstrip("s") for w in re.findall(r"[a-z0-9]{3,}", r["title"].lower())}
            if (
                want
                and want <= have
                and not r.get("done")
                and not r.get("paid")
                and (day >= today or r.get("every"))
            ):
                fits.append((day, r))
    if not fits:
        return None
    r = min(fits, key=lambda f: f[0])[1]
    m.do("update", r["ref"], {"alert": str(mins)})
    reach = (
        ""
        if to(m)
        else " First, add your email address in Settings, under Mail, so I can reach you."
    )
    return (
        f"I’ll email you {ago(mins) + ' before' if mins else 'on the day of'} {r['title']}.{reach}"
    )


def mine(s: str) -> str:
    return re.sub(
        r"(?i)\b(my|i|me|i'm|i’m)\b",
        lambda x: {"my": "your", "i": "you", "me": "you", "i'm": "you’re", "i’m": "you’re"}[
            x[0].lower()
        ],
        s,
    )


def ago(mins: int) -> str:
    return (
        f"{mins // 10080} week{'s' * (mins > 10080)}"
        if mins and mins % 10080 == 0
        else f"{mins // 1440} day{'s' * (mins > 1440)}"
        if mins and mins % 1440 == 0
        else f"{mins // 60} hour{'s' * (mins > 60)}"
        if mins % 60 == 0
        else f"{mins} minutes"
    )


def fits(rule: str, words: str, amounts: list[float]) -> bool:
    low, text = rule.lower(), words.lower()
    if x := re.search(r"(?:over|more than|above|bigger than) [£$€]?\s?([\d,]+(?:\.\d+)?)", low):
        if not any(a > float(x[1].replace(",", "")) for a in amounts):
            return False
        low = low.replace(x[0], " ")
        low = re.sub(r"\bbills?\b|\bcharges?\b|\bpayments?\b", " ", low)
        if not [w for w in re.findall(r"[a-z]{3,}", low) if w not in SMALL]:
            return True
    if re.search(r"\burgent\b|\bimportant\b", low):
        return bool(PRESSING.search(words))
    need = [w for w in re.findall(r"[a-z]{3,}", low) if w not in SMALL]
    return bool(need) and all(re.search(rf"\b{re.escape(w.rstrip('s'))}", text) for w in need)


WRITER = re.compile(
    r"(?i)\b(?:if|when|whenever|as soon as)\s+(?:my |the |our |a |an )?(?P<who>[\w' ]{3,30}?)\s+(?:writes?|e?mails?|repl(?:y|ies)|messages?|contacts? me|gets? back)\b"
)


def judge(
    m,
    words: str,
    sender: str = "",
    amounts: list[float] | None = None,
    soon: bool = False,
    urgent: bool = True,
) -> tuple[str, str]:
    a = get(m)
    rules = [w["say"] for w in a["watch"]]
    urgent = urgent and a["urgent"]
    if not rules and not urgent:
        return "", ""
    if m.brain.on:
        try:
            got = m.brain.worth(rules, sender, words)
            hit = [
                n - 1 for n in got.get("rules") or [] if isinstance(n, int) and 0 < n <= len(rules)
            ]
            kind = f"{got.get('from') or ''} {sender} {words}".lower()
            hit = [
                n
                for n in hit
                if not got.get("from")
                or not (w := WRITER.search(rules[n]))
                or any(
                    x.rstrip("s") in kind
                    for x in w["who"].lower().split()
                    if len(x) > 2 and x not in ("the", "someone", "anyone", "from")
                )
            ]
            line = ai._clean(got.get("say"), 240)
            line = line if line and ai.grounded(line, words, sender, ai.week(m.clock())) else ""
            if hit:
                return f"You asked me to tell you {mine(rules[hit[0]])}.", line
            return (
                ("This looks urgent.", line) if got.get("urgent") is True and urgent else ("", "")
            )
        except Away:
            pass
    if r := next((r for r in rules if fits(r, f"{sender} {words}", amounts or [])), None):
        return f"You asked me to tell you {mine(r)}.", ""
    return ("This looks urgent.", "") if urgent and (soon or PRESSING.search(words)) else ("", "")


def mail(m, sender: str, subject: str, words: str, found: list[dict]) -> bool:
    if not ready(m):
        return False
    changes = [c for p in found for c in p.get("changes") or []]
    edge = str(m.clock().date() + dt.timedelta(days=1))
    amounts = [c["fields"]["amount"] for c in changes if c["kind"] == "bill"]
    soon = any(
        c["kind"] in ("task", "bill") and c["fields"].get("due") and c["fields"]["due"] <= edge
        for c in changes
    )
    why, line = judge(m, f"{subject}\n{words[:6000]}", sender, amounts, soon)
    if not why:
        return False
    who = re.sub(r"\s*<.*$", "", sender).strip('" ') or sender
    did = say.told([c for c in changes if c["op"] == "create"][:6], m.us) if changes else ""
    waits = any(p["status"] in ("waiting", "partly") for p in found)
    gist = (
        line
        or next((g for p in found if (g := (p.get("letter") or {}).get("gist"))), "")
        or " ".join(words.split())[:300]
    )
    body = (
        f"{who} wrote: {subject}\n\n{gist}"
        + (f"\n\n{'Waiting for you to check' if waits else 'I’ve added'}: {did}" if did else "")
        + "".join(
            f"\n\n{p['said']}"
            for p in found
            if p.get("said") and any(c["op"] != "create" for c in p.get("changes") or [])
        )
        + f"\n\n{why}"
    )
    return send(
        m,
        f"mail|{sender}|{subject}|{words[:200]}",
        f"{who}: {subject}"[:120],
        body,
        wait=not why.startswith("This looks urgent"),
    )


def quiet(now: dt.datetime) -> bool:
    return not DAY <= f"{now:%H:%M}" < NIGHT


def send(
    m, key: str, subject: str, body: str, ref: str = "", wait: bool = False, foot: str = ""
) -> bool:
    a, now, k = get(m), m.clock(), hashlib.sha256(key.encode()).hexdigest()[:16]
    if k in a["sent"] or any(h["key"] == key for h in a["held"]):
        return False
    if wait and quiet(now):
        put(
            m,
            held=(a["held"] + [{"key": key, "subject": subject, "body": body, "ref": ref}])[-MOST:],
        )
        return False
    if sum(1 for t in a["sent"].values() if t > time.time() - 86400) >= MOST:
        return False
    put(m, sent=dict([*a["sent"].items(), (k, time.time())][-300:]))
    try:
        mailbox._call(
            m,
            "POST",
            mailbox._at(m, "/messages/send"),
            {
                "to": [to(m)],
                "subject": subject,
                "text": f"{body}\n\n{foot or 'Reply to this email to add or change something.'}\nMarley",
            },
        )
    except (Unreachable, Refused) as e:
        put(m, sent={x: t for x, t in get(m)["sent"].items() if x != k})
        mailbox.put(m, trouble="I couldn’t email you just now. I’ll try again.")
        print(f"An alert wasn't sent: {str(e)[:120]}", flush=True)
        return False
    a = get(m)
    put(
        m,
        log=[*a["log"], {"at": time.time(), "what": subject}][-30:],
        **({"refs": dict([*a["refs"].items(), (subject, ref)][-60:])} if ref else {}),
    )
    return True


def upcoming(m) -> list[tuple]:
    """List reminder emails in the order they are due."""
    a, now, desk, out = get(m), m.clock(), m.apps["desk"], []
    today = now.date()
    touched = {}
    for link in m.journal.links().values():
        if link.get("ref") and link["status"] == "done":
            touched[link["ref"]] = max(link["at"], touched.get(link["ref"], 0))

    def add(at, x, key, subject, words):
        if at < now - GRACE or dt.datetime.fromtimestamp(
            touched.get(x["ref"], 0), now.tzinfo or m.zone()
        ).replace(tzinfo=None) > at.replace(tzinfo=None):
            return
        if hashlib.sha256(key.encode()).hexdigest()[:16] not in a["sent"]:
            out.append((at, key, subject, words, x["ref"]))

    def when(d, t):
        return dt.datetime.combine(dt.date.fromisoformat(d), dt.time.fromisoformat(t), now.tzinfo)

    far = str(today + dt.timedelta(days=60))

    def early(x):
        return int(x["alert"]) if str(x.get("alert") or "").isdigit() else None

    for x in [*desk.list("task"), *desk.list("bill")]:
        bill = "amount" in x
        own = early(x)
        if (
            x.get("done")
            or x.get("paid")
            or not x["due"]
            or x["due"] > far
            or x.get("alert") == "none"
            or own is None
            and (bill or not x["time"])
        ):
            continue
        at = when(x["due"], x.get("time") or "09:00") - dt.timedelta(minutes=own or 0)
        left = (dt.date.fromisoformat(x["due"]) - at.date()).days
        day = {0: "today", 1: "tomorrow"}.get(left, f"on {say.day(x['due'], m.us)}")
        cost = f", {x['currency']}{x['amount']:,.2f}," if bill else ""
        add(
            at,
            x,
            f"task|{x['ref']}|{x['due']}|{x.get('time', '')}|{own or 0}",
            x["title"],
            (
                f"It’s {say.clock(x['time'])}: {x['title']}."
                if x.get("time") and not own
                else f"{x['title']}{cost} is due {day}"
                + (f" at {say.clock(x['time'])}" if x.get("time") else "")
                + "."
            )
            + (f"\n{x['notes']}" if x.get("notes") else ""),
        )
    for e in say.expand(desk.list("event"), today, today + dt.timedelta(days=30)):
        own = early(e)
        lead = a["lead"] if own is None else own
        if e.get("alert") == "none" or not lead and own is None or e["start"][:10] < str(today):
            continue
        if e.get("allday"):
            if own is not None:
                at = when(e["start"][:10], "09:00") - dt.timedelta(minutes=own)
                left = (dt.date.fromisoformat(e["start"][:10]) - at.date()).days
                add(
                    at,
                    e,
                    f"event|{e['ref']}|{e['start']}|{own}",
                    e["title"],
                    f"{e['title']} is {({0: 'today', 1: 'tomorrow'}).get(left, 'on ' + say.day(e['start'][:10], m.us))}."
                    + (f"\n{e['notes']}" if e.get("notes") else ""),
                )
            continue
        if e["start"] <= f"{now:%Y-%m-%d %H:%M}":
            continue
        start = when(e["start"][:10], e["start"][11:])
        tip = next(
            (
                n
                for n in ahead.notes(m)
                if n.get("ref") == e["ref"]
                and n["day"] == e["start"][:10]
                and n["kind"] == "weather"
            ),
            None,
        )
        add(
            start - dt.timedelta(minutes=lead),
            e,
            f"event|{e['ref']}|{e['start']}|{lead}",
            f"{say.clock(e['start'][11:])}: {e['title']}",
            f"{e['title']} is {'' if lead < 720 else say.day(e['start'][:10], m.us) + ' '}at {say.clock(e['start'][11:])}"
            + (f", {e['place']}" if e.get("place") else "")
            + "."
            + (f"\n{e['notes']}" if e.get("notes") else "")
            + (f"\n{tip['text']} {tip['note']}".rstrip() if tip else ""),
        )
    return sorted(out, key=lambda r: r[0])


def soonest(m) -> dt.datetime | None:
    if not ready(m):
        return None
    now, p = m.clock(), mailbox.get(m)

    def at(hhmm, d=0):
        return dt.datetime.combine(
            now.date() + dt.timedelta(days=d), dt.time.fromisoformat(hhmm), now.tzinfo
        )

    times = [r[0] for r in upcoming(m)]
    if p.get("brief"):
        h = p.get("at", "07:30")
        times.append(at(h, 0 if now < at(h) else 1))
    if get(m)["held"]:
        times.append(at(DAY, 0 if f"{now:%H:%M}" < DAY else 1))
    return min((t for t in times if t > now), default=None)


def tick(m) -> int:
    if not ready(m):
        return 0
    with _lock(m):
        now, n = m.clock(), 0
        for at, key, subject, words, ref in upcoming(m):
            if at <= now:
                n += send(
                    m,
                    key,
                    subject,
                    words,
                    ref,
                    foot="Reply “done” to tick it off, or “later” to be asked again tomorrow."
                    if key.startswith("task")
                    else "",
                )
        for x in ahead.notes(m) if get(m)["watch"] else []:
            r = next(
                (
                    w["say"]
                    for w in get(m)["watch"]
                    if fits(w["say"], f"{x['kind']} {x['text']} {x['note']}", [])
                ),
                None,
            )
            if r:
                n += send(
                    m,
                    f"ahead|{x['key']}",
                    x["text"][:120],
                    f"{x['text']} {x['note']}\n\nYou asked me to tell you {mine(r)}.",
                    x.get("ref", ""),
                    wait=True,
                )
        if not quiet(now) and (held := get(m)["held"]):
            put(m, held=[])
            for h in held:
                n += send(m, h["key"], h["subject"], h["body"], h["ref"])
        return n + morning(m)


def morning(m) -> int:
    p, now = mailbox.get(m), m.clock()
    at = p.get("at", "07:30")
    today = str(now.date())
    if (
        not getattr(m, "wakes", False)
        or not p.get("brief")
        or get(m).get("briefed") == today
        or not at <= f"{now:%H:%M}"
        or now
        > dt.datetime.combine(now.date(), dt.time.fromisoformat(at), now.tzinfo)
        + dt.timedelta(hours=3)
    ):
        return 0
    put(m, briefed=today)
    got = mailbox.write(m, now.date())
    if got and not send(
        m,
        f"morning|{today}",
        got[0],
        got[1].rsplit("\n\nReply to this", 1)[0],
        foot="Reply to this email to add something, or forward me a letter.",
    ):
        put(m, briefed="")
        return 0
    return int(bool(got))


_guard = threading.Lock()


def _lock(m):
    with _guard:
        if not hasattr(m, "alerting"):
            m.alerting = threading.RLock()
        return m.alerting


def reply(m, subject: str, said: str) -> bool:
    ref = get(m)["refs"].get(subject)
    low = said.lower().strip(" .!")
    if not ref or not (
        row := next(
            (r for k in ("task", "bill") for r in m.apps["desk"].list(k) if r["ref"] == ref), None
        )
    ):
        return False
    kind = "paid" if "amount" in row else "done"
    if re.fullmatch(
        r"(?:it'?s |i'?ve |all )?(?:done|did it|did that|finished|paid|sorted|completed?|yes|yep|ok done)(?: it| thanks| thank you)?",
        low,
    ):
        m.do("update", ref, {kind: True})
        return True
    if re.fullmatch(r"(?:later|snooze|tomorrow|not now|not yet|remind me (?:later|tomorrow))", low):
        m.do("update", ref, {"due": str(m.clock().date() + dt.timedelta(days=1))})
        return True
    return False
