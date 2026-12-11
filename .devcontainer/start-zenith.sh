#!/usr/bin/env bash
set -euo pipefail

if [ ! -f .env ]; then
  cp .env.example .env
fi

alembic -c backend/alembic.ini upgrade head

export VITE_BACKEND_PROXY="${VITE_BACKEND_PROXY:-http://127.0.0.1:8000}"

echo "Starting ZENITH AI FastAPI backend on :8000..."
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 &
BACK_PID=$!

cleanup() {
  kill "$BACK_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "Starting ZENITH AI React + Vite frontend on :5173..."
cd frontend
npm run dev
