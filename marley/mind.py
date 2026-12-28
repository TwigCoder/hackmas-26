"""What Marley learns, and the copy of his journal that outlives the machine.

Local first: everything is written to this disk and works offline. When Pinecone is
connected it adds search by meaning, and holds the journal copy that brings Marley's
knowledge back after the whole machine is rewound.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
from collections import Counter

from . import errors
from .journal import Broken, Journal, canon, new_id
from .memory import Memory, MemoryError_

PART = 20000
NEAR = float(os.environ.get("MARLEY_NEAR", "0.34"))  # measured: "raincoat" and "waterproof coat" are 0.39, unrelated things under 0.23
STOP = set("a an the to of in on for and or is it this that with set add drop change create remove by from as at".split())


def words(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w not in STOP and len(w) > 1:
            out.append(re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w)
    return out


def gist(text: str) -> str:
    """What an action is about, without the words every action of its kind shares.

    "Create Home shopping item: Eggs" and "Create Home shopping item: Coat" are not alike."""
    text = re.sub(r"^([A-Z][^:“”]{0,60}: )Dinner: ", r"\1", text)  # or every dinner looks like every other
    return re.sub(r"^(?:[A-Z][^:“”]{0,60}: |[A-Z][^:“”]{0,60}“)", "", text) or text


def similar(a: str, corpus: list[str]) -> list[float]:
    """TF-IDF cosine against each text."""
    docs = [Counter(words(t)) for t in corpus]
    q, n = Counter(words(a)), len(docs) + 1
    df = Counter(w for d in docs + [q] for w in d)
    idf = {w: math.log(1 + n / c) for w, c in df.items()}
    def norm(d): return math.sqrt(sum((v * idf[w]) ** 2 for w, v in d.items())) or 1
    return [sum(q[w] * d[w] * idf[w] ** 2 for w in q if w in d) / (norm(q) * norm(d)) for d in docs]


def thing(name: str, row: dict | None) -> str:
    """Something on the desk, in a line that says what it is. "Dentist, appointment, 3 March"."""
    if not row: return ""
    kind, title = name.split("/")[1], str(row.get("title") or row.get("name") or "")
    day = str(row.get("start") or row.get("due") or row.get("date") or "")[:10]
    more = {"event": ["on the calendar", row.get("place", "")], "task": ["to do"], "bill": ["a bill to pay"], "item": ["shopping"], "spend": ["spent", row.get("group", "")], "person": ["birthday"] if row.get("birthday") else ["a person"], "note": ["a note"]}.get(kind, [])
    return errors.redact(". ".join(str(x) for x in [title, *more, day, row.get("notes", ""), row.get("text", "")] if x))[:600] if title else ""


class Mind:
    def __init__(self, journal: Journal, cloud: Memory | None, scope: str = ""):
        self.journal, self.cloud, self.scope = journal, cloud, scope
        self.online, self.trouble = False, None
        if journal.get("chain") is None:
            journal.set("chain", new_id("c"))
        self.chain = journal.get("chain")
        self.wake = threading.Event()
        self.pushing = threading.Lock()
        journal.listeners.append(lambda e: self.wake.set())

    # -- learning -------------------------------------------------------------------
    def remember(self, kind: str, text: str, **more) -> dict:
        row = {"id": new_id("m-"), "kind": kind, "text": errors.redact(text)[:2000], "at": time.time(), **more}
        self.journal.set(f"mind/{kind}/{row['id']}", row)
        self.journal.set(f"sync/{row['id']}", row)
        self.wake.set()
        return row

    def forget_all(self) -> None:
        """Take every trace of this home out of Pinecone. Fails loudly, so nothing is left by accident."""
        ids = [r["id"] for k in ("regret", "remedy", "note", "paper", "fact") for r in self.all(k)] + [f"snap-{self.chain}-{t}-{n}" for t in (0, 1) for n in range(20)] + [d["_id"] for e in self.journal.events() for d in self._event_docs(e)]
        with self.pushing:
            if self.sealed: self.cloud.wipe()
            if not self.sealed or self.journal.get("moving"): self._scrub(ids)
            self.cloud = None  # so nothing is sent again behind our back

    @property
    def sealed(self) -> bool: return bool(getattr(self.cloud, "sealed", False))

    def _scrub(self, ids: list[str]) -> None:
        old = Memory(self.cloud._base, "homes") if self.sealed else self.cloud
        for i in range(0, len(ids), 200):
            try: old._ns("delete", {"ids": ids[i:i + 200]})
            except MemoryError_ as e:
                if "404" not in str(e): raise

    def moved(self) -> None:
        """The readable copy from before homes were locked goes, once the locked one is safely there."""
        if not self.sealed or not self.journal.get("moving"): return
        seq = self.journal.head()[0]
        if seq and not self.cloud.fetch([f"ev-{self.chain}-{seq}-0"]): return  # not there yet, so another day
        self._scrub([r["id"] for k in ("regret", "remedy", "note", "paper", "fact") for r in self.all(k)] + [f"snap-{self.chain}-{t}-{n}" for t in (0, 1) for n in range(20)] + [d["_id"] for e in self.journal.events() for d in self._event_docs(e)])
        self.journal.drop("moving")

    def forget_paper(self, paper: str) -> None:
        """Every line of a letter, in one request."""
        rows = [r for r in self.all("paper") if r["paper"] == paper]
        for r in rows: self.journal.drop(f"mind/paper/{r['id']}"); self.journal.drop(f"sync/{r['id']}")
        if self.online and rows: self.cloud.drop_group(paper) if self.sealed else self.cloud._ns("delete", {"ids": [r["id"] for r in rows]})

    def find(self, kind: str, text: str, top_k: int = 14) -> list[dict]:
        """What's closest, by meaning and by words together. Empty when Pinecone isn't here, so callers use the words alone."""
        if not self.cloud or not self.online: return []
        try: return self.cloud.like(self.scope + kind, text, top_k)
        except MemoryError_ as e: self.trouble = str(e); return []

    # -- everything on the desk, so it can be found by meaning too
    def _things(self) -> int:
        """A line for each date, to-do, bill, note, person and receipt. Only what changed is sent, and what's gone goes there too."""
        if not self.sealed: return 0
        now = {}
        for n in self.journal.names("desk/"):
            row = self.journal.get(n)
            if text := thing(n, row): now[n] = text
        had = self.journal.get("things") or {}; mark = {n: hashlib.sha256(t.encode()).hexdigest()[:16] for n, t in now.items()}
        new, gone = [n for n in now if had.get(n) != mark[n]], [n for n in had if n not in now]
        for i in range(0, len(new), 50): self.cloud.put(*[{"_id": f"th-{n}", "kind": self.scope + "thing", "error": now[n], "ref": n} for n in new[i:i + 50]])
        if gone: self.cloud.drop([f"th-{n}" for n in gone])
        if new or gone: self.journal.set("things", mark)
        return len(new)

    def things_like(self, text: str) -> list[tuple[float, str]]:
        """Things on the desk that mean something like this, closest first."""
        try: return [(d["score"], d["ref"].replace("/", ":", 1)) for d in self.cloud.near(self.scope + "thing", text, 6)]
        except MemoryError_ as e: self.trouble = str(e); return []

    def forget(self, kind: str, _id: str) -> None:
        self.journal.drop(f"mind/{kind}/{_id}")
        self.journal.drop(f"sync/{_id}")
        if self.online:
            self.cloud._ns("delete", {"ids": [_id]})

    def all(self, kind: str) -> list[dict]:
        return [self.journal.get(n) for n in self.journal.names(f"mind/{kind}/")]

    def recall(self, kind: str, text: str, least: float = 0.5) -> list[dict]:
        """Closest first. Merges both searches, so losing Pinecone loses nuance, not memory."""
        rows, about = self.all(kind), gist if kind == "regret" else str
        text = about(text)
        found = {r["id"]: {**r, "score": round(s, 3), "how": "words"} for r, s in zip(rows, similar(text, [about(r["text"]) for r in rows]))}
        if self.online and rows:  # nothing learned yet means nothing to look up
            try:
                for d in self.cloud.near(self.scope + kind, text):
                    old = found.get(d["_id"], {"score": 0})
                    if d["score"] >= NEAR and d["score"] > old["score"]:
                        found[d["_id"]] = {**json.loads(d["row"]), "score": round(d["score"], 3), "how": "meaning"}
            except MemoryError_ as e:
                self.trouble = str(e)
        return sorted((r for r in found.values() if r["score"] >= least or r["how"] == "meaning"), key=lambda r: -r["score"])

    # -- the journal's copy ------------------------------------------------------------
    def _event_docs(self, e: dict) -> list[dict]:
        text = canon(e)
        parts = [text[i:i + PART] for i in range(0, len(text), PART)]
        note = errors.redact(str(e["body"].get("text") or e["kind"]))[:500]
        return [{"_id": f"ev-{self.chain}-{e['seq']}-{n}", "kind": "event", "chain": self.chain, "seq": e["seq"],
                 "parts": len(parts), "part": p, "error": note, "signature": e["kind"]} for n, p in enumerate(parts)]

    def push(self) -> int:
        """Send anything Pinecone hasn't confirmed. Safe to repeat."""
        with self.pushing:
            sent = 0
            if not self.cloud:
                return 0
            for name in self.journal.names("sync/"):
                row = self.journal.get(name)
                if row:
                    about = gist(row["text"]) if row["kind"] == "regret" else row["text"]
                    self.cloud.put({"_id": row["id"], "kind": self.scope + row["kind"], "error": about, "signature": about,
                                    "row": canon(row), "at": int(row["at"]), **({"of": row["paper"]} if self.sealed and row.get("paper") else {})})
                    self.journal.drop(name)
                    sent += 1
            sent += self._snapshot() + self._things()
            while True:
                events = self.journal.events(after=self.journal.get("copied", 0))[:40]
                if not events:
                    # Something may have landed on the desk while its history was being sent.
                    sent += self._snapshot(); self.moved(); return sent
                docs = [d for e in events for d in self._event_docs(e)]
                for i in range(0, len(docs), 50):
                    self.cloud.put(*docs[i:i + 50])
                self.journal.set("copied", events[-1]["seq"])
                sent += len(events)

    # -- everything that isn't history -----------------------------------------------------
    def _snapshot(self) -> int:
        """What's on the desk right now, so a lost computer costs nothing. Two copies take
        turns, so one is always whole."""
        shelf = {n: self.journal.get(n) for n in self.journal.names("") if not n.startswith(("sync/", "snap", "copied", "proposal/", "things", "moving", "secret/"))}
        for n in self.journal.names("proposal/"):
            p = self.journal.get(n)
            if p and p["status"] in ("waiting", "partly"): shelf[n] = p
        text = canon(shelf)
        mark, last = hashlib.sha256(text.encode()).hexdigest()[:16], self.journal.get("snap") or {"turn": 0}
        if last.get("mark") == mark:
            return 0
        turn, parts = 1 - last["turn"], [text[i:i + PART] for i in range(0, len(text), PART)]
        for n, part in enumerate(parts):
            self.cloud.put({"_id": f"snap-{self.chain}-{turn}-{n}", "kind": "snapshot", "chain": self.chain, "turn": turn, "mark": mark, "parts": len(parts),
                            "at": round(time.time(), 3), "part": part, "error": "snapshot", "signature": "snapshot"})
        self.journal.set("snap", {"turn": turn, "mark": mark})
        return len(parts)

    def restore(self) -> bool:
        """On a computer that has never seen this home: bring back the desk, then the history."""
        first = self.cloud.fetch([f"snap-{self.chain}-{t}-0" for t in (0, 1)])
        # Newest first. The time is kept to the millisecond because both can be sent within a second.
        for d in sorted(first.values(), key=lambda d: -d["at"]):
            ids = [f"snap-{self.chain}-{int(d['turn'])}-{n}" for n in range(int(d["parts"]))]
            got = self.cloud.fetch(ids)
            text = "".join(got[i]["part"] for i in ids) if len(got) == len(ids) else ""
            if hashlib.sha256(text.encode()).hexdigest()[:16] != d["mark"]:
                continue
            for n, v in json.loads(text).items():
                if n != "chain": self.journal.set(n, v)
            self.journal.set("snap", {"turn": int(d["turn"]), "mark": d["mark"]})
            self.recover()
            return True
        return False

    def seal(self, timeout: float = 120) -> None:
        """Do not return until the last event can be read back. Called before a rewind."""
        self.push()
        seq, _ = self.journal.head()
        if not seq:
            return
        last, end = self._event_docs(self.journal.events(after=seq - 1)[0])[-1]["_id"], time.time() + timeout
        while last not in self.cloud.fetch([last]):
            if time.time() > end:
                raise MemoryError_("The journal copy could not be read back, so nothing was rewound")
            time.sleep(0.5)

    def recover(self) -> list[dict]:
        """If the copy is ahead of this disk, the disk was rewound. Take the events back."""
        got = []
        while True:
            seq = self.journal.head()[0] + 1
            first = self.cloud.fetch([f"ev-{self.chain}-{s}-0" for s in range(seq, seq + 40)])
            batch = []
            for s in range(seq, seq + 40):
                doc = first.get(f"ev-{self.chain}-{s}-0")
                if not doc:
                    break
                rest = [f"ev-{self.chain}-{s}-{n}" for n in range(1, int(doc["parts"]))]
                more = self.cloud.fetch(rest) if rest else {}
                if len(more) != len(rest):
                    break
                batch.append(json.loads(doc["part"] + "".join(more[i]["part"] for i in rest)))
            if not batch:
                return got
            self.journal.adopt(batch)
            got += batch
            self.journal.set("copied", self.journal.head()[0])

    def pull(self) -> None:
        """Lessons learned on your other machines."""
        for kind in ("regret", "remedy", "note"):
            for d in self.cloud.every(self.scope + kind):
                row = json.loads(d["row"])
                self.journal.set(f"mind/{kind}/{row['id']}", row)

    # -- background ----------------------------------------------------------------------
    def connect(self) -> list[dict]:
        self.cloud.ensure_index()
        got = self.recover()
        self.pull()
        self.online, self.trouble = True, None
        return got

    def run(self, on_recovered) -> None:
        while self.cloud:
            try:
                if not self.online:
                    got = self.connect()
                    if got:
                        on_recovered(got)
                self.push()
                self.trouble = None
            except Broken as e:
                self.trouble = f"{e}. Not copying the journal until this is looked at."
                return
            except AttributeError:
                if self.cloud is None:
                    return  # the home was closed or deleted while this was talking to Pinecone
                raise
            except MemoryError_ as e:
                self.trouble = str(e)
                time.sleep(15)
            self.wake.wait(30)
            self.wake.clear()
