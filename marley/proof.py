from __future__ import annotations

from .memory import MemoryError_
from .vault import Key, Wrong
from .world import Refused


def show(m) -> dict:
    c = m.mind.cloud
    if not m.mind.sealed or not m.mind.online:
        raise Refused("Pinecone isn’t connected here, so nothing is kept there.")
    rows = sorted(
        (
            r
            for k in ("paper", "fact")
            for r in m.mind.all(k)
            if not m.journal.get(f"sync/{r['id']}")
        ),
        key=lambda r: -r["at"],
    )[:1]
    ids = [(r["id"], r["text"]) for r in rows] or [
        (f"th-{n}", None) for n in list(m.journal.get("things") or {})[-1:]
    ]
    if not ids:
        raise Refused("There’s nothing of yours in Pinecone yet. Add something, then look again.")
    try:
        d, n = c.as_stored(ids[0][0]), c.count()
    except MemoryError_:
        raise Refused("I couldn’t reach Pinecone. Try again in a minute.") from None
    if not d:
        raise Refused("It’s still on its way to Pinecone. Try again in a moment.")
    yours = (c._open(d) or {}).get("error", "")
    try:
        Key.new().open_text(d["box"], d["_id"])
        other = True
    except Wrong:
        other = False
    return {
        "yours": yours[:240],
        "box": d["box"][:220],
        "words": " ".join(d["words"].split()[:5]),
        "meaning": [round(x, 4) for x in d["meaning"][:5]],
        "id": d["_id"],
        "mine": bool(yours),
        "other": other,
        "count": n,
    }
