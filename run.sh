#!/usr/bin/env bash
# Start STOCKASTIC backend (port 8000) and frontend (port 3000). Ctrl+C stops both.
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/backend/.venv/bin/python"
[ -x "$PY" ] || PY="$ROOT/backend/.venv/Scripts/python.exe"
(cd "$ROOT/backend" && "$PY" -m uvicorn app.main:app --port 8000) &
BACK=$!
trap 'kill $BACK 2>/dev/null' EXIT
cd "$ROOT/frontend" && npm run dev
