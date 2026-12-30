#!/usr/bin/env python3

import datetime as dt
import json
import secrets
import sys
import time
import urllib.error
import urllib.request

AT = (sys.argv[1:] or ["http://localhost:8080"])[0].rstrip("/")
ME, failed = secrets.token_hex(16), []
TRIP, SLIP = (dt.date.today() + dt.timedelta(days=n) for n in (20, 12))
LETTER = f"""Maple Street School

Dear families,

Our class trip to the zoo is on {TRIP:%A, %B} {TRIP.day} from 9am to 2:30pm.
Please return the permission slip by {SLIP:%A, %B} {SLIP.day}.
Children should bring a packed lunch.
Nobody may bring peanut butter, because of an allergy in the class."""


def api(path, body=None):
    head = {
        "Content-Type": "application/json",
        "X-Marley-Visitor": ME,
        "X-Marley-Lang": "en-US",
        "X-Marley-Zone": "America/New_York",
    }
    r = urllib.request.Request(
        f"{AT}/api/{path}", None if body is None else json.dumps(body).encode(), head
    )
    try:
        with urllib.request.urlopen(r, timeout=60) as got:
            return json.loads(got.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(json.loads(e.read() or b"{}").get("error", e.code)) from None


def check(what, does):
    t = time.time()
    try:
        said = does()
        ok = True
    except Exception as e:
        said, ok = f"{type(e).__name__}: {e}", False
        failed.append(what)
    print(
        f"{'ok  ' if ok else 'FAIL'} {what:<34} {time.time() - t:5.2f}s  {said or ''}", flush=True
    )


def need(true, why):
    if not true:
        raise RuntimeError(why)


def titles(kind):
    return [x["title"] for x in api("state")["desk"][kind]]


def do(goal):
    p = api("propose", {"goal": goal})
    if p["status"] == "waiting":
        p = {
            **p,
            **api(
                "commit",
                {"id": p["id"], "chosen": [c["n"] for c in p["changes"]], "seal": p["seal"]},
            ),
        }
    return p


def opens():
    api("welcome", {"name": "Check", "people": [], "food": []})
    s = api("state")
    return f"AI: {s['ai']['name'] or 'none'}. Pinecone: {'connected' if s['pinecone']['connected'] else 'none'}. Mail: {'connected' if s['post']['there'] else 'none'}"


def reads():
    p = api("give", {"name": "Letter", "text": LETTER})
    if p["status"] == "waiting":
        api("commit", {"id": p["id"], "chosen": [c["n"] for c in p["changes"]], "seal": p["seal"]})
    days = [e["start"][:10] for e in api("state")["desk"]["event"]]
    need(str(TRIP) in days, f"the trip isn't on {TRIP}: {days}")
    need(titles("task"), "no to-do for the slip")
    return p["said"]


def several():
    p = do("vet on friday at 3, and we're out of milk")
    need(
        any("vet" in t.lower() for t in titles("event"))
        and any("milk" in t.lower() for t in titles("item")),
        p.get("said") or p["status"],
    )
    return p.get("said")


def undoes():
    before = len(titles("item"))
    p = do("buy candles")
    need(len(titles("item")) == before + 1, "it wasn't added")
    r = api("undo", {"ids": [x["link"] for x in p["results"]]})["results"]
    need(len(titles("item")) == before, f"it's still there: {r}")


def answers():
    a = api(
        "ask",
        {
            "question": "Can I pack a PB&J?"
            if api("state")["ai"]["on"]
            else "What about peanut butter?"
        },
    )
    said = [x["said"] for x in a["answers"]]
    need(
        any("peanut" in x.lower() or "allerg" in x.lower() for x in [*said, a.get("say") or ""]),
        f"it didn't find the line: {said}",
    )
    return a.get("say") or said[0]


def locked():
    if not api("state")["pinecone"]["connected"]:
        return "skipped, no Pinecone"
    for left in range(25, -1, -1):
        try:
            got = api("sealed")
            break
        except RuntimeError:
            if not left:
                raise
            time.sleep(1)
    need(
        got["yours"] and got["yours"][:20] not in got["box"] and not got["other"],
        "what's there can be read",
    )
    return f"“{got['yours'][:40]}” is kept there as {got['box'][:24]}"


def checks_out():
    r = api("verify", {})
    return f"{r}"[:90]


def gone():
    api("erase", {})
    need(not api("state")["desk"]["event"], "something was left")
    api("erase", {})


for what, does in (
    ("Opens a new home", opens),
    (
        "Turns the AI on",
        lambda: api("ai", {"on": True}) and "" if api("state")["ai"]["there"] else "skipped, no AI",
    ),
    ("Reads a letter", reads),
    ("Two things in one message", several),
    ("Does something, then undoes it", undoes),
    ("Answers from the letter", answers),
    ("Looks at what Pinecone holds", locked),
    ("Checks the history", checks_out),
    ("Deletes the home", gone),
):
    check(what, does)
live = json.loads(urllib.request.urlopen(f"{AT}/api/live", timeout=20).read())
print("Sleep log:", json.dumps(live)[:300])
print("Everything worked." if not failed else f"{len(failed)} didn't work: {', '.join(failed)}")
sys.exit(bool(failed))
