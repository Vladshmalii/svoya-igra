#!/usr/bin/env bash
set -e
export PYTHONPATH="/root/projects/svoya-igra"
cd /root/projects/svoya-igra
exec /root/projects/svoya-igra/.venv/bin/uvicorn server:app --host 0.0.0.0 --port 7777
