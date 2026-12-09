"""End-to-end simulation tests against a real Icarus (sandboxed or local).

Skipped when no backend is available, exactly like the synthesis tests: a
missing tool is reported, never faked.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from app.core.config import settings
from app.simulation import engine, runner, vcd

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
# A backend exists if the sandbox image is built or a local Icarus is installed.
BACKEND = runner.available() or runner._binary() is not None


@pytest.fixture(autouse=True)
def _allow_local_fallback(monkeypatch):
    """Inside a trusted toolbox there is no podman; enable the local binary.

    This mirrors tests/test_crosscheck.py: the policy flag exists to protect
    untrusted submissions, and the reference examples are trusted.
    """
    if BACKEND and not runner.available():
        monkeypatch.setattr(
            runner,
            "settings",
            replace(settings, allow_unsandboxed_simulation=True),
        )


def _files(case: str) -> list[tuple[str, str]]:
    return [
        (p.name, p.read_text(encoding="utf-8"))
        for p in sorted((EXAMPLES / case).glob("*.sv"))
    ]


def _samples(report, name: str) -> list[str | None]:
    signal = next(s for s in report.signals if s.name == name)
    trace = [(change.t, change.bits) for change in signal.changes]
    return [vcd.value_at(trace, t) for t in report.sample_times_ns]


def test_missing_backend_is_unavailable_not_fake(monkeypatch):
    monkeypatch.setattr(engine.runner, "available", lambda: False)
    report = engine.simulate(_files("mux"), "mux")
    assert report.status == "unavailable"
    assert report.signals == []
    assert "no simulation backend" in (report.message or "")


def test_unavailable_reason_distinguishes_missing_binary_from_policy():
    """An installed binary blocked by policy is not a missing binary."""
    blocked = engine._unavailable_reason(
        {
            "local_binary": "/usr/bin/iverilog",
            "podman": True,
            "image": "rtlv-sim:0.1",
            "image_present": False,
        }
    )
    assert "installed at /usr/bin/iverilog" in blocked
    assert "RTLV_ALLOW_UNSANDBOXED_SIMULATION=1" in blocked
    assert "not installed" not in blocked
    assert "rtlv-sim:0.1" in blocked

    missing = engine._unavailable_reason(
        {
            "local_binary": None,
            "podman": False,
            "image": "rtlv-sim:0.1",
            "image_present": False,
        }
    )
    assert "Icarus Verilog is not installed" in missing
    assert "podman is not installed" in missing


def test_summary_does_not_call_a_comb_initial_cycles_reset():
    """`mux` has no reset. The report must not claim one."""
    from app.simulation import testbench

    bench = testbench.Testbench(
        text="",
        module="mux",
        scope="dut",
        tb_scope="tb",
        internal_clock="clk_tb",
        clock=None,
        reset=None,
        reset_polarity=None,
        enable=None,
        enable_polarity=None,
        data_inputs=("a", "b", "sel"),
        outputs=("y",),
        period_ns=10,
        cycles=24,
        reset_cycles=2,
        seed=1,
    )
    message = engine._summary(bench, 28)
    assert "ciclos iniciais de acomodação" in message
    assert "o DUT não tem reset" in message
    assert "ciclos de reset" not in message


def test_every_report_carries_the_requested_cycles_and_seed(monkeypatch):
    """A failed run must not echo defaults the user never asked for."""
    monkeypatch.setattr(engine.runner, "available", lambda: False)
    report = engine.simulate(_files("mux"), "mux", cycles=40, seed=7)
    assert report.cycles == 40
    assert report.seed == 7

    clamped = engine.simulate(_files("mux"), "mux", cycles=999, seed=-3)
    assert clamped.cycles == engine.MAX_CYCLES
    assert clamped.seed == 0


def test_cycle_and_seed_are_validated_before_running(monkeypatch):
    captured = {}

    class Stub:
        @staticmethod
        def available():
            return True

        def run(self, sources, bench):
            captured["bench"] = bench
            from app.simulation.runner import SimRun

            return SimRun(error="stub")

    monkeypatch.setattr(engine, "runner", Stub())
    engine.simulate(_files("mux"), "mux", cycles=-5, seed=-1)
    assert "// cycle 1" in captured["bench"]
    assert "// cycle 2" not in captured["bench"]


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_internal_signals_are_dumped_and_never_duplicate_ports():
    """The FSM state is a register the wave can show, but it is not a port."""
    report = engine.simulate(_files("fsm"), "fsm", cycles=8, seed=2)
    assert report.status == "ok", report.message
    names = [signal.name for signal in report.signals]
    assert len(names) == len(set(names)), "a port must not be repeated as internal"
    by_name = {signal.name: signal for signal in report.signals}
    assert by_name["state"].role == "internal"
    assert by_name["state"].direction is None
    assert by_name["state"].changes, "internal state must carry real changes"
    assert "next_state" in by_name
    # `state_out` is the state register wired to a port: the same values must
    # appear in both, or the internal row would be lying about the register.
    assert _samples(report, "state") == _samples(report, "state_out")
    ports = {
        signal.name for signal in report.signals if signal.role != "internal"
    }
    assert "state" not in ports


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_the_same_seed_and_cycles_reproduce_the_same_trace():
    first = engine.simulate(_files("fsm"), "fsm", cycles=10, seed=9)
    second = engine.simulate(_files("fsm"), "fsm", cycles=10, seed=9)
    assert first.status == second.status == "ok"
    assert first.sample_times_ns == second.sample_times_ns
    assert [(s.name, [(c.t, c.bits) for c in s.changes]) for s in first.signals] == [
        (s.name, [(c.t, c.bits) for c in s.changes]) for s in second.signals
    ]


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_mux_output_matches_the_selected_input_on_every_edge():
    report = engine.simulate(_files("mux"), "mux", cycles=12, seed=5)
    assert report.status == "ok", report.message
    assert report.sandboxed is True or report.version
    assert report.stimulus == "auto"
    # reset phase + data cycles, plus a short drain before $finish
    assert len(report.sample_times_ns) >= 12 + report.reset_cycles
    assert len(report.sample_times_ns) <= 12 + report.reset_cycles + 4

    a = _samples(report, "a")
    b = _samples(report, "b")
    sel = _samples(report, "sel")
    y = _samples(report, "y")
    for index in range(len(report.sample_times_ns)):
        expected = a[index] if sel[index] == "1" else b[index]
        assert y[index] == expected, f"edge {index}: y={y[index]} expected {expected}"


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_counter_resets_and_then_counts_by_one():
    report = engine.simulate(_files("counter"), "counter", cycles=12, seed=1)
    assert report.status == "ok", report.message
    assert report.clock == "clk"
    assert report.reset == "reset"

    count = _samples(report, "count")
    assert count[: report.reset_cycles] == ["0000"] * report.reset_cycles
    tail = [int(value, 2) for value in count[report.reset_cycles :]]
    assert tail == list(range(1, len(tail) + 1))


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_enable_holds_the_register_value():
    report = engine.simulate(_files("register_enable"), "register_enable", cycles=12, seed=2)
    assert report.status == "ok", report.message

    q = _samples(report, "q")
    enable = _samples(report, "enable")
    held = [index for index, value in enumerate(enable) if value == "0"]
    assert held, "the automatic stimulus must exercise the enable"
    for index in held:
        if index == 0:
            continue
        assert q[index] == q[index - 1], f"q changed while enable was low at {index}"


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_changing_the_seed_changes_the_stimulus():
    first = engine.simulate(_files("mux"), "mux", cycles=8, seed=1)
    second = engine.simulate(_files("mux"), "mux", cycles=8, seed=99)
    assert first.status == second.status == "ok"
    assert _samples(first, "a") != _samples(second, "a")


@pytest.mark.skipif(not BACKEND, reason="no Icarus Verilog backend available")
def test_unknown_bits_are_preserved_not_zeroed():
    report = engine.simulate(_files("register_enable"), "register_enable", cycles=4, seed=1)
    q = next(s for s in report.signals if s.name == "q")
    first = q.changes[0]
    assert "x" in first.bits
    assert first.hex is None
