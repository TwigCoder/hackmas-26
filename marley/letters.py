from __future__ import annotations

import datetime as dt
import re

from . import lookup, papers, plain, say
from .ai import Away
from .world import Refused

KINDS = {
    "cancel": "Cancel something",
    "refund": "Ask for a refund",
    "repair": "Report a problem at home",
    "absence": "Tell school or work about an absence",
    "decline": "Turn down an invitation",
    "accept": "Accept an invitation",
    "complain": "Make a complaint",
}
ASK = [
    (
        "cancel",
        re.compile(
            r"^(?:please\s+)?(?:help me\s+)?(?:write (?:a letter |an email )?to )?cancel(?:ling)?\s+(?:my|our|the)?\s*(.+)$",
            re.I,
        ),
    ),
    (
        "refund",
        re.compile(
            r"^(?:please\s+)?(?:ask|write)?\s*(?:for\s+)?(?:a\s+)?refund\s+(?:for|on|from)\s+(?:my|our|the|a|an)?\s*(.+)$|^(?:i(?:'d| would)? (?:want|need|like)|ask for|get|request|write for) (?:to get )?(?:a|my) refund (?:for|on|from)\s+(?:my|our|the|a|an)?\s*(.+)$",
            re.I,
        ),
    ),
    (
        "repair",
        re.compile(
            r"^(?:please\s+)?(?:report|tell (?:my|our|the) landlord about|write to (?:my|our|the) landlord about|(?:tell|let|email|text|ask) (?:my|our|the) (?:landlord|super|building manager|property manager|agent) (?:know )?(?:that |about |to fix )?)\s*(?:the|a|our|my)?\s*(.+)$",
            re.I,
        ),
    ),
    (
        "absence",
        re.compile(
            r"^(?:please\s+)?(?:tell|let|write (?:a (?:note|letter) )?to|email|(?:a )?note (?:to|for))\s+(?:the\s+|my\s+)?(?:school|work|boss|nursery|teacher)[,:]?\s+(?:know\s+)?(?:that\s+)?(.+)$|^(.+?\b(?:is|am|'m|’m) (?:ill|sick|off sick|unwell|poorly)\b.*)$",
            re.I,
        ),
    ),
    (
        "complain",
        re.compile(
            r"^(?:please\s+)?(?:complain|make a complaint|write a complaint)\s+(?:to .+? )?about\s+(?:the|my|our)?\s*(.+)$",
            re.I,
        ),
    ),
    (
        "decline",
        re.compile(
            r"^(?:please\s+)?(?:decline|turn down|say no to)\s+(?:the|my|our)?\s*(?:invitation to\s+)?(.+)$",
            re.I,
        ),
    ),
    (
        "accept",
        re.compile(
            r"^(?:please\s+)?(?:accept|say yes to|rsvp (?:yes )?to)\s+(?:the|my|our)?\s*(?:invitation to\s+)?(.+)$",
            re.I,
        ),
    ),
]
SERVICES = r"gym|netflix|hulu|spotify|disney(?: plus|\+)?|hbo(?: max)?|max|amazon prime|prime|audible|youtube(?: premium| tv)?|apple (?:music|tv)|paramount(?: plus|\+)?|peacock|adobe|dropbox|icloud|xbox|playstation(?: plus)?|new york times|hellofresh"
NAMED = {
    "hbo": "HBO",
    "youtube": "YouTube",
    "icloud": "iCloud",
    "tv": "TV",
    "playstation": "PlayStation",
    "hellofresh": "HelloFresh",
}
NUMBER = re.compile(
    r"\b(account|reference|ref|policy|membership|customer|order|booking)\s*(?:no\.?|number|id|ref(?:erence)?)?\s*[:#]?\s*([A-Z]{0,4}[ -]?\d[A-Z0-9-]{3,17})\b",
    re.I,
)


def match(goal: str) -> tuple[str, str] | None:
    g = plain.tidy(goal)
    if len(g) > 90 or "\n" in g:
        return None
    for kind, pattern in ASK:
        if m := pattern.match(g):
            return kind, next(x for x in m.groups() if x).strip()
    return None


WHAT = re.compile(
    r"(?i)\b(membership|bill|letter|trip|handbook|invoice|statement|notice|reminder|appointment|renewal|agreement|contract|policy|check-?up|tenancy|club details|your|welcome|re:|fwd?:|pasted|something|receipt|booking|confirmation|order|update|schedule|offer)\b"
)


def writer(title: str, text: str) -> str:
    lines = [line.strip(" ,.") for line in text.strip().splitlines() if line.strip()]

    def name(line):
        return (
            bool(line)
            and len(line) < 48
            and len(line.split()) < 7
            and line[0].isupper()
            and not re.search(
                r"\d|[@:!?]|^(?:Dear|Hi|Hello|Hey|Thank|Thanks|Best|Kind|Yours|Sincerely|Regards|The team)\b",
                line,
            )
            and not WHAT.search(line)
        )

    if lines and name(lines[0]):
        return lines[0]
    end = next(
        (
            n
            for n in range(len(lines) - 1, max(-1, len(lines) - 7), -1)
            if re.match(
                r"(?i)(?:many )?(?:thank you|thanks|kind regards|best|regards|yours|sincerely|best wishes|warm regards)",
                lines[n],
            )
        ),
        None,
    )
    signed = [line for line in lines[end + 1 :] if name(line)] if end is not None else []
    return signed[-1] if signed else title if name(title) else ""


def known(m, about: str) -> dict:
    rows = m.mind.all("paper")
    marks = papers._plain(about, [r["text"] for r in rows]) if rows else []
    top = max(zip(marks, rows, strict=False), key=lambda x: x[0], default=(0, None))
    best = m.journal.get(f"papers/{top[1]['paper']}") if top[0] > 0.12 else None
    if not best:
        return {}
    out = {
        "paper": best["id"],
        "title": best["title"],
        "who": writer(best["title"], best["text"]),
        "text": best["text"],
    }
    if x := NUMBER.search(best["text"]):
        out["number"], out["label"] = (
            x.group(2).strip(),
            {"ref": "reference"}.get(x.group(1).lower(), x.group(1).lower()),
        )
    return out


def draft(m, kind: str, about: str) -> dict:
    """Write a letter from what is already known."""
    about = re.sub(r"\s+", " ", about).strip()[:160]
    about = (
        re.sub(r"\s+(?:that )?i (?:bought|ordered|got)\b", "", about, flags=re.I)
        if kind == "refund"
        else about
    )
    if kind == "cancel" and re.fullmatch(SERVICES, about, re.I):
        about = (
            about
            if about.lower() == "gym"
            else " ".join(NAMED.get(w.lower(), w[:1].upper() + w[1:]) for w in about.split())
        )
        about += " membership" if about.lower() == "gym" else " subscription"
    me, us, today = (
        m.journal.get("fullname") or m.journal.get("name", "") or "[Your name]",
        m.us,
        m.clock().date(),
    )
    facts = known(m, about) if kind in ("cancel", "refund", "complain") else {}
    quote = f"\n\nMy {facts['label']} number is {facts['number']}." if facts.get("number") else ""
    to, extra = "", ""
    if kind == "cancel":
        to = facts.get("who", "")
        subject = f"Please cancel my {about}"
        got = (
            papers.ask(m, f"How do I cancel {about}? How much notice?")["answers"] if facts else []
        )
        extra = next(
            (
                a["said"]
                for a in got
                if a["kind"] == "paper" and re.search(r"cancel|notice", a["said"], re.I)
            ),
            "",
        )
        words = set(re.findall(r"[a-z]{3,}", papers._same(f"{about} {to}"))) - {
            "membership",
            "subscription",
            "the",
            "and",
            "insurance",
        }
        bill = next(
            (
                b
                for b in m.apps["desk"].list("bill")
                if not b["paid"] and words & set(re.findall(r"[a-z]{3,}", papers._same(b["title"])))
            ),
            None,
        )
        pay = (
            f" I pay {bill['currency']}{bill['amount']:,.2f}{' ' + say.how_often(bill['every']).replace('every ', 'a ') if bill['every'] in ('month', 'week', 'year') else ''}, and the next payment is due on {say.day(bill['due'], us)}."
            if bill and bill["due"] and bill["amount"]
            else ""
        )
        n = re.search(r"\b(\d{1,2}|seven|fourteen|thirty)\s+days?\b", extra, re.I)
        days = n and (
            int(n[1])
            if n[1].isdigit()
            else {"seven": 7, "fourteen": 14, "thirty": 30}[n[1].lower()]
        )
        when = (
            f"Please take this as my {days} days' notice, starting today, {say.day(today, us)}. That makes the last day {say.day(today + dt.timedelta(days=days), us)}."
            if days
            else "Please end it from the earliest date you can."
        )
        if (
            days
            and bill
            and bill["due"]
            and re.search(
                r"(?i)days?\b[^.]{0,30}\b(?:before|prior to|ahead of)\b[^.]{0,40}\b(?:payment|billing|bill|charge|renew\w*|due)\b",
                extra,
            )
        ):
            left = (dt.date.fromisoformat(bill["due"]) - today).days
            when = (
                f"You ask for {days} days before a payment, and this is {left} days ahead, so please don't take that one."
                if left >= days
                else f"You ask for {days} days before a payment, so I understand that one may be the last. Please don't take any after it."
            )
        quote = (
            quote
            or f"\n\nMy {'membership' if 'member' in about.lower() else 'account'} number is [your number, if you have one]."
        )
        body = f"I'd like to cancel my {about}.{pay} {when}{quote}\n\nPlease confirm in writing the date it ends and any final amount, and make sure no more payments are taken after that."
    elif kind == "refund":
        subject = f"Refund for {about}"
        thing = (
            re.sub(r"^(?:my|our)\b", "the", about)
            if re.match(r"(?:my|our|the|a|an|some) ", about)
            else f"the {about}"
        )
        body = f"I bought {thing} on [date] and I'd like a refund, because [what went wrong].{quote}\n\nPlease let me know how you'd like it returned, and when the money will be back with me."
    elif kind == "repair":
        about = re.sub(r"\s+to (?:my|our|the) landlord$", "", about, flags=re.I)
        subject = f"Repair needed: {about}"
        body = f"I'm writing to report a problem at home: {about}. I first noticed it on {say.day(today, us)}.\n\nPlease let me know when someone can come and look at it. I can be in on [days that suit you]."
    elif kind == "absence":
        said = re.sub(r"\bi(?:'m|’m| am)\b", "I'm", about, flags=re.I)
        when = (
            say.day(today + dt.timedelta(days=1), us)
            if re.search(r"\btomorrow\b", said, re.I)
            else say.day(today, us)
        )
        who = re.sub(r"\s*\b(today|tomorrow)\b", "", said, flags=re.I).strip()
        who = re.sub(r"^(my \w+|[a-z]+)\b", lambda x: x.group(0)[:1].upper() + x.group(0)[1:], who)
        first = who.startswith("I'm")
        subject = f"Absence on {when}"
        body = (
            f"{who} and won't be in on {when}. I'll let you know if it's longer than that.\n\n"
            + (
                "Please let me know if there's anything urgent I should pass on."
                if first
                else "Please let me know about anything that needs catching up on."
            )
        )
    elif kind in ("accept", "decline"):
        subject = about[:1].upper() + about[1:]
        body = f"Thank you for the invitation to {about}. " + (
            "We'd love to come. Is there anything we can bring?"
            if kind == "accept"
            else "I'm sorry, but we can't make it this time. I hope it goes well."
        )
    else:
        subject = f"Complaint about {about}"
        body = f"I'm writing to complain about {about}.{quote}\n\nWhat happened: [a sentence or two, with dates].\n\nTo put this right, I'd like [what you want them to do]. Please reply within 14 days."
    body = f"Hello{' ' + to if to else ''},\n\n{body}\n\nThank you,\n{me}"
    if m.brain.on:
        try:
            if better := m.brain.write(
                f"{KINDS[kind]}: {about}{f', written to {to}' if to else ''}. Keep what makes it theirs: the amount, the dates, the notice and any gaps in [brackets].",
                passages(m, about) + [f"A plain version to improve on:\n{body}"],
            ):
                subject, body, to = (
                    better["subject"],
                    better["body"],
                    to
                    or re.sub(
                        r"(?i)^(?:the )?(?:whole )?(?:team|management|manager|staff|customer (?:service|support|care)|support|membership team)(?: team)?(?: at| of| for)?\b\s*",
                        "",
                        better["to"],
                    ),
                )
        except Away:
            pass
    return {
        "kind": kind,
        "about": about,
        "to": to,
        "subject": subject,
        "body": body,
        "says": extra,
        "who": to,
        "me": me,
        "find": who_to_find(to, about) if kind in ("cancel", "refund", "complain") else "",
        "tip": f"{about.removesuffix(' subscription')} is usually cancelled in your account settings, which is quicker than writing."
        if kind == "cancel" and about.endswith(" subscription")
        else "",
        "from": facts.get("who") or facts.get("title", ""),
        "paper": facts.get("paper", ""),
        "chase": f"Check for a reply about {about}"[:70],
        "again": (today + dt.timedelta(days=14)).isoformat(),
    }


def who_to_find(to: str, about: str) -> str:
    if to:
        return to
    name = re.sub(
        r"(?i)\b(?:my|the|our|membership|subscription|account|insurance|policy|contract)\b",
        " ",
        about,
    ).strip()
    return name if re.search(r"[A-Z][a-z]", name) and not about.endswith(" subscription") else ""


def contact(m, name: str, paper: str = "") -> dict:
    return lookup.find(
        m,
        " ".join(name.split())[:80],
        (m.journal.get(f"papers/{paper}") or {}).get("text", "") if paper else "",
    )


def passages(m, about: str) -> list[str]:
    papers_ = list(m.mind.all("paper"))
    marks = (
        sorted(
            zip(
                papers._plain(about, [r["text"] for r in papers_]),
                range(len(papers_)),
                strict=False,
            ),
            reverse=True,
        )[:6]
        if papers_
        else []
    )
    return [papers_[n]["text"][:700] for s, n in marks if s > 0.05]


def free(m, want: str) -> dict | None:
    try:
        got = m.brain.write(want, passages(m, want))
    except Away:
        return None
    return got and {
        "kind": "other",
        "about": want,
        **got,
        "says": "",
        "from": "",
        "paper": "",
        "chase": f"Check for a reply: {got['subject']}"[:70],
        "again": (m.clock().date() + dt.timedelta(days=14)).isoformat(),
    }


def revise(m, subject: str, body: str, change: str) -> dict:
    try:
        got = m.brain.write(
            "The same letter, changed", [], {"subject": subject, "body": body}, change
        )
    except Away:
        got = None
    if not got:
        raise Refused("I couldn't change it just now. Your letter is as you left it.")
    return got
