/* boot_sd.S - boot ROM của SoC LiteX khi soc.boot = sdcard (kit của flow, litex_gen.py build và nạp vào ROM).
 *
 * Thẻ SD đọc ở chế độ SPI qua SPIMaster 8 bit của LiteX (add_spi_sdcard: CSR control/status/mosi/miso/cs/clk_divider).
 * Ảnh firmware ghi thô trên thẻ từ sector SD_SECTOR (512 byte/sector), cùng định dạng ảnh SPI flash của boot.S:
 *   word 0  BOOT_MAGIC ("CHIA")
 *   word 1  số byte firmware (bội của 4)
 *   word 2..  fw.bin (link vào SRAM, _start ở đầu SRAM)
 * Trình tự (SD Physical Layer Simplified Spec, chế độ SPI):
 *   1. xung SPI 400 kHz (SD_DIV_INIT), CS cao, 80 xung (>= 74 theo chuẩn)
 *   2. CMD0 (CRC 0x95) tới khi R1 = 0x01 (idle), thử tối đa 16 lần
 *   3. CMD8 0x1AA (CRC 0x87): R1 = 0x01, R7 trả lại 0x1AA (thẻ SD v2; thẻ v1 rất cũ: BOOT FAIL)
 *   4. CMD55 + ACMD41 (HCS = 1) tới khi R1 = 0x00, tối đa SD_ACMD41_TRIES lần (khoảng 1 s ở 400 kHz)
 *   5. CMD58: bit CCS của OCR. CCS = 1 (SDHC/SDXC): địa chỉ CMD17 theo sector, CCS = 0 (SDSC): theo byte
 *   6. CMD16 512 (SDSC: độ dài khối; SDHC bỏ qua), rồi tăng xung lên SD_DIV_FAST
 *   7. CMD17 từng sector: chờ token 0xFE, đọc 512 byte + 2 byte CRC; 8 byte đầu ảnh là header, phần sau ghi vào SRAM
 *   8. CS cao, thêm 8 xung, nhảy tới đầu SRAM
 * Lỗi ở bước nào: in "BOOT FAIL <bước>" ra UART rồi đứng (bước 1-8 như trên; 9: sai magic; A: firmware lớn hơn SRAM).
 * Không dùng stack, không dùng thư viện. Thanh ghi: s0 base CSR SD, s1 mã bước (ASCII), s3 CCS, s4 sector, s5 byte cuối ảnh,
 * s6 chỉ số byte trong ảnh, s7 thanh ghi gom header, s2/s8 bộ đếm, s9-s11 tạm của sd_cmd.
 */
#include "boot_cfg.h"           /* litex_gen.py sinh: SD_*, SRAM_BASE, SRAM_SIZE, UART_RXTX, UART_TXFULL */

#define BOOT_MAGIC      0x43484941      /* "CHIA" */
#define CS_MANUAL       0x10000         /* cs.mode = 1: CS theo cs.sel, giữ qua nhiều byte */
#define XFER8           0x801           /* control: length = 8, start = 1 */
#define SD_ACMD41_TRIES 3000           /* mỗi lần khoảng 0,36 ms ở 400 kHz: tổng khoảng 1 s */
#define SD_TOKEN_TRIES  100000         /* chờ token đọc: chuẩn cho tới 100 ms */

    .section .text.start, "ax"
    .global _start
_start:
    li      s0, SD_CSR
    li      s1, 0x31
    li      t0, SD_DIV_INIT
    sw      t0, SD_CLK_DIVIDER_OFF(s0)
    li      t0, CS_MANUAL               /* sel = 0: CS cao */
    sw      t0, SD_CS_OFF(s0)
    li      s2, 10                      /* 10 byte = 80 xung */
1:  li      a0, 0xff
    jal     xfer
    addi    s2, s2, -1
    bnez    s2, 1b
    li      t0, CS_MANUAL | 1           /* CS thấp tới hết lần boot */
    sw      t0, SD_CS_OFF(s0)

    li      s1, 0x32                     /* CMD0 */
    li      s2, 16
2:  li      a0, 0x40
    li      a1, 0
    li      a2, 0x95
    jal     sd_cmd
    li      t0, 1
    beq     a0, t0, 3f
    addi    s2, s2, -1
    bnez    s2, 2b
    j       fail

3:  li      s1, 0x33                     /* CMD8 */
    li      a0, 0x48
    li      a1, 0x1aa
    li      a2, 0x87
    jal     sd_cmd
    li      t0, 1
    bne     a0, t0, fail
    jal     rd32                        /* R7: ... 0x000001AA */
    li      t0, 0xfff
    and     a0, a0, t0
    li      t0, 0x1aa
    bne     a0, t0, fail

    li      s1, 0x34                     /* ACMD41 */
    li      s2, SD_ACMD41_TRIES
4:  li      a0, 0x77                    /* CMD55 */
    li      a1, 0
    li      a2, 0x01
    jal     sd_cmd
    li      a0, 0x69                    /* ACMD41, HCS = 1 */
    li      a1, 0x40000000
    li      a2, 0x01
    jal     sd_cmd
    beqz    a0, 5f
    li      t0, 1
    bne     a0, t0, fail
    addi    s2, s2, -1
    bnez    s2, 4b
    j       fail

5:  li      s1, 0x35                     /* CMD58: OCR */
    li      a0, 0x7a
    li      a1, 0
    li      a2, 0x01
    jal     sd_cmd
    bnez    a0, fail
    jal     rd32
    srli    s3, a0, 30                  /* CCS */
    andi    s3, s3, 1

    li      s1, 0x36                     /* CMD16 512, rồi tăng xung */
    li      a0, 0x50
    li      a1, 512
    li      a2, 0x01
    jal     sd_cmd
    bnez    a0, fail
    li      t0, SD_DIV_FAST
    sw      t0, SD_CLK_DIVIDER_OFF(s0)

    li      s1, 0x37                     /* đọc ảnh */
    li      s4, SD_SECTOR
    li      s5, 8                       /* tới khi đọc xong header thì đổi thành 8 + số byte firmware */
    li      s6, 0
sector:
    li      a0, 0x51                    /* CMD17 */
    mv      a1, s4
    bnez    s3, 6f
    slli    a1, s4, 9                   /* SDSC: địa chỉ byte */
6:  li      a2, 0x01
    jal     sd_cmd
    bnez    a0, fail
    li      s2, SD_TOKEN_TRIES
7:  li      a0, 0xff
    jal     xfer
    li      t0, 0xfe
    beq     a0, t0, 8f
    addi    s2, s2, -1
    bnez    s2, 7b
    j       fail
8:  li      s8, 512
byte:
    li      a0, 0xff
    jal     xfer
    srli    s7, s7, 8                   /* header little-endian: byte mới vào bit 31..24 */
    slli    t0, a0, 24
    or      s7, s7, t0
    li      t0, 3
    bne     s6, t0, 9f
    li      s1, 0x39                     /* byte 3: đủ magic */
    li      t0, BOOT_MAGIC
    bne     s7, t0, fail
    li      s1, 0x37
    j       10f
9:  li      t0, 7
    bne     s6, t0, 11f
    li      s1, 0x41                     /* byte 7: đủ số byte */
    li      t0, SRAM_SIZE
    bgtu    s7, t0, fail
    li      s1, 0x37
    addi    s5, s7, 8
    j       10f
11: bltu    s6, t0, 10f                 /* t0 = 7: còn trong header */
    bgeu    s6, s5, 10f                 /* phần đệm sau ảnh */
    li      t0, SRAM_BASE - 8
    add     t0, t0, s6
    sb      a0, 0(t0)
10: addi    s6, s6, 1
    addi    s8, s8, -1
    bnez    s8, byte
    li      a0, 0xff                    /* 2 byte CRC của khối */
    jal     xfer
    li      a0, 0xff
    jal     xfer
    addi    s4, s4, 1
    bltu    s6, s5, sector

    li      s1, 0x38
    li      t0, CS_MANUAL               /* CS cao, thêm 8 xung để thẻ nhả MISO */
    sw      t0, SD_CS_OFF(s0)
    li      a0, 0xff
    jal     xfer
    li      t0, SRAM_BASE
    jr      t0

/* xfer: gửi a0[7:0], trả byte nhận trong a0. Dùng t0. */
xfer:
    sw      a0, SD_MOSI_OFF(s0)
    li      t0, XFER8
    sw      t0, SD_CONTROL_OFF(s0)
1:  lw      t0, SD_STATUS_OFF(s0)
    andi    t0, t0, 1
    beqz    t0, 1b
    lw      a0, SD_MISO_OFF(s0)
    andi    a0, a0, 0xff
    ret

/* sd_cmd: a0 = 0x40 | số lệnh, a1 = tham số, a2 = CRC7 | 1. Gửi 1 byte 0xff rồi 6 byte lệnh, đọc tối đa 10 byte tới
   khi bit 7 = 0 (R1). Trả R1 trong a0 (0xff nếu thẻ không trả lời). Dùng s9-s11, t0. */
sd_cmd:
    mv      s11, ra
    mv      s9, a0
    mv      s10, a1
    li      a0, 0xff
    jal     xfer
    mv      a0, s9
    jal     xfer
    srli    a0, s10, 24
    jal     xfer
    srli    a0, s10, 16
    jal     xfer
    srli    a0, s10, 8
    jal     xfer
    mv      a0, s10
    jal     xfer
    mv      a0, a2
    jal     xfer
    li      s9, 10
1:  li      a0, 0xff
    jal     xfer
    andi    t0, a0, 0x80
    beqz    t0, 2f
    addi    s9, s9, -1
    bnez    s9, 1b
2:  mv      ra, s11
    ret

/* rd32: đọc 4 byte, trả trong a0 (byte đầu ở bit 31..24). Dùng s9, s10, t0. */
rd32:
    mv      s10, ra
    li      s9, 4
    li      a1, 0
1:  li      a0, 0xff
    jal     xfer
    slli    a1, a1, 8
    or      a1, a1, a0
    addi    s9, s9, -1
    bnez    s9, 1b
    mv      a0, a1
    mv      ra, s10
    ret

fail:
    la      a0, msg
    jal     puts_
    mv      a0, s1
    jal     putc_
    li      a0, 0x0a
    jal     putc_
1:  j       1b

/* putc_: in a0 ra UART. puts_: in chuỗi a0 (kết thúc 0). Dùng a1-a3. */
putc_:
    li      a2, UART_TXFULL
1:  lw      a3, 0(a2)
    bnez    a3, 1b
    li      a2, UART_RXTX
    sw      a0, 0(a2)
    ret
puts_:
    mv      a1, a0
    mv      s10, ra
1:  lbu     a0, 0(a1)
    beqz    a0, 2f
    jal     putc_
    addi    a1, a1, 1
    j       1b
2:  mv      ra, s10
    ret

    .section .rodata
msg:
    .string "\nBOOT FAIL "
