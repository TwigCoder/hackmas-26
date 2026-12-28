#!/usr/bin/env bash
# Runs Marley on this computer and opens him in your browser. Ctrl-C stops him.
#   ./scripts/try.sh         what a new visitor sees: a welcome, then an empty home that is kept
#   ./scripts/try.sh mine    the owner's Marley, which can use your connected apps
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-python3}
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Marley needs Python 3.10 or later. Try: PY=python3.14 $0"; exit 1; }
# One package, for the encryption. It goes in a folder of its own here, not into your Python.
if ! "$PY" -c 'import cryptography' 2>/dev/null; then
  V="$(cd "$(dirname "$0")/.." && pwd)/.marley/python"
  [ -x "$V/bin/python" ] && "$V/bin/python" -c 'import cryptography' 2>/dev/null || { echo "Setting up encryption, once."; "$PY" -m venv "$V" && "$V/bin/python" -m pip install -q cryptography; }
  PY="$V/bin/python"
fi
"$PY" scripts/readers.py || true  # lets the page read photos and PDFs; needs the internet once
export PORT=${PORT:-8090} MARLEY_HOST=127.0.0.1 MARLEY_MACHINE=laptop MARLEY_CHILD=1
URL="http://localhost:$PORT/"
if [ "${1:-}" = mine ]; then
  export MARLEY_ROOT="$PWD/.marley/mine" MARLEY_PRACTICE=0
  URL="$URL$("$PY" -m marley key | grep -o '#key=.*')"
else
  export MARLEY_ROOT="$PWD/.marley/practice" MARLEY_PRACTICE=1
fi
( for _ in $(seq 50); do curl -fs "http://localhost:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
  echo "Open $URL"
  if command -v open >/dev/null; then open "$URL"; fi ) &
exec "$PY" -m marley serve
