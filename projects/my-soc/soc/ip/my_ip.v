// my_ip.v - KHỐI RTL MẪU của projects/my-soc (thay bằng khối của bạn). Cộng hai số 32 bit, kết quả có thanh ghi.
// Quy ước để chạy được cả Sim, FPGA và ASIC: Verilog/SystemVerilog tổng hợp được, một clock, reset đồng bộ mức cao
// (nối thẳng reset của LiteX), không tristate, không giá trị khởi tạo `initial`.
module my_ip (
    input  wire        clk,
    input  wire        rst,
    input  wire [31:0] a,
    input  wire [31:0] b,
    output reg  [31:0] y
);
    always @(posedge clk)
        if (rst) y <= 32'd0;
        else     y <= a + b;
endmodule
