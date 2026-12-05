`timescale 1ns/1ps
module tb_trim;
    reg clk = 0, rst_n = 0, start = 0;
    reg [3:0] thresh = 0;
    wire mon_go, locked, fail;
    wire [2:0] code;
    reg mon_done = 0, mon_ok = 0;
    integer pend = 0;
    integer t, errors = 0, exp_code;

    trim_ctrl dut(.clk(clk), .rst_n(rst_n), .start(start), .mon_done(mon_done),
                  .mon_ok(mon_ok), .mon_go(mon_go), .code(code),
                  .locked(locked), .fail(fail));
    always #5 clk = ~clk;

    always @(posedge clk) begin
        mon_done <= 0;
        if (mon_go) pend <= 3;
        else if (pend > 0) begin
            pend <= pend - 1;
            if (pend == 1) begin
                mon_done <= 1;
                mon_ok   <= ({1'b0, code} >= thresh);
            end
        end
    end

    initial begin
        #22 rst_n = 1;
        for (t = 0; t <= 8; t = t + 1) begin
            if (t == 1 || t == 3 || t == 5) t = t + 1;
            thresh = t;
            @(negedge clk); start = 1;
            @(posedge clk); @(negedge clk);
            wait (locked);
            @(negedge clk);
            exp_code = (t + 1 > 7) ? 7 : t + 1;
            $display("thresh=%0d  code=%0d  fail=%0d  (expect code=%0d fail=%0d)",
                     t, code, fail, (t > 7) ? 7 : exp_code, (t > 7));
            if (t <= 7 && (code !== exp_code[2:0] || fail)) errors = errors + 1;
            if (t > 7 && (code !== 3'd7 || !fail)) errors = errors + 1;
            start = 0;
            repeat (3) @(negedge clk);
        end
        if (errors == 0) $display("PASS"); else $display("FAIL: %0d errors", errors);
        $finish;
    end
    initial begin #20000 $display("TIMEOUT"); $finish; end
endmodule
