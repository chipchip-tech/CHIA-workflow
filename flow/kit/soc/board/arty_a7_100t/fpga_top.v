// fpga_top.v - vỏ board Arty A7-100T cho SoC LiteX của flow (kit flow/kit/soc/board/arty_a7_100t).
// flow/board.py chép file này vào <run_dir>/board/ và thay @DUT@ bằng tên SoC (cfg dut).
// SoC tự kiểm bằng CPU + firmware qua UART (khác ALU: ALU không có đường I/O nên vỏ tự sinh vector LFSR/MISR),
// nên vỏ chỉ nối chân:
//   CLK100MHZ (E3)  -> clk của SoC trực tiếp (SoC chạy 100 MHz, không MMCM)
//   ck_rst (C2)     nút RESET của board, mức thấp khi bấm -> rst = ~ck_rst (CRG của SoC đồng bộ 2 flop)
//   uart_txd_in     (A9, FTDI -> FPGA) -> serial_rx; serial_tx -> uart_rxd_out (D10, FPGA -> FTDI)
//   SPI flash cấu hình (chung với bitstream): SCK đi qua STARTUPE2.USRCCLKO ra chân CCLK (không có chân I/O thường),
//   CS L13, DQ0/MOSI K17, DQ1/MISO K18; DQ2 (WP#), DQ3 (HOLD#) giữ mức 1 (đọc 1x).
//   Ba cạnh USRCCLKO đầu sau cấu hình không ra chân (AMD AR 52626): boot ROM của kit đọc bỏ 2 lần trước khi chép ảnh.
//   led[0]: nhịp tim khoảng 0,75 Hz (clock chạy, đã cấu hình xong); led[1]: sáng khi đang giữ reset.
`default_nettype none
module fpga_top (
    input  wire       CLK100MHZ,
    input  wire       ck_rst,
    input  wire       uart_txd_in,
    output wire       uart_rxd_out,
    output wire       qspi_cs,
    output wire       qspi_dq0,
    input  wire       qspi_dq1,
    output wire       qspi_dq2,
    output wire       qspi_dq3,
    output wire [1:0] led
);
    wire sck;

    @DUT@ u_soc (
        .clk           (CLK100MHZ),
        .rst           (~ck_rst),
        .serial_rx     (uart_txd_in),
        .serial_tx     (uart_rxd_out),
        .spiflash_clk  (sck),
        .spiflash_cs_n (qspi_cs),
        .spiflash_mosi (qspi_dq0),
        .spiflash_miso (qspi_dq1)
    );

    (* DONT_TOUCH = "TRUE" *)
    STARTUPE2 #(.PROG_USR("FALSE"), .SIM_CCLK_FREQ(0.0)) u_startup (
        .CFGCLK(), .CFGMCLK(), .EOS(), .PREQ(),
        .CLK(1'b0), .GSR(1'b0), .GTS(1'b0), .KEYCLEARB(1'b1), .PACK(1'b0),
        .USRCCLKO(sck), .USRCCLKTS(1'b0),
        .USRDONEO(1'b1), .USRDONETS(1'b1)
    );

    assign qspi_dq2 = 1'b1;
    assign qspi_dq3 = 1'b1;

    reg [26:0] beat = 27'd0;
    always @(posedge CLK100MHZ) beat <= beat + 27'd1;
    assign led[0] = beat[26];
    assign led[1] = ~ck_rst;
endmodule
`default_nettype wire
