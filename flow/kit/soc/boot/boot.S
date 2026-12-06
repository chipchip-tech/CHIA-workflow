/* boot.S - boot ROM của SoC LiteX khi soc.boot = spiflash (kit của flow, litex_gen.py build và nạp vào ROM).
 *
 * Ảnh firmware trong SPI flash (litex_gen.py ghi, ở offset soc.flash_offset của flash, đọc qua cửa sổ memory-mapped
 * của LiteSPI; FLASH_IMG = SPIFLASH_BASE + offset. Trên board Arty bitstream chiếm đầu flash nên offset là 4 MiB):
 *   word 0  BOOT_MAGIC
 *   word 1  số byte firmware (bội của 4)
 *   word 2..  fw.bin (link vào SRAM, _start ở đầu SRAM)
 * Đầu tiên đọc bỏ một word: trên FPGA 7-series, SCK đi qua STARTUPE2 (chân CCLK) và 3 cạnh xung đầu tiên sau cấu hình
 * không ra tới chân (Xilinx AR 52626), nên giao dịch SPI đầu tiên có thể hỏng. Lần đọc bỏ tạo đủ cạnh xung; ở Sim, ASIC
 * và FPGA không có STARTUPE2 nó chỉ tốn một giao dịch.
 * Chép từng word sang SRAM rồi nhảy tới đầu SRAM. Sai magic hoặc firmware lớn hơn SRAM: in "BOOT FAIL" ra UART rồi
 * đứng (testbench báo timeout). Không dùng stack, không dùng thư viện.
 */
#include "boot_cfg.h"                   /* litex_gen.py sinh: FLASH_IMG, SRAM_BASE, SRAM_SIZE, UART_RXTX, UART_TXFULL */

#define BOOT_MAGIC 0x43484941           /* "CHIA" */

    .section .text.start, "ax"
    .global _start
_start:
    li      t0, FLASH_IMG
    lw      t1, 0(t0)                   /* đọc bỏ (STARTUPE2) */
    lw      t1, 0(t0)
    li      t2, BOOT_MAGIC
    bne     t1, t2, fail
    lw      t3, 4(t0)                   /* số byte */
    li      t2, SRAM_SIZE
    bgtu    t3, t2, fail
    addi    t0, t0, 8
    li      t4, SRAM_BASE
    add     t5, t4, t3
copy:
    bgeu    t4, t5, done
    lw      t6, 0(t0)
    sw      t6, 0(t4)
    addi    t0, t0, 4
    addi    t4, t4, 4
    j       copy
done:
    li      t0, SRAM_BASE
    jr      t0

fail:
    la      a0, msg
1:  lbu     a1, 0(a0)
    beqz    a1, 3f
    li      a2, UART_TXFULL
2:  lw      a3, 0(a2)
    bnez    a3, 2b
    li      a2, UART_RXTX
    sw      a1, 0(a2)
    addi    a0, a0, 1
    j       1b
3:  j       3b

    .section .rodata
msg:
    .string "\nBOOT FAIL\n"
