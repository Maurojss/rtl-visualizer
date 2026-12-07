module alu #(
    parameter W = 8
) (
    input  logic [W-1:0] a,
    input  logic [W-1:0] b,
    input  logic [1:0]   op,
    output logic [W-1:0] y
);

    logic [W-1:0] sum;
    logic [W-1:0] diff;

    assign sum  = a + b;
    assign diff = a - b;

    assign y = (op == 2'b00) ? sum :
               (op == 2'b01) ? diff :
               (op == 2'b10) ? (a & b) : (a ^ b);

endmodule
