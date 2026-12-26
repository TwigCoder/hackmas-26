#!/usr/bin/env bash
# Plays all the stories on the real Sprite and prints how each one ended.
set -uo pipefail
NAME=${NAME:-hackmas-marley}; ORG=${ORG:-}
FLY=$(command -v fly || command -v flyctl || echo "$HOME/.fly/bin/fly")
on() { "$FLY" sprites exec -s "$NAME" ${ORG:+-o "$ORG"} -- bash -lc "$1"; }
for i in $(seq 40); do
  on "curl -fsS localhost:8080/api/state | grep -q '\"ready\": true'" >/dev/null 2>&1 && break
  [ "$i" = 40 ] && { echo "Marley isn't ready. His last word:"; on "curl -s localhost:8080/api/state"; exit 1; }
  sleep 3
done
LAST=/home/sprite/marley-state/home/last.json
for story in ${@:-thumbnails gifts gifts letters}; do
  echo "== $story"
  on "rm -f $LAST; curl -fsS -XPOST -H 'X-Marley: 1' localhost:8080/api/demo/$story" || exit 1
  # Each rewind drops the connection, so keep asking until the case is closed.
  for i in $(seq 90); do
    sleep 4
    on "test -f $LAST" >/dev/null 2>&1 && break
    [ "$i" = 90 ] && { echo "No result after 6 minutes"; on "curl -s localhost:8080/api/state"; exit 1; }
  done
  on "cd /home/sprite/marley && MARLEY_ROOT=/home/sprite/marley-state python3 -m marley last; python3 -c 'import json;[print(\"  \",json.loads(l)[\"text\"]) for l in open(\"/home/sprite/marley-state/home/journal.jsonl\")]'"
  sleep 60  # Pinecone can take about a minute to make new memories searchable
done
