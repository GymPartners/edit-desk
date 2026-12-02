#!/usr/bin/env bash
# Start Edit Desk: the web page and the worker together. Ctrl-C stops both.
cd "$(dirname "$(readlink -f "$0")")"
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" app/worker.py & W=$!
trap 'kill $W 2>/dev/null' EXIT INT TERM
"$PY" app/server.py
