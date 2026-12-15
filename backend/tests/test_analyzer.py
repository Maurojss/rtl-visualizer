"""RTL analysis regression tests: one test per reference example."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analyzers.engine import analyze_sources
from app.analyzers.parser import parse_file

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def analyze_example(name: str):
    folder = EXAMPLES / name
    files = [(p.name, p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.sv"))]
    assert files, f"example {name} has no sources"
    return analyze_sources(files, name, run_synthesis=True)


def registers(result, module=None):
    mods = [m for m in result.modules if module is None or m.name == module]
    return [r for m in mods for r in m.registers]


def component_kinds(result, module=None):
    mods = [m for m in result.modules if module is None or m.name == module]
    return [c.kind for m in mods for c in m.components]


def test_register_8bit():
    result = analyze_example("register_8bit")
    regs = registers(result)
    assert len(regs) == 1
    reg = regs[0]
    assert (reg.name, reg.width, reg.ff_type.value) == ("q", 8, "DFF")
    assert reg.clock == "clk"
    assert reg.clock_edge == "posedge"
    assert reg.reset is None
    assert result.rtl_stats.flip_flops == 8


def test_register_with_async_reset():
    result = analyze_example("register_reset")
    (reg,) = registers(result)
    assert (reg.name, reg.width, reg.ff_type.value) == ("q", 1, "DFFR")
    assert reg.reset is not None
    assert reg.reset.signal == "reset"
    assert reg.reset.type.value == "asynchronous"
    assert reg.reset.polarity == "positive"
    assert reg.reset.value == "1'b0"
    assert reg.clock_edge == "posedge"


def test_counter_has_incrementer_and_reset():
    result = analyze_example("counter")
    (reg,) = registers(result)
    assert (reg.name, reg.width) == ("count", 4)
    assert reg.reset.value == "4'b0000"

    kinds = component_kinds(result)
    assert "add" in kinds

    mod = result.modules[0]
    add = next(c for c in mod.components if c.kind == "add")
    d_conn = next(
        c for c in mod.connections
        if c.dst.component == reg.id and c.dst.pin == "D"
    )
    assert d_conn.src.component == add.id
    assert d_conn.src.pin == "y"


def test_register_with_enable():
    result = analyze_example("register_enable")
    (reg,) = registers(result)
    assert reg.ff_type.value == "DFFE"
    assert reg.reset is None
    assert reg.enable is not None and reg.enable.signal == "enable"
    # the enable is real hardware: a feedback mux sits in front of D
    assert "mux" in component_kinds(result)


def test_fsm_separates_state_register_from_combinational_logic():
    result = analyze_example("fsm")
    regs = registers(result)
    assert [r.name for r in regs] == ["state"]
    assert regs[0].width == 2
    assert regs[0].ff_type.value == "DFFR"

    # next_state and busy are combinational: no storage, no latch warnings
    assert all(r.name != "busy" for r in regs)
    assert not [d for d in result.diagnostics if d.code == "SV2006"]
    kinds = component_kinds(result)
    assert kinds.count("mux") >= 2


def test_hierarchical_instance_is_resolved():
    result = analyze_example("hierarchical")
    assert {m.name for m in result.modules} == {"alu", "top"}
    assert result.project.top_module == "top"

    top = next(m for m in result.modules if m.name == "top")
    assert len(top.instances) == 1
    inst = top.instances[0]
    assert inst.module == "alu" and inst.name == "u_alu"

    alu_inst = next(c for c in top.components if c.kind == "instance")
    y_pin = next(p for p in alu_inst.ports if p.name == "y")
    assert y_pin.direction.value == "output"

    # alu_y is driven by the instance output, and y is driven through it
    assert any(
        c.src.component == alu_inst.id and c.src.pin == "y" for c in top.connections
    )
    assert not [d for d in result.diagnostics if d.severity.value == "error"]


def test_every_connection_is_integrity_checked():
    """Module's validator already enforces this; assert it holds in practice."""
    for name in ("counter", "fsm", "hierarchical"):
        result = analyze_example(name)
        for mod in result.modules:
            ids = {c.id for c in mod.components}
            for conn in mod.connections:
                assert conn.src.component in ids
                assert conn.dst.component in ids


def test_invalid_syntax_produces_diagnostic_not_a_crash():
    text = (EXAMPLES / "invalid_syntax" / "broken.sv").read_text()
    modules, diags = parse_file(text)
    assert modules == []
    assert diags and diags[0]["code"] == "SV1002"
    assert diags[0]["line"] == 6


def test_missing_module_is_an_error():
    result = analyze_example("missing_module")
    errors = [d for d in result.diagnostics if d.code == "SV2001"]
    assert len(errors) == 1
    assert "missing_block" in errors[0].message
    assert errors[0].severity.value == "error"


def test_unsupported_construct_is_reported():
    result = analyze_example("unsupported_construct")
    errors = [d for d in result.diagnostics if d.severity.value == "error"]
    assert errors
    assert "initial" in errors[0].message


def test_duplicate_module_detected():
    src = (EXAMPLES / "counter" / "counter.sv").read_text()
    result = analyze_sources([("a.sv", src), ("b.sv", src)], "dup", run_synthesis=False)
    assert [d for d in result.diagnostics if d.code == "SV2101"]


def test_structural_and_synthesis_stats_are_separate():
    """RTL counts are always real; synthesis counts only when synthesis ran.

    This must hold on a host without Yosys *and* inside a container that has it,
    so it asserts the invariant instead of this machine's inventory.
    """
    result = analyze_example("counter")
    assert result.synthesis is not None

    # The RTL structural counts do not depend on any external tool.
    assert result.rtl_stats.flip_flops == 4
    assert result.rtl_stats.gates >= 1

    if result.synthesis.status == "ok":
        # A successful synthesis must describe the same design, not zeros.
        assert result.synthesis.stats.flip_flops == result.rtl_stats.flip_flops
        assert result.synthesis.stats.modules >= 1
        assert result.synthesis.stats.gates + result.synthesis.stats.multiplexers >= 1
    else:
        assert result.synthesis.status in {"unavailable", "error"}
        assert result.synthesis.stats.flip_flops == 0
        assert result.synthesis.stats.gates == 0
        # and the reason must be stated, never silently blank
        assert (result.synthesis.message or "").strip()


def test_widths_from_parameters():
    folder = EXAMPLES / "hierarchical"
    files = [(p.name, p.read_text()) for p in sorted(folder.glob("*.sv"))]
    result = analyze_sources(files, "hier", run_synthesis=False)
    alu = next(m for m in result.modules if m.name == "alu")
    widths = {p.name: p.width for p in alu.ports}
    assert widths == {"a": 8, "b": 8, "op": 2, "y": 8}


def test_unbased_fill_literal_and_descending_part_select():
    source = """
module m(input logic clk, input logic rst_n, input logic [127:0] a,
         output logic [31:0] y);
  logic [31:0] q;
  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) q <= '0;
    else q <= a[127 -: 32];
  assign y = q;
endmodule
"""
    modules, diags = parse_file(source)
    assert [m.name for m in modules] == ["m"]
    assert not [d for d in diags if d["severity"] == "error"]


@pytest.mark.parametrize(
    "source",
    [
        "module m; endmodule",
        "module m(input logic a); assign a = a; endmodule",
        "module m(input logic a, output logic y); always_comb y = a & ; endmodule",
    ],
)
def test_malformed_sources_never_raise(source: str):
    modules, diags = parse_file(source)
    # either it parses or it yields a diagnostic; never an exception
    assert modules or diags


def test_header_fragment_is_info_not_error():
    result = analyze_sources(
        [("defs.svh", "`define WIDTH 8\nlogic [WIDTH-1:0] shared;\n")],
        "headers",
        run_synthesis=False,
    )
    assert result.modules == []
    assert not [d for d in result.diagnostics if d.severity.value == "error"]
    assert [d for d in result.diagnostics if d.code == "SV1004"]


def test_mux2_infers_mux_with_real_branch_wiring():
    result = analyze_example("mux")
    assert not [d for d in result.diagnostics if d.severity.value == "error"]
    assert registers(result) == []
    assert result.rtl_stats.flip_flops == 0

    (mux,) = [c for c in result.modules[0].components if c.kind == "mux"]
    assert mux.width == 8
    assert [p.name for p in mux.ports] == ["sel", "a", "b", "y"]

    by_pin = {
        (c.src.pin, c.dst.pin)
        for c in result.modules[0].connections
        if c.dst.component == mux.id
    }
    # sel ? a : b  ->  the true branch lands on the mux "a" pin.
    assert by_pin == {("out", "sel"), ("out", "a"), ("out", "b")}
    assert any(
        c.src.component == mux.id and c.dst.pin == "in"
        for c in result.modules[0].connections
    )


def test_for_loop_unrolls_into_per_bit_register_logic():
    source = """
module loop_ff #(parameter W = 4) (
  input logic clk, input logic rst,
  input logic [W-1:0] d, output logic [W-1:0] q
);
  always_ff @(posedge clk or posedge rst) begin
    if (rst) q <= '0;
    else for (int i = 0; i < W; i++) q[i] <= d[i];
  end
endmodule
"""
    result = analyze_sources([("loop_ff.sv", source)], "loop_ff", run_synthesis=False)
    assert not [d for d in result.diagnostics if d.severity.value == "error"]
    (reg,) = registers(result)
    assert (reg.name, reg.width, reg.ff_type.value) == ("q", 4, "DFFR")
    assert reg.reset.value == "'0"

    module = result.modules[0]
    concat = [c for c in module.components if c.kind == "concat"]
    assert len(concat) == 1 and concat[0].width == 4
    assert [p.name for p in concat[0].ports] == ["in0", "in1", "in2", "in3", "y"]
    d_pin = [c for c in module.connections if c.dst.component == reg.id and c.dst.pin == "D"]
    assert len(d_pin) == 1 and d_pin[0].src.component == concat[0].id
    assert d_pin[0].width == 4


def test_for_loop_in_combinational_block_builds_one_operator_per_bit():
    source = """
module loop_comb #(parameter W = 4) (
  input logic [W-1:0] a, b, output logic [W-1:0] y
);
  always_comb begin
    for (int i = 0; i < W; i = i + 1) y[i] = a[i] ^ b[i];
  end
endmodule
"""
    result = analyze_sources([("loop_comb.sv", source)], "loop_comb", run_synthesis=False)
    assert not [d for d in result.diagnostics if d.severity.value == "error"]
    module = result.modules[0]
    assert [c.kind for c in module.components].count("xor") == 4
    concat = [c for c in module.components if c.kind == "concat"]
    assert len(concat) == 1 and concat[0].width == 4
    assert any(
        c.src.component == concat[0].id
        and c.dst.component == f"loop_comb.$out.y"
        for c in module.connections
    )


def test_for_loop_with_enable_stays_dffe():
    source = """
module en_loop #(parameter W = 4) (
  input logic clk, input logic en, input logic [W-1:0] d,
  output logic [W-1:0] q
);
  always_ff @(posedge clk) begin
    if (en) for (integer i = 0; i < W; i++) q[i] <= d[i];
  end
endmodule
"""
    result = analyze_sources([("en_loop.sv", source)], "en_loop", run_synthesis=False)
    (reg,) = registers(result)
    assert reg.ff_type.value == "DFFE"
    assert reg.enable is not None and reg.enable.signal == "en"


def test_for_loop_with_non_constant_bound_is_diagnosed():
    source = """
module bad(input logic clk, input int n, output logic [3:0] q);
  always_ff @(posedge clk) for (int i = 0; i < n; i++) q[i] <= 1'b1;
endmodule
"""
    result = analyze_sources([("bad.sv", source)], "bad", run_synthesis=False)
    diagnostics = [d for d in result.diagnostics if d.code == "SV2018"]
    assert diagnostics, "an unrollable loop must be reported, not silently guessed"
    assert "not constant" in diagnostics[0].message


def test_generate_for_instantiates_once_per_value():
    source = """
module leaf(input logic a, output logic y);
  assign y = a;
endmodule

module gen_inst #(parameter N = 2) (
  input logic [N-1:0] a, output logic [N-1:0] y
);
  genvar i;
  generate
    for (i = 0; i < N; i++) begin : g
      leaf u (.a(a[i]), .y(y[i]));
    end
  endgenerate
endmodule
"""
    result = analyze_sources([("gen_inst.sv", source)], "gen_inst", run_synthesis=False)
    assert not [d for d in result.diagnostics if d.code == "SV2001"]
    top = next(m for m in result.modules if m.name == "gen_inst")
    assert [(i.name, i.module) for i in top.instances] == [
        ("g[0].u", "leaf"),
        ("g[1].u", "leaf"),
    ]
    assert [c.kind for c in top.components].count("instance") == 2
    # the two instance outputs are assembled into the 2-bit port y
    concat = [c for c in top.components if c.kind == "concat"]
    assert len(concat) == 1 and concat[0].width == 2


def test_generate_for_assign_assembles_the_vector():
    source = """
module gen_assign #(parameter W = 4) (
  input logic [W-1:0] a, output logic [W-1:0] y
);
  genvar i;
  for (i = 0; i < W; i++) begin : g
    assign y[i] = a[i];
  end
endmodule
"""
    result = analyze_sources([("gen_assign.sv", source)], "gen_assign", run_synthesis=False)
    assert not [d for d in result.diagnostics if d.severity.value == "error"]
    module = result.modules[0]
    concat = [c for c in module.components if c.kind == "concat"]
    assert len(concat) == 1 and concat[0].width == 4
    assert any(
        c.src.component == concat[0].id and c.dst.component == "gen_assign.$out.y"
        for c in module.connections
    )


def test_generate_for_example_end_to_end():
    result = analyze_example("generate_for")
    (reg,) = registers(result)
    assert (reg.name, reg.width, reg.ff_type.value) == ("q", 4, "DFFR")
    assert reg.reset is not None and reg.reset.signal == "rst"
    module = next(m for m in result.modules if m.name == "generate_for")
    assert [c.kind for c in module.components].count("xor") == 4
    assert result.rtl_stats is not None and result.rtl_stats.flip_flops == 4
