// trim_ctrl.v : adaptive assist trim controller (synthesizable, Verilog-2001)
//
// On 'start' the code is set to 0 and the replica write monitor is launched (mon_go).
// When the monitor reports (mon_done) that the replica did not flip (mon_ok = 0), the
// code is incremented and the test repeats. When the replica flips (mon_ok = 1), the
// code is locked at (code + GUARD), saturating at the maximum. If even the maximum code
// fails, 'fail' is raised and the code stays at maximum.
//
// Use one instance for the NBL code and one for the RWL code (RWL monitor = replica read).
module trim_ctrl #(
    parameter NB    = 3,   // trim bits (matches the 3-bit binary-weighted cap bank)
    parameter GUARD = 1    // extra steps added after the first passing code
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          start,     // level or pulse; a new run begins from idle
    input  wire          mon_done,  // monitor result valid (synchronous to clk)
    input  wire          mon_ok,    // 1 = replica operation succeeded
    output reg           mon_go,    // one-cycle pulse: launch a monitor test
    output reg  [NB-1:0] code,      // trim code to the assist driver
    output reg           locked,    // search finished
    output reg           fail       // no code passed
);
    localparam [NB-1:0] MAXC = {NB{1'b1}};
    localparam [1:0] S_IDLE = 2'd0, S_RUN = 2'd1, S_WAIT = 2'd2, S_DONE = 2'd3;

    reg  [1:0]  state;
    wire [NB:0] code_g = {1'b0, code} + GUARD;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state  <= S_IDLE;
            code   <= {NB{1'b0}};
            mon_go <= 1'b0;
            locked <= 1'b0;
            fail   <= 1'b0;
        end else begin
            mon_go <= 1'b0;
            case (state)
                S_IDLE: if (start) begin
                    code   <= {NB{1'b0}};
                    locked <= 1'b0;
                    fail   <= 1'b0;
                    state  <= S_RUN;
                end
                S_RUN: begin
                    mon_go <= 1'b1;
                    state  <= S_WAIT;
                end
                S_WAIT: if (mon_done) begin
                    if (mon_ok) begin
                        code   <= (code_g > {1'b0, MAXC}) ? MAXC : code_g[NB-1:0];
                        locked <= 1'b1;
                        state  <= S_DONE;
                    end else if (code == MAXC) begin
                        fail   <= 1'b1;
                        locked <= 1'b1;
                        state  <= S_DONE;
                    end else begin
                        code   <= code + 1'b1;
                        state  <= S_RUN;
                    end
                end
                S_DONE: if (!start) state <= S_IDLE;
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
