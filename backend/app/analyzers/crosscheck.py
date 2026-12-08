"""Structural comparison between our RTL elaboration and the synthesized netlist.

The two views are produced by independent tools. Comparing them turns the
synthesizer into an oracle for the elaborator: if the flip-flop bits, port
widths or instance counts disagree, at least one of the two is wrong, and the
report says so instead of showing two pretty diagrams that silently differ.

Only invariants that survive ``proc; opt`` are treated as strict:

- top module presence;
- port names, directions and widths;
- flip-flop and latch bits;
- register widths (names are not stable after optimization);
- instance count.

Multiplexer and operator counts are shown for information only: Yosys legally
absorbs an enable mux into ``$dffe`` and merges comparison logic, so a
difference there is not evidence of a bug.
"""

from __future__ import annotations

from ..models.ir import (
    Diagnostic,
    FFType,
    Module,
    NetlistCrossCheck,
    CrossCheckItem,
    Severity,
    SynthesisReport,
)

_PARAMOD_PREFIX = "$paramod\\"


def compare(
    rtl_modules: list[Module],
    synthesis: SynthesisReport | None,
    top_module: str | None,
) -> NetlistCrossCheck:
    """Compare every RTL module that has a counterpart in the netlist."""
    if synthesis is None:
        return NetlistCrossCheck(
            status="unavailable",
            summary="synthesis was not requested, so there is no netlist to compare",
        )
    if synthesis.status != "ok":
        return NetlistCrossCheck(
            status="unavailable",
            summary=(
                "synthesis did not produce a netlist "
                f"(status={synthesis.status}); comparison skipped"
            ),
        )
    if not synthesis.netlist:
        return NetlistCrossCheck(
            status="unavailable",
            summary=(
                "the synthesized netlist was not rendered "
                "(see synthesis.netlist_diagnostics); comparison skipped"
            ),
        )

    by_name = {m.name: m for m in synthesis.netlist}
    paramods: dict[str, list[str]] = {}
    for name in by_name:
        if name.startswith(_PARAMOD_PREFIX):
            base = name[len(_PARAMOD_PREFIX):].split("\\", 1)[0]
            paramods.setdefault(base, []).append(name)

    items: list[CrossCheckItem] = []
    diagnostics: list[Diagnostic] = []
    compared = 0
    skipped = 0

    ordered = sorted(
        rtl_modules, key=lambda m: (m.name != top_module, m.name)
    )
    for rtl in ordered:
        netlist, note = _match_netlist_module(rtl.name, by_name, paramods)
        if netlist is None:
            skipped += 1
            items.append(
                CrossCheckItem(
                    module=rtl.name,
                    check="module",
                    label="Módulo na netlist",
                    rtl=rtl.name,
                    netlist=None,
                    status="skipped",
                    detail=(
                        "not present in the synthesized netlist; it may be unused "
                        "or replaced by a differently named parameterized module"
                    ),
                )
            )
            continue

        compared += 1
        items.extend(_compare_module(rtl, netlist, note, diagnostics))

    mismatch = any(item.status == "mismatch" for item in items)
    if mismatch:
        status = "mismatch"
    elif skipped:
        status = "partial"
    else:
        status = "ok"

    divergence = sum(1 for item in items if item.status == "mismatch")
    summary = (
        f"{compared} module(s) compared against the Yosys netlist, "
        f"{divergence} divergence(s)"
    )
    if skipped:
        summary += f", {skipped} module(s) not comparable"

    return NetlistCrossCheck(
        status=status,
        summary=summary,
        compared_modules=compared,
        skipped_modules=skipped,
        items=items,
        diagnostics=diagnostics,
    )


def _match_netlist_module(
    name: str, by_name: dict[str, Module], paramods: dict[str, list[str]]
) -> tuple[Module | None, str | None]:
    if name in by_name:
        return by_name[name], None
    candidates = paramods.get(name) or []
    if len(candidates) == 1:
        return by_name[candidates[0]], (
            f"RTL module {name!r} was compared with parameterized netlist "
            f"module {candidates[0]!r}"
        )
    return None, None


def _compare_module(
    rtl: Module,
    netlist: Module,
    note: str | None,
    diagnostics: list[Diagnostic],
) -> list[CrossCheckItem]:
    items: list[CrossCheckItem] = []

    # --- ports -------------------------------------------------------------
    rtl_ports = {p.name: p for p in rtl.ports}
    net_ports = {p.name: p for p in netlist.ports}
    port_diffs: list[str] = []
    for name in sorted(set(rtl_ports) | set(net_ports)):
        left = rtl_ports.get(name)
        right = net_ports.get(name)
        if left is None:
            port_diffs.append(f"{name}: missing in RTL, netlist {right.width}b")
        elif right is None:
            port_diffs.append(f"{name}: missing in netlist, RTL {left.width}b")
        elif left.direction != right.direction or left.width != right.width:
            port_diffs.append(
                f"{name}: RTL {left.width}b {left.direction.value} / "
                f"netlist {right.width}b {right.direction.value}"
            )
    items.append(
        CrossCheckItem(
            module=rtl.name,
            check="ports",
            label="Portas (nome, direção, largura)",
            rtl=f"{len(rtl_ports)} porta(s)",
            netlist=f"{len(net_ports)} porta(s)",
            status="mismatch" if port_diffs else "ok",
            detail=_detail(port_diffs) or note,
        )
    )
    if port_diffs:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code="SV3001",
                message=(
                    f"module {rtl.name!r}: port mismatch between RTL and netlist: "
                    + _detail(port_diffs)
                ),
            )
        )

    # --- sequential bits ---------------------------------------------------
    rtl_ff = _bits(rtl, FFType.LATCH, invert=True)
    net_ff = _bits(netlist, FFType.LATCH, invert=True)
    items.append(
        CrossCheckItem(
            module=rtl.name,
            check="flip_flops",
            label="Flip-flops (bits)",
            rtl=str(rtl_ff),
            netlist=str(net_ff),
            status="ok" if rtl_ff == net_ff else "mismatch",
            detail=None if rtl_ff == net_ff else _ff_detail(rtl_ff, net_ff),
        )
    )
    if rtl_ff != net_ff:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code="SV3002",
                message=(
                    f"module {rtl.name!r}: flip-flop bits differ between RTL and "
                    f"netlist (RTL {rtl_ff}, netlist {net_ff})"
                ),
            )
        )

    rtl_latch = _bits(rtl, FFType.LATCH, invert=False)
    net_latch = _bits(netlist, FFType.LATCH, invert=False)
    items.append(
        CrossCheckItem(
            module=rtl.name,
            check="latches",
            label="Latches (bits)",
            rtl=str(rtl_latch),
            netlist=str(net_latch),
            status="ok" if rtl_latch == net_latch else "mismatch",
            detail=None if rtl_latch == net_latch else _ff_detail(rtl_latch, net_latch),
        )
    )
    if rtl_latch != net_latch:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code="SV3002",
                message=(
                    f"module {rtl.name!r}: latch bits differ between RTL and "
                    f"netlist (RTL {rtl_latch}, netlist {net_latch})"
                ),
            )
        )

    # --- register widths ---------------------------------------------------
    rtl_widths = sorted(r.width for r in rtl.registers)
    net_widths = sorted(r.width for r in netlist.registers)
    items.append(
        CrossCheckItem(
            module=rtl.name,
            check="register_widths",
            label="Larguras de registrador",
            rtl=_widths_text(rtl_widths),
            netlist=_widths_text(net_widths),
            status="ok" if rtl_widths == net_widths else "mismatch",
            detail=None
            if rtl_widths == net_widths
            else "register names are not compared; only widths and multiplicities",
        )
    )
    if rtl_widths != net_widths:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code="SV3003",
                message=(
                    f"module {rtl.name!r}: register widths differ between RTL and "
                    f"netlist (RTL {_widths_text(rtl_widths)}, "
                    f"netlist {_widths_text(net_widths)})"
                ),
            )
        )

    # --- instances ---------------------------------------------------------
    rtl_instances = sum(1 for c in rtl.components if c.kind == "instance")
    net_instances = sum(1 for c in netlist.components if c.kind == "instance")
    items.append(
        CrossCheckItem(
            module=rtl.name,
            check="instances",
            label="Instâncias de submódulo",
            rtl=str(rtl_instances),
            netlist=str(net_instances),
            status="ok" if rtl_instances == net_instances else "mismatch",
        )
    )
    if rtl_instances != net_instances:
        diagnostics.append(
            Diagnostic(
                severity=Severity.WARNING,
                code="SV3004",
                message=(
                    f"module {rtl.name!r}: instance count differs between RTL and "
                    f"netlist (RTL {rtl_instances}, netlist {net_instances})"
                ),
            )
        )

    # --- informational -----------------------------------------------------
    rtl_muxes = sum(1 for c in rtl.components if c.kind in ("mux", "pmux"))
    net_muxes = sum(1 for c in netlist.components if c.kind in ("mux", "pmux"))
    items.append(
        CrossCheckItem(
            module=rtl.name,
            check="muxes",
            label="Muxes (informativo)",
            rtl=str(rtl_muxes),
            netlist=str(net_muxes),
            status="ok" if rtl_muxes == net_muxes else "info",
            detail=(
                None
                if rtl_muxes == net_muxes
                else "Yosys may absorb an enable mux into a flip-flop or merge "
                "equivalent muxes; this difference is not treated as a bug"
            ),
        )
    )

    return items


def _bits(module: Module, kind: FFType, invert: bool) -> int:
    total = 0
    for register in module.registers:
        is_kind = register.ff_type == kind
        if is_kind != invert:
            total += register.width
    return total


def _widths_text(widths: list[int]) -> str:
    if not widths:
        return "—"
    return ", ".join(f"{w}b" for w in widths)


def _ff_detail(rtl: int, netlist: int) -> str:
    delta = netlist - rtl
    sign = "+" if delta > 0 else ""
    return f"netlist has {sign}{delta} bit(s)"


def _detail(diffs: list[str], limit: int = 6) -> str:
    if not diffs:
        return ""
    shown = "; ".join(diffs[:limit])
    if len(diffs) > limit:
        shown += f"; … (+{len(diffs) - limit})"
    return shown
