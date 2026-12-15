"""Automatic testbench generation.

Honesty rule: this module produces **stimulus**, not a specification. It only
knows what the elaborator knows -- port names and widths, and the clock, reset
and enable inferred from the registers. It does not know the protocol of the
design (a handshake, an instruction sequence, a memory image), so the UI must
label the result as automatic stimulus, never as behaviour of the spec.

The generated bench is deliberately boring and reproducible:

* a free-running clock with a fixed period;
* the reset asserted for a fixed number of cycles, then released;
* pseudo-random data on every remaining input, from a seeded Python RNG, so
  the same source and seed produce the same waveform (no simulator RNG);
* the enable toggled off for two cycles, so a hold condition is visible.

Nothing is inferred about values. An input whose role cannot be established is
driven as data.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from ..models.ir import Module, Port, PortDirection

CLOCK_NAMES = {
    "clk", "clock", "ck", "clk_i", "i_clk", "clock_i", "clk_in", "clk_in_i",
    "sysclk", "sys_clk", "aclk", "sclk", "mclk",
}

DEFAULT_CYCLES = 24
DEFAULT_SEED = 1
DEFAULT_PERIOD_NS = 10
RESET_CYCLES = 2


@dataclass(frozen=True)
class Testbench:
    text: str
    module: str
    scope: str
    tb_scope: str
    internal_clock: str
    clock: str | None
    reset: str | None
    reset_polarity: str | None
    enable: str | None
    enable_polarity: str | None
    data_inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    period_ns: int
    cycles: int
    reset_cycles: int
    seed: int


def _is_input(port: Port) -> bool:
    return port.direction == PortDirection.INPUT


def _pick_clock(module: Module, ports: dict[str, Port]) -> str | None:
    counts: dict[str, int] = {}
    for register in module.registers:
        name = register.clock
        if name and name in ports and _is_input(ports[name]):
            counts[name] = counts.get(name, 0) + 1
    if counts:
        return max(counts.items(), key=lambda item: item[1])[0]
    for port in module.ports:
        if _is_input(port) and port.name.lower() in CLOCK_NAMES:
            return port.name
    return None


def _pick_reset(module: Module, ports: dict[str, Port]) -> tuple[str, str] | None:
    for register in module.registers:
        reset = register.reset
        if reset and reset.signal in ports and _is_input(ports[reset.signal]):
            return reset.signal, reset.polarity
    return None


def _pick_enable(module: Module, ports: dict[str, Port]) -> tuple[str, str] | None:
    for register in module.registers:
        enable = register.enable
        if enable and enable.signal in ports and _is_input(ports[enable.signal]):
            return enable.signal, enable.polarity
    return None


def _unique(base: str, taken: set[str]) -> str:
    name = base
    while name in taken:
        name += "_"
    return name


def _literal(width: int, value: int) -> str:
    return f"{width}'b{value & ((1 << width) - 1):0{width}b}"


def _declare(port: Port) -> str:
    keyword = "reg" if port.direction == PortDirection.INPUT else "wire"
    sign = " signed" if port.signed else ""
    width = "" if port.width == 1 else f" [{port.width - 1}:0]"
    return f"  {keyword}{sign}{width} {port.name};"


def build(
    module: Module,
    module_name: str,
    cycles: int = DEFAULT_CYCLES,
    seed: int = DEFAULT_SEED,
    period_ns: int = DEFAULT_PERIOD_NS,
) -> Testbench:
    """Return a self-contained testbench for ``module``."""
    ports = {p.name: p for p in module.ports}
    clock = _pick_clock(module, ports)
    reset_info = _pick_reset(module, ports)
    enable_info = _pick_enable(module, ports)
    reset = reset_info[0] if reset_info else None
    reset_polarity = reset_info[1] if reset_info else None
    enable = enable_info[0] if enable_info else None
    enable_polarity = enable_info[1] if enable_info else None

    reserved = set(ports) | {"tb", module_name, "dut", "clk", "reset", "enable"}
    internal_clock = _unique("rtlv_clk", reserved)
    instance = _unique("rtlv_dut", reserved | {internal_clock})
    tb_name = _unique("tb", {module_name})

    data_inputs = [
        p.name
        for p in module.ports
        if _is_input(p) and p.name not in {clock, reset, enable}
    ]
    outputs = [p.name for p in module.ports if p.direction == PortDirection.OUTPUT]

    # Testbench stimulus, not cryptographic.
    rng = random.Random(seed)  # nosec B311
    stimulus: list[dict[str, str]] = []
    for index in range(cycles):
        values = {
            name: _literal(ports[name].width, rng.getrandbits(ports[name].width))
            for name in data_inputs
        }
        stimulus.append(values)

    reset_active = "1'b1" if reset_polarity == "positive" else "1'b0"
    reset_inactive = "1'b0" if reset_polarity == "positive" else "1'b1"
    enable_active = "1'b1" if enable_polarity == "positive" else "1'b0"
    enable_inactive = "1'b0" if enable_polarity == "positive" else "1'b1"

    lines: list[str] = [
        "`timescale 1ns / 1ps",
        "// Generated by RTL Visualizer: automatic stimulus, not a specification.",
        f"module {tb_name};",
    ]

    if clock is None and module.registers:
        lines.append(
            "  // WARNING: a register was inferred but no clock port was found."
        )
    lines.append(f"  reg {internal_clock} = 1'b0;")
    for port in module.ports:
        lines.append(_declare(port))

    lines.append("")
    lines.append(f"  // device under test")
    lines.append(f"  {module_name} {instance} (")
    connections = []
    for port in module.ports:
        signal = internal_clock if port.name == clock else port.name
        connections.append(f"    .{port.name}({signal})")
    lines.append(",\n".join(connections))
    lines.append("  );")
    lines.append("")
    lines.append(f"  always #{period_ns // 2} {internal_clock} = ~{internal_clock};")
    lines.append("")
    lines.append("  initial begin")
    lines.append('    $dumpfile("waves.vcd");')
    lines.append(f"    $dumpvars(0, {tb_name});")

    for name in data_inputs:
        lines.append(f"    {name} = {_literal(ports[name].width, 0)};")
    if reset:
        lines.append(f"    {reset} = {reset_active};")
    if enable:
        lines.append(f"    {enable} = {enable_active};")

    if reset:
        lines.append(f"    repeat ({RESET_CYCLES}) @(negedge {internal_clock});")
        lines.append(f"    {reset} = {reset_inactive};")
    else:
        lines.append(f"    repeat ({RESET_CYCLES}) @(negedge {internal_clock});")

    for index, values in enumerate(stimulus):
        lines.append(f"    @(negedge {internal_clock});  // cycle {index}")
        for name, value in values.items():
            lines.append(f"    {name} = {value};")
        if enable:
            held = cycles >= 6 and index in (2, 3)
            lines.append(
                f"    {enable} = {enable_inactive if held else enable_active};"
            )

    lines.append(f"    repeat (2) @(posedge {internal_clock});")
    lines.append("    $finish;")
    lines.append("  end")
    lines.append("endmodule")

    return Testbench(
        text="\n".join(lines) + "\n",
        module=module_name,
        scope=f"{tb_name}.{instance}",
        tb_scope=tb_name,
        internal_clock=internal_clock,
        clock=clock,
        reset=reset,
        reset_polarity=reset_polarity,
        enable=enable,
        enable_polarity=enable_polarity,
        data_inputs=tuple(data_inputs),
        outputs=tuple(outputs),
        period_ns=period_ns,
        cycles=cycles,
        reset_cycles=RESET_CYCLES,
        seed=seed,
    )


def write(bench: Testbench, folder: Path) -> Path:
    """Write the bench as ``tb.sv`` inside ``folder``."""
    path = Path(folder) / "tb.sv"
    path.write_text(bench.text, encoding="utf-8")
    return path
