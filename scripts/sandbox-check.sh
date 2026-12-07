#!/usr/bin/env bash
# Constrói a imagem de sandbox e prova que o Yosys roda isolado nela.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${RTLV_SANDBOX_IMAGE:-rtlv-yosys:0.1}"

command -v podman >/dev/null 2>&1 || { echo "podman não encontrado" >&2; exit 1; }

echo "== build $IMAGE =="
podman build -t "$IMAGE" -f "$ROOT/docker/Dockerfile.sandbox" "$ROOT/docker"

echo "== sandbox: counter.sv =="
W="$(mktemp -d /tmp/opencode/sbx-check-XXXX)"
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/src" "$W/out"
chmod 777 "$W/out"
cp "$ROOT/examples/counter/counter.sv" "$W/src/"
chmod -R a+rX "$W/src"

printf 'read_verilog -sv /work/src/counter.sv\nhierarchy -top counter\nproc\nopt\nwrite_json /work/out/netlist.json\n' > "$W/src/run.ys"
chmod 644 "$W/src/run.ys"

podman run --rm \
  --network none \
  --read-only \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --pids-limit 64 \
  --memory 512m \
  --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  -v "$W/src:/work/src:ro" \
  -v "$W/out:/work/out:rw" \
  "$IMAGE" -q -s /work/src/run.ys

python3 - "$W/out/netlist.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
module = data["modules"]["counter"]
cells = {c["type"]: len(c.get("connections", {}).get("D", [])) for c in module["cells"].values()}
ff = cells.get("$adff", 0)
print("creator:", data.get("creator"))
print("cells:", cells)
assert ff == 4, f"esperado 4 bits de FF, obtido {ff}"
print("OK: 4 flip-flops, igual ao rtl_stats")
PY
