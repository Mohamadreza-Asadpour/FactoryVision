#!/usr/bin/env bash
# FactoryVision AI - full local development stack (backend + frontend).
# Usage: scripts/dev.sh            (SQLite + embedded PLC + simulated camera)
set -e
cd "$(dirname "$0")/.."

echo "[factoryvision] starting backend on :8000"
python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 &
BACK_PID=$!

echo "[factoryvision] starting frontend on :3000"
cd frontend
if [ ! -d node_modules ]; then npm install; fi
npm run dev -- --host 0.0.0.0 --port 3000 &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null" EXIT
echo "[factoryvision] backend :8000 (pid $BACK_PID) | frontend :3000 (pid $FRONT_PID)"
wait
