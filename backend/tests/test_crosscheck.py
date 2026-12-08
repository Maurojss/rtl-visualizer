"""Structural RTL × netlist comparison tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from app.analyzers.crosscheck import compare
from app.core.config import settings
from app.synthesis import sandbox, yosys
from app.models.ir import (
    FFType,
    Module,
    Port,
    PortDirection,
    Register,
    SynthesisReport,
)

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _register(width: int) -> Register:
    return Register(
        id=f"top.q{width}",
        module="top",
        name="q",
        width=width,
        ff_type=FFType.DFF,
    )


def _rtl(width: int) -> Module:
    return Module(
        name="top",
        ports=[
            Port(name="clk", direction=PortDirection.INPUT, width=1),
            Port(name="q", direction=PortDirection.OUTPUT, width=width),
        ],
        registers=[_register(width)],
    )


def _netlist(port_width: int, register_width: int, name: str = "top") -> Module:
    return Module(
        name=name,
        ports=[
            Port(name="clk", direction=PortDirection.INPUT, width=1),
            Port(name="q", direction=PortDirection.OUTPUT, width=port_width),
        ],
        registers=[_register(register_width)],
    )


def _synthesis(*modules: Module) -> SynthesisReport:
    return SynthesisReport(tool="yosys", status="ok", netlist=list(modules))


def test_matching_modules_report_ok():
    result = compare([_rtl(4)], _synthesis(_netlist(4, 4)), "top")
    assert result.status == "ok"
    assert result.compared_modules == 1
    assert result.skipped_modules == 0
    assert result.diagnostics == []
    assert all(item.status in ("ok", "info") for item in result.items)


def test_port_width_divergence_is_reported():
    result = compare([_rtl(4)], _synthesis(_netlist(8, 4)), "top")
    assert result.status == "mismatch"
    ports = next(i for i in result.items if i.check == "ports")
    assert ports.status == "mismatch"
    assert "q" in (ports.detail or "")
    assert any(d.code == "SV3001" for d in result.diagnostics)


def test_flip_flop_divergence_is_reported():
    result = compare([_rtl(4)], _synthesis(_netlist(4, 8)), "top")
    assert result.status == "mismatch"
    ff = next(i for i in result.items if i.check == "flip_flops")
    assert (ff.rtl, ff.netlist) == ("4", "8")
    codes = {d.code for d in result.diagnostics}
    assert {"SV3002", "SV3003"} <= codes


def test_parameterized_module_is_matched_by_base_name():
    net = _netlist(4, 4, name="$paramod\\top\\W=s32'00000000000000000000000000000100")
    result = compare([_rtl(4)], _synthesis(net), "top")
    assert result.status == "ok"
    assert result.compared_modules == 1
    assert result.skipped_modules == 0
    port_item = next(i for i in result.items if i.check == "ports")
    assert "$paramod" in (port_item.detail or "")


def test_missing_synthesis_is_unavailable_but_never_raises():
    result = compare([_rtl(4)], None, "top")
    assert result.status == "unavailable"
    assert result.items == []
    assert "not requested" in result.summary


def test_failed_synthesis_is_unavailable():
    failed = SynthesisReport(tool="yosys", status="error", message="boom")
    result = compare([_rtl(4)], failed, "top")
    assert result.status == "unavailable"
    assert "error" in result.summary


def test_engine_adds_crosscheck_diagnostics(monkeypatch):
    import app.analyzers.engine as engine

    bad = _synthesis(_netlist(8, 4, name="counter"))
    monkeypatch.setattr(engine.yosys, "run_yosys", lambda *a, **k: bad)

    folder = EXAMPLES / "counter"
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.sv"))]
    result = engine.analyze_sources(files, "counter", run_synthesis=True)

    assert result.crosscheck is not None
    assert result.crosscheck.status == "mismatch"
    assert any(d.code == "SV3001" for d in result.diagnostics)


@pytest.mark.skipif(
    not (sandbox.available() or yosys._binary()),
    reason="no synthesis backend available",
)
@pytest.mark.parametrize(
    "case",
    [
        "register_8bit",
        "register_reset",
        "counter",
        "register_enable",
        "fsm",
        "hierarchical",
        "mux",
    ],
)
def test_reference_examples_match_the_netlist(case, monkeypatch):
    from app.analyzers.engine import analyze_sources

    if not sandbox.available():
        # The toolbox has a real Yosys but no podman. These are trusted
        # reference examples, so exercising the local fallback is allowed here.
        patched = replace(settings, allow_unsandboxed_synthesis=True)
        monkeypatch.setattr(yosys, "settings", patched)

    folder = EXAMPLES / case
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.sv"))]
    result = analyze_sources(files, case, run_synthesis=True)

    assert result.crosscheck is not None
    assert result.crosscheck.status == "ok", result.crosscheck.summary
    assert not result.crosscheck.diagnostics
