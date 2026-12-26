"""Reads everyday paper: letters, emails, bank statements, calendar files.

No model needed. It only proposes what it can point to in the text, and says what it
left out. With a model connected, letters go to the model and this is the fallback.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
from collections import defaultdict

from .world import Refused, Rehearsal

MONTHS = {m: i for i, names in enumerate(("january jan", "february feb", "march mar", "april apr", "may", "june jun", "july jul", "august aug",
                                         "september sep sept", "october oct", "november nov", "december dec"), 1) for m in names.split()}
MON = "|".join(sorted(MONTHS, key=len, reverse=True))
DATES = re.compile(rf"\b(?:(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MON})\.?(?:,?\s+(\d{{4}}))?|({MON})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?"
                   r"|(\d{4})-(\d\d)-(\d\d)|(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d\d))\b", re.I)
CLOCK = re.compile(r"\b(\d{1,2})(?:[:.](\d\d))?\s*(am|pm)\b|\b([01]?\d|2[0-3])[:.]([0-5]\d)\b(?!\s*(?:am|pm|%|\d))|\b(noon|midday)\b", re.I)
MONEY = re.compile(r"([£$€])\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d\d)?")
LAST = re.compile(r"\b(by|before|due|deadline|no later than|return(?:ed)? .{0,20}by|rsvp|respond|reply|until|closes?|expires?|payable|pay)\b", re.I)
ASKS = re.compile(r"\b(please|need(?:s)? to|must|remember to|don'?t forget|make sure|required to|kindly)\b", re.I)
BRING = re.compile(r"\b(?:bring|pack|will need|provide)\b[^.:\n]*?(?::|\b(?:a|an|the|their|your|some)\b)\s*([^.\n]+)", re.I)
JUNK = re.compile(r"unsubscribe|view (?:this email )?in (?:your )?browser|manage (?:your )?preferences", re.I)
SELL = re.compile(r"\b(\d+% off|sale|offer|deal|discount|shop now|newsletter|don'?t miss|last chance|limited time)\b", re.I)


def date_of(m: re.Match, now: dt.date, us: bool) -> dt.date | None:
    g = m.groups()
    try:
        if g[0]: d, mo, y = int(g[0]), MONTHS[g[1].lower()], g[2]
        elif g[3]: d, mo, y = int(g[4]), MONTHS[g[3].lower()], g[5]
        elif g[6]: return dt.date(int(g[6]), int(g[7]), int(g[8]))
        else:
            a, b, y = int(g[9]), int(g[10]), g[11]
            d, mo = (b, a) if (us and a <= 12) or b > 12 else (a, b)
        if y:
            return dt.date(int(y) + (2000 if len(y) == 2 else 0), mo, d)
        day = dt.date(now.year, mo, d)
        return day if day >= now - dt.timedelta(days=60) else dt.date(now.year + 1, mo, d)
    except ValueError:
        return None


def clock_of(m: re.Match) -> str:
    if m.group(6): return "12:00"
    if m.group(1):
        h, mi = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0), int(m.group(2) or 0)
        return f"{h:02d}:{mi:02d}" if mi < 60 else ""
    return f"{int(m.group(4)):02d}:{m.group(5)}"


def sentences(text: str) -> list[str]:
    text = re.sub(r"\b(\d{1,2})\.(\d\d)\s*(am|pm)\b", r"\1:\2\3", text, flags=re.I)
    flat = re.sub(r"[ \t]+", " ", text)
    parts = re.split(r"\n\s*\n|\n(?=\s*[-•*])|(?<=[.!?])\s+(?=[A-Z£$€])", flat)
    return [re.sub(r"\s+", " ", p).strip(" -•*") for p in parts if p.strip()]


def step(day: dt.date, every: str, of: int) -> dt.date:
    """The next payment day. "The 31st" means the last day of a shorter month."""
    if every == "week":
        return day + dt.timedelta(days=7)
    n = day.year * 12 + day.month - 1 + {"month": 1, "quarter": 3, "year": 12}[every]
    y, m = n // 12, n % 12 + 1
    last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(y, m, min(of, last))


def short(s: str, n: int = 70) -> str:
    s = re.sub(r"^(please|kindly|remember to|don'?t forget to|you (?:need|must) (?:to )?)\s+", "", s.strip(), flags=re.I)
    s = re.sub(r"\s+", " ", s).rstrip(".!")
    if len(s) > n:
        s = s[:n].rsplit(" ", 1)[0] + "…"
    return s[:1].upper() + s[1:]


def is_junk(sender: str, subject: str, text: str) -> bool:
    return bool(JUNK.search(text)) and bool(SELL.search(subject + " " + text))


def letter(world: Rehearsal, subject: str, text: str, now: dt.datetime, source: str = "", us: bool = False, calendar: str = "desk") -> dict:
    """Propose what a letter asks for. Returns a tally of what was found."""
    subject = re.sub(r"^\s*(re|fwd?|fw):\s*", "", subject or "", flags=re.I).strip() or "Letter"
    seen, found, today = set(), defaultdict(int), now.date()
    known = {(e["title"].lower(), e["start"][:10]) for e in world.list(calendar, "event")}
    for d in world.list("desk", "bill"): seen.add(("had", "bill", d["title"], d["due"]))
    for t in world.list("desk", "task"): seen.add(("had", "task", t["title"], t["due"]))
    for i in world.list("desk", "item"): seen.add(("had", "item", i["title"], i["for"]))
    def add(kind, fields, why, tally):
        mark = ("had", kind, fields["title"], fields.get("due", "") if kind != "item" else fields["for"])
        if mark in seen:
            found["already"] += 1
            return
        seen.add(mark)
        world.change("create", f"desk:{kind}", fields, why)
        found[tally] += 1
    lead = re.match(r"\s*" + re.escape(subject) + r"\s*\n", text)
    for s in sentences(text[lead.end():] if lead and text[lead.end():].strip() else text):
        dates = [(m, d) for m in DATES.finditer(s) if (d := date_of(m, today, us))]
        cash = MONEY.search(s)
        for i, (m, d) in enumerate(dates):
            if d < today or d > today + dt.timedelta(days=550):
                found["past"] += d < today
                continue
            before = s[max(0, m.start() - 45):m.start()]
            late = LAST.search(before) or (i == 0 and re.match(r"\s*(is the deadline|at the latest)", s[m.end():], re.I))
            clock = next((clock_of(c) for c in CLOCK.finditer(s) if not DATES.search(c.group(0))), "")
            if late and cash and re.search(r"\b(due|pay|bill|invoice|balance|amount|total|cost)", s, re.I):
                key = ("bill", d, cash.group(0))
                if key not in seen:
                    seen.add(key)
                    add("bill", {"title": subject, "amount": float(cash.group(2).replace(",", "") + (cash.group(3) or "")), "currency": cash.group(1), "due": d.isoformat()}, f"It says: {short(s, 120)}", "bills")
            elif late:
                key = ("task", d)
                if key not in seen:
                    seen.add(key)
                    lead = re.sub(r"\s*\b(by|before|no later than)\s*(on\s+)?((mon|tues|wednes|thurs|fri|satur|sun)day,?\s*)?$", "", s[:m.start()].strip(), flags=re.I)
                    add("task", {"title": short(lead or s), "due": d.isoformat(), "notes": f"For: {subject}"}, f"It says: {short(s, 120)}", "deadlines")
            elif ("event", d) not in seen and (clock or not cash):
                seen.add(("event", d))
                if (subject.lower(), d.isoformat()) in known:
                    found["already"] += 1
                    continue
                times = [clock_of(c) for c in CLOCK.finditer(s)]
                start = times[0] if times else "09:00"
                end = times[1] if len(times) > 1 and times[1] > start else f"{min(int(start[:2]) + 1, 23):02d}:{start[3:]}"
                world.change("create", f"{calendar}:event", {"title": subject, "start": f"{d} {start}", "end": f"{d} {end}"},
                             f"It says: {short(s, 120)}" + ("" if times else " No time is given, so I guessed 9 o'clock."))
                found["dates"] += 1
        b = BRING.search(s)
        if b and not re.search(r"\b(back|together|forward)\b", b.group(1)):
            for thing in re.split(r",|\band\b|&", b.group(1)):
                thing = re.sub(r"^(a|an|the|some|their|your)\s+", "", thing.strip(), flags=re.I)
                thing = re.split(r"\b(?:on|for|with them|to school|by|before)\b", thing)[0].strip()
                if 2 < len(thing) < 40 and ("item", thing.lower()) not in seen:
                    seen.add(("item", thing.lower()))
                    add("item", {"title": thing[:1].upper() + thing[1:], "for": subject}, f"It says: {short(s, 120)}", "things to get")
        elif ASKS.search(s) and not dates and not re.search(r"\bif you\b|\bif (?:this|that|there)\b", s, re.I) and re.search(r"\b(sign|call|ring|confirm|complete|fill in|contact|renew|send|return|register|book)\b", s, re.I):
            if ("ask", s) not in seen:
                seen.add(("ask", s))
                add("task", {"title": short(s), "notes": f"For: {subject}"}, "It asks you to", "requests")
    return dict(found)


def tell(found: dict, subject: str) -> str:
    one = {"bills": "bill", "deadlines": "deadline", "dates": "date", "things to get": "thing to get", "requests": "request"}
    parts = [f"{n} {k if n != 1 else one[k]}" for k, n in found.items() if n and k in one]
    said = f"I found {', '.join(parts[:-1]) + ' and ' if len(parts) > 1 else ''}{parts[-1]}." if parts else "I couldn't find a date, a bill or a request in this."
    if found.get("past"): said += " I skipped dates that have passed."
    if found.get("already"): said += " Some of it is already in your calendar."
    return said + (" Check them against the original." if parts else "")


# -- bank statements ---------------------------------------------------------------------
EVERY = (("week", 7, 1), ("month", 30.4, 4), ("quarter", 91, 7), ("year", 365, 12))


def statement(world: Rehearsal, text: str, us: bool, now: dt.datetime) -> str:
    """Find what goes out regularly, and what has quietly gone up."""
    for mark in ",;\t":
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=mark) if any(c.strip() for c in r)]
        top = next((i for i, r in enumerate(rows[:15]) if any(re.search(r"date", c, re.I) for c in r) and len(r) > 2), None)
        if top is not None: break
    if top is None:
        raise Refused("I need a statement with a row of headings that includes a date")
    head = [c.strip().lower() for c in rows[top]]
    def col(*names): return next((i for n in names for i, h in enumerate(head) if re.search(n, h)), None)
    when, what = col(r"^(transaction |posting |posted )?date", r"date"), col(r"descr|merchant|payee|name|details|narrative|reference|memo")
    out, amount = col(r"debit|paid out|money out|withdraw"), col(r"^amount|amount|value")
    if what is None or (out is None and amount is None):
        raise Refused("I couldn't tell which columns hold the description and the amount")
    def money(c):
        c = c.strip()
        neg = c.startswith("(") or c.startswith("-") or c.endswith("-")
        n = re.sub(r"[^\d.,]", "", c)
        n = n.replace(".", "").replace(",", ".") if re.search(r",\d\d$", n) else n.replace(",", "")
        try: return -float(n) if neg else float(n)
        except ValueError: return None
    spent, sign, symbol = [], [], (re.search(r"[£$€]", text) or [""])[0]
    for r in rows[top + 1:]:
        if len(r) <= max(when, what, out or 0, amount or 0): continue
        m = DATES.search(r[when])
        d = m and date_of(m, now.date(), us)
        v = money(r[out]) if out is not None and r[out].strip() else money(r[amount]) if amount is not None and out is None else None
        if d and v:
            spent.append((d, r[what].strip(), v))
            sign.append(v < 0)
    if not spent:
        raise Refused("I couldn't read any payments in that file")
    if out is None and any(sign):  # negatives are money going out
        spent = [(d, w, -v) for d, w, v in spent if v < 0]
    groups = defaultdict(list)
    for d, w, v in sorted((d, w, abs(v)) for d, w, v in spent):
        name = re.sub(r"\b(card payment( to)?|direct debit|dd|pos|purchase|payment to|recurring|visa|debit card)\b|[*#]\S*|\b\d{2,}\S*|\.com\b.*", " ", w, flags=re.I)
        groups[re.sub(r"[^a-z& ]+", " ", name.lower()).strip()[:24]].append((d, w, v))
    total, count, rises = 0.0, 0, []
    for name, pays in sorted(groups.items()):
        days = sorted({d for d, *_ in pays})
        if not name or len(days) < 3: continue
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        for every, length, slack in EVERY:
            if all(abs(g - length) <= slack for g in gaps):
                values = [v for *_, v in pays]
                changes = sum(abs(a - b) > 0.005 for a, b in zip(values, values[1:]))
                steady = re.search(r"gas|electric|energy|power|water|phone|mobile|broadband|council|insurance", name)
                if max(values) > 1.6 * min(values) or (changes > len(values) / 3 and not steady): break  # shopping, not a subscription
                last, first = values[-1], values[0]
                due = days[-1]
                while due <= now.date(): due = step(due, every, days[-1].day)
                title = " ".join(x.capitalize() for x in name.split())
                rise = last > first * 1.02
                if rise: rises.append(f"{title} went from {symbol}{first:.2f} to {symbol}{last:.2f}")
                world.change("create", "desk:bill", {"title": title, "amount": last, "currency": symbol, "due": due.isoformat(), "every": every},
                             f"Paid {len(pays)} times, every {every}." + (f" It went up from {symbol}{first:.2f}." if rise else ""))
                total += last * 365 / length / 12
                count += 1
                break
    if not count:
        return f"I read {len(spent)} payments and none of them repeats regularly. A longer statement, three months or more, works best."
    return f"{count} regular {'payment' if count == 1 else 'payments'}, about {symbol}{total:,.0f} a month in all." + (f" {'. '.join(rises[:3])}." if rises else "")


# -- calendar files -----------------------------------------------------------------------
def calendar_file(world: Rehearsal, text: str, now: dt.datetime, target: str, zone) -> str:
    text = re.sub(r"\r?\n[ \t]", "", text)
    have = {(e["title"].lower(), e["start"]) for e in world.list(target, "event")}
    added = old = 0
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        got = {}
        for line in block.splitlines():
            if ":" in line:
                left, value = line.split(":", 1)
                got.setdefault(left.split(";")[0].upper(), (left, value))
        def stamp(name):
            if name not in got: return None, False
            left, v = got[name]
            m = re.match(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)(Z?))?", v.strip())
            if not m: return None, False
            if not m.group(4): return dt.datetime(*map(int, m.groups()[:3]), 9), True
            t = dt.datetime(*map(int, m.groups()[:6]))
            if m.group(7) and zone: t = t.replace(tzinfo=dt.timezone.utc).astimezone(zone).replace(tzinfo=None)
            return t, False
        start, whole = stamp("DTSTART")
        if not start: continue
        end = (stamp("DTEND")[0] if not whole else None) or start + dt.timedelta(hours=1)
        title = re.sub(r"\\([,;nN\\])", lambda m: " " if m.group(1) in "nN" else m.group(1), got.get("SUMMARY", ("", "Untitled"))[1]).strip()
        if end < now or (title.lower(), f"{start:%Y-%m-%d %H:%M}") in have:
            old += 1
            continue
        if added < 100:
            world.change("create", f"{target}:event", {"title": title, "start": f"{start:%Y-%m-%d %H:%M}", "end": f"{end:%Y-%m-%d %H:%M}"}, "All day" if whole else "From the calendar file")
            added += 1
    if not added and not old:
        raise Refused("There are no events in that calendar file")
    return f"{added} upcoming {'event' if added == 1 else 'events'}." + (f" I left out {old} that are over or already there." if old else "") + (" Repeating events appear once." if "RRULE" in text else "")
