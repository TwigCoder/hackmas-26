from __future__ import annotations

import datetime as dt
import re
import time

from . import ai, outside, papers, say, whole
from . import money as spending
from .ai import Away
from .world import Refused

MORE = re.compile(r"(?i)(?:and|what about|how about|what if|with|or|but|so)\b")
CLAIM = re.compile(
    r"(?i)\bwho pays\b|\bcovered\b|\bwarrant(?:y|ies)\b|\binsur(?:ance|ed)\b|\bclaim\b|\bowed?\b.*\bback\b|\b(?:get|claim) (?:my |the |any )?money back\b|\brefund\b|\breimburse|\b(?:broke|broken|cracked|stolen?|robbed|theft|stopped working|damaged|leak(?:ed|ing)?|cancell?ed on me|flight (?:was |got )?(?:cancell?ed|delayed))\b"
)
USUAL = [
    (
        r"\b(phone|laptop|tablet|tv|washer|dryer|fridge|dishwasher|headphones|console|warrant|broke|broken|cracked|stopped working)",
        [
            ("The warranty", "In the box, or on the maker’s website"),
            ("The receipt or order email", "Shows the date you bought it"),
            ("Your credit card’s benefits guide", "Your card’s website. Many cards cover damage"),
        ],
    ),
    (
        r"\b(stolen|theft|burgl|insur|flood|leak)",
        [
            ("Your home or renters insurance policy", "Your insurer’s website, under documents"),
            ("Your credit card’s benefits guide", "Your card’s website"),
        ],
    ),
    (
        r"\b(flight|airline|hotel|trip|luggage|baggage)",
        [
            ("The booking confirmation", "In your email"),
            ("Your travel insurance policy", "Your insurer’s website"),
            ("The airline’s or hotel’s conditions", "Linked from the booking"),
        ],
    ),
    (
        r"\b(lease|rent|landlord|deposit|move out|tenant|pets?|sublet)",
        [
            ("Your lease", "The copy you signed, often in your email"),
            ("The building’s house rules", "From your landlord"),
        ],
    ),
    (
        r"\b(school|class|exam|midterm|homework|grade|professor|teacher|syllabus|late work)",
        [
            ("The syllabus or class handbook", "The course page"),
            ("The latest email from the teacher", "In your email"),
        ],
    ),
    (
        r"\b(gym|membership|subscription|cancel)",
        [("The membership agreement", "In the email from when you joined")],
    ),
    (
        r"\b(doctor|dentist|vet|medicine|prescription|clinic|copay)",
        [
            ("The letter or visit summary", "From the clinic, or its website"),
            ("Your insurance card or plan summary", "Your insurer’s website"),
        ],
    ),
    (
        r"\b(car|tires?|mot|oil change|mileage)",
        [
            ("The service book or last service invoice", "In the glovebox"),
            ("Your car insurance policy", "Your insurer’s website"),
        ],
    ),
    (
        r"\b(job|work|vacation|pto|holiday|sick (?:day|leave)|pay(?:slip|check)|notice period)",
        [
            ("Your contract or staff handbook", "From HR"),
            ("Your latest pay stub", "Your payroll website"),
        ],
    ),
    (
        r"\b(tax|w-?2|1099|refund)",
        [("The tax form or notice", "In the post or your account online")],
    ),
    (
        r"\b(open|close|hours|bin|trash|recycling|collection)",
        [("A photo of the sign or leaflet", "Any photo with the times on it")],
    ),
]


def needs(m, q: str) -> list[dict]:
    if m.brain.on:
        try:
            return m.brain.needs(q, [p["title"] for p in papers.listed(m)[:30]])
        except Away:
            pass
    out = []
    for p, rows in USUAL:
        if re.search(p, q, re.I):
            out += [{"what": a, "where": b} for a, b in rows if a not in [x["what"] for x in out]]
    return out[:4]


def add(m, files: list[dict]) -> list[str]:
    ids = []
    for f in files[:8]:
        text, _ = ai.orders(str(f.get("text") or "")[:60_000])
        name = " ".join(str(f.get("name") or "").split())[:80]
        if len(text.strip()) < 15:
            continue
        name = re.sub(r"\.\w{2,5}$", "", name)
        first = next((line.strip() for line in text.splitlines() if len(line.strip()) > 3), "")
        if not name or re.match(
            r"(?i)pasted|photo|img|image|scan|screenshot|dsc|document|untitled|\d", name
        ):
            name = first[:60] or "Something you added"
        ids.append(papers.keep(m, name, text))
    return list(dict.fromkeys(ids))


def _figs(s: str) -> set[str]:
    return ai.numbers(s)


def _in(v: float, figs: set[str]) -> bool:
    return v > 0 and f"{v:.2f}".rstrip("0").rstrip(".") in figs


def money(got: dict, q: str, lines: str, symbol: str) -> tuple[str, float]:

    def n(k):
        try:
            return round(float(got.get(k) or 0), 2)
        except (TypeError, ValueError):
            return 0.0

    cost, less, most = n("cost"), n("excess"), n("limit")
    if (
        not _in(cost, _figs(q) | _figs(lines))
        or less
        and not _in(less, _figs(lines))
        or most
        and not _in(most, _figs(lines))
    ):
        return "", 0
    back = round(min(cost - less, most or cost), 2)

    def f(v):
        return f"{symbol}{v:,.2f}".removesuffix(".00")

    if back <= 0:
        return f"Not worth claiming. You pay the first {f(less)}, and this cost {f(cost)}.", 0
    if not less and not most:
        return "", back
    return f"Up to {f(back)} back: {f(cost)}" + (
        f", less the first {f(less)} you pay" if less else ""
    ) + (f", and they stop at {f(most)}" if most and cost - less > most else "") + ".", back


def deadline(got: dict, lines: str, today: dt.date) -> dt.date | None:
    try:
        n, start = int(got.get("days") or 0), ai._date(got.get("since"))
    except (TypeError, ValueError):
        return None
    return (
        start + dt.timedelta(days=n)
        if 0 < n < 1100 and start and start <= today and str(n) in _figs(lines)
        else None
    )


FACTS = {
    "excess": r"deductible|excess|you pay|first|responsib",
    "limit": r"up to|most|maximum|limit|at most|no more than",
    "days": r"within|days (?:of|from|after)|no later|notify|claim",
}


def said_so(got: dict, text: str) -> list[str]:
    out = []
    for s in [
        x
        for line in text.split("\n")
        for x in re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)
        if x.strip()
    ]:
        for k, words in FACTS.items():
            try:
                v = float(got.get(k) or 0)
            except (TypeError, ValueError):
                continue
            if (
                v
                and _in(v, _figs(s))
                and re.search(rf"(?i)\b(?:{words})", s)
                and s.strip() not in out
            ):
                out.append(s.strip())
    return out[:4]


def look(m, q: str, ids: list[str]) -> dict | None:
    """Find who is responsible for a cost and draft the claim."""
    kept = [p for i in ids if (p := m.journal.get(f"papers/{i}"))]
    if not m.brain.on or not kept:
        return None
    try:
        got = m.brain.weigh(q, kept)
    except Away:
        return None
    points = []
    for x in got.get("points") or []:
        if not isinstance(x, dict):
            continue
        n = x.get("paper")
        quote = ai._clean(x.get("quote"), 400)
        if (
            not isinstance(n, int)
            or not 0 < n <= len(kept)
            or len(ai._flat(quote)) < 6
            or ai._flat(quote) not in ai._flat(kept[n - 1]["text"])
        ):
            continue
        says = ai._clean(x.get("says"), 200)
        points.append(
            {
                "title": kept[n - 1]["title"],
                "paper": kept[n - 1]["id"],
                "quote": quote,
                "says": says if ai.grounded(says, kept[n - 1]["text"], q) else "",
                "helps": x.get("helps") if x.get("helps") in ("yes", "no") else "",
            }
        )
    points = [
        p
        for p in points
        if not re.search(
            r"(?i)\b(?:not mention|doesn[’']t mention|says? nothing|nothing about|no information|unrelated)\b",
            p["says"],
        )
    ]
    if got.get("known") is not True or not points:
        return None
    if best := next((p for p in points if p["helps"] == "yes"), None):
        extra = [
            s
            for s in said_so(got, next(k["text"] for k in kept if k["id"] == best["paper"]))
            if ai._flat(s)
            not in ai._flat(" ".join(p["quote"] for p in points if p["paper"] == best["paper"]))
        ]
        if extra:
            best["quote"] = (best["quote"] + " " + " ".join(extra))[:700]
    lines = " ".join(p["quote"] for p in points)
    today = m.clock().date()
    sums, back = money(
        got,
        q,
        " ".join(p["quote"] for p in points if p["helps"] != "no"),
        say.symbol_in(q, lines) or ("$" if m.us else "£"),
    )
    end = deadline(got, lines, today)
    said = ai._clean(got.get("answer"), 500)
    if not said or not ai.grounded(said, q, *(p["text"] for p in kept), ai.week(m.clock())):
        said = points[0]["quote"]
    good = any(p["helps"] == "yes" for p in points)
    return {
        "said": said[:1].upper() + said[1:],
        "sums": sums,
        "points": points[:6],
        "claim": bool(CLAIM.search(q)) and good and not sums.startswith("Not worth"),
        "by": end.isoformat() if end and good else "",
        "late": bool(end and end < today),
    }


def ask(m, q: str, files: list[dict]) -> dict:
    new = add(m, files)
    if files and not new:
        raise Refused(
            "I couldn’t find any words in that. Try a clearer photo, or paste the words in."
        )
    return answer(m, q, new)


def likely(m, q: str, n: int = 4) -> list[str]:
    rows = m.mind.all("paper")
    if not rows:
        return []
    marks = papers._plain(q, [r["text"] for r in rows])
    best = {}
    for s, r in zip(marks, rows, strict=False):
        best[r["paper"]] = max(best.get(r["paper"], 0), s)
    ids = [k for k, v in sorted(best.items(), key=lambda x: -x[1]) if v > 0.05][:n]
    if m.mind.cloud and m.mind.online:
        by = {x["id"]: x["paper"] for x in rows}
        ids += [by[d["_id"]] for d in m.mind.find("paper", q) if d["_id"] in by]
    if CLAIM.search(q):
        ids += [
            r["paper"]
            for r in rows
            if re.search(
                r"(?i)\b(?:warrant\w*|policy|cover\w*|deductible|excess|guide to benefits|benefits guide|refund\w*|accidental)\b",
                r["text"],
            )
        ]
    return list(dict.fromkeys(ids))[: n + 2]


def answer(m, q: str, new: list[str]) -> dict:
    asked = q
    q = m.plainly(q)
    got = _answer(m, q, new)
    return {**got, "question": asked} if q != asked else got


def _answer(m, q: str, new: list[str]) -> dict:
    if near := outside.nearby(m, q):
        return near
    last, m.asked = getattr(m, "asked", None), (time.time(), q)
    if not new and last and time.time() - last[0] < 900 and MORE.match(q) and len(q.split()) < 12:
        m.asked = (time.time(), f"{last[1]} {q}"[-400:])
        if got := whole.answer(m, m.asked[1]):
            return {**got, "question": q}
        if m.brain.spent or m.brain.on and time.time() - getattr(m, "late", 0) < 5:
            return {
                "question": q,
                "told": m.brain.sorry(),
                "answers": [],
                "related": [],
                "how": "words",
                "papers": 0,
            }
    got = (
        look(m, q, list(dict.fromkeys([*new, *likely(m, q)]))[:8])
        if new or CLAIM.search(q)
        else None
    )
    if got:
        return {
            "question": q,
            "answers": [],
            "related": [],
            "how": "ai",
            "papers": len(papers.listed(m)),
            "solved": got,
        }
    if (
        not new
        and whole.CROSS.search(q)
        and not papers.exact(m, q)
        and not spending.answer(m, q)
        and (got := whole.answer(m, q))
    ):
        return got
    out = papers.ask(m, q)
    if not out.get("told") and not out["answers"] and "agenda" not in out:
        if not new and (got := whole.answer(m, q) or outside.answer(m, q)):
            return got
        if m.brain.spent or m.brain.on and time.time() - getattr(m, "late", 0) < 5:
            return {
                "question": q,
                "told": m.brain.sorry(),
                "answers": [],
                "related": [],
                "how": "words",
                "papers": 0,
            }
        if want := needs(m, q):
            out["need"] = want
    if new:
        out["looked"] = len(new)
    return out
