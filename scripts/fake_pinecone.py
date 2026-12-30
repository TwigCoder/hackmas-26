import hashlib
import json
import math
import os
import re
import sys
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import msgspec
from pinecone.models.documents import requests as R

LAG = float(os.environ.get("LAG", "0.6"))
indexes, docs, history = {}, {}, []


def grams(t):
    t = re.sub(r"\W+", " ", t.lower())
    return Counter(t[i : i + 3] for i in range(len(t) - 2))


def cos(a, b):
    dot = sum(v * b[k] for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values())) or 1)


def overlap(q, t):
    q, t = set(re.findall(r"\w+", q.lower())), set(re.findall(r"\w+", t.lower()))
    return len(q & t) / (len(q) or 1)


def matches(d, f):
    for k, v in f.items():
        if k == "$and":
            if not all(matches(d, x) for x in v):
                return False
        elif set(v) == {"$match_all"}:
            if not set(v["$match_all"].split()) <= set(str(d.get(k, "")).split()):
                return False
        elif set(v) != {"$eq"}:
            raise ValueError(f"unsupported filter {v}")
        elif k in ("error", "signature"):
            raise ValueError("$eq on a data field")
        elif d.get(k) != v["$eq"]:
            return False
    return True


def dense(t):
    v = [0.0] * 1024
    for g, n in grams(t).items():
        v[int(hashlib.md5(g.encode()).hexdigest(), 16) % 1024] += n
    s = math.sqrt(sum(x * x for x in v)) or 1
    return [x / s for x in v]


def sparse(t):
    c = Counter(
        int(hashlib.md5(w.encode()).hexdigest()[:8], 16) for w in set(re.findall(r"\w+", t.lower()))
    )
    return {"sparse_indices": sorted(c), "sparse_values": [1.0] * len(c)}


def visible():
    now = time.time()
    return {k: next((d for at, d in reversed(v) if now - at >= LAG), None) for k, v in docs.items()}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, code, v):
        b = json.dumps(v).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/clear":
            docs.clear()
            history.clear()
            return self.out(200, {})
        if self.path == "/history":
            return self.out(200, {"history": history})
        if self.path == "/indexes":
            return self.out(200, {"indexes": list(indexes.values())})
        i = indexes.get(self.path.rsplit("/", 1)[-1])
        return self.out(200, i) if i else self.out(404, {"error": "no index"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        history.append((self.path, body))
        try:
            assert not self.headers.get("Api-Key") and not self.headers.get("Authorization"), (
                "a key was sent"
            )
            assert self.headers.get("X-Pinecone-Api-Version") == "2026-10", "wrong API version"
            self.out(200, self.route(body))
        except Exception as e:
            self.out(400, {"error": f"{type(e).__name__}: {e}"})

    def route(self, b):
        """Answer one request the way Pinecone would."""
        if self.path == "/indexes":
            for f in b["schema"]["fields"].values():
                assert (
                    {"full_text_search", "embed", "sparse_embed"} & set(f)
                    or f["type"] in ("dense_vector", "sparse_vector")
                    and not (f["type"] == "sparse_vector" and "metric" in f)
                )
            indexes[b["name"]] = {
                "name": b["name"],
                "status": {"ready": True},
                "schema": b["schema"],
            }
            return indexes[b["name"]]
        if self.path == "/embed":
            return {
                "data": [
                    {"values": dense(i["text"])}
                    if b["model"].startswith("llama")
                    else sparse(i["text"])
                    for i in b["inputs"]
                ]
            }
        if m := re.fullmatch(r"/indexes/([\w-]+)/describe_index_stats", self.path):
            n = Counter(k[0][1] for k, d in visible().items() if d and k[0][0] == m[1])
            return {"namespaces": {k: {"vectorCount": v} for k, v in n.items()}}
        if self.path == "/rerank":
            rows = [
                {"index": i, "score": cos(grams(b["query"]), grams(d["text"]))}
                for i, d in enumerate(b["documents"])
            ]
            return {
                "model": b["model"],
                "data": sorted(rows, key=lambda r: -r["score"]),
                "usage": {"rerank_units": 1},
            }
        m = re.fullmatch(r"/indexes/([\w-]+)/namespaces/([\w-]+)/documents/(\w+)", self.path)
        assert m and m[1] in indexes, "bad path or index"
        ns, op = (m[1], m[2]), m[3]
        fields = indexes[m[1]]["schema"]["fields"]
        if op == "upsert":
            for d in R.UpsertDocumentsRequest(**b).documents:
                assert not any(
                    isinstance(v, dict)
                    and fields.get(k, {}).get("type") != "sparse_vector"
                    or v is None
                    for k, v in d.items()
                ), "nested or null metadata"
                assert all(k in d for k, f in fields.items() if f["type"].endswith("_vector")), (
                    "a vector is missing"
                )
                assert "meaning" not in d or len(d["meaning"]) == 1024
                assert "terms" not in d or 0 < len(d["terms"]["indices"]) == len(
                    d["terms"]["values"]
                )
                docs.setdefault((ns, d["_id"]), []).append((time.time(), d))
            return {"upserted_count": len(b["documents"])}
        now = {k[1]: d for k, d in visible().items() if k[0] == ns and d}
        if op == "fetch":
            r = R.FetchDocumentsRequest(**b)
            got = (
                {i: now[i] for i in r.ids if i in now}
                if r.ids
                else {i: d for i, d in now.items() if matches(d, r.filter)}
            )
            return {"documents": got, "namespace": ns[1], "usage": {}}
        if op == "delete":
            if b.get("delete_all") or b.get("filter"):
                assert any(k[0] == ns for k in docs), "404"
                for i in [
                    i for i, d in now.items() if b.get("delete_all") or matches(d, b["filter"])
                ]:
                    docs[(ns, i)].append((time.time(), None))
                return {"matched_records": 0}
            for i in R.DeleteDocumentsRequest(**b).ids:
                docs.setdefault((ns, i), []).append((time.time(), None))
            return {}
        if op == "search":
            r = R.SearchDocumentsRequest(**b)
            if any("alias" in c for c in b["score_by"]):
                return self.fused(
                    b, [d for d in now.values() if matches(d, b.get("filter") or {})], ns
                )
            for clause in [
                c for c in b["score_by"] if c["type"] not in ("dense_vector", "sparse_vector")
            ]:
                msgspec.convert(clause, R._CLAUSES_BY_TAG[clause["type"]])
            pool, fused = [d for d in now.values() if matches(d, r.filter or {})], Counter()
            alone = len(b["score_by"]) == 1
            for c in b["score_by"]:
                if c["type"] == "dense_vector":
                    for d in pool:
                        fused[d["_id"]] += sum(
                            x * y for x, y in zip(c["values"], d["meaning"], strict=False)
                        )
                    continue
                fields = c.get("fields") or [c["field"]]
                fn = overlap if c["type"] == "text" else (lambda q, t: cos(grams(q), grams(t)))
                rank = sorted(
                    (
                        (fn(c["query"], " ".join(d.get(f, "") for f in fields)), d["_id"])
                        for d in pool
                    ),
                    reverse=True,
                )
                for n, (s, i) in enumerate(rank):
                    if s > 0:
                        fused[i] += s if alone else 1 / (61 + n)
            return {
                "matches": [{**now[i], "_score": s} for i, s in fused.most_common(r.top_k)],
                "namespace": ns[1],
                "usage": {},
            }
        raise ValueError(op)

    def fused(self, b, pool, ns):
        weight = b["fusion"]["clauses"]
        assert (
            b["fusion"]["type"] == "rrf"
            and set(weight) == {c["alias"] for c in b["score_by"]}
            and len(weight) > 1
        )
        total, by = Counter(), {}
        for n, c in enumerate(b["score_by"]):
            if c["type"] == "dense_vector":

                def score(d):
                    return sum(x * y for x, y in zip(c["values"], d["meaning"], strict=False))
            elif c["type"] == "sparse_vector":
                q = dict(
                    zip(c["sparse_values"]["indices"], c["sparse_values"]["values"], strict=False)
                )

                def score(d):
                    return sum(
                        q.get(i, 0) * v
                        for i, v in zip(d["terms"]["indices"], d["terms"]["values"], strict=False)
                    )
            else:

                def score(d):
                    return overlap(c["query"], " ".join(d.get(f, "") for f in c["fields"]))

            for k, (v, i) in enumerate(sorted(((score(d), d["_id"]) for d in pool), reverse=True)):
                if v > 0:
                    total[i] += weight[c["alias"]]["weight"] / (61 + k)
                    by.setdefault(i, [None] * len(b["score_by"]))[n] = {"rank": k + 1, "score": v}
        now = {d["_id"]: d for d in pool}
        return {
            "matches": [
                {**now[i], "_score": v, "_clauses": by[i]} for i, v in total.most_common(b["top_k"])
            ],
            "namespace": ns[1],
        }


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5081
    print(f"Fake Pinecone on {port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
