"""Letters people put off writing. Drafts only: Marley fills in what he knows, you check it and send it."""
from __future__ import annotations

import datetime as dt
import re

from . import papers, plain, say
from .ai import Away
from .world import Refused

KINDS = {
    "cancel": "Cancel something", "refund": "Ask for a refund", "repair": "Report a problem at home",
    "absence": "Tell school or work about an absence", "decline": "Turn down an invitation", "accept": "Accept an invitation", "complain": "Make a complaint"}
ASK = [
    ("cancel", re.compile(r"^(?:please\s+)?(?:help me\s+)?(?:write (?:a letter |an email )?to )?cancel(?:ling)?\s+(?:my|our|the)?\s*(.+)$", re.I)),
    ("refund", re.compile(r"^(?:please\s+)?(?:ask|write)?\s*(?:for\s+)?(?:a\s+)?refund\s+(?:for|on|from)\s+(?:my|our|the|a|an)?\s*(.+)$|^(?:i(?:'d| would)? (?:want|need|like)|ask for|get|request|write for) (?:to get )?(?:a|my) refund (?:for|on|from)\s+(?:my|our|the|a|an)?\s*(.+)$", re.I)),
    ("repair", re.compile(r"^(?:please\s+)?(?:report|tell (?:my|our|the) landlord about|write to (?:my|our|the) landlord about|(?:tell|let|email|text|ask) (?:my|our|the) (?:landlord|super|building manager|property manager|agent) (?:know )?(?:that |about |to fix )?)\s*(?:the|a|our|my)?\s*(.+)$", re.I)),
    ("absence", re.compile(r"^(?:please\s+)?(?:tell|let|write (?:a (?:note|letter) )?to|email|(?:a )?note (?:to|for))\s+(?:the\s+|my\s+)?(?:school|work|boss|nursery|teacher)[,:]?\s+(?:know\s+)?(?:that\s+)?(.+)$|^(.+?\b(?:is|am|'m|’m) (?:ill|sick|off sick|unwell|poorly)\b.*)$", re.I)),
    ("complain", re.compile(r"^(?:please\s+)?(?:complain|make a complaint|write a complaint)\s+(?:to .+? )?about\s+(?:the|my|our)?\s*(.+)$", re.I)),
    ("decline", re.compile(r"^(?:please\s+)?(?:decline|turn down|say no to)\s+(?:the|my|our)?\s*(?:invitation to\s+)?(.+)$", re.I)),
    ("accept", re.compile(r"^(?:please\s+)?(?:accept|say yes to|rsvp (?:yes )?to)\s+(?:the|my|our)?\s*(?:invitation to\s+)?(.+)$", re.I))]
SERVICES = r"gym|netflix|hulu|spotify|disney(?: plus|\+)?|hbo(?: max)?|max|amazon prime|prime|audible|youtube(?: premium| tv)?|apple (?:music|tv)|paramount(?: plus|\+)?|peacock|adobe|dropbox|icloud|xbox|playstation(?: plus)?|new york times|hellofresh"
NAMED = {"hbo": "HBO", "youtube": "YouTube", "icloud": "iCloud", "tv": "TV", "playstation": "PlayStation", "hellofresh": "HelloFresh"}
NUMBER = re.compile(r"\b(account|reference|ref|policy|membership|customer|order|booking)\s*(?:no\.?|number|id|ref(?:erence)?)?\s*[:#]?\s*([A-Z]{0,4}[ -]?\d[A-Z0-9-]{3,17})\b", re.I)


def match(goal: str) -> tuple[str, str] | None:
    g = plain.tidy(goal)
    if len(g) > 90 or "\n" in g:
        return None
    for kind, pattern in ASK:
        if m := pattern.match(g):
            return kind, next(x for x in m.groups() if x).strip()
    return None


def known(m, about: str) -> dict:
    """What your own letters say that would help: who wrote, the number to quote, how to do it."""
    rows = m.mind.all("paper")
    marks = papers._plain(about, [r["text"] for r in rows]) if rows else []
    top = max(zip(marks, rows), key=lambda x: x[0], default=(0, None))
    best = m.journal.get(f"papers/{top[1]['paper']}") if top[0] > 0.12 else None
    if not best:
        return {}
    out = {"paper": best["id"], "title": best["title"]}
    if x := NUMBER.search(best["text"]):
        out["number"], out["label"] = x.group(2).strip(), {"ref": "reference"}.get(x.group(1).lower(), x.group(1).lower())
    return out


def draft(m, kind: str, about: str) -> dict:
    about = re.sub(r"\s+", " ", about).strip()[:160]
    about = re.sub(r"\s+(?:that )?i (?:bought|ordered|got)\b", "", about, flags=re.I) if kind == "refund" else about
    if kind == "cancel" and re.fullmatch(SERVICES, about, re.I):
        about = about if about.lower() == "gym" else " ".join(NAMED.get(w.lower(), w[:1].upper() + w[1:]) for w in about.split())
        about += " membership" if about.lower() == "gym" else " subscription"
    me, us, today = m.journal.get("name", "") or "[Your name]", m.us, m.clock().date()
    facts = known(m, about) if kind in ("cancel", "refund", "complain") else {}
    quote = f"\n\nMy {facts['label']} number is {facts['number']}." if facts.get("number") else ""
    to, extra = "", ""
    if kind == "cancel":
        to = facts.get("title", "")
        subject = f"Please cancel my {about}"
        body = f"I'd like to cancel my {about}, please, from the earliest date you can.{quote}\n\nPlease confirm in writing the date it ends and any final amount, and make sure no more payments are taken after that."
        got = papers.ask(m, f"How do I cancel {about}? How much notice?")["answers"] if facts else []
        extra = next((a["said"] for a in got if a["kind"] == "paper" and re.search(r"cancel|notice", a["said"], re.I)), "")
    elif kind == "refund":
        subject = f"Refund for {about}"
        thing = re.sub(r"^(?:my|our)\b", "the", about) if re.match(r"(?:my|our|the|a|an|some) ", about) else f"the {about}"
        body = f"I bought {thing} on [date] and I'd like a refund, because [what went wrong].{quote}\n\nPlease let me know how you'd like it returned, and when the money will be back with me."
    elif kind == "repair":
        about = re.sub(r"\s+to (?:my|our|the) landlord$", "", about, flags=re.I)
        subject = f"Repair needed: {about}"
        body = f"I'm writing to report a problem at home: {about}. I first noticed it on {say.day(today, us)}.\n\nPlease let me know when someone can come and look at it. I can be in on [days that suit you]."
    elif kind == "absence":
        said = re.sub(r"\bi(?:'m|’m| am)\b", "I'm", about, flags=re.I)
        when = say.day(today + dt.timedelta(days=1), us) if re.search(r"\btomorrow\b", said, re.I) else say.day(today, us)
        who = re.sub(r"\s*\b(today|tomorrow)\b", "", said, flags=re.I).strip()
        who = re.sub(r"^(my \w+|[a-z]+)\b", lambda x: x.group(0)[:1].upper() + x.group(0)[1:], who)
        first = who.startswith("I'm")
        subject = f"Absence on {when}"
        body = f"{who} and won't be in on {when}. I'll let you know if it's longer than that.\n\n" + ("Please let me know if there's anything urgent I should pass on." if first else "Please let me know about anything that needs catching up on.")
    elif kind in ("accept", "decline"):
        subject = about[:1].upper() + about[1:]
        body = f"Thank you for the invitation to {about}. " + ("We'd love to come. Is there anything we can bring?" if kind == "accept" else "I'm sorry, but we can't make it this time. I hope it goes well.")
    else:
        subject = f"Complaint about {about}"
        body = f"I'm writing to complain about {about}.{quote}\n\nWhat happened: [a sentence or two, with dates].\n\nTo put this right, I'd like [what you want them to do]. Please reply within 14 days."
    body = f"Hello{' ' + to if to else ''},\n\n{body}\n\nThank you,\n{me}"
    if m.brain.on:
        try:
            if better := m.brain.write(f"{KINDS[kind]}: {about}", passages(m, about) + [f"A plain version to improve on:\n{body}"]):
                subject, body, to = better["subject"], better["body"], to or better["to"]
        except Away: pass
    return {"kind": kind, "about": about, "to": to, "subject": subject, "body": body, "says": extra, "from": facts.get("title", ""), "paper": facts.get("paper", ""),
            "chase": f"Check for a reply about {about}"[:70], "again": (today + dt.timedelta(days=14)).isoformat()}


def passages(m, about: str) -> list[str]:
    """The parts of your own letters that a new one might need."""
    papers_ = [r for r in m.mind.all("paper")]
    marks = sorted(zip(papers._plain(about, [r["text"] for r in papers_]), range(len(papers_))), reverse=True)[:6] if papers_ else []
    return [papers_[n]["text"][:700] for s, n in marks if s > 0.05]


def free(m, want: str) -> dict | None:
    """Any letter at all, for when the ready-made kinds don't fit. Needs the model."""
    try: got = m.brain.write(want, passages(m, want))
    except Away: return None
    return got and {"kind": "other", "about": want, **got, "says": "", "from": "", "paper": "", "chase": f"Check for a reply: {got['subject']}"[:70], "again": (m.clock().date() + dt.timedelta(days=14)).isoformat()}


def revise(m, subject: str, body: str, change: str) -> dict:
    """The same letter, said differently."""
    try: got = m.brain.write("The same letter, changed", [], {"subject": subject, "body": body}, change)
    except Away: got = None
    if not got: raise Refused("I couldn't change it just now. Your letter is as you left it.")
    return got
