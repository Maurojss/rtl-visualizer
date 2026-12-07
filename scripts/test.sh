#!/usr/bin/env bash
# Roda toda a verificação que o projeto considera obrigatória.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "== backend: pytest =="
(cd "$ROOT/backend" && .venv/bin/python -m pytest -q)

echo "== frontend: typecheck =="
(cd "$ROOT/frontend" && npm run typecheck --silent)

echo "== frontend: vitest =="
(cd "$ROOT/frontend" && npm run test --silent)

echo "== frontend: build =="
(cd "$ROOT/frontend" && npx vite build --logLevel warn)

echo "OK"
