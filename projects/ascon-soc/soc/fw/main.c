// main.c - firmware của ascon-soc: firmware mẫu của kit flow (flow/kit/soc/fw/main.c, chạy trong SRAM sau boot ROM thẻ
// SD) + driver ascon_ip_decrypt() cho lõi Ascon-AEAD128 gắn qua CSR (soc/ascon_ext.py). Phép kiểm của lõi nằm ở
// ascon_check.c (harness cố định, bản gốc ở soc/integrate/fw/): chạy vector ascon_vectors.h, đo chu kỳ.
//
// Mỗi phép kiểm in một dòng "<tên> test: ok" (hoặc "<tên> test: FAIL ..."). Project khai báo các dòng bắt buộc trong
// sim.pass_patterns; testbench UART của flow in RESULT: PASS khi thấy soc.done ("CHIA FW DONE").
// Agent (bước Sim) được thêm phép kiểm để tăng coverage của SoC, không được bỏ các dòng bắt buộc.
// Chỉ dùng CSR do LiteX sinh (generated/csr.h): UART thăm dò cờ txfull, không dùng ngắt.
#include <stdint.h>
#include <generated/csr.h>
#include <generated/soc.h>

#include "ascon_vectors.h"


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

// Ascon: driver CSR thăm dò (soc/ascon_ext.py). Byte i của một word nằm ở bit 8i (little endian, như testbench IP).
#define D_NONCE 1u
#define D_AD    2u
#define D_MSG   3u
#define D_TAG   4u
#define ST_KEY_BUSY   (1u << CSR_ASCON_STATUS_KEY_BUSY_OFFSET)
#define ST_BDI_BUSY   (1u << CSR_ASCON_STATUS_BDI_BUSY_OFFSET)
#define ST_BDO_FULL   (1u << CSR_ASCON_STATUS_BDO_FULL_OFFSET)
#define ST_AUTH_VALID (1u << CSR_ASCON_STATUS_AUTH_VALID_OFFSET)
#define ST_AUTH       (1u << CSR_ASCON_STATUS_AUTH_OFFSET)
#define ASCON_POLLS 10000u

static uint32_t ld_word(const uint8_t *p, uint32_t n)
{
    uint32_t w = 0;
    for (uint32_t i = 0; i < n; i++)
        w |= (uint32_t)p[i] << (8 * i);
    return w;
}

// Chờ các bit mask của status về want; quá hạn trả 0 (lõi treo, sai bắt tay).
static int ascon_wait(uint32_t mask, uint32_t want)
{
    for (uint32_t n = 0; n < ASCON_POLLS; n++)
        if ((ascon_status_read() & mask) == want)
            return 1;
    return 0;
}

// Gửi một đoạn (nonce, AD, ciphertext, tag) word theo word; eoi ở word cuối nếu last_input. D_MSG: nhận plaintext vào out.
static int ascon_send(uint32_t type, const uint8_t *d, uint32_t len, int last_input, uint8_t *out)
{
    for (uint32_t i = 0; i < len; i += 4) {
        uint32_t n = len - i < 4 ? len - i : 4;
        uint32_t last = i + 4 >= len;
        ascon_ctrl_write(((1u << n) - 1) << CSR_ASCON_CTRL_VALID_OFFSET | type << CSR_ASCON_CTRL_TYPE_OFFSET |
                         last << CSR_ASCON_CTRL_EOT_OFFSET | (last && last_input) << CSR_ASCON_CTRL_EOI_OFFSET);
        ascon_bdi_write(ld_word(d + i, n));
        if (!ascon_wait(ST_BDI_BUSY, 0))
            return 0;
        if (type == D_MSG) {
            if (!ascon_wait(ST_BDO_FULL, ST_BDO_FULL))
                return 0;
            uint32_t w = ascon_bdo_read();
            ascon_pop_write(1);
            for (uint32_t k = 0; k < n; k++)
                out[i + k] = (uint8_t)(w >> (8 * k));
        }
    }
    return 1;
}

// Một phép giải mã + kiểm tag (khai báo trong harness cố định ascon_check.c). Trả 1 nếu chạy xong (auth_valid), *auth là
// cờ của lõi.
void ascon_check(void);

int ascon_ip_decrypt(const struct ascon_vec *v, uint8_t *pt, int *auth)
{
    ascon_key_write(ld_word(v->key, 4));        // key word 0 chờ sẵn: start ở IDLE thấy key_valid thì nạp key mới
    ascon_start_write(1);
    for (uint32_t i = 0; i < 16; i += 4) {
        if (i)
            ascon_key_write(ld_word(v->key + i, 4));
        if (!ascon_wait(ST_KEY_BUSY, 0))
            return 0;
    }
    if (!ascon_send(D_NONCE, v->nonce, 16, v->ad_len == 0 && v->ct_len == 0, 0) ||
        !ascon_send(D_AD, v->ad, v->ad_len, v->ct_len == 0, 0) ||
        !ascon_send(D_MSG, v->ct, v->ct_len, 1, pt) ||
        !ascon_send(D_TAG, v->tag, 16, 0, 0) ||
        !ascon_wait(ST_AUTH_VALID, ST_AUTH_VALID))
        return 0;
    *auth = (ascon_status_read() & ST_AUTH) != 0;
    return 1;
}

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
    ascon_check();                          // phép kiểm cố định của lõi Ascon (ascon_check.c, in "ascon test: ...")
    puts_("CHIA FW DONE\n");
    for (;;)
        ;
    return 0;
}
