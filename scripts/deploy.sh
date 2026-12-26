#!/usr/bin/env bash
# Puts Marley on a Sprite. Run from your computer after `fly auth login`.
# The page stays private to your Fly organization. This script never makes it public.
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=${NAME:-hackmas-marley}; LABEL=${LABEL:-env:production}; ORG=${ORG:-}
FLY=$(command -v fly || command -v flyctl || echo "$HOME/.fly/bin/fly")
[ -x "$FLY" ] || { echo "Install the Fly CLI first: curl -L https://fly.io/install.sh | sh"; exit 1; }
on() { "$FLY" sprites exec -s "$NAME" ${ORG:+-o "$ORG"} -- bash -lc "$1"; }

if ! on true >/dev/null 2>&1; then
  echo "Creating Sprite $NAME"
  "$FLY" sprites create ${ORG:+-o "$ORG"} --skip-console --label "$LABEL" "$NAME"
fi

echo "Copying the code"
DIR=/home/sprite/marley
PACK=$(COPYFILE_DISABLE=1 tar cz marley demos web scripts | base64 | tr -d '\n')
on "rm -f /tmp/marley.b64"
while [ -n "$PACK" ]; do on "printf %s '${PACK:0:60000}' >> /tmp/marley.b64"; PACK=${PACK:60000}; done
on "mkdir -p $DIR && base64 -d /tmp/marley.b64 | tar xz -C $DIR && rm /tmp/marley.b64"

echo "Checking the Pinecone connector"
on "/.sprite/bin/sprite-env connectors find pinecone" | tee /tmp/marley-connector.json
grep -Eq '"match": *"connected"' /tmp/marley-connector.json || {
  echo "This Sprite can't use the Pinecone connector. Its access rule needs the prefix hackmas and the label $LABEL."; exit 1; }

on "cd $DIR && python3 -m marley seed"
on "/.sprite/bin/sprite-env services create marley --cmd python3 --args '-m,marley,serve' --dir $DIR --env MARLEY_ROOT=/home/sprite/marley-state --http-port 8080 --duration 5s"
"$FLY" sprites url -s "$NAME" ${ORG:+-o "$ORG"} || true
echo "Done. Next: ./scripts/check.sh"
