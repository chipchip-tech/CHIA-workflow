// cnn_core.v - lõi tích chập 3x3 dạng streaming theo mô tả của github.com/Senthil7271/CNN_Accelarator (repo chỉ có
// README, không có RTL; viết lại theo README 19/12/2026, các chỗ README bỏ trống do người dùng duyệt):
//   - 1 pixel INT8 có dấu mỗi chu kỳ (input_valid), line buffer 2 hàng + cửa sổ 3x3, 9 MAC INT8 song song, cộng dồn
//     ACC_WIDTH bit, ReLU, lượng tử hoá out = min((relu(acc) * scale) >> shift, 127).
//   - Mỗi lượt quét ảnh ra một kênh: OUT_CHANNELS bộ (9 trọng số INT8 có dấu, scale 16 bit không dấu, shift 5 bit) nạp
//     qua cổng w_*; xung start bắt đầu ảnh mới và chốt kênh ch_sel cho cả ảnh.
//   - Tích chập "valid", không đệm viền: ảnh W x H cho (W-2) x (H-2) kết quả, ra theo thứ tự quét hàng.
//     out(y, x) = sum_{i,j in 0..2} weight[i*3+j] * in(y+i, x+j); bias = 0.
// Ảnh rộng đúng IMG_WIDTH pixel; số hàng tuỳ ý (>= 3), không cần khai báo. Start giữa hàng bỏ dở ảnh đang chạy: các
// cửa sổ đã đủ pixel trước đó vẫn ra kết quả, ảnh mới bắt đầu lại từ cột 0, hàng 0.
// Không có backpressure (như README): output_valid lên ở cạnh clock thứ 4 sau cạnh nhận pixel làm đủ cửa sổ, giữ 1 chu kỳ.
// Pipeline chạy liên tục nên kết quả cuối vẫn ra khi đã ngừng đưa pixel; start ngay sau pixel cuối của ảnh trước không
// làm hỏng các kết quả đang trên đường ra (mỗi kết quả dùng kênh đã chốt lúc cửa sổ của nó đủ).
// Bản đồ cổng nạp (w_we = 1 trong 1 chu kỳ): w_addr = {kênh, k[3:0]}; k = 0..8 trọng số (w_data[7:0], hàng trước,
// trái sang phải), k = 9 scale (w_data[15:0]), k = 10 shift (w_data[4:0]); k khác bị bỏ qua.
// Một clock, reset đồng bộ mức cao `rst` (chỉ xoá bộ đếm, cờ valid và kênh; trọng số và line buffer không reset).
`timescale 1ns/1ps
module cnn_core #(
    parameter integer DATA_WIDTH   = 8,
    parameter integer WEIGHT_WIDTH = 8,
    parameter integer ACC_WIDTH    = 32,
    parameter integer IMG_WIDTH    = 128,
    parameter integer KERNEL_SIZE  = 3,      // chỉ hỗ trợ 3 (README); để khớp danh sách tham số, không dùng
    parameter integer OUT_CHANNELS = 8,
    parameter integer SCALE_WIDTH  = 16,
    parameter integer SHIFT_WIDTH  = 5
) (
    input  wire                              clk,
    input  wire                              rst,
    // Cấu hình
    input  wire                              w_we,
    input  wire [CH_W+3:0]                   w_addr,
    input  wire [15:0]                       w_data,
    input  wire [CH_W-1:0]                   ch_sel,
    input  wire                              start,
    // Luồng vào
    input  wire                              input_valid,
    input  wire signed [DATA_WIDTH-1:0]      input_data,
    // Luồng ra
    output reg                               output_valid,
    output reg  [DATA_WIDTH-1:0]             output_data
);
    localparam integer CH_W  = (OUT_CHANNELS > 1) ? $clog2(OUT_CHANNELS) : 1;
    localparam integer COL_W = $clog2(IMG_WIDTH);
    localparam integer PROD_W = DATA_WIDTH + WEIGHT_WIDTH;
    localparam integer QPROD_W = ACC_WIDTH + SCALE_WIDTH;
    localparam [DATA_WIDTH-1:0] OUT_MAX = {1'b0, {(DATA_WIDTH-1){1'b1}}};   // 127 với INT8

    // ---- Trọng số, scale, shift của mọi kênh ----
    reg signed [WEIGHT_WIDTH-1:0] wgt   [0:OUT_CHANNELS*9-1];
    reg        [SCALE_WIDTH-1:0]  scale [0:OUT_CHANNELS-1];
    reg        [SHIFT_WIDTH-1:0]  shamt [0:OUT_CHANNELS-1];
    wire [CH_W-1:0] w_ch = w_addr[CH_W+3:4];
    wire [3:0]      w_k  = w_addr[3:0];
    always @(posedge clk) begin
        if (w_we && w_ch < OUT_CHANNELS) begin
            if (w_k < 4'd9)
                wgt[w_ch*9 + w_k] <= w_data[WEIGHT_WIDTH-1:0];
            else if (w_k == 4'd9)
                scale[w_ch] <= w_data[SCALE_WIDTH-1:0];
            else if (w_k == 4'd10)
                shamt[w_ch] <= w_data[SHIFT_WIDTH-1:0];
        end
    end

    // ---- Bộ đếm vị trí và kênh của ảnh đang chạy ----
    reg [COL_W-1:0] col;
    reg [1:0]       row;          // bão hoà ở 2: chỉ cần biết đã có đủ 2 hàng trước chưa
    reg [CH_W-1:0]  ch_q;
    wire [COL_W-1:0] col_b = start ? {COL_W{1'b0}} : col;
    wire [1:0]       row_b = start ? 2'd0 : row;
    wire             last_col = (col_b == IMG_WIDTH - 1);
    always @(posedge clk) begin
        if (rst) begin
            col  <= {COL_W{1'b0}};
            row  <= 2'd0;
            ch_q <= {CH_W{1'b0}};
        end else begin
            if (start)
                ch_q <= ch_sel;
            if (input_valid) begin
                col <= last_col ? {COL_W{1'b0}} : col_b + 1'b1;
                row <= (last_col && row_b != 2'd2) ? row_b + 1'b1 : row_b;
            end else if (start) begin
                col <= {COL_W{1'b0}};
                row <= 2'd0;
            end
        end
    end

    // ---- Line buffer 2 hàng và cửa sổ 3x3 ----
    // lb1: hàng y-2, lb0: hàng y-1 (tại cột đang vào). win[i][j]: hàng y-2+i, cột x-2+j.
    reg signed [DATA_WIDTH-1:0] lb0 [0:IMG_WIDTH-1];
    reg signed [DATA_WIDTH-1:0] lb1 [0:IMG_WIDTH-1];
    reg signed [DATA_WIDTH-1:0] win [0:8];
    reg win_ok;                   // cửa sổ vừa cập nhật đủ 3x3 hợp lệ
    reg [CH_W-1:0] win_ch;
    always @(posedge clk) begin
        if (input_valid) begin
            lb1[col_b] <= lb0[col_b];
            lb0[col_b] <= input_data;
            win[0] <= win[1]; win[1] <= win[2]; win[2] <= lb1[col_b];
            win[3] <= win[4]; win[4] <= win[5]; win[5] <= lb0[col_b];
            win[6] <= win[7]; win[7] <= win[8]; win[8] <= input_data;
        end
    end
    always @(posedge clk) begin
        if (rst) begin
            win_ok <= 1'b0;
            win_ch <= {CH_W{1'b0}};
        end else begin
            win_ok <= input_valid && row_b == 2'd2 && col_b >= 2;
            win_ch <= start ? ch_sel : ch_q;
        end
    end

    // ---- Tầng 1: 9 tích INT8 x INT8 ----
    reg signed [PROD_W-1:0] prod [0:8];
    reg p_ok;
    reg [CH_W-1:0] p_ch;
    integer k;
    always @(posedge clk) begin
        for (k = 0; k < 9; k = k + 1)
            prod[k] <= win[k] * wgt[win_ch*9 + k];
        p_ch <= win_ch;
    end
    always @(posedge clk) p_ok <= rst ? 1'b0 : win_ok;

    // ---- Tầng 2: cộng 9 tích ----
    reg signed [ACC_WIDTH-1:0] acc;
    reg a_ok;
    reg [CH_W-1:0] a_ch;
    reg signed [ACC_WIDTH-1:0] sum;
    integer m;
    always @(*) begin
        sum = {ACC_WIDTH{1'b0}};
        for (m = 0; m < 9; m = m + 1)
            sum = sum + {{(ACC_WIDTH-PROD_W){prod[m][PROD_W-1]}}, prod[m]};
    end
    always @(posedge clk) begin
        acc  <= sum;
        a_ch <= p_ch;
    end
    always @(posedge clk) a_ok <= rst ? 1'b0 : p_ok;

    // ---- Tầng 3: ReLU, nhân scale (chốt tích) ----
    // Tách khỏi phép dịch/bão hoà từ 19/12/2026: baseline trên cluster thiếu setup ở 10 ns (ASIC tt + OCV -0,712 ns,
    // FPGA -1,556 ns) vì nhân 32x16, dịch và bão hoà nằm chung một chu kỳ.
    wire [ACC_WIDTH-1:0] relu = acc[ACC_WIDTH-1] ? {ACC_WIDTH{1'b0}} : acc;
    reg  [QPROD_W-1:0]     qprod;
    reg  [SHIFT_WIDTH-1:0] q_sh;
    reg q_ok;
    always @(posedge clk) begin
        qprod <= relu * scale[a_ch];
        q_sh  <= shamt[a_ch];
    end
    always @(posedge clk) q_ok <= rst ? 1'b0 : a_ok;

    // ---- Tầng 4: dịch, bão hoà ----
    wire [QPROD_W-1:0] qsh = qprod >> q_sh;
    wire               big = |qsh[QPROD_W-1:DATA_WIDTH-1];
    always @(posedge clk) begin
        if (q_ok)
            output_data <= big ? OUT_MAX : qsh[DATA_WIDTH-1:0];
    end
    always @(posedge clk) output_valid <= rst ? 1'b0 : q_ok;
endmodule
