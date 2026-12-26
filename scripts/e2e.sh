#!/usr/bin/env bash
# Plays the three-act story offline, with real process deaths. Needs: pip install pinecone
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python3}; T=$(mktemp -d); FP=${FP:-5081}; export PORT=${PORT:-8091} MARLEY_HOST=127.0.0.1
export MARLEY_ROOT=$T/state MARLEY_PINECONE_URL=http://127.0.0.1:$FP
$PY scripts/fake_pinecone.py $FP & A=$!; sleep 1.5
$PY -m marley seed
$PY -m marley serve & B=$!
trap 'kill $A 2>/dev/null; pkill -P $B 2>/dev/null; kill $B 2>/dev/null; rm -rf "$T"' EXIT
sleep 2.5
for story in thumbnails gifts gifts letters; do
  echo "== $story"
  rm -f "$MARLEY_ROOT/home/last.json"
  curl -fsS -XPOST -H 'X-Marley: 1' localhost:$PORT/api/demo/$story >/dev/null
  for _ in $(seq 120); do [ -f "$MARLEY_ROOT/home/last.json" ] && break; sleep .5; done
  $PY -m marley last
  $PY -c 'import json,sys;[print("  ",j["text"]) for j in map(json.loads,open(sys.argv[1]))]' "$MARLEY_ROOT/home/journal.jsonl"
done
[ -n "${HOLD:-}" ] && { echo HOLD; sleep "$HOLD"; } || true
