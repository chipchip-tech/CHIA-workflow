// fpga_top_sdcard.v - vỏ board Arty A7-100T cho SoC LiteX boot từ thẻ SD (soc.boot: sdcard).
// flow/board.py chép file này thành <run_dir>/board/fpga_top.v và thay @DUT@ bằng tên SoC (cfg dut).
// Thẻ microSD qua module Pmod MicroSD (Digilent) cắm cổng JD, chế độ SPI, chân theo litex-boards
// (digilent_arty.py, sdcard_pmod_io("pmodd")):
//   JD1 D4 = CS#   JD2 D3 = MOSI (DI)   JD3 F4 = MISO (DO)   JD4 F3 = SCK
//   SCK là chân I/O thường (khác SPI flash cấu hình, không cần STARTUPE2). Kéo lên trong board.xdc.
// SPI flash trên board chỉ giữ bitstream (FPGA tự nạp lúc bật nguồn); SoC không nối tới flash.
//   CLK100MHZ (E3)  -> clk của SoC trực tiếp (SoC chạy 100 MHz, không MMCM)
//   ck_rst (C2)     nút RESET của board, mức thấp khi bấm -> rst = ~ck_rst (CRG của SoC đồng bộ 2 flop)
//   uart_txd_in     (A9, FTDI -> FPGA) -> serial_rx; serial_tx -> uart_rxd_out (D10, FPGA -> FTDI)
//   led[0]: nhịp tim khoảng 0,75 Hz (clock chạy, đã cấu hình xong); led[1]: sáng khi đang giữ reset.
`default_nettype none
module fpga_top (
    input  wire       CLK100MHZ,
    input  wire       ck_rst,
    input  wire       uart_txd_in,
    output wire       uart_rxd_out,
    output wire       sd_cs_n,
    output wire       sd_mosi,
    input  wire       sd_miso,
    output wire       sd_sck,
    output wire [1:0] led
);
    @DUT@ u_soc (
        .clk            (CLK100MHZ),
        .rst            (~ck_rst),
        .serial_rx      (uart_txd_in),
        .serial_tx      (uart_rxd_out),
        .spisdcard_clk  (sd_sck),
        .spisdcard_cs_n (sd_cs_n),
        .spisdcard_mosi (sd_mosi),
        .spisdcard_miso (sd_miso)
    );

    reg [26:0] beat = 27'd0;
    always @(posedge CLK100MHZ) beat <= beat + 27'd1;
    assign led[0] = beat[26];
    assign led[1] = ~ck_rst;
endmodule
`default_nettype wire
