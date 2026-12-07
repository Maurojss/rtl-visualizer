module fsm (
    input  logic       clk,
    input  logic       reset,
    input  logic       start,
    input  logic       done,
    output logic       busy,
    output logic [1:0] state_out
);

    typedef enum logic [1:0] {IDLE = 2'b00, RUN = 2'b01, FINISH = 2'b10} state_t;

    state_t state, next_state;

    always_ff @(posedge clk or posedge reset) begin
        if (reset)
            state <= IDLE;
        else
            state <= next_state;
    end

    always_comb begin
        next_state = state;
        busy = 1'b0;
        case (state)
            IDLE: begin
                if (start)
                    next_state = RUN;
            end
            RUN: begin
                busy = 1'b1;
                if (done)
                    next_state = FINISH;
            end
            FINISH: begin
                next_state = IDLE;
            end
            default: begin
                next_state = IDLE;
            end
        endcase
    end

    assign state_out = state;

endmodule
