"""Cross-check our elaborator against an independent frontend (slang).

Skipped automatically when pyslang is not installed, so the suite stays green on
a bare host. Inside the toolbox (or after ``pip install pyslang``) these tests
compare module names, top-level port widths and diagnostics.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("pyslang")

from app.analyzers import slang_frontend  # noqa: E402
from app.analyzers.engine import analyze_sources  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
VALID = [
    "register_8bit", "register_reset", "counter",
    "register_enable", "fsm", "hierarchical", "mux",
]


def load(case: str) -> list[tuple[str, str]]:
    folder = EXAMPLES / case
    return [(p.name, p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.sv"))]


def test_probe_reports_availability():
    info = slang_frontend.probe()
    assert info["tool"] == "slang"
    assert info["available"] is True
    assert info["version"]


@pytest.mark.parametrize("case", VALID)
def test_valid_examples_are_accepted_by_both_frontends(case):
    files = load(case)
    result = analyze_sources(files, case, run_synthesis=False)
    assert result.independent_check is not None
    assert result.independent_check.status == "ok", result.independent_check.message
    assert not [d for d in result.diagnostics if d.severity == "error"]


@pytest.mark.parametrize("case", VALID)
def test_module_names_and_top_port_widths_match(case):
    files = load(case)
    ours = analyze_sources(files, case, run_synthesis=False)
    theirs = slang_frontend.module_summary(files)

    assert theirs is not None
    assert sorted(m.name for m in ours.modules) == theirs["modules"]

    top = next(m for m in ours.modules if m.name == ours.project.top_module)
    our_ports = {p.name: p.width for p in top.ports}
    assert our_ports == theirs["ports"]


def test_invalid_syntax_is_rejected_with_a_location():
    files = load("invalid_syntax")
    check = slang_frontend.check_sources(files)
    assert check.status == "error"
    errors = [d for d in check.diagnostics if d.severity == "error"]
    assert errors
    assert errors[0].code == "SV1100"
    assert errors[0].file == "broken.sv"
    assert errors[0].line and errors[0].line > 0


def test_missing_module_is_reported_by_slang_too():
    check = slang_frontend.check_sources(load("missing_module"))
    assert check.status == "error"
    assert any("SV1100" == d.code for d in check.diagnostics)


def test_construct_legal_in_sv_but_outside_our_subset():
    """``initial`` is legal SystemVerilog: slang accepts it, our subset does not.

    The two reports must stay separate instead of one hiding the other.
    """
    files = load("unsupported_construct")
    result = analyze_sources(files, "unsupported", run_synthesis=False)
    assert result.independent_check is not None
    assert result.independent_check.status == "ok"
    assert [d for d in result.diagnostics if d.severity == "error"]
