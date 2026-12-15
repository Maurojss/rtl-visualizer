"""Analysis pipeline: sources -> parse -> elaborate -> IR (+ optional synthesis)."""

from __future__ import annotations

from datetime import datetime, timezone

from ..core.config import settings
from ..models.ir import (
    AnalysisResult,
    Diagnostic,
    ProjectMeta,
    Severity,
    SynthesisReport,
    SynthesisStats,
)
from ..synthesis import yosys
from . import crosscheck as crosscheck_mod
from . import slang_frontend
from .elaborate import elaborate_module, module_port_widths
from .parser import parse_file


class AnalysisLimitError(Exception):
    pass


_HEADER_SUFFIXES = (".vh", ".svh")


def analyze_sources(
    files: list[tuple[str, str]],
    project_name: str = "untitled",
    top_module: str | None = None,
    run_synthesis: bool = True,
) -> AnalysisResult:
    diagnostics: list[Diagnostic] = []
    decls = []
    sources: list[tuple[str, object]] = []

    total_lines = 0
    for name, text in files:
        lines = text.count("\n") + 1
        total_lines += lines
        if total_lines > settings.max_source_lines:
            raise AnalysisLimitError(
                f"source exceeds {settings.max_source_lines} lines"
            )
        modules, file_diags = parse_file(text)
        if not modules and name.lower().endswith(_HEADER_SUFFIXES):
            # An include fragment has no module and is not expanded (there is no
            # preprocessor). Saying "unexpected token at top level" would be a
            # false error for a perfectly valid header, so report the real
            # limitation once instead.
            diagnostics.append(
                Diagnostic(
                    severity=Severity.INFO, code="SV1004",
                    message="include fragment stored as inert text; "
                            "the preprocessor is not expanded",
                    file=name,
                )
            )
            continue
        for d in file_diags:
            diagnostics.append(
                Diagnostic(
                    severity=Severity(d["severity"]), code=d["code"],
                    message=d["message"], file=name, line=d.get("line"),
                    column=d.get("column"),
                )
            )
        if len(decls) + len(modules) > settings.max_modules:
            raise AnalysisLimitError(
                f"design exceeds {settings.max_modules} modules"
            )
        for m in modules:
            decls.append(m)
            sources.append((name, m))

    # duplicate module names
    seen: dict[str, str] = {}
    deduped = []
    for name, m in sources:
        if m.name in seen:
            diagnostics.append(
                Diagnostic(
                    severity=Severity.ERROR, code="SV2101",
                    message=f"module '{m.name}' is defined more than once "
                            f"({seen[m.name]} and {name})",
                    file=name, line=m.line,
                )
            )
            continue
        seen[m.name] = name
        deduped.append((name, m))

    known = {m.name for _, m in deduped}
    known_ports = {m.name: module_port_widths(m) for _, m in deduped}
    modules_ir = []
    for name, m in deduped:
        ir = elaborate_module(m, name, known, known_ports)
        modules_ir.append(ir)
        diagnostics.extend(ir.diagnostics)
        ir.diagnostics = []

    # top inference
    instantiated = {i.module for m in modules_ir for i in m.instances}
    candidates = [m.name for m in modules_ir if m.name not in instantiated]
    if top_module and top_module not in {m.name for m in modules_ir}:
        diagnostics.append(
            Diagnostic(
                severity=Severity.ERROR, code="SV2102",
                message=f"requested top module '{top_module}' was not found",
            )
        )
    resolved_top = None
    if top_module and top_module in {m.name for m in modules_ir}:
        resolved_top = top_module
    elif len(candidates) == 1:
        resolved_top = candidates[0]
    elif candidates:
        resolved_top = sorted(candidates)[0]
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING, code="SV2103",
                message="several top-level candidates "
                        f"({', '.join(sorted(candidates))}); '{resolved_top}' was "
                        "selected - pass top_module to choose explicitly",
            )
        )

    # RTL-level statistics (clearly separate from synthesis)
    stats = _rtl_stats(modules_ir)

    synthesis: SynthesisReport | None = None
    if run_synthesis and resolved_top:
        synthesis = yosys.run_yosys(resolved_top, files)
        if synthesis.status == "unavailable":
            synthesis.stats = SynthesisStats()
    elif run_synthesis:
        synthesis = yosys.unavailable("no top module could be determined")

    # A second, independent frontend: it does not feed the IR, it only reports
    # whether slang accepts the same sources and where it complains.
    independent_check = slang_frontend.check_sources(files)

    # Structural diff: our elaboration vs the netlist Yosys actually produced.
    comparison = (
        crosscheck_mod.compare(modules_ir, synthesis, resolved_top)
        if run_synthesis
        else None
    )
    if comparison is not None:
        diagnostics.extend(comparison.diagnostics)

    return AnalysisResult(
        project=ProjectMeta(
            name=project_name,
            top_module=resolved_top,
            files=[n for n, _ in files],
            created_at=datetime.now(timezone.utc).isoformat(),
        ),
        modules=modules_ir,
        diagnostics=diagnostics,
        rtl_stats=stats,
        synthesis=synthesis,
        independent_check=independent_check,
        crosscheck=comparison,
    )


def _rtl_stats(modules) -> SynthesisStats:
    ff = 0
    latches = 0
    gates = 0
    muxes = 0
    signals = 0
    nets = 0
    logic_kinds = {
        "and", "or", "xor", "nand", "nor", "xnor", "not", "lnot", "land", "lor",
        "eq", "ne", "lt", "le", "gt", "ge", "add", "sub", "mul", "div", "mod",
        "shl", "shr", "neg", "reduce_and", "reduce_or", "reduce_xor",
    }
    for m in modules:
        signals += len(m.signals)
        nets += len(m.connections)
        for r in m.registers:
            if str(getattr(r.ff_type, "value", r.ff_type)) == "LATCH":
                latches += r.width
            else:
                ff += r.width
        for c in m.components:
            if c.kind in logic_kinds:
                gates += 1
            elif c.kind == "mux":
                muxes += 1
    return SynthesisStats(
        flip_flops=ff, latches=latches, gates=gates, multiplexers=muxes,
        modules=len(modules), signals=signals, internal_nets=nets,
    )
