module uses_missing (
    input  logic a,
    output logic y
);

    missing_block u_missing (
        .a(a),
        .y(y)
    );

endmodule
