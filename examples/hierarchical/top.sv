module top (
    input  logic       clk,
    input  logic       reset,
    input  logic [7:0] a,
    input  logic [7:0] b,
    input  logic [1:0] op,
    output logic [7:0] y,
    output logic [7:0] acc
);

    logic [7:0] alu_y;

    alu #(.W(8)) u_alu (
        .a(a),
        .b(b),
        .op(op),
        .y(alu_y)
    );

    always_ff @(posedge clk or posedge reset) begin
        if (reset)
            acc <= 8'h00;
        else
            acc <= acc + alu_y;
    end

    assign y = alu_y;

endmodule
