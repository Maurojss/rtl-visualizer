"""Automatic testbench generation tests.

The bench must be honest and boring: fixed period, reset first, deterministic
data, no simulator RNG.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analyzers.engine import analyze_sources
from app.simulation import testbench

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _module(case: str):
    files = [
        (p.name, p.read_text(encoding="utf-8"))
        for p in sorted((EXAMPLES / case).glob("*.sv"))
    ]
    result = analyze_sources(files, case, run_synthesis=False)
    return result.modules[0]


def test_counter_bench_has_clock_reset_and_instantiation():
    module = _module("counter")
    bench = testbench.build(module, module.name, cycles=6, seed=7)
    text = bench.text

    assert bench.clock == "clk"
    assert bench.reset == "reset"
    assert bench.reset_polarity == "positive"
    assert "always #5 rtlv_clk = ~rtlv_clk;" in text
    assert f"{module.name} rtlv_dut (" in text
    assert ".clk(rtlv_clk)" in text
    assert "repeat (2) @(negedge rtlv_clk);" in text
    assert "reset = 1'b1;" in text
    assert "reset = 1'b0;" in text
    assert "// cycle 5" in text
    assert "$dumpfile(\"waves.vcd\");" in text


def test_stimulus_is_deterministic_for_the_same_seed():
    module = _module("mux")
    first = testbench.build(module, module.name, cycles=8, seed=3).text
    again = testbench.build(module, module.name, cycles=8, seed=3).text
    other = testbench.build(module, module.name, cycles=8, seed=4).text
    assert first == again
    assert first != other


def test_combinational_module_still_gets_a_stimulus_clock():
    module = _module("mux")
    bench = testbench.build(module, module.name, cycles=4, seed=1)
    assert bench.clock is None
    assert bench.reset is None
    assert "always #5 rtlv_clk = ~rtlv_clk;" in bench.text
    assert "reg [7:0] a;" in bench.text
    assert "wire [7:0] y;" in bench.text
    assert bench.data_inputs == ("a", "b", "sel")


def test_enable_is_held_off_for_two_cycles_and_restored():
    module = _module("register_enable")
    bench = testbench.build(module, module.name, cycles=8, seed=1)
    assert bench.enable == "enable"
    lines = [line.strip() for line in bench.text.splitlines()]
    assert lines.count("enable = 1'b0;") == 2
    # reset defaults + 8 cycles, minus the two held cycles
    assert lines.count("enable = 1'b1;") >= 7


def test_internal_names_never_collide_with_ports():
    module = _module("counter")
    bench = testbench.build(module, module.name, cycles=4, seed=1)
    assert bench.internal_clock not in {p.name for p in module.ports}
    assert ".clk(rtlv_clk)" in bench.text


def test_every_input_except_clock_reset_enable_is_driven():
    module = _module("hierarchical")
    bench = testbench.build(module, module.name, cycles=4, seed=1)
    port_inputs = {
        p.name for p in module.ports if p.direction.value == "input"
    }
    specials = {bench.clock, bench.reset, bench.enable} - {None}
    assert set(bench.data_inputs) == port_inputs - specials


def test_cycle_bounds_are_clamped_to_the_supported_range(monkeypatch):
    from app.simulation import engine
    from app.simulation.runner import SimRun

    files = [
        (p.name, p.read_text(encoding="utf-8"))
        for p in sorted((EXAMPLES / "mux").glob("*.sv"))
    ]

    class StubRunner:
        bench = ""

        available = staticmethod(lambda: True)

        def run(self, sources, bench):
            StubRunner.bench = bench
            return SimRun(error="stub")

    monkeypatch.setattr(engine, "runner", StubRunner())
    report = engine.simulate(files, "mux", cycles=10_000)

    assert report.status == "error"
    assert "// cycle 127" in StubRunner.bench
    assert "// cycle 128" not in StubRunner.bench


@pytest.mark.parametrize("case", ["counter", "mux", "fsm"])
def test_generated_bench_compiles(case):
    """Compilation is checked by the integration test; this keeps the shape."""
    module = _module(case)
    bench = testbench.build(module, module.name, cycles=4, seed=1)
    assert bench.text.count("endmodule") == 1
    assert bench.text.count("initial begin") == 1
