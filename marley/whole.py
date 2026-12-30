from __future__ import annotations

import ast
import datetime as dt
import operator
import re
import time

from . import know, money, say, ties
from .ai import SAFE, Away, _clean, arr, grounded, numbers, obj, txt, week

OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def letters(m, q: str, most: int = 12) -> list[dict]:
    from . import papers

    rows = m.mind.all("paper")
    if not rows:
        return []
    marks = papers._plain(q, [r["text"] for r in rows])
    best = [r for s, r in sorted(zip(marks, rows, strict=False), key=lambda x: -x[0]) if s > 0.03][
        :most
    ]
    if m.mind.cloud and m.mind.online:
        near = {d["_id"] for d in m.mind.find("paper", q)}
        best = [
            *(meant := [r for r in rows if r["id"] in near][: most // 2]),
            *(r for r in best if r not in meant),
        ][:most]
    return [
        {
            "text": r["text"],
            "said": r["said"],
            "kind": "paper",
            "title": r["title"],
            "paper": r["paper"],
            "ref": "",
        }
        for r in best
    ]


def lines(m, q: str = "") -> list[dict]:
    """Collect the facts needed to answer a question."""
    desk, now, us, out = m.apps["desk"], m.clock(), m.us, []
    today = now.date()

    def add(text, kind, title="", ref=""):
        out.append({"text": text, "said": text, "kind": kind, "title": title, "ref": ref})

    for e in say.expand(desk.list("event"), today, today + dt.timedelta(days=60))[:90]:
        add(
            f"{e['title']} is on {say.day(e['start'][:10], us)}"
            + (
                ", all day"
                if e.get("allday")
                else f", {say.clock(e['start'][11:])} to {say.clock(e['end'][11:])}"
            )
            + (f" at {e['place']}" if e.get("place") else "")
            + ".",
            "date",
            e["title"],
            e["ref"],
        )
    for t in [t for t in desk.list("task") if not t["done"]][:50]:
        add(
            f"To do: {t['title']}"
            + (
                f", {'overdue since' if t['due'] < str(today) else 'by'} {say.day(t['due'], us)}"
                if t["due"]
                else ", any time"
            )
            + ".",
            "task",
            t["title"],
            t["ref"],
        )
    for b in [b for b in desk.list("bill") if not b["paid"]][:40]:
        add(
            f"{b['title']} costs {b['currency']}{b['amount']:,.2f}"
            + (f" every {b['every']}" if b.get("every") else "")
            + (
                f", {'overdue since' if b['due'] < str(today) else 'due'} {say.day(b['due'], us)}"
                if b["due"]
                else ""
            )
            + ".",
            "bill",
            b["title"],
            b["ref"],
        )
    for p in [p for p in desk.list("person") if p["birthday"]][:40]:
        add(
            f"{p['name']}’s birthday is {dt.date(2000, int(p['birthday'][-5:-3]), int(p['birthday'][-2:])):%B %d}.",
            "birthday",
            p["name"],
            p["ref"],
        )
    for f in know.rows(m)[-60:]:
        add(f"About {'you' if f['who'] == know.YOU else f['who']}: {f['said']}.", "fact", f["who"])
    held = ties.goes_with(m)
    left = {i["ref"]: i["title"] for i in desk.list("item") if not i["got"]}
    for ref, refs in held.items():
        if (e := desk.read(ref)) and (some := [left.pop(r) for r in refs if r in left]):
            add(f"Still to buy for {e['title']}: " + "; ".join(some[:40]) + ".", "list", "Shopping")
    if left:
        add(
            "Still to buy, not for anything in particular: "
            + "; ".join(list(left.values())[:50])
            + ".",
            "list",
            "Shopping",
        )
    for n in desk.list("note")[:20]:
        add(f"Note, {n['title']}: {(n.get('text') or '')[:200]}", "note", n["title"], n["ref"])
    s = money.summary(m)
    month = s["months"].get(f"{today:%Y-%m}")
    if month:
        add(
            f"Spent this month: {s['symbol']}{month['total']:,.2f}, made up of "
            + ", ".join(f"{g} {s['symbol']}{v:,.2f}" for g, v in month["groups"].items())
            + ".",
            "money",
            "Spending",
        )
    if s["budget"]:
        add(f"Monthly budget: {s['symbol']}{s['budget']:,.0f}.", "money", "Budget")
    for d in (m.journal.get("sky") or {}).get("days") or []:
        if d["day"] >= str(today):
            add(
                f"Weather on {say.day(d['day'], us)}: {d['odds']}% chance of rain, {d['lo']} to {d['hi']}.",
                "weather",
            )
    return out + (letters(m, q) if q else [])


CROSS = re.compile(
    r"(?i)\b(?:clash\w*|conflicts?|overlap\w*|miss(?:ing)?|afford|share of|half of|my half|owes?|prepared|ready for|forget(?:ting)?|can['’]?t (?:eat|have|make)|still need|left to|busiest|too much|enough time|on top of|what should i|how am i doing|worth it)\b"
)


def work_out(sum_: str, given: set[str]) -> float | None:

    def go(n):
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            if f"{n.value:.2f}".rstrip("0").rstrip(".") not in given and not (
                float(n.value).is_integer() and 0 < n.value <= 12
            ):
                raise ValueError("not a figure it was given")
            return float(n.value)
        raise ValueError("not a sum")

    try:
        v = go(ast.parse(re.sub(r"[£$€,]", "", sum_), mode="eval").body)
    except (ValueError, SyntaxError, ZeroDivisionError, RecursionError, MemoryError):
        return None
    return round(v, 2) if abs(v) < 1e9 else None


def answer(m, q: str) -> dict | None:
    if not m.brain.on or not (rows := lines(m, q)):
        return None
    try:
        got = m.brain.ask(
            f"{week(m.clock())} Answer this person's question from the numbered lines, which are everything they keep: calendar, to-dos, bills, spending, people, shopping and letters. {SAFE}\n"
            "- known: true when the lines are enough for a useful answer. For 'can I afford it', say what's owed, spent and left of the budget, and that you don't know their balance. False for general knowledge, or when what they ask about isn't there.\n"
            "- answer: one to three short sentences, answer first, speaking to them as you. When they ask what to do, choose for them: what's late or due soonest first, and say why in a few words. Never suggest something that isn't in the lines.\n"
            "- When it needs adding up, sharing or comparing, put the sum in sum using the exact figures from the lines, like 850 / 2 or 45 + 850, and write {total} in the answer where the result goes. Otherwise leave sum empty.\n"
            "- lines: the numbers of the lines you used.",
            f"Question: {q[:400]}\n<<<\n"
            + "\n".join(f"[{n}] {r['text'][:400]}" for n, r in enumerate(rows, 1))
            + "\n>>>",
            obj(
                {
                    "known": {"type": "boolean"},
                    "answer": txt(),
                    "sum": txt(),
                    "lines": arr({"type": "integer"}, 12),
                }
            ),
        )
    except Away:
        m.late = time.time()
        return None
    used = [
        rows[int(n) - 1]
        for n in got.get("lines") or []
        if isinstance(n, (int, float)) and 0 < n <= len(rows)
    ]
    said = _clean(got.get("answer"), 700)
    if got.get("known") is not True or not used or not said:
        return None
    text = " ".join(r["text"] for r in used)
    if "{total}" in said:
        v = work_out(str(got.get("sum") or ""), numbers(f"{text} {q}"))
        if v is None:
            return None
        said = re.sub(
            r"[£$€]?\{total\}",
            f"{money.symbol(m) if re.search(r'[£$€]', text) else ''}{v:,.2f}"
            if re.search(r"[£$€]", text)
            else f"{v:g}",
            said,
        )
        if not grounded(said, q, week(m.clock()), text, f"{v:.2f} {v:g} {v:,.2f}"):
            return None
    elif not grounded(said, q, week(m.clock()), text):
        return None
    return {
        "question": q,
        "told": said,
        "answers": [{k: v for k, v in r.items() if k != "text"} for r in used[:6]],
        "related": [],
        "how": "ai",
        "papers": 1,
    }
