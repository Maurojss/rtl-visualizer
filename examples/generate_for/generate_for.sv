// Two ways to write the same per-bit structure: a generate loop for the
// combinational XOR, and a for loop inside always_ff for the register.
module generate_for #(parameter W = 4) (
    input  logic         clk,
    input  logic         rst,
    input  logic [W-1:0] a,
    input  logic [W-1:0] b,
    output logic [W-1:0] y,
    output logic [W-1:0] q
);

    genvar i;
    integer k;
    generate
        for (i = 0; i < W; i++) begin : gbit
            assign y[i] = a[i] ^ b[i];
        end
    endgenerate

    always_ff @(posedge clk or posedge rst) begin
        if (rst) q <= '0;
        else for (k = 0; k < W; k++) q[k] <= a[k];
    end

endmodule
