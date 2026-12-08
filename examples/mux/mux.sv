// 2:1 multiplexer, 8 bits wide by default.
//
// sel = 0 -> y = b
// sel = 1 -> y = a
//
// The ternary is the whole design on purpose: it lets both views be compared
// directly — the RTL elaborator infers a `mux` block and Yosys emits `$mux`.
module mux2 #(
    parameter W = 8
) (
    input  logic [W-1:0] a,
    input  logic [W-1:0] b,
    input  logic         sel,
    output logic [W-1:0] y
);

    assign y = sel ? a : b;

endmodule
