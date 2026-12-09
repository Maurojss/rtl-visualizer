"""Intermediate Representation (IR) - version 1.

This is the contract between the RTL analysis layer, the API and the frontend.
It is intentionally independent from any EDA tool and from any UI framework.

Design rules (see docs/DATA_MODEL.md):
  * ids are stable and deterministic (derived from module/signal names), so the
    frontend can diff two analyses of the same design;
  * every entity keeps ``source`` provenance (file + line) when available;
  * nothing in this model claims to be a synthesis result unless the producer
    says so (``provenance`` field).
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

IR_VERSION = "1.3.2"


# --------------------------------------------------------------------------- #
# Diagnostics
# --------------------------------------------------------------------------- #
class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class Diagnostic(BaseModel):
    severity: Severity
    code: str = Field(description="Stable machine-readable code, e.g. SV1001")
    message: str
    file: str | None = None
    line: int | None = None
    column: int | None = None


# --------------------------------------------------------------------------- #
# Provenance
# --------------------------------------------------------------------------- #
class SourceRef(BaseModel):
    file: str
    line: int | None = None
    column: int | None = None


Provenance = Literal["rtl-elaboration", "synthesis", "technology-mapping"]


# --------------------------------------------------------------------------- #
# Signals / ports
# --------------------------------------------------------------------------- #
class PortDirection(str, Enum):
    INPUT = "input"
    OUTPUT = "output"
    INOUT = "inout"


class SignalKind(str, Enum):
    PORT = "port"
    WIRE = "wire"
    REG = "reg"
    LOGIC = "logic"
    PARAM = "param"
    IMPLICIT = "implicit"


class Port(BaseModel):
    name: str
    direction: PortDirection
    width: int = 1
    signed: bool = False
    type_name: str = "logic"
    source: SourceRef | None = None


class Signal(BaseModel):
    id: str
    name: str
    kind: SignalKind
    width: int = 1
    signed: bool = False
    packed_dims: list[tuple[int, int]] = Field(default_factory=list)
    source: SourceRef | None = None


# --------------------------------------------------------------------------- #
# Registers
# --------------------------------------------------------------------------- #
class FFType(str, Enum):
    DFF = "DFF"          # plain D flip-flop bank
    DFFE = "DFFE"        # with clock enable
    SDFF = "SDFF"        # synchronous reset
    DFFR = "DFFR"        # asynchronous reset
    DFFS = "DFFS"        # asynchronous set
    DFFSR = "DFFSR"      # asynchronous set + reset
    LATCH = "LATCH"      # level sensitive storage (always_latch / incomplete if)


class ResetType(str, Enum):
    ASYNC = "asynchronous"
    SYNC = "synchronous"


class ResetInfo(BaseModel):
    signal: str
    type: ResetType
    polarity: Literal["positive", "negative"]
    value: str | None = Field(
        default=None, description="Reset value as written in RTL, e.g. 4'b0000"
    )


class EnableInfo(BaseModel):
    signal: str
    polarity: Literal["positive", "negative"]


class Register(BaseModel):
    id: str
    module: str
    name: str
    width: int = 1
    ff_type: FFType = FFType.DFF
    clock: str | None = None
    clock_edge: Literal["posedge", "negedge"] | None = None
    reset: ResetInfo | None = None
    enable: EnableInfo | None = None
    update_condition: str | None = Field(
        default=None, description="Human readable guard, e.g. 'if (en)'"
    )
    source: SourceRef | None = None
    provenance: Provenance = "rtl-elaboration"


# --------------------------------------------------------------------------- #
# Structural graph
# --------------------------------------------------------------------------- #
class Pin(BaseModel):
    name: str
    direction: PortDirection
    width: int = 1


class Component(BaseModel):
    id: str
    kind: str = Field(
        description=(
            "input|output|register|const|add|sub|mul|div|mod|neg|not|"
            "and|or|xor|nand|nor|xnor|shl|shr|eq|ne|lt|le|gt|ge|"
            "land|lor|lnot|mux|concat|slice|instance"
        )
    )
    name: str
    width: int = 1
    ports: list[Pin] = Field(default_factory=list)
    props: dict[str, Any] = Field(default_factory=dict)
    source: SourceRef | None = None
    provenance: Provenance = "rtl-elaboration"


class Endpoint(BaseModel):
    component: str
    pin: str


class Connection(BaseModel):
    id: str
    src: Endpoint
    dst: Endpoint
    net: str
    width: int = 1


class Instance(BaseModel):
    id: str
    module: str
    name: str
    port_map: dict[str, str] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Module / project
# --------------------------------------------------------------------------- #
class Module(BaseModel):
    name: str
    parameters: dict[str, str] = Field(default_factory=dict)
    ports: list[Port] = Field(default_factory=list)
    signals: list[Signal] = Field(default_factory=list)
    registers: list[Register] = Field(default_factory=list)
    components: list[Component] = Field(default_factory=list)
    connections: list[Connection] = Field(default_factory=list)
    instances: list[Instance] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    source: SourceRef | None = None

    @model_validator(mode="after")
    def _check_integrity(self) -> "Module":
        """Reject dangling connections: this is the IR integrity contract."""
        ids = {c.id for c in self.components}
        pins = {c.id: {p.name for p in c.ports} for c in self.components}
        for conn in self.connections:
            for end in (conn.src, conn.dst):
                if end.component not in ids:
                    raise ValueError(
                        f"connection {conn.id}: unknown component {end.component}"
                    )
                if pins[end.component] and end.pin not in pins[end.component]:
                    raise ValueError(
                        f"connection {conn.id}: component {end.component} "
                        f"has no pin {end.pin}"
                    )
        seen: set[str] = set()
        for c in self.components:
            if c.id in seen:
                raise ValueError(f"duplicate component id {c.id}")
            seen.add(c.id)
        return self


class SynthesisStats(BaseModel):
    flip_flops: int = 0
    latches: int = 0
    gates: int = 0
    multiplexers: int = 0
    modules: int = 0
    signals: int = 0
    internal_nets: int = 0


class SynthesisReport(BaseModel):
    tool: str
    version: str | None = None
    available: bool = False
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    message: str | None = None
    sandboxed: bool = Field(
        default=False,
        description="True when the tool ran inside an isolated container.",
    )
    stats: SynthesisStats = Field(default_factory=SynthesisStats)
    netlist: list[Module] = Field(
        default_factory=list,
        description=(
            "Gate-level structure parsed from the netlist the tool produced. "
            "Every entity has provenance='synthesis'; it is never mixed with "
            "the elaborated RTL modules."
        ),
    )
    netlist_diagnostics: list[Diagnostic] = Field(
        default_factory=list,
        description="Problems found while rendering the synthesized netlist.",
    )


class IndependentCheck(BaseModel):
    """Result of parsing the same sources with a second, independent frontend."""

    tool: str = "slang"
    version: str | None = None
    available: bool = False
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    message: str | None = None
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class CrossCheckItem(BaseModel):
    """One invariant compared between the RTL elaboration and the netlist."""

    module: str
    check: str
    label: str
    rtl: str | None = None
    netlist: str | None = None
    status: Literal["ok", "mismatch", "info", "skipped"] = "ok"
    detail: str | None = None


class NetlistCrossCheck(BaseModel):
    """Result of comparing our elaborator against the synthesized netlist."""

    status: Literal["ok", "mismatch", "partial", "unavailable"] = "unavailable"
    summary: str = ""
    compared_modules: int = 0
    skipped_modules: int = 0
    items: list[CrossCheckItem] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class WaveChange(BaseModel):
    """One value change of a signal in the simulation trace (VCD semantics)."""

    t: int = Field(description="Time in nanoseconds.")
    bits: str = Field(description="Value as a binary string, x/z preserved.")
    hex: str | None = Field(
        default=None, description="Hex rendering, or None when x/z are present."
    )


class WaveSignal(BaseModel):
    name: str
    width: int = 1
    direction: PortDirection | None = Field(
        default=None, description="None for internal signals, which are not ports."
    )
    role: Literal[
        "clock", "reset", "enable", "input", "output", "internal"
    ] = "input"
    changes: list[WaveChange] = Field(default_factory=list)


class SimulationReport(BaseModel):
    """Result of simulating the submitted sources with an automatic stimulus.

    ``stimulus="auto"`` is a promise: the waveform comes from a testbench that
    only knows ports, widths and the inferred clock/reset/enable. It is not a
    specification of the design and it does not prove the design correct.
    """

    tool: str = "iverilog"
    version: str | None = None
    available: bool = False
    status: Literal["ok", "unavailable", "error"] = "unavailable"
    message: str | None = None
    sandboxed: bool = False
    module: str | None = None
    clock: str | None = None
    reset: str | None = None
    enable: str | None = None
    period_ns: int = 10
    reset_cycles: int = 2
    cycles: int = 0
    seed: int = 1
    stimulus: str = "auto"
    simulated_ns: int = 0
    sample_times_ns: list[int] = Field(default_factory=list)
    signals: list[WaveSignal] = Field(default_factory=list)
    testbench: str | None = Field(
        default=None, description="Generated testbench, truncated for display."
    )
    diagnostics: list[Diagnostic] = Field(default_factory=list)


class ProjectMeta(BaseModel):
    name: str
    top_module: str | None = None
    files: list[str] = Field(default_factory=list)
    created_at: str | None = None


class AnalysisResult(BaseModel):
    ir_version: str = IR_VERSION
    project: ProjectMeta
    modules: list[Module] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    rtl_stats: SynthesisStats = Field(
        default_factory=SynthesisStats,
        description="Counts from the RTL structural elaboration. Not synthesis.",
    )
    synthesis: SynthesisReport | None = Field(
        default=None,
        description="Only populated by a real synthesis tool run.",
    )
    independent_check: IndependentCheck | None = Field(
        default=None,
        description="Second opinion from an independent frontend (slang), if installed.",
    )
    crosscheck: NetlistCrossCheck | None = Field(
        default=None,
        description=(
            "Structural comparison between the RTL elaboration and the "
            "synthesized netlist. None when synthesis was not requested."
        ),
    )
