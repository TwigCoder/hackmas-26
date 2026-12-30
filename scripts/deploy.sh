#!/usr/bin/env bash
# Puts Marley on a Sprite. Run after `fly auth login`.
#   ./scripts/deploy.sh practice   the version anyone can sign up to, with a separate home for each person
#   ./scripts/deploy.sh mine       just yours, with your apps connected
# The Sprite's address stays private to your Fly organization until you change that.
set -euo pipefail
cd "$(dirname "$0")/.."
MODE=${1:-practice}
case "$MODE" in
  practice) NAME=${NAME:-hackmas-marley} ;;
  mine)     NAME=${NAME:-hackmas-marley-mine} ;;
  *) echo "Usage: $0 practice|mine"; exit 1 ;;
esac
LABEL=${LABEL:-env:production}; ORG=${ORG:-}
FLY=$(command -v fly || command -v flyctl || echo "$HOME/.fly/bin/fly")
[ -x "$FLY" ] || { echo "Install the Fly CLI first: curl -L https://fly.io/install.sh | sh"; exit 1; }
on() { "$FLY" sprites exec -s "$NAME" ${ORG:+-o "$ORG"} -- bash -lc "$1"; }

if ! on true >/dev/null 2>&1; then
  echo "Creating $NAME"
  "$FLY" sprites create ${ORG:+-o "$ORG"} --skip-console --label "$LABEL" "$NAME"
fi

echo "Copying the code"
DIR=/home/sprite/marley; STATE=/home/sprite/marley-state
PACK=$(COPYFILE_DISABLE=1 tar cz --exclude=web/readers --exclude=web/film.mp4 --exclude=__pycache__ marley demos web scripts/readers.py | base64 | tr -d '\n')
on "rm -f /tmp/marley.b64"
while [ -n "$PACK" ]; do on "printf %s '${PACK:0:60000}' >> /tmp/marley.b64"; PACK=${PACK:60000}; done
on "mkdir -p $DIR $STATE && base64 -d /tmp/marley.b64 | tar xz -C $DIR && rm /tmp/marley.b64"
# The film is too big to send that way, so the Sprite fetches it. Without it, the page for judges leaves it out.
on "curl -fsSL --retry 2 -o $DIR/web/film.mp4 https://raw.githubusercontent.com/TwigCoder/hackmas-26/main/web/film.mp4 || rm -f $DIR/web/film.mp4"
[ "$MODE" = practice ] && FLAG=1 || FLAG=0
on "touch $STATE/settings.env && sed -i '/^MARLEY_PRACTICE=/d' $STATE/settings.env && echo MARLEY_PRACTICE=$FLAG >> $STATE/settings.env"

on "python3 -m pip install -q cryptography"
on "cd $DIR && python3 scripts/readers.py" || true

echo "Checking the connections"
RUN="cd $DIR && MARLEY_ROOT=$STATE python3 -m marley"
on "$RUN doctor" || echo "Carrying on without Pinecone."
[ "$MODE" = mine ] && { on "$RUN seed" || true; }
on "/.sprite/bin/sprite-env services delete marley" >/dev/null 2>&1 || true
on "/.sprite/bin/sprite-env services create marley --http-port 8080 --env MARLEY_ROOT=$STATE -- /bin/sh -c 'cd $DIR && exec python3 -m marley serve'"
"$FLY" sprites url -s "$NAME" ${ORG:+-o "$ORG"} || true
[ "$MODE" = mine ] && on "$RUN key"
echo "Done. Next: ./scripts/check.sh $MODE"
