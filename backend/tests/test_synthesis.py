"""Tests for the Yosys adapter's netlist parsing.

These run without Yosys installed: they feed a netlist shape identical to what
``write_json`` produces, so the bit-width accounting is verified on any host.
"""

from __future__ import annotations

import pytest

from app.synthesis import sandbox
from app.synthesis.yosys import _cell_width, _stats_from_netlist


def cell(cell_type: str, width: int | None = None) -> dict:
    connections: dict[str, list[int]] = {}
    if width is not None:
        connections["D"] = list(range(width))
        connections["Q"] = list(range(100, 100 + width))
    return {"type": cell_type, "connections": connections, "parameters": {}}


def netlist(cells: dict[str, dict], name: str = "top") -> dict:
    return {"modules": {name: {"cells": cells, "netnames": {}}}}


def test_register_width_is_counted_in_bits_not_instances():
    # Yosys reports "1 $adff" for a 4-bit register; the report must say 4.
    stats = _stats_from_netlist(netlist({"r": cell("$adff", 4)}), "top")
    assert stats.flip_flops == 4
    assert stats.latches == 0
    assert stats.modules == 1


def test_gate_level_flip_flop_names_are_recognised():
    stats = _stats_from_netlist(
        netlist({"a": cell("$_DFF_P_", 1), "b": cell("$_SDFFE_PP0P_", 1)}), "top"
    )
    assert stats.flip_flops == 2


def test_latches_are_not_counted_as_flip_flops():
    stats = _stats_from_netlist(netlist({"l": cell("$dlatch", 8)}), "top")
    assert stats.latches == 8
    assert stats.flip_flops == 0


def test_operators_and_muxes_are_counted_as_instances():
    stats = _stats_from_netlist(
        netlist(
            {
                "sum": cell("$add", 4),
                "sel": cell("$mux", 4),
                "g": cell("$_AND_", 1),
            }
        ),
        "top",
    )
    assert stats.gates == 2
    assert stats.multiplexers == 1
    assert stats.flip_flops == 0


def test_missing_top_is_accepted_when_only_one_module_exists():
    data = netlist({"r": cell("$dff", 2)}, name="renamed_by_yosys")
    assert _stats_from_netlist(data, "top").flip_flops == 2


def test_missing_top_with_several_modules_is_an_error():
    data = {"modules": {"a": {"cells": {}}, "b": {"cells": {}}}}
    with pytest.raises(ValueError):
        _stats_from_netlist(data, "top")


def test_empty_netlist_is_an_error():
    with pytest.raises(ValueError):
        _stats_from_netlist({"modules": {}}, "top")


def test_width_falls_back_to_parameter_then_to_one():
    assert _cell_width({"type": "$x", "connections": {}, "parameters": {"WIDTH": "8"}}) == 8
    assert _cell_width({"type": "$x", "connections": {}, "parameters": {}}) == 1


def test_sandbox_probe_never_raises():
    info = sandbox.probe()
    assert info["tool"] == "podman"
    assert isinstance(info["ready"], bool)


@pytest.mark.skipif(
    not sandbox.available(), reason="sandbox image not built on this host"
)
def test_sandboxed_yosys_matches_rtl_flip_flop_count():
    from pathlib import Path

    from app.analyzers.engine import analyze_sources

    folder = Path(__file__).resolve().parents[2] / "examples" / "counter"
    files = [(p.name, p.read_text()) for p in sorted(folder.glob("*.sv"))]
    result = analyze_sources(files, "counter", run_synthesis=True)

    assert result.synthesis is not None
    assert result.synthesis.status == "ok", result.synthesis.message
    assert result.synthesis.sandboxed is True
    assert result.synthesis.stats.flip_flops == result.rtl_stats.flip_flops == 4
    assert result.synthesis.netlist, "netlist was not rendered"
    top = next(m for m in result.synthesis.netlist if m.name == "counter")
    assert all(c.provenance == "synthesis" for c in top.components)
    assert any(c.kind == "register" and c.width == 4 for c in top.components)


def test_netlist_conversion_preserves_structure_and_provenance():
    from app.synthesis.netlist import to_modules

    netlist = {
        "creator": "Yosys test",
        "modules": {
            "top": {
                "ports": {
                    "clk": {"direction": "input", "bits": [2]},
                    "q": {"direction": "output", "bits": [4, 5]},
                },
                "cells": {
                    "ff": {
                        "type": "$dff",
                        "parameters": {"WIDTH": "00000000000000000000000000000010",
                                       "CLK_POLARITY": "00000000000000000000000000000001"},
                        "connections": {"CLK": [2], "D": [6, 7], "Q": [4, 5]},
                    }
                },
                "netnames": {
                    "clk": {"bits": [2], "hide_name": 0},
                    "q": {"bits": [4, 5], "hide_name": 0},
                },
            }
        },
    }

    modules, diags = to_modules(netlist)
    assert diags == []
    top = modules[0]
    kinds = sorted(c.kind for c in top.components)
    assert kinds == ["input", "output", "register"]
    assert all(c.provenance == "synthesis" for c in top.components)
    assert top.registers[0].width == 2
    assert top.registers[0].clock == "clk"
    # The Module validator already rejects dangling endpoints; reaching here
    # means every connection points at a real component and pin.
    assert {c.net for c in top.connections} <= {"clk", "q", "ff.Q"}


def test_netlist_conversion_refuses_oversized_design():
    from app.synthesis.netlist import MAX_NETLIST_CELLS, to_modules

    cells = {
        f"c{i}": {"type": "$not", "connections": {"A": [0], "Y": [1]}}
        for i in range(MAX_NETLIST_CELLS + 1)
    }
    netlist = {
        "modules": {
            "huge": {
                "ports": {"a": {"direction": "input", "bits": [0]},
                          "y": {"direction": "output", "bits": [1]}},
                "cells": cells,
                "netnames": {},
            }
        }
    }

    modules, diags = to_modules(netlist)
    assert modules == []
    assert diags and diags[0].code == "SV1202"
