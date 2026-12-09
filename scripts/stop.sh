#!/usr/bin/env bash
# Para os servidores locais do RTL Visualizer (API em 8000, UI em 5173).
#
#   ./scripts/stop.sh            # encerra os dois
#   ./scripts/stop.sh --dry-run  # só mostra quem seria encerrado
#
# Se você subiu tudo com scripts/dev-toolbox.sh, Ctrl+C naquele terminal já
# encerra os dois processos; este script serve para o caso de eles terem ficado
# rodando em segundo plano.
#
# O casamento é por linha de comando limitada ao diretório deste projeto, não
# por porta: dentro de um user namespace o `ss`/`fuser` não conseguem mapear o
# socket para o pid, e um kill cego por porta poderia atingir outro projeto.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1

# Padrões dos dois servidores deste projeto.
PATTERNS=(
  "uvicorn app\.main:app"
  "node_modules/\.bin/vite"
)

port_busy() {
  local port_hex
  port_hex="$(printf '%04X' "$1")"
  { cat /proc/net/tcp /proc/net/tcp6 2>/dev/null; } |
    awk -v p=":$port_hex" '$2 ~ p"$" && $4 == "0A" {found=1} END{exit !found}'
}

describe() {
  tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null | cut -c1-110
}

# Só python e node executando aqui: evita casar o próprio `bash -c` que chamou
# este script (a linha de comando dele contém o caminho do projeto).
is_server() {
  local first
  first="$(tr '\0' '\n' < "/proc/$1/cmdline" 2>/dev/null | head -1)"
  case "$first" in
    *python*|*node) return 0 ;;
    *) return 1 ;;
  esac
}

found=""
for pattern in "${PATTERNS[@]}"; do
  while read -r pid; do
    [[ -z "$pid" || "$pid" == "$$" ]] && continue
    is_server "$pid" || continue
    cmd="$(describe "$pid")"
    # Só processos deste checkout.
    [[ "$cmd" == *"$ROOT"* ]] || continue
    [[ "$cmd" == *"stop.sh"* ]] && continue
    found+="$pid "
    echo "pid $pid — $cmd"
  done < <(pgrep -f -- "$pattern" 2>/dev/null)
done

if [[ -z "$found" ]]; then
  echo "nenhum servidor deste projeto rodando"
  for port in 8000 5173; do
    port_busy "$port" && echo "aviso: a porta $port está ocupada por outro processo (fora deste projeto)"
  done
  exit 0
fi

if ((DRY)); then
  echo "(dry-run: nada foi encerrado)"
  exit 0
fi

# SIGTERM primeiro: uvicorn e vite fecham conexões e saem limpos.
kill $found 2>/dev/null
for _ in $(seq 1 20); do
  sleep 0.25
  alive=""
  for pid in $found; do
    kill -0 "$pid" 2>/dev/null && alive+="$pid "
  done
  [[ -z "$alive" ]] && break
done
if [[ -n "${alive:-}" ]]; then
  echo "não saíram em 5 s, enviando SIGKILL: $alive"
  kill -9 $alive 2>/dev/null
  sleep 0.3
fi

echo "ok: servidores do RTL Visualizer parados"
for port in 8000 5173; do
  port_busy "$port" && echo "aviso: a porta $port continua ocupada por outro processo"
done
exit 0
