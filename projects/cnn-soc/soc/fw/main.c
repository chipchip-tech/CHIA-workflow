// main.c - firmware của cnn-soc: firmware mẫu của kit flow (flow/kit/soc/fw/main.c, chạy trong SRAM sau boot ROM thẻ
// SD) + driver cnn_ip_load()/cnn_ip_run() cho lõi tích chập gắn qua CSR (soc/cnn_ext.py). Phép kiểm của lõi nằm ở
// cnn_check.c (harness cố định, bản gốc ở soc/integrate/fw/): ảnh 32x32, 2 kênh, so checksum, đo chu kỳ.
//
// Mỗi phép kiểm in một dòng "<tên> test: ok" (hoặc "<tên> test: FAIL ..."). Project khai báo các dòng bắt buộc trong
// sim.pass_patterns; testbench UART của flow in RESULT: PASS khi thấy soc.done ("CHIA FW DONE").
// Agent (bước Sim) được thêm phép kiểm để tăng coverage của SoC, không được bỏ các dòng bắt buộc.
// Chỉ dùng CSR do LiteX sinh (generated/csr.h): UART thăm dò cờ txfull, không dùng ngắt.
#include <stdint.h>
#include <generated/csr.h>
#include <generated/soc.h>

#include "cnn_vectors.h"


static void putch(char c)
{
    while (uart_txfull_read())
        ;
    uart_rxtx_write(c);
}

static void puts_(const char *s)
{
    while (*s)
        putch(*s++);
}

static void puthex(uint32_t v)
{
    for (int i = 28; i >= 0; i -= 4)
        putch("0123456789abcdef"[(v >> i) & 15]);
}

static int report(const char *name, int ok, uint32_t info)
{
    puts_(name);
    if (ok) {
        puts_(" test: ok\n");
    } else {
        puts_(" test: FAIL 0x");
        puthex(info);
        putch('\n');
    }
    return ok;
}

// CPU: xorshift32 1000 bước (dịch, XOR, nhánh; không cần MUL/DIV). Giá trị đúng tính sẵn bằng Python.
static int cpu_test(uint32_t *out)
{
    uint32_t x = 0x12345678u;
    for (int i = 0; i < 1000; i++) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
    }
    *out = x;
    return x == 0xe1d909c5u;
}

// SRAM: ghi rồi đọc lại một mảng (word, rồi byte) trong .bss.
static volatile uint32_t buf[64];

static int sram_test(uint32_t *bad)
{
    for (uint32_t i = 0; i < 64; i++)
        buf[i] = 0xa5a50000u ^ (i << 8) ^ i;
    for (uint32_t i = 0; i < 64; i++)
        if (buf[i] != (0xa5a50000u ^ (i << 8) ^ i)) {
            *bad = i;
            return 0;
        }
    volatile uint8_t *b = (volatile uint8_t *)buf;
    for (uint32_t i = 0; i < 64; i++)
        b[i] = (uint8_t)(i * 3u + 1u);
    for (uint32_t i = 0; i < 64; i++)
        if (b[i] != (uint8_t)(i * 3u + 1u)) {
            *bad = 0x100u + i;
            return 0;
        }
    return 1;
}

// Timer: đếm lùi từ 200 (one-shot); giá trị phải giảm, rồi cờ sự kiện zero phải bật.
static int timer_test(uint32_t *info)
{
    timer0_en_write(0);
    timer0_reload_write(0);
    timer0_load_write(200);
    timer0_ev_pending_write(timer0_ev_pending_read());
    timer0_en_write(1);
    timer0_update_value_write(1);
    uint32_t v1 = timer0_value_read();
    for (volatile int i = 0; i < 10; i++)
        ;
    timer0_update_value_write(1);
    uint32_t v2 = timer0_value_read();
    int n = 0;
    while (!(timer0_ev_pending_read() & 1) && n < 10000)
        n++;
    timer0_en_write(0);
    *info = (v1 << 16) | (v2 & 0xffffu);
    return v2 < v1 && n < 10000;
}

// UART RX: in "RX?" (testbench của flow thấy chuỗi này thì gửi "CHIA" vào serial_rx), rồi đọc lại 4 byte qua FIFO RX
// (thăm dò rxempty, lấy ký tự bằng ghi ev_pending bit RX như uart_read của libbase). Quá hạn hoặc sai byte: FAIL.
#define RX_POLLS 4000000u

static int uart_rx_test(uint32_t *info)
{
    static const char want[4] = {'C', 'H', 'I', 'A'};
    puts_("RX?");
    for (uint32_t k = 0; k < 4; k++) {
        // Chờ mỗi byte tối đa RX_POLLS vòng (khoảng 0,5 s ở 100 MHz): testbench trả lời ngay, trên board host trả lời
        // qua USB-UART mất vài ms (scripts/board_uart.py). Trước 06/12/2026 là 5000 vòng (khoảng 1 ms), quá ngắn cho board.
        uint32_t n = 0;
        while (uart_rxempty_read() && n < RX_POLLS)
            n++;
        if (n >= RX_POLLS) {
            *info = 0x100u + k;
            return 0;
        }
        uint32_t c = uart_rxtx_read() & 0xffu;
        uart_ev_pending_write(2);           // UART_EV_RX
        if (c != (uint8_t)want[k]) {
            *info = (k << 8) | c;
            return 0;
        }
    }
    putch('\n');
    return 1;
}

// CNN: driver CSR thăm dò (soc/cnn_ext.py). Mỗi pixel một lần ghi; pixel làm đủ cửa sổ (hàng >= 2, cột >= 2) thì chờ
// kết quả rồi pop. Không dùng phép nhân (CPU minimal không có MUL): địa chỉ kênh tính bằng dịch.
#define CNN_OUT_VALID (1u << CSR_CNN_OUT_VALID_OFFSET)
#define CNN_OUT_OVF   (1u << CSR_CNN_OUT_OVF_OFFSET)
#define CNN_POLLS 1000u

static void cnn_w(uint32_t ch, uint32_t k, uint32_t data)
{
    cnn_w_write(((ch << 4) | k) << CSR_CNN_W_ADDR_OFFSET | (data & 0xffffu) << CSR_CNN_W_DATA_OFFSET);
}

int cnn_ip_load(uint32_t ch, const struct cnn_chan *c)
{
    for (uint32_t k = 0; k < 9; k++)
        cnn_w(ch, k, (uint8_t)c->w[k]);
    cnn_w(ch, 9, c->scale);
    cnn_w(ch, 10, c->shift);
    return 1;
}

int cnn_ip_run(uint32_t ch, const int8_t *img, uint8_t *out)
{
    uint32_t n = 0;
    cnn_pop_write(1);
    cnn_start_write(ch << CSR_CNN_START_CH_OFFSET);
    for (uint32_t y = 0; y < CNN_H; y++)
        for (uint32_t x = 0; x < CNN_W; x++) {
            cnn_pix_write((uint8_t)*img++);
            if (y < 2 || x < 2)
                continue;
            uint32_t s, k = 0;
            while (!((s = cnn_out_read()) & CNN_OUT_VALID))
                if (++k >= CNN_POLLS)
                    return 0;
            if (s & CNN_OUT_OVF)
                return 0;
            out[n++] = (uint8_t)s;
            cnn_pop_write(1);
        }
    return n == CNN_OUT;
}

void cnn_check(void);

// crt0 của LiteX gọi litex_startup_init() trước main và isr() khi có trap. Firmware tự định nghĩa cả hai (không lấy bản
// của libbase: litex_startup_init gọi irq_init, kéo theo isr.o, printf và driver UART dùng ngắt, khoảng 2,5 KiB, quá lớn
// khi firmware chạy trong SRAM). Không có constructor C nên không cần init_array. Firmware không bật ngắt: trap nào tới
// isr cũng là lỗi, in mcause rồi đứng (testbench báo FAIL theo "test: FAIL" hoặc timeout).
void litex_startup_init(void);
void litex_startup_init(void)
{
}

void isr(void);
void isr(void)
{
    uint32_t cause;
    __asm__ volatile("csrr %0, mcause" : "=r"(cause));
    puts_("trap test: FAIL 0x");
    puthex(cause);
    putch('\n');
    for (;;)
        ;
}

int main(void)
{
    uint32_t info = 0;
    puts_("\nCHIA firmware\n");
    report("cpu", cpu_test(&info), info);
    report("sram", sram_test(&info), info);
    report("timer", timer_test(&info), info);
    report("uart_rx", uart_rx_test(&info), info);
    cnn_check();                            // phép kiểm cố định của lõi CNN (cnn_check.c, in "cnn test: ...")
    puts_("CHIA FW DONE\n");
    for (;;)
        ;
    return 0;
}
