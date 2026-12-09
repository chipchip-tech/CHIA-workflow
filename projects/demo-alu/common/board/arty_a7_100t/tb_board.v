// tb_board.v - testbench của vỏ board demo-alu (fpga_top.v cùng thư mục). flow/board.py chép vào <run_dir>/board/ (thay
// @DUT@); khối vivado chạy nó trên netlist sau route (out/funcsim.v, UNISIM). Chạy được cả trên RTL (iverilog/xsim).
// Kịch bản (khoảng 3,6 triệu chu kỳ):
//   1. Reset, SW = 0000: đợi dòng hướng dẫn AUTO và dòng "AUTO frames=0001 ... PASS"; LED: xong khung, PASS, không FAIL.
//   2. SW = 1000 (bằng tay, ADD): dòng hướng dẫn MANUAL; BTN0 (a, b ngẫu nhiên), BTN1 (a + 1).
//   3. SW = 1001 (SUB): BTN3 (lặp a, b). SW = 1111 (SLT): BTN2 (b + 1).
//   Mỗi dòng bằng tay: tb đọc a, b, y, z, c từ UART, tự tính bằng mô hình riêng của tb, kiểm a/b đổi đúng theo nút,
//   kiểm chữ PASS và LED LD4..LD7 = y[3:0].
// Kết quả: dòng "RESULT: PASS board ..." hoặc "RESULT: FAIL board ...".
`timescale 1ps/1ps
module tb_board;
    localparam integer PERIOD = 10000;              // 100 MHz
    localparam integer BIT    = 100;                // chu kỳ mỗi bit UART (1 Mbaud)
    reg        clk = 1'b0, ck_rst = 1'b0;
    reg  [3:0] sw = 4'b0000, btn = 4'b0000;
    wire [3:0] led, led_r, led_g, led_b;
    wire       txd;
    fpga_top dut (.CLK100MHZ(clk), .ck_rst(ck_rst), .sw(sw), .btn(btn), .led(led),
                  .led_r(led_r), .led_g(led_g), .led_b(led_b), .uart_rxd_out(txd));
    always #(PERIOD / 2) clk = ~clk;

    // ---- Nhận UART, gom từng dòng ----
    reg [7:0] line [0:127];
    integer   len = 0, nlines = 0, errors = 0;
    reg       got_line = 1'b0;
    reg [7:0] rx;
    integer   k;
    always begin
        @(negedge txd);
        repeat (BIT / 2) @(posedge clk);
        for (k = 0; k < 8; k = k + 1) begin
            repeat (BIT) @(posedge clk);
            rx[k] = txd;
        end
        repeat (BIT) @(posedge clk);
        if (rx == 8'h0A) begin
            got_line = ~got_line;
            nlines   = nlines + 1;
        end else if (rx != 8'h0D && len < 128) begin
            line[len] = rx;
            len = len + 1;
        end
    end

    task show;
        integer j;
        reg [8*128-1:0] s;
        begin
            s = 0;
            for (j = 0; j < len; j = j + 1) s = {s[8*127-1:0], line[j]};
            $display("uart: %0s", s);
        end
    endtask

    // Đợi tới khi có dòng mới so với mốc g (tối đa n chu kỳ); dòng nằm trong line[0..len-1].
    reg g;
    task mark; begin g = got_line; len = 0; end endtask
    task wait_line(input integer n);
        integer c;
        begin
            for (c = 0; c < n && got_line == g; c = c + 1) @(posedge clk);
            if (got_line == g) begin
                $display("tb: LỖI hết %0d chu kỳ mà không có dòng UART", n);
                errors = errors + 1;
            end else show;
        end
    endtask

    function [3:0] hv(input [7:0] ch);
        hv = (ch >= "A") ? ch - 8'h37 : ch - 8'h30;
    endfunction
    function [7:0] h2(input integer p);
        h2 = {hv(line[p]), hv(line[p + 1])};
    endfunction
    function has(input integer p, input [8*8-1:0] s, input integer n);   // line[p..p+n-1] == n ký tự cuối của s
        integer j;
        begin
            has = (len >= p + n);
            for (j = 0; j < n; j = j + 1)
                if (line[p + j] !== s[8*(n - 1 - j) +: 8]) has = 1'b0;
        end
    endfunction

    // Mô hình riêng của tb: {carry, y}
    function [8:0] model(input [2:0] o, input [7:0] x, input [7:0] z);
        case (o)
            3'd0: model = x + z;
            3'd1: model = {x < z, x - z};
            3'd2: model = {1'b0, x & z};
            3'd3: model = {1'b0, x | z};
            3'd4: model = {1'b0, x ^ z};
            3'd5: model = {1'b0, x << z[2:0]};
            3'd6: model = {1'b0, x >> z[2:0]};
            default: model = {1'b0, 7'd0, $signed(x) < $signed(z)};
        endcase
    endfunction

    // Bấm nút i: giữ 3 ms rồi nhả 3 ms (chống dội cần khoảng 2 ms mỗi phía), dòng in ra trong lúc đó.
    task press(input integer i);
        begin
            mark;
            btn[i] = 1'b1; repeat (300000) @(posedge clk);
            btn[i] = 1'b0; repeat (300000) @(posedge clk);
        end
    endtask

    reg [7:0] pa, pb, ca, cb, cy;
    reg [8:0] m;
    reg [2:0] cop;
    integer   nman = 0;
    // Kiểm một dòng bằng tay; ea/eb: a, b mong đợi (khi kiểm), chk_ab: 1 thì so.
    task check_manual(input [2:0] o, input chk_ab, input [7:0] ea, input [7:0] eb);
        begin
            ca = h2(12); cb = h2(17); cy = h2(25);
            m  = model(o, ca, cb);
            if (line[0] !== "#") begin $display("tb: LỖI không phải dòng bằng tay"); errors = errors + 1; end
            else begin
                if (chk_ab && (ca !== ea || cb !== eb)) begin
                    $display("tb: LỖI a/b = %h/%h, mong đợi %h/%h", ca, cb, ea, eb); errors = errors + 1;
                end
                if (cy !== m[7:0] || hv(line[34]) !== {3'd0, m[8]} || hv(line[30]) !== {3'd0, m[7:0] == 8'd0}) begin
                    $display("tb: LỖI y/z/c sai so với mô hình tb (y mong đợi %h, c %b)", m[7:0], m[8]); errors = errors + 1;
                end
                if (!has(57, "PASS", 4)) begin $display("tb: LỖI dòng không báo PASS"); errors = errors + 1; end
                repeat (10) @(posedge clk);
                if (led !== cy[3:0]) begin $display("tb: LỖI LED %b khác y[3:0] %b", led, cy[3:0]); errors = errors + 1; end
                nman = nman + 1;
            end
            pa = ca; pb = cb;
        end
    endtask

    integer c0;
    initial begin
        #(200000 + 10 * PERIOD);                    // GSR của glbl giữ 100 ns đầu
        mark;
        ck_rst = 1'b1;
        wait_line(200000);                          // hướng dẫn AUTO
        if (!has(0, "== AUTO", 7)) begin $display("tb: LỖI thiếu dòng hướng dẫn AUTO"); errors = errors + 1; end
        mark;
        wait_line(1100000);                         // khung đầu
        if (!has(0, "AUTO fra", 8) || !has(43, "PASS", 4)) begin
            $display("tb: LỖI dòng tự kiểm không PASS"); errors = errors + 1;
        end
        repeat (10) @(posedge clk);
        if (led[3] !== 1'b1 || led[2] !== 1'b0 || led[1] !== 1'b1) begin
            $display("tb: LỖI LED tự kiểm %b (cần 1x10 / 1x11)", led); errors = errors + 1;
        end

        mark; sw = 4'b1000;                        // bằng tay, ADD
        wait_line(200000);
        if (!has(0, "== MANUA", 8)) begin $display("tb: LỖI thiếu dòng hướng dẫn MANUAL"); errors = errors + 1; end
        press(0); wait_line(100000); check_manual(3'd0, 1'b0, 8'h00, 8'h00);
        press(1); wait_line(100000); check_manual(3'd0, 1'b1, pa + 8'd1, pb);
        sw = 4'b1001; repeat (1000) @(posedge clk);
        press(3); wait_line(100000); check_manual(3'd1, 1'b1, pa, pb);
        if (!has(6, "SUB", 3)) begin $display("tb: LỖI tên phép không phải SUB"); errors = errors + 1; end
        sw = 4'b1111; repeat (1000) @(posedge clk);
        press(2); wait_line(100000); check_manual(3'd7, 1'b1, pa, pb + 8'd1);

        if (errors == 0 && nman == 4)
            $display("RESULT: PASS board lines=%0d manual=%0d", nlines, nman);
        else
            $display("RESULT: FAIL board errors=%0d manual=%0d", errors, nman);
        $finish;
    end
endmodule
