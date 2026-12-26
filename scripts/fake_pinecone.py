"""An offline stand-in for the Pinecone gateway. Development and tests only.

It checks every body against the official SDK's request classes, and hides writes for
LAG seconds the way an eventually consistent store does. Its "embeddings" are character
trigrams, so it says nothing about real retrieval quality.
"""
import json, math, os, re, sys, time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import msgspec
from pinecone.models.documents import requests as R

LAG = float(os.environ.get("LAG", "0.6"))
indexes, docs, history = {}, {}, []


def grams(t):
    t = re.sub(r"\W+", " ", t.lower())
    return Counter(t[i:i + 3] for i in range(len(t) - 2))

def cos(a, b):
    dot = sum(v * b[k] for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values())) or 1)

def overlap(q, t):
    q, t = set(re.findall(r"\w+", q.lower())), set(re.findall(r"\w+", t.lower()))
    return len(q & t) / (len(q) or 1)

def matches(d, f):
    for k, v in f.items():
        if k == "$and":
            if not all(matches(d, x) for x in v): return False
        elif set(v) != {"$eq"}: raise ValueError(f"unsupported filter {v}")
        elif k in ("error", "signature"): raise ValueError("$eq on a data field")
        elif d.get(k) != v["$eq"]: return False
    return True

def visible():
    now = time.time()
    return {k: next((d for at, d in reversed(v) if now - at >= LAG), None) for k, v in docs.items()}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, v):
        b = json.dumps(v).encode()
        self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/indexes": return self.out(200, {"indexes": list(indexes.values())})
        i = indexes.get(self.path.rsplit("/", 1)[-1])
        return self.out(200, i) if i else self.out(404, {"error": "no index"})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        history.append((self.path, body))
        try:
            assert not self.headers.get("Api-Key") and not self.headers.get("Authorization"), "a key was sent"
            assert self.headers.get("X-Pinecone-Api-Version") == "2026-10", "wrong API version"
            self.out(200, self.route(body))
        except Exception as e:
            self.out(400, {"error": f"{type(e).__name__}: {e}"})
    def route(self, b):
        if self.path == "/indexes":
            for f in b["schema"]["fields"].values(): assert {"full_text_search", "embed", "sparse_embed"} & set(f)
            indexes[b["name"]] = {"name": b["name"], "status": {"ready": True}}; return indexes[b["name"]]
        if self.path == "/rerank":
            rows = [{"index": i, "score": cos(grams(b["query"]), grams(d["text"]))} for i, d in enumerate(b["documents"])]
            return {"model": b["model"], "data": sorted(rows, key=lambda r: -r["score"]), "usage": {"rerank_units": 1}}
        m = re.fullmatch(r"/indexes/([\w-]+)/namespaces/([\w-]+)/documents/(\w+)", self.path)
        assert m and m[1] in indexes, "bad path or index"
        ns, op = m[2], m[3]
        if op == "upsert":
            for d in R.UpsertDocumentsRequest(**b).documents:
                assert not any(isinstance(v, dict) or v is None for v in d.values()), "nested or null metadata"
                docs.setdefault((ns, d["_id"]), []).append((time.time(), d))
            return {"upserted_count": len(b["documents"])}
        now = {k[1]: d for k, d in visible().items() if k[0] == ns and d}
        if op == "fetch":
            r = R.FetchDocumentsRequest(**b)
            got = {i: now[i] for i in r.ids if i in now} if r.ids else {i: d for i, d in now.items() if matches(d, r.filter)}
            return {"documents": got, "namespace": ns, "usage": {}}
        if op == "delete":
            for i in R.DeleteDocumentsRequest(**b).ids: docs.setdefault((ns, i), []).append((time.time(), None))
            return {}
        if op == "search":
            r = R.SearchDocumentsRequest(**b)
            for clause in b["score_by"]:
                msgspec.convert(clause, R._CLAUSES_BY_TAG[clause["type"]])
            pool, fused = [d for d in now.values() if matches(d, r.filter or {})], Counter()
            alone = len(b["score_by"]) == 1
            for c in b["score_by"]:
                fields = c.get("fields") or [c["field"]]
                fn = overlap if c["type"] == "text" else (lambda q, t: cos(grams(q), grams(t)))
                rank = sorted(((fn(c["query"], " ".join(d.get(f, "") for f in fields)), d["_id"]) for d in pool), reverse=True)
                for n, (s, i) in enumerate(rank):
                    if s > 0: fused[i] += s if alone else 1 / (61 + n)
            return {"matches": [{**now[i], "_score": s} for i, s in fused.most_common(r.top_k)], "namespace": ns, "usage": {}}
        raise ValueError(op)

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5081
    print(f"Fake Pinecone on {port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
