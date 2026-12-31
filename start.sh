#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Load environment variables from .env if present
if [ -f .env ]; then
  set -a
  source .env
  set +a
fi

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-7777}"

exec .venv/bin/uvicorn server:app --host "$HOST" --port "$PORT"
