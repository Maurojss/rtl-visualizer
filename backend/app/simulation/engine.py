"""Simulation pipeline: sources -> automatic testbench -> VCD -> IR trace."""

from __future__ import annotations

from ..models.ir import (
    Diagnostic,
    PortDirection,
    Severity,
    SignalKind,
    SimulationReport,
    WaveChange,
    WaveSignal,
)
from . import runner, testbench, vcd

MAX_CYCLES = 128
MIN_CYCLES = 2
MAX_TESTBENCH_CHARS = 16_000
# Internal wires are useful (FSM state, datapath nets) but a huge design must
# not turn the report into a dump of every temporary. Registers come first.
MAX_INTERNAL_SIGNALS = 48


def simulate(
    files: list[tuple[str, str]],
    project_name: str = "untitled",
    top_module: str | None = None,
    cycles: int = testbench.DEFAULT_CYCLES,
    seed: int = testbench.DEFAULT_SEED,
) -> SimulationReport:
    """Simulate the design and record what was requested on every outcome.

    A failure report is still a report about *this* request: it must carry the
    clamped cycle count and seed so the UI does not show defaults the user never
    asked for. ``_simulate`` does the work; this wrapper stamps the request.
    """
    clamped_cycles = max(MIN_CYCLES, min(MAX_CYCLES, int(cycles)))
    clamped_seed = max(0, min(2**31 - 1, int(seed)))
    report = _simulate(files, project_name, top_module, clamped_cycles, clamped_seed)
    report.cycles = clamped_cycles
    report.seed = clamped_seed
    return report


def _simulate(
    files: list[tuple[str, str]],
    project_name: str,
    top_module: str | None,
    cycles: int,
    seed: int,
) -> SimulationReport:
    """Simulate the design with automatic stimulus and return a trace.

    The structural analysis is run again here without synthesis: the simulator
    needs the elaborated ports, not the netlist. It is cheap (no tool is
    invoked) and keeps this endpoint independent from the synthesis path.
    """
    from ..analyzers.engine import AnalysisLimitError, analyze_sources

    if not runner.available():
        return unavailable(_unavailable_reason(runner.probe()))

    try:
        analysis = analyze_sources(
            files, project_name, top_module, run_synthesis=False
        )
    except AnalysisLimitError as exc:
        return _error("error", str(exc), code="SV4010")

    name = analysis.project.top_module
    module = next((m for m in analysis.modules if m.name == name), None)
    if module is None:
        return _error(
            "error",
            "no top module could be determined, so there is nothing to simulate",
            code="SV4011",
        )

    bench = testbench.build(module, name, cycles=cycles, seed=seed)
    run = runner.run(files, bench.text)

    if run.error:
        report = _error(
            "error",
            run.error,
            code="SV4002" if run.returncode > 0 else "SV4003",
            module=name,
        )
        report.testbench = bench.text[:MAX_TESTBENCH_CHARS]
        if run.output:
            report.message = f"{run.error}: {run.output[:1200]}"
        return report

    parsed = vcd.parse(run.vcd or "")
    prefix = f"{bench.scope}."
    clock_trace = parsed.changes(
        f"{bench.tb_scope}.{bench.internal_clock}"
    )
    sample_times = vcd.rising_edges(clock_trace)
    if not sample_times:
        report = _error(
            "error",
            "the simulator produced a dump without a single clock edge",
            code="SV4004",
            module=name,
        )
        report.sandboxed = run.sandboxed
        report.testbench = bench.text[:MAX_TESTBENCH_CHARS]
        return report

    signals: list[WaveSignal] = []
    diagnostics: list[Diagnostic] = []
    for port in module.ports:
        trace = parsed.changes(prefix + port.name)
        role = "input" if port.direction == PortDirection.INPUT else "output"
        if port.direction == PortDirection.INOUT:
            role = "input"
        if port.name == bench.clock:
            role = "clock"
        elif port.name == bench.reset:
            role = "reset"
        elif port.name == bench.enable:
            role = "enable"
        if not trace:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code="SV4005",
                    message=(
                        f"port {port.name!r} did not appear in the dump; it is "
                        "shown as unknown"
                    ),
                )
            )
        signals.append(
            WaveSignal(
                name=port.name,
                width=port.width,
                direction=port.direction,
                role=role,
                changes=_wave_changes(trace),
            )
        )

    port_names = {port.name for port in module.ports}
    seen = set(port_names)
    internal = []
    for signal in module.signals:
        if signal.kind == SignalKind.PARAM or signal.name in seen:
            continue
        seen.add(signal.name)
        internal.append(signal)
    internal.sort(key=lambda signal: 0 if signal.kind == SignalKind.REG else 1)
    shown = 0
    for signal in internal:
        if shown >= MAX_INTERNAL_SIGNALS:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.WARNING,
                    code="SV4006",
                    message=(
                        f"more than {MAX_INTERNAL_SIGNALS} internal signals carry "
                        "data; the waveform shows the first ones (registers first)"
                    ),
                )
            )
            break
        trace = parsed.changes(prefix + signal.name)
        if not trace:
            # A net the simulator did not dump is not invented; the canvas keeps
            # it unlabelled.
            continue
        signals.append(
            WaveSignal(
                name=signal.name,
                width=max(1, signal.width),
                role="internal",
                changes=_wave_changes(trace),
            )
        )
        shown += 1

    return SimulationReport(
        tool="iverilog",
        version=run.version,
        available=True,
        status="ok",
        message=_summary(bench, len(sample_times)),
        sandboxed=run.sandboxed,
        module=name,
        clock=bench.clock,
        reset=bench.reset,
        enable=bench.enable,
        period_ns=bench.period_ns,
        reset_cycles=bench.reset_cycles,
        cycles=bench.cycles,
        seed=seed,
        stimulus="auto",
        simulated_ns=sample_times[-1] - sample_times[0],
        sample_times_ns=sample_times,
        signals=signals,
        testbench=bench.text[:MAX_TESTBENCH_CHARS],
        diagnostics=diagnostics,
    )


def _unavailable_reason(info: dict) -> str:
    """Say exactly why no simulator ran.

    "not found" and "found but blocked by policy" are different facts, and the
    report must not blur them: a user who installed Icarus deserves to be told
    that the flag is what is missing, not the binary.
    """
    binary = info.get("local_binary")
    if binary:
        parts = [
            f"Icarus Verilog is installed at {binary}, but running a simulator "
            "on untrusted RTL outside a container is blocked by policy "
            "(RTLV_ALLOW_UNSANDBOXED_SIMULATION=1 on a trusted host)"
        ]
    else:
        parts = ["Icarus Verilog is not installed on this host"]

    if not info.get("podman"):
        parts.append("podman is not installed, so no sandbox is possible")
    elif not info.get("image_present"):
        parts.append(
            f"the sandbox image '{info.get('image')}' is not available "
            "(not built, or podman cannot start on this host)"
        )

    return (
        "no simulation backend is available: "
        + "; ".join(parts)
        + ". The structural views do not depend on this."
    )


def _wave_changes(trace: list[tuple[int, str]]) -> list[WaveChange]:
    return [
        WaveChange(t=stamp, bits=bits, hex=vcd.as_hex(bits))
        for stamp, bits in trace
    ]


def _summary(bench: testbench.Testbench, rows: int) -> str:
    """Describe the stimulus without claiming signals the design does not have.

    A combinational design has no reset; its first cycles are a settling window.
    Calling that "reset" would put a word on the report that the DUT cannot
    honour, so the wording follows the bench.
    """
    parts = [
        "estímulo automático",
        f"clock interno de {bench.period_ns} ns",
    ]
    if bench.reset:
        parts.append(f"{bench.reset_cycles} ciclos de reset em {bench.reset}")
    else:
        parts.append(
            f"{bench.reset_cycles} ciclos iniciais de acomodação (o DUT não tem reset)"
        )
    parts += [
        f"{bench.cycles} ciclos de dados",
        f"seed {bench.seed}",
    ]
    if bench.enable:
        parts.append(f"enable {bench.enable} inativo em dois ciclos")
    return ", ".join(parts) + f" — {rows} bordas amostradas"


def _error(
    status: str, message: str, code: str, module: str | None = None
) -> SimulationReport:
    return SimulationReport(
        tool="iverilog",
        status=status,  # type: ignore[arg-type]
        message=message,
        module=module,
        diagnostics=[
            Diagnostic(
                severity=Severity.ERROR if status == "error" else Severity.WARNING,
                code=code,
                message=message,
            )
        ],
    )


def unavailable(reason: str) -> SimulationReport:
    return SimulationReport(
        tool="iverilog", available=False, status="unavailable", message=reason
    )
