#!/usr/bin/env bash
# Constrói a imagem de simulação e prova que o Icarus roda isolado nela.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${RTLV_SIM_IMAGE:-rtlv-sim:0.1}"

command -v podman >/dev/null 2>&1 || { echo "podman não encontrado" >&2; exit 1; }

echo "== build $IMAGE =="
podman build -t "$IMAGE" -f "$ROOT/docker/Dockerfile.simulation" "$ROOT/docker"

echo "== sandbox: mux.sv =="
W="$(mktemp -d /tmp/opencode/sim-check-XXXX)"
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/src" "$W/out"
chmod 777 "$W/out"
cp "$ROOT/examples/mux/mux.sv" "$W/src/"
chmod -R a+rX "$W/src"

cat > "$W/src/tb.sv" <<'SV'
`timescale 1ns / 1ps
module tb;
  reg rtlv_clk = 1'b0;
  reg [7:0] a;
  reg [7:0] b;
  reg sel;
  wire [7:0] y;
  mux2 rtlv_dut (.a(a), .b(b), .sel(sel), .y(y));
  always #5 rtlv_clk = ~rtlv_clk;
  initial begin
    $dumpfile("waves.vcd");
    $dumpvars(0, tb);
    a = 8'b0; b = 8'b0; sel = 1'b0;
    repeat (2) @(negedge rtlv_clk);
    @(negedge rtlv_clk); a = 8'h22; b = 8'h91; sel = 1'b1;
    @(negedge rtlv_clk); a = 8'hcd; b = 8'hc3; sel = 1'b0;
    repeat (2) @(posedge rtlv_clk);
    $finish;
  end
endmodule
SV
chmod 644 "$W/src/tb.sv"

printf 'set -e\ncd /work/out\n/usr/bin/iverilog -g2012 -o sim.vvp /work/src/tb.sv /work/src/mux.sv\n/usr/bin/vvp -n sim.vvp\n' > "$W/src/run.sh"
chmod 644 "$W/src/run.sh"

podman run --rm \
  --network none \
  --read-only \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --pids-limit 64 \
  --memory 256m \
  --tmpfs /tmp:rw,noexec,nosuid,size=16m \
  -v "$W/src:/work/src:ro" \
  -v "$W/out:/work/out:rw" \
  "$IMAGE" /bin/sh /work/src/run.sh

python3 - "$W/out/waves.vcd" <<'PY'
import sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
assert "$enddefinitions" in text, "VCD sem tabela de variáveis"
assert "rtlv_dut" in text, "VCD não contém a instância do DUT"
assert "#35000" in text, "sem borda de clock em 35 ns"
print("VCD:", len(text), "bytes")
print("OK: Icarus rodou isolado e produziu onda")
PY
