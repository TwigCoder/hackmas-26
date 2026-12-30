from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import errors
from .machine import here
from .memory import Memory, MemoryError_
from .rewind import Agent
from .server import ROOT
from .world import Refused


def say(result: dict) -> int:
    outcome = result["outcome"]
    failed = sum(t["status"] == "failed" for t in result.get("trials", []))
    if outcome == "fixed":
        print(f"Fixed by: {result['plan'][result['winner']]['command']}")
        print(f"Wrong turns, all rewound: {failed}")
    elif outcome == "healthy":
        print("It already works.")
    elif outcome == "beaten":
        print(f"Tried {failed} remedies and none worked. The machine is back where it started.")
    else:
        print(
            "Nothing in memory matches. When you find the fix, run:\n  marley fix '<command>' --with '<what fixed it>'"
        )
    return 0 if outcome in ("fixed", "healthy") else 1


def do(args) -> int:
    agent_home = ROOT / "home"
    inbox = ROOT / "inbox"
    if not inbox.is_dir():
        print("The Marley service isn't running here. Start it with: marley serve", file=sys.stderr)
        return 2
    asked = time.time()
    tmp = inbox / f"{time.time_ns()}.tmp"
    tmp.write_text(
        json.dumps({"command": args.command, "cwd": os.getcwd(), "project": args.project})
    )
    tmp.replace(tmp.with_suffix(".json"))
    print(
        "Handed to Marley. A rewind restarts this machine and will drop your session; "
        "run 'marley last' to see how it ended."
    )
    last = agent_home / "last.json"
    while True:
        if last.exists():
            result = json.loads(last.read_text())
            if result["closed"] >= asked:
                return say(result)
        time.sleep(0.5)


def last(args) -> int:
    path = ROOT / "home" / "last.json"
    if not path.exists():
        print("No finished cases yet.")
        return 1
    return say(json.loads(path.read_text()))


def fix(args) -> int:
    agent = Agent(ROOT / "home", Memory(), here(ROOT))
    r = agent.teach(args.command, args.remedy, os.getcwd(), args.project)
    if r["outcome"] == "healthy":
        print("That command already works, so there is nothing to learn from.")
        return 1
    print(
        "Checked and remembered: " + r["memory"]["remedy"]
        if r["outcome"] == "learned"
        else "That didn't fix it. I'll remember that too.\n" + r["after"]
    )
    return 0 if r["outcome"] == "learned" else 1


def before(args) -> int:
    seen = Agent(ROOT / "home", Memory(), here(ROOT)).warn(
        args.command, args.project or Path.cwd().name
    )
    if not seen:
        print("No trouble on record.")
        return 0
    print("This has gone wrong here before:")
    for d in seen:
        print(
            f"\n  {d['error'].splitlines()[-1][:160]}\n  {'fixed by' if d.get('wins') else 'NOT fixed by'}: {d['remedy']}"
        )
    return 3


def seed(args) -> int:
    memory = Memory()
    memory.ensure_index()
    rows = json.loads((Path(__file__).parent / "almanac.json").read_text())
    memory.put(
        *(
            {
                "_id": "mem-" + errors.key("almanac", errors.signature(r["error"]), r["remedy"]),
                "kind": "memory",
                "error": r["error"],
                "signature": errors.signature(r["error"]),
                "remedy": r["remedy"],
                "project": "almanac",
                "command": "",
                "origin": "almanac",
                "win_ids": [],
                "loss_ids": [],
                "wins": 0,
                "losses": 0,
            }
            for r in rows
        )
    )
    print(f"Gave Marley {len(rows)} common remedies. None has a track record yet.")
    return 0


def core():
    from .core import Marley

    m = Marley(ROOT / "marley")
    if m.mind.cloud:
        m.mind.connect()
    return m


def ask(args) -> int:
    m = core()
    p = m.propose(goal=args.goal, check=args.check or "", commands=args.run)
    print(p["said"] or p["goal"])
    for c in p["changes"]:
        print(f"  {c['n'] + 1}. {c['text']}" + "".join(f"\n     ! {f['text']}" for f in c["flags"]))
    if not p["changes"]:
        return 0
    safe = [c["n"] for c in p["changes"] if not c["flags"]]
    reply = (
        input(
            f"Nothing is real yet. Make {'all' if len(safe) == len(p['changes']) else 'the unflagged'} {len(safe)} real? [y/N] "
        )
        if sys.stdin.isatty() and safe
        else "n"
    )
    if reply.lower() != "y":
        print("Left waiting on the page.")
        return 0
    for r in m.commit(p["id"], safe, p["seal"])["results"]:
        print(
            f"  {r['status']}: {p['changes'][r['n']]['text']}"
            + (f" ({r['error']})" if r.get("error") else "")
        )
    m.mind.online and m.mind.push()
    return 0


def log(args) -> int:
    for link in core().journal.links().values():
        print(f"{link['id']}  {link['status']:<8}  {link['text']}")
    return 0


def undo(args) -> int:
    m = core()
    for r in m.undo(args.links, args.why or "", args.force):
        print(f"{r['status']}: {r['text']}" + (f"  {r['note']}" if r.get("note") else ""))
    m.mind.online and m.mind.push()
    return 0


def doctor(args) -> int:
    """Check every connection and print the result."""
    from .apps.gateway import connectors
    from .mind import NEAR

    got = connectors()
    print("Connectors this Sprite may use:", ", ".join(sorted(got)) or "none")
    google = next((p for p in got if "google" in p and "gemini" not in p), None)
    tries = []
    if google:
        from .apps.gateway import Http, google_paths
        from .apps.google import Calendar, Mail

        where, http = google_paths(got[google]), Http(got[google]["gateway_base_url"])
        tries += [
            ("Google Calendar", lambda: Calendar(http, where["calendar"]).list("event")),
            ("Gmail", lambda: Mail(http, where["mail"]).list("thread")),
        ]
        if got[google].get("usage_snippet"):
            print("The gateway's example for Google:\n" + got[google]["usage_snippet"])
    if "agentmail" in got:
        from .apps.gateway import Http
        from .apps.letterbox import Letterbox

        tries.append(
            (
                "AgentMail",
                lambda: Letterbox(Http(got["agentmail"]["gateway_base_url"])).list("email"),
            )
        )
    for name, look in tries:
        try:
            print(f"{name}: working, {len(look())} found")
        except Exception as e:
            print(f"{name}: not working. {str(e)[:300]}")
    if "pinecone" not in got:
        print(
            "Pinecone: not connected. Marley works without it, but can't survive a machine rewind."
        )
        return 1
    m = Memory(got["pinecone"]["gateway_base_url"], "doctor")
    started = time.time()
    print(
        f"Pinecone index: {'created' if m.ensure_index() else 'ready'} ({time.time() - started:.1f}s)"
    )
    probe = f"probe-{time.time_ns()}"
    text = "Create Linear issue: Sleigh firmware loops when the altimeter reads zero"
    print(
        f"Write, then read back: {m.put_durably({'_id': probe, 'kind': probe, 'error': text, 'signature': text}, 'signature'):.1f}s"
    )
    for _ in range(45):
        if m.near(probe, text):
            break
        time.sleep(2)
    print(
        f"Searchable after {time.time() - started:.0f}s. Similarity (Marley treats {NEAR} and up as alike):"
    )
    for label, q in (
        ("the same action", text),
        ("a close one", "File a Linear ticket about the sleigh's altimeter reboot loop"),
        ("a related one", "Create Linear issue: Gift tags print in the wrong time zone"),
        ("an unrelated one", "Delete the file notes.txt"),
    ):
        rows = m.near(probe, q)
        print(f"  {rows[0]['score']:.3f}  {label}" if rows else f"  none   {label}")
    ranked = m.rerank(
        "no such column: price",
        [
            {"error": "sqlite3.OperationalError: no such column: wrapped"},
            {"error": "Permission denied"},
        ],
    )
    print("Reranker:", [round(x, 3) for x in ranked] if ranked else "not available")
    m._ns("delete", {"ids": [probe]})
    if "github" in got:
        from .apps.gateway import Http
        from .apps.github import GitHub

        repos = GitHub(Http(got["github"]["gateway_base_url"])).repos
        print("GitHub:", len(repos), "repositories, first is", repos[0] if repos else "none")
    return 0


def show_key(args) -> int:
    from .server import key

    print(f"Add this to the end of your Sprite's address:\n  #key={key()}")
    return 0


def serve(args) -> int:
    from .server import main as run_server

    if here(ROOT).name == "sprite" or os.environ.get("MARLEY_CHILD"):
        run_server()
        return 0
    while True:
        code = subprocess.call(
            [sys.executable, "-m", "marley", "serve"], env={**os.environ, "MARLEY_CHILD": "1"}
        )
        if code != 75:
            return code


def main() -> int:
    p = argparse.ArgumentParser(prog="marley", description="An agent for everyday paperwork")
    sub = p.add_subparsers(required=True)

    def add(name, fn, text, command=False):
        s = sub.add_parser(name, help=text)
        s.set_defaults(fn=fn)
        if command:
            s.add_argument("command")
            s.add_argument("--project", help="defaults to this folder's name")
        return s

    a = add("ask", ask, "rehearse something, then choose whether to make it real")
    a.add_argument("goal", nargs="?", default="")
    a.add_argument("--check", help="a failing command to fix")
    a.add_argument(
        "--run",
        action="append",
        help="a command to rehearse, or a remedy to try with --check (repeatable)",
    )
    add("log", log, "everything Marley has done")
    u = add("undo", undo, "take back one or more links, and whatever depends on them")
    u.add_argument("links", nargs="+")
    u.add_argument("--why", help="remembered for next time")
    u.add_argument("--force", action="store_true", help="undo even over someone else's edit")
    add("doctor", doctor, "check the real connections")
    add("key", show_key, "the key that opens your page")
    add("do", do, "fix a command by rewinding the whole machine", True)
    add("fix", fix, "teach Marley a remedy, after checking that it works", True).add_argument(
        "--with", dest="remedy", required=True
    )
    add("before", before, "ask how a command has gone wrong here before", True)
    add("last", last, "how the last case ended")
    add("seed", seed, "load the starter remedies into Pinecone")
    add("serve", serve, "run the service and the page")
    args = p.parse_args()
    try:
        return args.fn(args)
    except (MemoryError_, Refused) as e:
        print(e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
