#!/usr/bin/env bash
# Exercises a deployed Marley. Usage: ./scripts/check.sh shared|mine
# shared uses it like a new visitor would (visit.py), then deletes the home it made.
set -uo pipefail
MODE=${1:-shared}; [ "$MODE" = practice ] && MODE=shared; ORG=${ORG:-}
[ "$MODE" = mine ] && NAME=${NAME:-hackmas-marley-mine} || NAME=${NAME:-hackmas-marley}
FLY=$(command -v fly || command -v flyctl || echo "$HOME/.fly/bin/fly")
on() { "$FLY" sprites exec -s "$NAME" ${ORG:+-o "$ORG"} -- bash -lc "$1"; }
STATE=/home/sprite/marley-state
for i in $(seq 30); do on "curl -fsS localhost:8080/healthz" >/dev/null 2>&1 && break; [ "$i" = 30 ] && { echo "Marley isn't answering"; exit 1; }; sleep 2; done

if [ "$MODE" = shared ]; then
  on "echo $(base64 < "$(dirname "$0")/visit.py" | tr -d '\n') | base64 -d | python3 - http://localhost:8080"
  exit $?
fi

echo "Two repairs that should rewind the whole Sprite, for real. Each rewind drops the connection."
# The cache teaches him that deleting the database works. On the gift list, that is wrong.
for job in thumbnails gifts; do
  echo "== $job"
  on "rm -rf /home/sprite/job-$job $STATE/home/last.json; cp -r /home/sprite/marley/demos/$job /home/sprite/job-$job && cd /home/sprite/job-$job && python3 manage.py break &&
    echo '{\"command\":\"python3 manage.py report\",\"cwd\":\"/home/sprite/job-$job\",\"project\":\"$job\"}' > $STATE/inbox/tmp && mv $STATE/inbox/tmp $STATE/inbox/check.json"
  for i in $(seq 90); do
    sleep 4; on "test -f $STATE/home/last.json" >/dev/null 2>&1 && break
    [ "$i" = 90 ] && { echo "No result after 6 minutes"; on "tail -40 /.sprite/logs/services/marley* 2>/dev/null"; exit 1; }
  done
  on "cd /home/sprite/marley && MARLEY_ROOT=$STATE python3 -m marley last; python3 -c 'import json;[print(\"  \",json.loads(l)[\"text\"]) for l in open(\"$STATE/home/journal.jsonl\")]'"
  sleep ${PAUSE:-60}  # new memories can take about a minute to become searchable
done
