"""The letters you've given him, kept so you can ask about them.

Pinecone finds the likely passages by words and by meaning, and its reranker picks the ones
that answer. Your own dates, bills and lists are put to the same reranker. Nothing is made up:
an answer is always a line from something of yours. Without Pinecone, words alone are matched.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import time

from . import reader, say
from .memory import MemoryError_
from .mind import similar

ANSWERS = 0.004   # the reranker's score for "this answers it", measured on real questions
A_DAY = 40        # questions a home may put to the reranker each day; after that, plain search
EMPTY = set("what when where who which how why did does do is are was were has have can could will would should we i my our me you the a an of for to in on at it there any much many need get got".split())


def passages(title: str, text: str) -> list[str]:
    """A sentence or two each, so an answer is short enough to read at a glance."""
    out: list[str] = []
    for s in reader.sentences(text):
        if len(s) < 4: continue
        if out and (len(out[-1]) < 60 or len(s) < 25) and len(out[-1]) + len(s) < 240: out[-1] += (" " if re.search(r"[.!?:]$", out[-1]) else ". ") + s
        else: out.append(s[:600])
    return out[:80]


def keep(m, title: str, text: str) -> str:
    _id = "pp-" + hashlib.sha256(re.sub(r"\s+", " ", text).strip().lower().encode()).hexdigest()[:12]
    if not text.strip() or m.journal.get(f"papers/{_id}"):
        return _id
    m.journal.set(f"papers/{_id}", {"id": _id, "title": title, "text": text[:60_000], "at": time.time()})
    for n, p in enumerate(passages(title, text)):
        m.mind.remember("paper", f"{title}: {p}", said=p, title=title, paper=_id, n=n)
    return _id


def listed(m) -> list[dict]:
    rows = [m.journal.get(n) for n in m.journal.names("papers/")]
    return sorted(({k: r[k] for k in ("id", "title", "at")} for r in rows), key=lambda r: -r["at"])


def forget(m, _id: str) -> None:
    for r in m.mind.all("paper"):
        if r["paper"] == _id: m.mind.forget("paper", r["id"])
    m.journal.drop(f"papers/{_id}")


WHEN = re.compile(r"\b(today|tonight|tomorrow|this week|next week|this weekend|this month|next month|coming up|(?:on )?(?:this |next )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b", re.I)
WHAT = re.compile(r"^(?:so )?(?:what(?:'?s|’s| is| do i have| do we have| have (?:i|we) got| are we doing| am i doing)?|anything|do (?:i|we) have anything|am i|are we)\b.{0,30}?\b(on|due|happening|planned|coming up|doing|have|got|to do|to pay|bills?|tasks?|free|busy)\b", re.I)


def agenda(m, q: str) -> dict | None:
    """"What's on this week?" has an exact answer, so it gets one."""
    if not WHAT.search(q) or len(q) > 70 or re.search(r"\b(list|shopping|menu|bring|wear|for|about)\b", q, re.I):
        return None
    today, hit = m.clock().date(), WHEN.search(q)
    span, name = (today, today + dt.timedelta(days=13)), "in the next two weeks"
    if hit:
        w = hit.group(1).lower()
        monday = today - dt.timedelta(days=today.weekday())
        if w in ("today", "tonight"): span, name = (today, today), "today"
        elif w == "tomorrow": span, name = (today + dt.timedelta(days=1),) * 2, "tomorrow"
        elif w == "this week": span, name = (today, today + dt.timedelta(days=6)), "in the next seven days"  # on a Saturday, "this week" still means the days ahead
        elif w == "next week": span, name = (monday + dt.timedelta(days=7), monday + dt.timedelta(days=13)), "next week"
        elif w == "this weekend": span, name = (max(today, monday + dt.timedelta(days=5)), monday + dt.timedelta(days=6)), "this weekend"
        elif w == "this month": span, name = (today, say.following(today.replace(day=1), "month") - dt.timedelta(days=1)), "this month"
        elif w == "next month": first = say.following(today.replace(day=1), "month"); span, name = (first, say.following(first, "month") - dt.timedelta(days=1)), "next month"
        elif hit.group(2):
            d = today + dt.timedelta(days=(say.DAYS.index(hit.group(2).lower()) - today.weekday()) % 7); span, name = (d, d), f"on {say.day(d, m.us)}"
    a, b, rows, desk = span[0].isoformat(), span[1].isoformat(), [], m.apps["desk"]
    money = re.search(r"\b(bills?|pay)\b", q, re.I)
    if not money:
        events = desk.list("event") + (m.apps["calendar"].list("event") if "calendar" in m.apps else [])
        rows += [{"when": e["start"][:10], "time": e["start"][11:], "kind": "event", "title": e["title"], "note": e.get("place", "")} for e in events if e["start"][:10] <= b and e["end"][:10] >= a]
        rows += [{"when": t["due"], "time": t.get("time", ""), "kind": "task", "title": t["title"], "note": ""} for t in desk.list("task") if not t["done"] and t["due"] and (a <= t["due"] <= b or t["due"] < a == today.isoformat())]
        for p in desk.list("person"):
            for y in {span[0].year, span[1].year}:
                try: d = dt.date(y, int(p["birthday"][-5:-3]), int(p["birthday"][-2:])).isoformat()
                except ValueError: continue
                if a <= d <= b: rows.append({"when": d, "time": "", "kind": "person", "title": f"{p['name']}'s birthday", "note": ""})
    rows += [{"when": x["due"], "time": "", "kind": "bill", "title": x["title"], "note": f"{x['currency']}{x['amount']:.2f}"} for x in desk.list("bill") if not x["paid"] and x["due"] and (a <= x["due"] <= b or x["due"] < a == today.isoformat())]
    return {"question": q, "answers": [], "how": "yours", "papers": 1, "agenda": sorted(rows, key=lambda r: (r["when"], r["time"] or "~")), "name": name, "money": bool(money)}


def yours(m) -> list[dict]:
    """Your dates, tasks, bills, people and lists, each as a sentence."""
    out, desk, today = [], m.apps["desk"], m.clock().date().isoformat()
    def day(iso): return say.day(iso, m.us)
    def add(text, kind, title, ref=""): out.append({"text": text, "said": text, "kind": kind, "title": title, "ref": ref})
    events = desk.list("event")
    if "calendar" in m.apps:
        try: events = events + m.apps["calendar"].list("event")
        except Exception: pass  # your calendar being away shouldn't stop him answering
    for e in sorted(events, key=lambda e: e["start"]):
        if e["end"][:10] >= today:
            same = e["start"][:10] == e["end"][:10]
            add(f"{e['title']} is on {day(e['start'])}, {say.clock(e['start'][11:])} to {say.clock(e['end'][11:])}" + (f" at {e['place']}" if e.get("place") else "") + "." if same else f"{e['title']} is from {day(e['start'])} to {day(e['end'])}.", "date", e["title"], e["ref"])
    for t in desk.list("task"):
        if not t["done"]: add(f"To do: {t['title']}" + (f", by {day(t['due'])}" if t["due"] else "") + (f", every {t['every']}" if t.get("every") else "") + ".", "task", t["title"], t["ref"])
    for b in desk.list("bill"):
        if not b["paid"]: add(f"{b['title']} costs {b['currency']}{b['amount']:.2f}" + (f" every {b['every']}" if b["every"] else "") + (f", due {day(b['due'])}" if b["due"] else "") + ".", "bill", b["title"], b["ref"])
    for p in desk.list("person"):
        if p["birthday"]:
            d = dt.date.fromisoformat("2028-" + p["birthday"][-5:])
            add(f"{p['name']}'s birthday is " + (f"{d:%B} {d.day}" if m.us else f"{d.day} {d:%B}") + (f" {p['birthday'][:4]}" if len(p["birthday"]) > 5 else "") + ".", "birthday", p["name"], p["ref"])
    for n in desk.list("note"): add(f"{n['title']}: {n['text']}"[:600], "note", n["title"], n["ref"])
    items = [i["title"] for i in desk.list("item") if not i["got"]]
    if items: add("On the shopping list: " + ", ".join(items[:60]) + ".", "list", "Shopping")
    return out


def _plain(q: str, texts: list[str]) -> list[float]:
    words = " ".join(w for w in re.findall(r"[\w'’]+", q.lower()) if w not in EMPTY)
    return similar(words, texts) if words else [0.0] * len(texts)


def ask(m, question: str) -> dict:
    q = " ".join(question.split())[:300]
    if plan := agenda(m, q):
        return plan
    papers = {r["id"]: {"text": r["text"], "said": r["said"], "kind": "paper", "title": r["title"], "paper": r["paper"], "at": r["at"]} for r in m.mind.all("paper")}
    picked = {i for s, i in sorted(zip(_plain(q, [p["text"] for p in papers.values()]), papers), reverse=True)[:10] if s > 0}
    how, cloud = "words", m.mind.cloud if m.mind.online else None
    if cloud and papers:
        try:
            picked |= {d["_id"] for d in cloud.like(m.mind.scope + "paper", q) if d["_id"] in papers}
        except MemoryError_ as e:
            m.mind.trouble = str(e)
    rows = yours(m)[:60] + [papers[i] for i in picked]
    scores, today = None, m.clock().date().isoformat()
    spent = m.journal.get("asked") or {}
    if cloud and len(rows) > 1 and spent.get(today, 0) < A_DAY:
        scores = cloud.rerank(q, [{"error": r["text"]} for r in rows])
        if scores is not None:
            how = "meaning"
            m.journal.set("asked", {today: spent.get(today, 0) + 1})
    least = ANSWERS
    if scores is None:
        scores, least = _plain(q, [r["text"] for r in rows]), 0.12
    best = max(scores, default=0)
    good = sorted((r for r in ({**r, "score": round(s, 4)} for r, s in zip(rows, scores)) if r["score"] >= max(least, best * 0.1)), key=lambda r: -r["score"])
    out, seen = [], set()
    for r in good:
        if r["said"] not in seen:
            seen.add(r["said"])
            out.append({k: v for k, v in r.items() if k != "text"})
    return {"question": q, "answers": out[:4], "how": how, "papers": len(listed(m))}
