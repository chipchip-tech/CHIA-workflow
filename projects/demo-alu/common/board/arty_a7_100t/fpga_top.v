// fpga_top.v - vỏ board Arty A7-100T có tương tác cho ALU của demo-alu (lệnh `python flow/run.py <demo> board`).
// flow/board.py chép file này vào <run_dir>/board/ và thay @DUT@ bằng module ALU (NoCG_alu, CG_alu). Vỏ này chỉ dùng
// để nạp board; bước FPGA của baseline/agent vẫn đo vỏ fpga/fpga_top.v (không đổi).
//
// Hai chế độ, chọn bằng SW3:
//   SW3 = 0, TỰ KIỂM: như fpga/fpga_top.v. LFSR sinh phép tính (khoảng 30 % số chu kỳ), MISR gom kết quả, cuối mỗi khung
//     1 048 576 chu kỳ so chữ ký với EXP_SIG (golden_sig.py). UART in một dòng ở khung 1, 129, 257, ...
//   SW3 = 1, BẰNG TAY: SW2..SW0 chọn phép (000 ADD, 001 SUB, 010 AND, 011 OR, 100 XOR, 101 SHL, 110 SHR, 111 SLT).
//     BTN0: a, b ngẫu nhiên (lấy từ LFSR chạy tự do)   BTN1: a + 1   BTN2: b + 1   BTN3: chạy lại a, b cũ
//     Mỗi lần bấm: gửi một phép vào ALU (en = 1 một chu kỳ), đợi valid, so với mô hình tham chiếu viết riêng ở dưới
//     (hàm ref_alu, theo đặc tả ở đầu rtl/*_alu.v, không dùng lại code của DUT), rồi in một dòng ra UART.
// UART (FPGA -> máy, cổng thứ hai của FTDI, thường /dev/ttyUSB1): 1 000 000 baud, 8N1, chỉ phát. Xem bằng
//   python -m serial.tools.miniterm /dev/ttyUSB1 1000000
// Dòng bằng tay:  #0007 ADD a=12 b=34 -> y=46 z=0 c=0 | ref y=46 z=0 c=0 | PASS   (số hex; #: số phép đã chạy)
// Dòng tự kiểm:   AUTO frames=0001 sig=EACBE87B exp=EACBE87B PASS
// Đổi SW3 thì in một dòng hướng dẫn của chế độ mới.
// LED:
//   LD4..LD7 (xanh lá)  tự kiểm: LD4 nhịp tim, LD5 PASS, LD6 FAIL (giữ tới khi RESET), LD7 đã xong khung đầu
//                       bằng tay: 4 bit thấp của y (LD4 = y[0])
//   LD0 (RGB)  xanh lá: đúng (tự kiểm: mọi khung đúng; bằng tay: phép vừa chạy khớp tham chiếu); đỏ: sai;
//              xanh dương: tự kiểm chưa xong khung đầu
//   LD1 (RGB)  xanh dương khi zero = 1 (bằng tay)     LD2 (RGB)  xanh dương khi carry = 1 (bằng tay)
//   LD3 (RGB)  tím: đang ở chế độ bằng tay
//   LED RGB chạy 1/16 độ sáng (sáng hết cỡ thì chói).
// Nút RESET (ck_rst): đưa mọi thứ về đầu, kể cả cờ FAIL và bộ đếm.
`default_nettype none
module fpga_top #(
    parameter integer N_CYCLES  = 1048576,
    parameter [31:0]  SEED      = 32'hACE12025,
    parameter [31:0]  EXP_SIG   = 32'hEACBE87B,   // python3 fpga/golden_sig.py 1048576 ACE12025 38
    parameter [7:0]   EN_THR    = 8'd38,
    parameter integer CLKS_BIT  = 100,            // 100 MHz / 1 Mbaud
    parameter integer DEB_BITS  = 16              // nhịp lấy mẫu nút: 2^16 chu kỳ = 0,66 ms (3 mẫu: khoảng 2 ms)
) (
    input  wire       CLK100MHZ,
    input  wire       ck_rst,       // nút RESET, mức thấp khi bấm
    input  wire [3:0] sw,
    input  wire [3:0] btn,          // mức cao khi bấm
    output wire [3:0] led,          // LD4..LD7
    output wire [3:0] led_r,        // LD0..LD3
    output wire [3:0] led_g,
    output wire [3:0] led_b,
    output wire       uart_rxd_out  // FPGA -> FTDI
);
    wire clk = CLK100MHZ;
    localparam [31:0] LFSR_POLY = 32'h00400007;
    localparam [31:0] MISR_POLY = 32'h04C11DB7;

    // ---------------- Reset, switch, nút ----------------
    reg [1:0] rst_sync;
    always @(posedge clk or negedge ck_rst)
        if (!ck_rst) rst_sync <= 2'b00;
        else         rst_sync <= {rst_sync[0], 1'b1};
    wire rst_n = rst_sync[1];

    reg [3:0] sw_m, sw_s, btn_m, btn_s;            // đồng bộ 2 flop
    always @(posedge clk) begin
        sw_m <= sw;   sw_s <= sw_m;
        btn_m <= btn; btn_s <= btn_m;
    end
    wire       manual = sw_s[3];
    wire [2:0] op_sw  = sw_s[2:0];

    // Chống dội: lấy mẫu mỗi 2^DEB_BITS chu kỳ, nút "bấm" khi 3 mẫu liên tiếp đều 1, "nhả" khi 3 mẫu đều 0; sự kiện ở cạnh lên.
    reg [DEB_BITS-1:0] tick_cnt;
    wire tick = &tick_cnt;
    reg [2:0] smp [0:3];
    reg [3:0] stable, stable_q;
    integer i;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            tick_cnt <= 0; stable <= 0; stable_q <= 0;
            for (i = 0; i < 4; i = i + 1) smp[i] <= 3'b000;
        end else begin
            tick_cnt <= tick_cnt + 1'b1;
            stable_q <= stable;
            if (tick)
                for (i = 0; i < 4; i = i + 1) begin
                    smp[i] <= {smp[i][1:0], btn_s[i]};
                    if (&{smp[i][1:0], btn_s[i]})       stable[i] <= 1'b1;
                    else if (~|{smp[i][1:0], btn_s[i]}) stable[i] <= 1'b0;
                end
        end
    wire [3:0] press = stable & ~stable_q;

    // ---------------- Mô hình tham chiếu (đặc tả ALU, độc lập với RTL của DUT) ----------------
    function [9:0] ref_alu;                         // {carry, zero, y}
        input [2:0] o;
        input [7:0] x, z;
        reg   [8:0] s;
        reg   [7:0] r;
        reg         c;
        begin
            c = 1'b0;
            case (o)
                3'd0: begin s = {1'b0, x} + {1'b0, z}; r = s[7:0]; c = s[8]; end
                3'd1: begin r = x - z; c = (x < z); end
                3'd2: r = x & z;
                3'd3: r = x | z;
                3'd4: r = x ^ z;
                3'd5: r = x << z[2:0];
                3'd6: r = x >> z[2:0];
                default: r = ($signed(x) < $signed(z)) ? 8'd1 : 8'd0;
            endcase
            ref_alu = {c, (r == 8'd0), r};
        end
    endfunction

    // ---------------- ALU (DUT) ----------------
    reg         en;
    reg  [2:0]  op;
    reg  [7:0]  a, b;
    wire [7:0]  y;
    wire        zero, carry, valid;
    @DUT@ u_alu (.clk(clk), .rst_n(rst_n), .en(en), .op(op), .a(a), .b(b),
                 .y(y), .zero(zero), .carry(carry), .valid(valid));

    // LFSR chạy tự do: nguồn a, b ngẫu nhiên cho BTN0.
    reg [31:0] rnd;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) rnd <= 32'h1234_5678;
        else        rnd <= {rnd[30:0], 1'b0} ^ (rnd[31] ? LFSR_POLY : 32'd0);

    // ---------------- Tự kiểm (như fpga/fpga_top.v) ----------------
    reg  [31:0] cnt, lfsr, sig, sig_last;
    reg  [15:0] frames;
    reg         fail, done1, auto_run, frame_end;
    wire        a_issue = (cnt < N_CYCLES - 4);
    wire        a_en    = auto_run && a_issue && ({1'b0, lfsr[6:0]} < EN_THR);
    wire [31:0] lfsr_next = {lfsr[30:0], 1'b0} ^ (lfsr[31] ? LFSR_POLY : 32'd0);
    wire [31:0] sig_next  = {sig[30:0], 1'b0} ^ (sig[31] ? MISR_POLY : 32'd0) ^ {22'd0, carry, zero, y};

    // ---------------- Bằng tay ----------------
    localparam M_IDLE = 2'd0, M_ISSUE = 2'd1, M_WAIT = 2'd2, M_PRINT = 2'd3;
    reg  [1:0]  mst;
    reg  [2:0]  m_op;
    reg  [7:0]  m_a, m_b, m_y, m_ry;
    reg         m_z, m_c, m_rz, m_rc, m_ok, m_done;
    reg  [15:0] m_n;
    wire [9:0]  ref_now = ref_alu(m_op, m_a, m_b);

    // ---------------- UART phát + bộ in dòng ----------------
    localparam MSG_MAN = 2'd0, MSG_AUTO = 2'd1, MSG_BMAN = 2'd2, MSG_BAUTO = 2'd3;
    localparam [8*61-1:0] T_MAN   = "#0000 ADD a=00 b=00 -> y=00 z=0 c=0 | ref y=00 z=0 c=0 | PASS";
    localparam [8*47-1:0] T_AUTO  = "AUTO frames=0000 sig=00000000 exp=00000000 PASS";
    localparam [8*72-1:0] T_BMAN  = "== MANUAL: SW2..0=op, BTN0=random a b, BTN1=a+1, BTN2=b+1, BTN3=again ==";
    localparam [8*57-1:0] T_BAUTO = "== AUTO: LFSR/MISR self-test, 1048576 cycles per frame ==";

    function [7:0] hx;
        input [3:0] n;
        hx = (n < 4'd10) ? (8'h30 + {4'h0, n}) : (8'h37 + {4'h0, n});
    endfunction

    reg        msg_busy;
    reg [1:0]  msg_sel;
    reg [6:0]  msg_idx;
    reg        tx_go;
    reg [7:0]  tx_byte;
    wire       tx_busy;
    reg        mode_q, banner_req;

    function [6:0] msg_len;
        input [1:0] s;
        case (s)
            MSG_MAN:  msg_len = 7'd61;
            MSG_AUTO: msg_len = 7'd47;
            MSG_BMAN: msg_len = 7'd72;
            default:  msg_len = 7'd57;
        endcase
    endfunction

    reg [7:0] ch;                                   // ký tự thứ msg_idx của dòng đang in
    always @* begin
        case (msg_sel)
            MSG_MAN: begin
                ch = T_MAN[8*(60 - msg_idx) +: 8];
                case (msg_idx)
                    7'd1: ch = hx(m_n[15:12]); 7'd2: ch = hx(m_n[11:8]); 7'd3: ch = hx(m_n[7:4]); 7'd4: ch = hx(m_n[3:0]);
                    7'd6, 7'd7, 7'd8: ch = opname(m_op, msg_idx - 7'd6);
                    7'd12: ch = hx(m_a[7:4]);  7'd13: ch = hx(m_a[3:0]);
                    7'd17: ch = hx(m_b[7:4]);  7'd18: ch = hx(m_b[3:0]);
                    7'd25: ch = hx(m_y[7:4]);  7'd26: ch = hx(m_y[3:0]);
                    7'd30: ch = hx({3'd0, m_z}); 7'd34: ch = hx({3'd0, m_c});
                    7'd44: ch = hx(m_ry[7:4]); 7'd45: ch = hx(m_ry[3:0]);
                    7'd49: ch = hx({3'd0, m_rz}); 7'd53: ch = hx({3'd0, m_rc});
                    7'd57: ch = m_ok ? "P" : "F"; 7'd58: ch = m_ok ? "A" : "A";
                    7'd59: ch = m_ok ? "S" : "I"; 7'd60: ch = m_ok ? "S" : "L";
                    default: ;
                endcase
            end
            MSG_AUTO: begin
                ch = T_AUTO[8*(46 - msg_idx) +: 8];
                case (msg_idx)
                    7'd12: ch = hx(frames[15:12]); 7'd13: ch = hx(frames[11:8]);
                    7'd14: ch = hx(frames[7:4]);   7'd15: ch = hx(frames[3:0]);
                    7'd21: ch = hx(sig_last[31:28]); 7'd22: ch = hx(sig_last[27:24]);
                    7'd23: ch = hx(sig_last[23:20]); 7'd24: ch = hx(sig_last[19:16]);
                    7'd25: ch = hx(sig_last[15:12]); 7'd26: ch = hx(sig_last[11:8]);
                    7'd27: ch = hx(sig_last[7:4]);   7'd28: ch = hx(sig_last[3:0]);
                    7'd34: ch = hx(EXP_SIG[31:28]); 7'd35: ch = hx(EXP_SIG[27:24]);
                    7'd36: ch = hx(EXP_SIG[23:20]); 7'd37: ch = hx(EXP_SIG[19:16]);
                    7'd38: ch = hx(EXP_SIG[15:12]); 7'd39: ch = hx(EXP_SIG[11:8]);
                    7'd40: ch = hx(EXP_SIG[7:4]);   7'd41: ch = hx(EXP_SIG[3:0]);
                    7'd43: ch = fail ? "F" : "P"; 7'd44: ch = "A";
                    7'd45: ch = fail ? "I" : "S"; 7'd46: ch = fail ? "L" : "S";
                    default: ;
                endcase
            end
            MSG_BMAN: ch = T_BMAN[8*(71 - msg_idx) +: 8];
            default:  ch = T_BAUTO[8*(56 - msg_idx) +: 8];
        endcase
        if (msg_idx == msg_len(msg_sel))      ch = 8'h0D;
        else if (msg_idx > msg_len(msg_sel))  ch = 8'h0A;
    end

    function [7:0] opname;                          // ADD SUB AND OR  XOR SHL SHR SLT, ký tự thứ k
        input [2:0] o;
        input [6:0] k;
        reg [23:0] s;
        begin
            case (o)
                3'd0: s = "ADD"; 3'd1: s = "SUB"; 3'd2: s = "AND"; 3'd3: s = "OR ";
                3'd4: s = "XOR"; 3'd5: s = "SHL"; 3'd6: s = "SHR"; default: s = "SLT";
            endcase
            opname = (k == 0) ? s[23:16] : (k == 1) ? s[15:8] : s[7:0];
        end
    endfunction

    // Bắt đầu in: start + sel trong một chu kỳ (chỉ khi rảnh).
    reg       start;
    reg [1:0] start_sel;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            msg_busy <= 1'b0; msg_sel <= MSG_BAUTO; msg_idx <= 0; tx_go <= 1'b0; tx_byte <= 8'h00;
        end else begin
            tx_go <= 1'b0;
            if (start && !msg_busy) begin
                msg_busy <= 1'b1; msg_sel <= start_sel; msg_idx <= 0;
            end else if (msg_busy && !tx_busy && !tx_go) begin
                tx_byte <= ch; tx_go <= 1'b1;
                if (msg_idx == msg_len(msg_sel) + 7'd1) msg_busy <= 1'b0;
                else                                    msg_idx  <= msg_idx + 1'b1;
            end
        end

    uart_tx_8n1 #(.CLKS_BIT(CLKS_BIT)) u_tx (.clk(clk), .rst_n(rst_n), .go(tx_go), .data(tx_byte),
                                             .busy(tx_busy), .tx(uart_rxd_out));

    // ---------------- Điều khiển chung ----------------
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            cnt <= 0; lfsr <= SEED; sig <= 0; sig_last <= 0; frames <= 0; fail <= 1'b0; done1 <= 1'b0;
            auto_run <= 1'b0; frame_end <= 1'b0;
            mst <= M_IDLE; m_op <= 0; m_a <= 0; m_b <= 0; m_y <= 0; m_ry <= 0;
            m_z <= 0; m_c <= 0; m_rz <= 0; m_rc <= 0; m_ok <= 1'b0; m_done <= 1'b0; m_n <= 0;
            en <= 1'b0; op <= 0; a <= 0; b <= 0;
            mode_q <= 1'b0; banner_req <= 1'b1; start <= 1'b0; start_sel <= MSG_BAUTO;
        end else begin
            start     <= 1'b0;
            frame_end <= 1'b0;
            mode_q    <= manual;
            if (manual != mode_q) banner_req <= 1'b1;

            // Tự kiểm: chạy khi SW3 = 0 và phần bằng tay đã rảnh; đổi chế độ thì khung bắt đầu lại.
            auto_run <= !manual && (mst == M_IDLE);
            if (!auto_run) begin
                cnt <= 0; lfsr <= SEED; sig <= 0;
            end else if (cnt == N_CYCLES - 1) begin
                if (sig != EXP_SIG) fail <= 1'b1;
                done1 <= 1'b1; frames <= frames + 1'b1; sig_last <= sig; frame_end <= 1'b1;
                cnt <= 0; lfsr <= SEED; sig <= 0;
            end else begin
                cnt  <= cnt + 1;
                lfsr <= lfsr_next;
                if (valid) sig <= sig_next;
            end

            // Đầu vào ALU: tự kiểm lái mỗi chu kỳ; bằng tay chỉ lái ở M_ISSUE.
            if (auto_run) begin
                en <= a_en; op <= lfsr[10:8]; a <= lfsr[23:16]; b <= lfsr[31:24];
            end else begin
                en <= 1'b0;
            end

            case (mst)
                M_IDLE: if (manual && auto_run == 1'b0 && !msg_busy && !start && !banner_req && |press) begin
                    m_op <= op_sw;
                    if (press[0])      begin m_a <= rnd[23:16]; m_b <= rnd[31:24]; end
                    else if (press[1]) m_a <= m_a + 1'b1;
                    else if (press[2]) m_b <= m_b + 1'b1;
                    mst <= M_ISSUE;
                end
                M_ISSUE: begin
                    en <= 1'b1; op <= m_op; a <= m_a; b <= m_b;
                    mst <= M_WAIT;
                end
                M_WAIT: if (valid) begin
                    m_y <= y; m_z <= zero; m_c <= carry;
                    {m_rc, m_rz, m_ry} <= ref_now;
                    m_ok <= ({carry, zero, y} == ref_now);
                    m_done <= 1'b1; m_n <= m_n + 1'b1;
                    start <= 1'b1; start_sel <= MSG_MAN;
                    mst <= M_PRINT;
                end
                default: if (!start && !msg_busy) mst <= M_IDLE;     // M_PRINT: đợi in xong
            endcase

            // Dòng hướng dẫn khi đổi chế độ; dòng tự kiểm ở khung 1, 129, ... (bỏ nếu UART đang bận).
            if (mst == M_IDLE && banner_req && !msg_busy && !start) begin
                banner_req <= 1'b0; start <= 1'b1; start_sel <= manual ? MSG_BMAN : MSG_BAUTO;
            end else if (frame_end && frames[6:0] == 7'd1 && !msg_busy && !start && !banner_req) begin
                start <= 1'b1; start_sel <= MSG_AUTO;
            end
        end

    // ---------------- LED ----------------
    reg [3:0] pwm;
    always @(posedge clk) pwm <= pwm + 1'b1;
    wire dim = (pwm == 4'd0);
    wire st_ok   = manual ? (m_done & m_ok)  : (done1 & ~fail);
    wire st_bad  = manual ? (m_done & ~m_ok) : fail;
    wire st_wait = !manual && !done1;
    assign led   = manual ? m_y[3:0] : {done1, fail, done1 & ~fail, frames[6]};
    assign led_g = {1'b0, 1'b0, 1'b0, st_ok & dim};
    assign led_r = {manual & dim, 1'b0, 1'b0, st_bad & dim};
    assign led_b = {manual & dim, manual & m_done & m_c & dim, manual & m_done & m_z & dim, st_wait & dim};
endmodule

// UART phát 8N1, CLKS_BIT chu kỳ mỗi bit. go một chu kỳ khi busy = 0.
module uart_tx_8n1 #(parameter integer CLKS_BIT = 100) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       go,
    input  wire [7:0] data,
    output wire       busy,
    output reg        tx
);
    reg [9:0]  sh;
    reg [3:0]  nbit;
    reg [15:0] cnt;
    localparam integer LAST = CLKS_BIT - 1;
    assign busy = (nbit != 0);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            tx <= 1'b1; sh <= 10'h3FF; nbit <= 0; cnt <= 0;
        end else if (nbit == 0) begin
            tx <= 1'b1;
            if (go) begin sh <= {1'b1, data, 1'b0}; nbit <= 4'd10; cnt <= 0; end
        end else begin
            tx <= sh[0];
            if (cnt == LAST[15:0]) begin
                cnt <= 0; sh <= {1'b1, sh[9:1]}; nbit <= nbit - 1'b1;
            end else cnt <= cnt + 1'b1;
        end
endmodule
`default_nettype wire
