#!/usr/bin/env bash
# Sobe backend e frontend em paralelo. Ctrl+C encerra os dois.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ ! -x "$ROOT/backend/.venv/bin/python" ]; then
  echo "criando venv do backend..."
  python3 -m venv "$ROOT/backend/.venv"
  "$ROOT/backend/.venv/bin/pip" install -q -r "$ROOT/backend/requirements.txt"
fi

if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "instalando dependências do frontend..."
  (cd "$ROOT/frontend" && npm install --no-audit --no-fund)
fi

cleanup() {
  kill "${BACK_PID:-}" "${FRONT_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(cd "$ROOT/backend" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload) &
BACK_PID=$!

(cd "$ROOT/frontend" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONT_PID=$!

echo "backend:  http://127.0.0.1:8000/docs"
echo "frontend: http://127.0.0.1:5173"
wait
