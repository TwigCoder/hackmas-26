from __future__ import annotations

import json
import re
import time
from collections import OrderedDict

from .memory import Memory, MemoryError_
from .vault import BLUR, Key, Wrong, canon, stems

SEARCH, VAULT = "marley-sealed", "marley-vault"
DENSE, SPARSE = "llama-text-embed-v2", "pinecone-sparse-english-v0"
WAYS = {"meaning": 1.0, "terms": 0.7, "words": 0.6}
BACKUP = ("ev-", "snap-")
CODE = re.compile(r"\b(?=[A-Za-z0-9/-]*\d)(?:[A-Za-z]+[-/]?\d[\w/-]{2,}|\d{5,}[\w/-]*)\b")
CLEAR = (1 + BLUR**2) ** 0.5
HIDE = (
    (re.compile(r"[^\s@<>]+@[^\s@<>]+\.[a-zA-Z]{2,}"), "an email address"),
    (re.compile(r"(?i)\bhttps?://\S+|\bwww\.\S+"), "a link"),
    (re.compile(r"(?<![\w$£€.,])\+?\(?\d[\d ().-]{7,}\d(?![\w])(?<!\d{4}-\d\d-\d\d)"), "a number"),
    (CODE, "a number"),
)


def hidden(text: str) -> str:
    for find, put in HIDE:
        text = find.sub(put, text)
    return text


AWS = {"deployment_type": "managed", "cloud": "aws", "region": "us-east-1"}
PLANS = {
    SEARCH: {
        "fields": {
            "meaning": {"type": "dense_vector", "dimension": 1024, "metric": "cosine"},
            "terms": {"type": "sparse_vector"},
            "words": {
                "type": "string",
                "full_text_search": {"stemming": False, "stop_words": False},
            },
        }
    },
    VAULT: {
        "fields": {
            "tag": {"type": "string", "full_text_search": {"stemming": False, "stop_words": False}}
        }
    },
}


class Indexes(Memory):
    made: set[str] = set()

    def ensure_index(self, timeout: float = 180) -> bool:
        if self.base in self.made:
            return False
        have, new = {i.get("name") for i in self.call("GET", "/indexes").get("indexes", [])}, False
        for name, schema in PLANS.items():
            if name not in have:
                self.call(
                    "POST",
                    "/indexes",
                    {"name": name, "schema": schema, "deployment": AWS},
                    ok=(200, 201, 202, 409),
                )
                new = True
        end = time.time() + timeout
        while time.time() < end:
            if all(self.call("GET", f"/indexes/{n}").get("status", {}).get("ready") for n in PLANS):
                self.made.add(self.base)
                return new
            time.sleep(2)
        raise MemoryError_("Pinecone’s indexes weren’t ready in time")


class Sealed(Indexes):
    sealed = True

    def __init__(self, base: str | None, key: Key):
        super().__init__(base, "h" + key.tag("namespace"))
        self.key, self.kept = key, OrderedDict()

    def at(self, index: str, op: str, body: dict, space: str = "") -> dict:
        return self.call(
            "POST", f"/indexes/{index}/namespaces/{space or self.namespace}/documents/{op}", body
        )

    def vectors(self, texts: list[str], asking: bool = False) -> list[tuple[list[float], dict]]:
        want = [t for t in dict.fromkeys(texts) if (asking, t) not in self.kept]
        for i in range(0, len(want), 90):
            part = [{"text": hidden(t or "-")[:6000]} for t in want[i : i + 90]]
            how = "query" if asking else "passage"
            a = self.call(
                "POST",
                "/embed",
                {
                    "model": DENSE,
                    "parameters": {"input_type": how, "truncate": "END", "dimension": 1024},
                    "inputs": part,
                },
            )["data"]
            b = self.call(
                "POST",
                "/embed",
                {
                    "model": SPARSE,
                    "parameters": {"input_type": how, "truncate": "END"},
                    "inputs": part,
                },
            )["data"]
            for t, x, y in zip(want[i : i + 90], a, b, strict=False):
                self.kept[(asking, t)] = (
                    self.key.turn(x["values"], blur=not asking),
                    self.key.terms(y["sparse_indices"], y["sparse_values"]),
                )
        out = [self.kept[(asking, t)] for t in texts]
        while len(self.kept) > 300:
            self.kept.popitem(last=False)
        return out

    def put(self, *docs: dict) -> None:
        back = [d for d in docs if d["_id"].startswith(BACKUP)]
        find = [d for d in docs if not d["_id"].startswith(BACKUP)]
        for i in range(0, len(back), 20):
            self.at(
                VAULT,
                "upsert",
                {
                    "documents": [
                        {
                            "_id": (t := self.key.tag(d["_id"])),
                            "tag": self.key.tag(d["_id"].split("-")[0]),
                            "box": self.key.shut_text(canon(d), t),
                        }
                        for d in back[i : i + 20]
                    ]
                },
            )
        for i in range(0, len(find), 50):
            part = find[i : i + 50]
            rows = []
            for d, (dense, sparse) in zip(
                part, self.vectors([d["error"] for d in part]), strict=False
            ):
                t = self.key.tag(d["_id"])
                row = {
                    "_id": t,
                    "kind": self.key.tag("kind/" + d["kind"]),
                    "of": self.key.tag("of/" + str(d.get("of") or d["_id"])),
                    "box": self.key.shut_text(canon(d), t),
                    "words": self.key.words(d["error"]) or "w0",
                    "meaning": dense,
                }
                rows.append(
                    {
                        **row,
                        "terms": sparse
                        if sparse["indices"]
                        else {"indices": [0], "values": [1e-6]},
                    }
                )
            self.at(SEARCH, "upsert", {"documents": rows})

    def drop(self, ids: list[str]) -> None:
        for index, part in (
            (VAULT, [i for i in ids if i.startswith(BACKUP)]),
            (SEARCH, [i for i in ids if not i.startswith(BACKUP)]),
        ):
            for i in range(0, len(part), 200):
                self.at(index, "delete", {"ids": [self.key.tag(x) for x in part[i : i + 200]]})

    def drop_group(self, of: str) -> None:
        self.at(SEARCH, "delete", {"filter": {"of": {"$eq": self.key.tag("of/" + of)}}})

    def wipe(self) -> None:
        for index in PLANS:
            try:
                self.at(index, "delete", {"delete_all": True})
            except MemoryError_ as e:
                if "404" not in str(e):
                    raise

    def _ns(self, op: str, body: dict) -> dict:
        if op == "delete" and "ids" in body:
            self.drop(body["ids"])
            return {}
        raise MemoryError_(f"{op} isn’t something a locked home does")

    def _open(self, d: dict) -> dict | None:
        try:
            return json.loads(self.key.open_text(d.get("box", ""), d["_id"]))
        except (Wrong, ValueError):
            return None

    def fetch(self, ids: list[str]) -> dict[str, dict]:
        out = {}
        for index, part in (
            (VAULT, [i for i in ids if i.startswith(BACKUP)]),
            (SEARCH, [i for i in ids if not i.startswith(BACKUP)]),
        ):
            if part:
                for d in (
                    self.at(
                        index,
                        "fetch",
                        {"ids": [self.key.tag(i) for i in part], "include_fields": ["box"]},
                    )
                    .get("documents", {})
                    .values()
                ):
                    if (x := self._open(d)) and x["_id"] in part:
                        out[x["_id"]] = x
        return out

    def every(self, kind: str, limit: int = 200) -> list[dict]:
        out, more = [], {}
        while len(out) < limit:
            got = self.at(
                SEARCH,
                "fetch",
                {
                    "filter": {"kind": {"$eq": self.key.tag("kind/" + kind)}},
                    "limit": 100,
                    "include_fields": ["box"],
                    **more,
                },
            )
            out += [x for d in got.get("documents", {}).values() if (x := self._open(d))]
            if not (n := (got.get("pagination") or {}).get("next")):
                break
            more = {"pagination_token": n}
        return out[:limit]

    def near(self, kind: str, text: str, top_k: int = 5) -> list[dict]:
        dense, _ = self.vectors([text], asking=True)[0]
        got = self.at(
            SEARCH,
            "search",
            {
                "score_by": [{"type": "dense_vector", "field": "meaning", "values": dense}],
                "filter": {"kind": {"$eq": self.key.tag("kind/" + kind)}},
                "top_k": top_k,
                "include_fields": ["box"],
            },
        )
        return [
            {**x, "score": d.get("_score", 0) * CLEAR}
            for d in got.get("matches", [])
            if (x := self._open(d))
        ]

    def like(self, kind: str, text: str, top_k: int = 14) -> list[dict]:
        dense, sparse = self.vectors([text], asking=True)[0]
        words = self.key.words(text)
        ways = [{"type": "dense_vector", "field": "meaning", "values": dense, "alias": "meaning"}]
        if sparse["indices"]:
            ways.append(
                {
                    "type": "sparse_vector",
                    "field": "terms",
                    "sparse_values": sparse,
                    "alias": "terms",
                }
            )
        if words:
            ways.append({"type": "text", "fields": ["words"], "query": words, "alias": "words"})
        only: dict = {"kind": {"$eq": self.key.tag("kind/" + kind)}}

        def ask(where: dict) -> list[dict]:
            body = {"score_by": ways, "filter": where, "top_k": top_k, "include_fields": ["box"]}
            if len(ways) > 1:
                body["fusion"] = {
                    "type": "rrf",
                    "include_scores": True,
                    "clauses": {w["alias"]: {"weight": WAYS[w["alias"]]} for w in ways},
                }
            else:
                body["score_by"] = [{k: v for k, v in ways[0].items() if k != "alias"}]
            return self.at(SEARCH, "search", body).get("matches", [])

        codes = " ".join(self.key.words(c) for c in CODE.findall(text)[:3])
        found = (codes and ask({"$and": [only, {"words": {"$match_all": codes}}]})) or ask(only)
        out = []
        for d in found:
            if not (x := self._open(d)):
                continue
            by = {
                w["alias"]: c
                for w, c in zip(ways, d.get("_clauses") or [None] * len(ways), strict=False)
            }
            hit = [n for n, c in by.items() if c and c.get("rank", 99) <= 5]
            out.append(
                {
                    **x,
                    "_score": d.get("_score", 0),
                    "near": (by.get("meaning") or {}).get("score", 0),
                    "by": "code"
                    if codes and found and _has(x, text)
                    else "meaning"
                    if by.get("meaning") and not by.get("words")
                    else "both"
                    if hit
                    else "",
                }
            )
        return out

    def rerank(self, error: str, docs: list[dict]) -> list[float] | None:
        return super().rerank(
            hidden(error), [{**d, "error": hidden(d.get("error", ""))} for d in docs]
        )

    def recall(self, *a, **k) -> list[dict]:
        return []

    def as_stored(self, _id: str) -> dict | None:
        got = self.at(SEARCH, "fetch", {"ids": [self.key.tag(_id)], "include_fields": ["*"]}).get(
            "documents", {}
        )
        return next(iter(got.values()), None)

    def count(self) -> int:
        n = 0
        for index in PLANS:
            n += int(
                (
                    self.call("POST", f"/indexes/{index}/describe_index_stats", {})
                    .get("namespaces", {})
                    .get(self.namespace)
                    or {}
                ).get("vectorCount", 0)
            )
        return n


def _has(d: dict, text: str) -> bool:
    return bool(set(stems(" ".join(CODE.findall(text)))) & set(stems(d.get("error", ""))))


class Rings(Indexes):
    def __init__(self, base: str | None):
        super().__init__(base, "keys")
        self.quick = True

    def _at(self, op: str, body: dict) -> dict:
        return self.call("POST", f"/indexes/{VAULT}/namespaces/keys/documents/{op}", body)

    def put_ring(self, by: Key, ring: dict) -> str:
        self.ensure_index()
        where = by.tag("where")
        self._at(
            "upsert",
            {"documents": [{"_id": where, "tag": "ring", "box": by.shut_text(canon(ring), where)}]},
        )
        return where

    def ring(self, by: Key) -> dict | None:
        self.ensure_index()
        where = by.tag("where")
        d = (
            self._at("fetch", {"ids": [where], "include_fields": ["box"]})
            .get("documents", {})
            .get(where)
        )
        try:
            return json.loads(by.open_text(d["box"], where)) if d else None
        except (Wrong, ValueError):
            return None

    def drop_ring(self, where: str) -> None:
        self._at("delete", {"ids": [where]})
