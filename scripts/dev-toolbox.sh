#!/usr/bin/env bash
# Sobe backend + frontend DENTRO do toolbox, com síntese habilitada.
#
# Aviso: o toolbox compartilha $HOME e a rede do host. Ele não é sandbox de
# segurança; por isso a síntese só é habilitada aqui, para uso local e confiável.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="${RTLV_TOOLBOX:-debian-toolbox-unstable}"
VENV="${RTLV_VENV:-.venv-tb}"

if ! command -v toolbox >/dev/null 2>&1; then
  echo "toolbox não encontrado no PATH" >&2
  exit 1
fi

if ! toolbox run -c "$CONTAINER" true 2>/dev/null; then
  echo "container '$CONTAINER' indisponível. Liste com: toolbox list" >&2
  exit 1
fi

cleanup() {
  kill "${BACK_PID:-}" "${FRONT_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "container: $CONTAINER"
echo "síntese:  habilitada (RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1, uso local)"
echo "simulação: habilitada (RTLV_ALLOW_UNSANDBOXED_SIMULATION=1, uso local)"

toolbox run -c "$CONTAINER" bash -lc "
  cd '$ROOT/backend'
  if [ ! -x $VENV/bin/python ]; then
    echo 'criando venv...'
    python3 -m venv $VENV
    $VENV/bin/pip install -q -r requirements.txt
  fi
  RTLV_ALLOW_UNSANDBOXED_SYNTHESIS=1 \
  RTLV_ALLOW_UNSANDBOXED_SIMULATION=1 \
  $VENV/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
" &
BACK_PID=$!

toolbox run -c "$CONTAINER" bash -lc "
  cd '$ROOT/frontend'
  if [ ! -d node_modules ]; then npm install --no-audit --no-fund; fi
  npm run dev -- --host 127.0.0.1 --port 5173
" &
FRONT_PID=$!

echo "backend:  http://127.0.0.1:8000/docs"
echo "frontend: http://127.0.0.1:5173"
wait
