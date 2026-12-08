"""VCD reader tests: scopes, aliases, x/z, timescale, sampling."""

from __future__ import annotations

from app.simulation import vcd

SAMPLE = """\
$date
\ttoday
$end
$timescale
\t1ps
$end
$scope module tb $end
$var reg 1 $ rtlv_clk $end
$var reg 8 " data [7:0] $end
$scope module dut $end
$var wire 1 $ rtlv_clk $end
$var wire 8 & q [7:0] $end
$upscope $end
$upscope $end
$enddefinitions $end
#0
$dumpvars
0$
b00000000 "
bxxxxxxxx &
$end
#5000
1$
#10000
0$
b10101010 "
b0000001 &
#15000
1$
b1z0x0001 &
"""


def test_timescale_is_converted_to_nanoseconds():
    parsed = vcd.parse(SAMPLE)
    assert parsed.timescale_ns == 0.001
    assert parsed.changes("tb.rtlv_clk")[0] == (0, "0")
    assert parsed.changes("tb.rtlv_clk")[1] == (5, "1")


def test_alias_nets_share_the_same_trace():
    parsed = vcd.parse(SAMPLE)
    assert parsed.changes("tb.rtlv_clk") == parsed.changes("tb.dut.rtlv_clk")


def test_vectors_are_padded_to_their_declared_width():
    parsed = vcd.parse(SAMPLE)
    assert parsed.changes("tb.dut.q") == [
        (0, "xxxxxxxx"),
        (10, "00000001"),
        (15, "1z0x0001"),
    ]


def test_rising_edges_ignore_x_and_z_levels():
    parsed = vcd.parse(SAMPLE)
    edges = vcd.rising_edges(parsed.changes("tb.rtlv_clk"))
    assert edges == [5, 15]


def test_value_at_returns_the_last_change_at_or_before_the_stamp():
    parsed = vcd.parse(SAMPLE)
    changes = parsed.changes("tb.data")
    assert vcd.value_at(changes, 9) == "00000000"
    assert vcd.value_at(changes, 10) == "10101010"
    assert vcd.value_at(changes, 99) == "10101010"


def test_hex_is_none_when_unknown_bits_are_present():
    assert vcd.as_hex("10101010") == "aa"
    assert vcd.as_hex("0001") == "1"
    assert vcd.as_hex("1z0x") is None


def test_other_scopes_are_kept_separate():
    parsed = vcd.parse(SAMPLE)
    assert "tb.dut.q" in parsed.signals
    assert "tb.dut.data" not in parsed.signals
