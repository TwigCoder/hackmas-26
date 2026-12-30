from __future__ import annotations

import re

from .mind import Mind
from .world import PERMANENT

MANY = 15


def check(changes: list[dict], mind: Mind, rules: list[dict], typed: bool = False) -> None:
    per_app: dict[str, int] = {}
    for c in changes:
        c["flags"] = []
        per_app[c["app"]] = per_app.get(c["app"], 0) + 1
        for r in rules:
            if (
                r.get("app")
                and r["app"] != c["app"]
                or not re.search(re.escape(r["match"]), c["text"], re.I)
            ):
                continue
            c["flags"].append(
                {"kind": "rule", "stop": r.get("stop", False), "text": f"Your rule: {r['say']}"}
            )
        if c["undo"] == PERMANENT:
            c["flags"].append({"kind": "permanent", "text": "This can't be undone once it's sent."})
        regrets = [] if typed else mind.recall("regret", c["text"], least=0.55)
        if regrets:
            r = regrets[0]
            c["flags"].append(
                {
                    "kind": "regret",
                    "memory": r["id"],
                    "score": r["score"],
                    "how": r["how"],
                    "text": f"You undid something like this: {r['text']}"
                    + (f" ({r['reason']})" if r.get("reason") else ""),
                }
            )
    for c in changes:
        if per_app[c["app"]] > MANY:
            c["flags"].append(
                {
                    "kind": "many",
                    "text": f"{per_app[c['app']]} changes to {c['app']} at once.",
                    "soft": c["op"] == "create",
                }
            )


def stopped(c: dict) -> bool:
    return any(f.get("stop") for f in c["flags"])
