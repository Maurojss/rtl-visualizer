module unsupported_construct (
    input  logic a,
    output logic y
);

    initial begin
        $display("simulation only");
    end

    assign y = a;

endmodule
