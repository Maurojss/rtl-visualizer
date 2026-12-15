#!/usr/bin/env bash
# Relatório de ambiente e evidências do RTL Visualizer.
#
# Uso:
#   ./scripts/env-report.sh          # versões e sondas (rápido, sem rede)
#   ./scripts/env-report.sh --full   # + pytest, typecheck, vitest e build
#
# Regra do projeto: nada aqui inventa resultado. Ferramenta ausente ou bloqueada
# pela política aparece como tal, com o motivo.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROBE_PY="$ROOT/backend/.venv/bin/python"
[ -x "$PROBE_PY" ] || PROBE_PY="$(command -v python3 || true)"

FULL=0
[ "${1:-}" = "--full" ] && FULL=1

echo "== ambiente =="
echo "data:    $(date -Iseconds)"
echo "os:      $(uname -srm)"
echo "python:  $("$PROBE_PY" -V 2>&1)"
echo "node:    $(node -v 2>/dev/null || echo 'ausente')"
echo "npm:     $(npm -v 2>/dev/null || echo 'ausente')"
echo "yosys:   $(yosys -V 2>/dev/null || echo 'ausente')"
echo "iverilog: $(iverilog -V 2>/dev/null | head -1 || echo 'ausente')"
echo

echo "== sondas do backend (sem executar código do usuário) =="
if [ -n "$PROBE_PY" ]; then
  (cd "$ROOT/backend" && "$PROBE_PY" - <<'PY'
import json
import sys

sys.path.insert(0, ".")

def line(label, value):
    print(f"{label:10} {value}")

try:
    from app.synthesis import sandbox, yosys

    line("yosys", json.dumps(yosys.probe(), ensure_ascii=False))
    line("sandbox", json.dumps(sandbox.probe(), ensure_ascii=False))
except Exception as exc:  # noqa: BLE001 - the report must survive a broken import
    line("síntese", f"indisponível no host: {exc}")

try:
    from app.simulation import runner

    line("simulação", json.dumps(runner.probe(), ensure_ascii=False))
except Exception as exc:  # noqa: BLE001
    line("simulação", f"indisponível no host: {exc}")

try:
    import pyslang

    line("pyslang", getattr(pyslang, "__version__", "instalado"))
except Exception:  # noqa: BLE001
    line("pyslang", "ausente (segunda opinião desligada)")
PY
  ) || echo "sondas falharam: o backend não importa neste Python"
else
  echo "python do backend não encontrado (crie backend/.venv)"
fi
echo

if [ "$FULL" = "1" ]; then
  echo "== testes e build =="
  (cd "$ROOT/backend" && "$PROBE_PY" -m pytest -q 2>&1 | tail -2) || true
  (cd "$ROOT/frontend" && npm run typecheck 2>&1 | tail -3) || true
  (cd "$ROOT/frontend" && npx vitest run 2>&1 | grep -E "Test Files|Tests " ) || true
  (cd "$ROOT/frontend" && npm run build 2>&1 | tail -4) || true
  echo
fi

cat <<'NOTE'
Lembrete honesto:
  - síntese/simulação só rodam isoladas quando a imagem do podman existe;
  - sem imagem e sem RTLV_ALLOW_UNSANDBOXED_*=1, o resultado é "unavailable";
  - "--full" reescreve frontend/dist, que é artefato local (gitignored).
NOTE
