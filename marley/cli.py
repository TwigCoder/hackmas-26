"""marley: hand over a broken command, teach a fix, or ask before you run something."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import errors
from .agent import Agent
from .machine import here
from .memory import Memory, MemoryError_
from .server import ROOT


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
        print("Nothing in memory matches. When you find the fix, run:\n  marley fix '<command>' --with '<what fixed it>'")
    return 0 if outcome in ("fixed", "healthy") else 1


def do(args) -> int:
    agent_home = ROOT / "home"
    inbox = ROOT / "inbox"
    if not inbox.is_dir():
        print("The Marley service isn't running here. Start it with: marley serve", file=sys.stderr)
        return 2
    asked = time.time()
    tmp = inbox / f"{time.time_ns()}.tmp"
    tmp.write_text(json.dumps({"command": args.command, "cwd": os.getcwd(), "project": args.project}))
    tmp.replace(tmp.with_suffix(".json"))
    print("Handed to Marley. A rewind restarts this machine and will drop your session; "
          "run 'marley last' to see how it ended.")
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
    print("Checked and remembered: " + r["memory"]["remedy"] if r["outcome"] == "learned"
          else "That didn't fix it. I'll remember that too.\n" + r["after"])
    return 0 if r["outcome"] == "learned" else 1


def before(args) -> int:
    seen = Agent(ROOT / "home", Memory(), here(ROOT)).warn(args.command, args.project or Path.cwd().name)
    if not seen:
        print("No trouble on record.")
        return 0
    print("This has gone wrong here before:")
    for d in seen:
        print(f"\n  {d['error'].splitlines()[-1][:160]}\n  {'fixed by' if d.get('wins') else 'NOT fixed by'}: {d['remedy']}")
    return 3


def seed(args) -> int:
    memory = Memory()
    memory.ensure_index()
    rows = json.loads((Path(__file__).parent / "almanac.json").read_text())
    memory.put(*({"_id": "mem-" + errors.key("almanac", errors.signature(r["error"]), r["remedy"]), "kind": "memory",
                  "error": r["error"], "signature": errors.signature(r["error"]), "remedy": r["remedy"],
                  "project": "almanac", "command": "", "origin": "almanac", "win_ids": [], "loss_ids": [],
                  "wins": 0, "losses": 0} for r in rows))
    print(f"Gave Marley {len(rows)} common remedies. None has a track record yet.")
    return 0


def serve(args) -> int:
    from .server import main as run_server
    if here(ROOT).name == "sprite" or os.environ.get("MARLEY_CHILD"):
        run_server()
        return 0
    # On a laptop, stand in for the Sprite's supervisor: exit 75 means "rewound, start me again".
    while True:
        code = subprocess.call([sys.executable, "-m", "marley", "serve"], env={**os.environ, "MARLEY_CHILD": "1"})
        if code != 75:
            return code


def main() -> int:
    p = argparse.ArgumentParser(prog="marley", description=__doc__)
    sub = p.add_subparsers(required=True)
    def add(name, fn, text, command=False):
        s = sub.add_parser(name, help=text)
        s.set_defaults(fn=fn)
        if command:
            s.add_argument("command")
            s.add_argument("--project", help="defaults to this folder's name")
        return s
    add("do", do, "fix a failing command", True)
    add("fix", fix, "teach Marley a remedy, after checking that it works", True).add_argument("--with", dest="remedy", required=True)
    add("before", before, "ask how a command has gone wrong here before", True)
    add("last", last, "how the last case ended")
    add("seed", seed, "load the starter remedies into Pinecone")
    add("serve", serve, "run the service and the page")
    args = p.parse_args()
    try:
        return args.fn(args)
    except MemoryError_ as e:
        print(e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
