#!/usr/bin/env bash
#
# Start the whole VentureX dev stack in the one order that avoids a page load
# landing while the API is down:
#
#   1. FastAPI backend on 127.0.0.1:8000
#   2. wait until /api/health answers
#   3. Vite dev server on 127.0.0.1:5173, in the foreground
#
# Ctrl-C stops both. If an API is already answering on :8000 it is reused and
# left running, so this can also be run while the backend is open in another
# terminal.
#
#   ./dev.sh                  # API + Vite
#   BACKEND_RELOAD=1 ./dev.sh # same, with uvicorn --reload
#   READY_TIMEOUT=90 ./dev.sh # allow longer for the API to boot

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT/backend"
FRONTEND_DIR="$ROOT/frontend"

API_ORIGIN="http://127.0.0.1:8000"
HEALTH_URL="$API_ORIGIN/api/health"
READY_TIMEOUT="${READY_TIMEOUT:-60}"
BACKEND_LOG="${BACKEND_LOG:-/tmp/venturex-backend.log}"

backend_pid=""

cleanup() {
  if [ -n "$backend_pid" ] && kill -0 "$backend_pid" 2>/dev/null; then
    echo
    echo "==> stopping backend (pid $backend_pid)"
    kill "$backend_pid" 2>/dev/null || true
    wait "$backend_pid" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

api_ready() {
  curl -fsS --max-time 2 "$HEALTH_URL" >/dev/null 2>&1
}

if api_ready; then
  echo "==> API already answering at $API_ORIGIN — reusing it"
else
  if [ ! -x "$BACKEND_DIR/.venv/bin/python" ]; then
    echo "error: $BACKEND_DIR/.venv is missing; see the Install steps in README.md" >&2
    exit 1
  fi

  # A plain string, not an array: macOS ships bash 3.2, where expanding an
  # empty array under `set -u` fails. Unquoted so an empty value adds nothing.
  reload_arg=""
  if [ "${BACKEND_RELOAD:-0}" = "1" ]; then
    reload_arg="--reload"
  fi

  echo "==> starting API on $API_ORIGIN (log: $BACKEND_LOG)"
  (
    cd "$BACKEND_DIR"
    exec ./.venv/bin/python -m uvicorn app.main:app \
      --host 127.0.0.1 --port 8000 $reload_arg
  ) >"$BACKEND_LOG" 2>&1 &
  backend_pid=$!

  printf '==> waiting for %s ' "$HEALTH_URL"
  waited=0
  while ! api_ready; do
    if ! kill -0 "$backend_pid" 2>/dev/null; then
      echo
      echo "error: the API process exited before it answered. Last lines of $BACKEND_LOG:" >&2
      tail -20 "$BACKEND_LOG" >&2
      exit 1
    fi
    if [ "$waited" -ge "$READY_TIMEOUT" ]; then
      echo
      echo "error: the API did not answer within ${READY_TIMEOUT}s. Last lines of $BACKEND_LOG:" >&2
      tail -20 "$BACKEND_LOG" >&2
      exit 1
    fi
    printf '.'
    sleep 1
    waited=$((waited + 1))
  done
  echo " ready"
fi

if [ ! -d "$FRONTEND_DIR/node_modules" ]; then
  echo "error: $FRONTEND_DIR/node_modules is missing; run npm install there first" >&2
  exit 1
fi

cd "$FRONTEND_DIR"
echo "==> starting Vite on http://127.0.0.1:5173 (Ctrl-C stops both)"
echo
npx vite --host 127.0.0.1 --port 5173
