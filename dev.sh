#!/bin/sh
# Runs the server on 8010 and the web interface, with live reload, on 5173.
set -e
cd "$(dirname "$0")"

uv sync
(cd web && npm install)

uv run uvicorn server.dev:app --host 127.0.0.1 --port 8010 --reload --reload-dir server --timeout-graceful-shutdown 2 &
server=$!
trap 'kill "$server" 2>/dev/null' EXIT INT TERM
echo "Open http://localhost:5173"
(cd web && npm run dev)
