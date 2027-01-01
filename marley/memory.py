from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request

from . import errors

API_VERSION = "2026-10"
INDEX = os.environ.get("MARLEY_INDEX", "hackmas-marley")
RELEVANT = float(os.environ.get("MARLEY_RELEVANT", "0.4"))
RERANK_MODEL = "bge-reranker-v2-m3"
SCHEMA = {
    "fields": {
        "error": {
            "type": "string",
            "full_text_search": {"language": "en"},
            "embed": {"model": "llama-text-embed-v2"},
        },
        "signature": {"type": "string", "full_text_search": {}},
    }
}


class MemoryError_(RuntimeError):
    pass


def discover() -> str:
    dev = json.loads(os.environ.get("MARLEY_CONNECTORS", "{}")).get("pinecone")
    if dev:
        return dev.rstrip("/")
    exe = "/.sprite/bin/sprite-env" if os.path.exists("/.sprite/bin/sprite-env") else "sprite-env"
    try:
        run = subprocess.run(
            [exe, "connectors", "find", "pinecone"], capture_output=True, text=True, timeout=30
        )
        found = json.loads(run.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise MemoryError_(f"Could not look up the Pinecone connector: {e}") from e
    if found.get("match") != "connected":
        raise MemoryError_(
            f"Pinecone connector is {found.get('match')}. {found.get('next_step', '')}"
        )
    return found["connector"]["gateway_base_url"].rstrip("/")


class Memory:
    quick = False
    down: dict[str, float] = {}

    def __init__(self, base: str | None = None, namespace: str | None = None):
        self._base = base
        self.namespace = namespace or os.environ.get("MARLEY_NAMESPACE", "marley")
        self.calls: list[dict] = []

    @property
    def base(self) -> str:
        if self._base is None:
            self._base = discover()
        return self._base

    def call(self, method: str, path: str, body: dict | None = None, ok=(200, 201, 202)) -> dict:
        data = None if body is None else json.dumps(body).encode()
        delay, started = 0.5, time.time()
        if self.quick and time.time() < self.down.get(self.base, 0):
            raise MemoryError_("Pinecone isn't answering")
        for _attempt in range(2 if self.quick else 5):
            req = urllib.request.Request(
                self.base + path,
                data=data,
                method=method,
                headers={"Content-Type": "application/json", "X-Pinecone-Api-Version": API_VERSION},
            )
            try:
                with urllib.request.urlopen(req, timeout=3 if self.quick else 30) as r:
                    status, text = r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                status, text = e.code, e.read().decode(errors="replace")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                status, text = 0, str(e)
                if self.quick and "timed out" in text:
                    break
            if status in ok:
                self.calls.append({"path": path, "ms": round((time.time() - started) * 1000)})
                del self.calls[:-50]
                return json.loads(text or "{}")
            if status not in (0, 408, 429, 500, 502, 503, 504):
                break
            time.sleep(delay)
            delay *= 2
        if status in (0, 502, 503, 504):
            self.down[self.base] = time.time() + 20
        raise MemoryError_(f"Pinecone {method} {path} returned {status}: {text[:300]}")

    def _ns(self, op: str, body: dict) -> dict:
        return self.call(
            "POST", f"/indexes/{INDEX}/namespaces/{self.namespace}/documents/{op}", body
        )

    def ensure_index(self, timeout: float = 180) -> bool:
        names = [i.get("name") for i in self.call("GET", "/indexes").get("indexes", [])]
        created = INDEX not in names
        if created:
            self.call(
                "POST",
                "/indexes",
                {
                    "name": INDEX,
                    "schema": SCHEMA,
                    "deployment": {
                        "deployment_type": "managed",
                        "cloud": "aws",
                        "region": "us-east-1",
                    },
                },
                ok=(200, 201, 202, 409),
            )
        end = time.time() + timeout
        while time.time() < end:
            if self.call("GET", f"/indexes/{INDEX}").get("status", {}).get("ready"):
                return created
            time.sleep(2)
        raise MemoryError_(f"Index {INDEX} was not ready after {timeout:.0f}s")

    def put(self, *docs: dict) -> None:
        self._ns("upsert", {"documents": list(docs)})

    def fetch(self, ids: list[str]) -> dict[str, dict]:
        return self._ns("fetch", {"ids": ids}).get("documents", {}) if ids else {}

    def put_durably(self, doc: dict, field: str, timeout: float = 120) -> float:
        self.put(doc)
        start, delay = time.time(), 0.2
        while time.time() - start < timeout:
            if self.fetch([doc["_id"]]).get(doc["_id"], {}).get(field) == doc[field]:
                return time.time() - start
            time.sleep(delay)
            delay = min(delay * 1.6, 3)
        raise MemoryError_(
            f"{doc['_id']} was still not readable after {timeout:.0f}s, so nothing was rewound"
        )

    def search(self, error: str, top_k: int = 12, extra: dict | None = None) -> list[dict]:
        where: dict = {"kind": {"$eq": "memory"}}
        if extra:
            where = {"$and": [where, extra]}
        body = {
            "score_by": [
                {"type": "text", "fields": ["signature"], "query": errors.signature(error)},
                {"type": "embed", "field": "error", "query": error},
            ],
            "fusion": {"type": "rrf"},
            "filter": where,
            "top_k": top_k,
            "include_fields": ["*"],
        }
        return self._ns("search", body).get("matches", [])

    def like(self, kind: str, text: str, top_k: int = 14) -> list[dict]:
        return self._ns(
            "search",
            {
                "score_by": [
                    {"type": "text", "fields": ["error"], "query": text},
                    {"type": "embed", "field": "error", "query": text},
                ],
                "fusion": {"type": "rrf"},
                "filter": {"kind": {"$eq": kind}},
                "top_k": top_k,
                "include_fields": ["kind"],
            },
        ).get("matches", [])

    def near(self, kind: str, text: str, top_k: int = 5) -> list[dict]:
        got = self._ns(
            "search",
            {
                "score_by": [{"type": "embed", "field": "error", "query": text}],
                "filter": {"kind": {"$eq": kind}},
                "top_k": top_k,
                "include_fields": ["*"],
            },
        )
        return [{**d, "score": d.get("_score", 0)} for d in got.get("matches", [])]

    def every(self, kind: str, limit: int = 200) -> list[dict]:
        return list(
            self._ns("fetch", {"filter": {"kind": {"$eq": kind}}, "limit": limit})
            .get("documents", {})
            .values()
        )

    def rerank(self, error: str, docs: list[dict]) -> list[float] | None:
        if len(docs) < 2 or os.environ.get("MARLEY_RERANK") == "off":
            return None
        try:
            out = self.call(
                "POST",
                "/rerank",
                {
                    "model": RERANK_MODEL,
                    "query": error,
                    "rank_fields": ["text"],
                    "return_documents": False,
                    "documents": [{"text": d.get("error", "")} for d in docs],
                },
            )
        except MemoryError_:
            return None
        scores = [0.0] * len(docs)
        for row in out.get("data", []):
            scores[row["index"]] = row["score"]
        return scores

    def recall(self, error: str, project: str) -> list[dict]:
        docs = self.search(error)
        if not docs:
            return []
        scores = self.rerank(error, docs)
        how = "reranked"
        if scores is None:
            how, top = "fused", max(d.get("_score", 0) for d in docs) or 1
            scores = [d.get("_score", 0) / top for d in docs]
        best = max(scores) or 1
        merged: dict[str, dict] = {}
        for doc, score in zip(docs, scores, strict=False):
            if score < best * RELEVANT:
                continue
            command = errors.fill(doc.get("remedy", ""), error)
            if not command:
                continue
            m = merged.setdefault(
                command,
                {
                    "command": command,
                    "template": doc["remedy"],
                    "relevance": 0.0,
                    "wins": 0,
                    "losses": 0,
                    "here_wins": 0,
                    "here_losses": 0,
                    "from": [],
                    "how": how,
                },
            )
            m["relevance"] = max(m["relevance"], score / best)
            w, item = len(doc.get("win_ids") or []), len(doc.get("loss_ids") or [])
            m["wins"] += w
            m["losses"] += item
            if doc.get("project") == project:
                m["here_wins"] += w
                m["here_losses"] += item
            m["from"].append(
                {"id": doc["_id"], "project": doc.get("project", ""), "wins": w, "losses": item}
            )
        out = []
        for m in merged.values():
            wins, losses = m["wins"] + 3 * m["here_wins"], m["losses"] + 3 * m["here_losses"]
            m["trust"] = round((wins + 1) / (wins + losses + 2), 3)
            m["score"] = round(m["relevance"] * m["trust"], 4)
            m["relevance"] = round(m["relevance"], 3)
            out.append(m)
        return sorted(out, key=lambda m: (-m["score"], m["command"]))

    def learn(
        self,
        *,
        error: str,
        remedy: str,
        project: str,
        command: str,
        trial: str,
        worked: bool,
        origin: str = "trial",
    ) -> dict:
        sig, template = errors.signature(error), errors.generalise(remedy, error)
        _id = "mem-" + errors.key(project, sig, template)
        doc = self.fetch([_id]).get(_id) or {
            "_id": _id,
            "kind": "memory",
            "error": error,
            "signature": sig,
            "remedy": template,
            "project": project,
            "command": errors.redact(command),
            "origin": origin,
            "win_ids": [],
            "loss_ids": [],
        }
        doc = {k: v for k, v in doc.items() if k != "_score"}
        wins = set(doc.get("win_ids") or []) - {trial}
        losses = set(doc.get("loss_ids") or []) - {trial}
        (wins if worked else losses).add(trial)
        doc.update(
            win_ids=sorted(wins),
            loss_ids=sorted(losses),
            wins=len(wins),
            losses=len(losses),
            updated=int(time.time()),
        )
        self.put(doc)
        return doc
