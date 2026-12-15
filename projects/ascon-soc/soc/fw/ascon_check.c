// ascon_check.c - phép kiểm CỐ ĐỊNH của lõi Ascon trong SoC (harness của bước agent integrate, 15/12/2026).
// Agent không sửa file này (flow so sha256 với projects/<project>/soc/integrate/fw/). Firmware của project/agent:
//   - hiện thực ascon_ip_decrypt() (driver của wrapper soc/<soc.ext>), dùng phần cứng (coverage dòng của RTL IP được
//     kiểm, giải mã bằng phần mềm không qua gate);
//   - gọi ascon_check() trong main() trước dòng soc.done.
// In "ascon test: ok" (hoặc "ascon test: FAIL 0x<info>") và "ascon cycles: <số>" (sim.metrics ascon_cycles,
// agent.perf). Vector: ascon_vectors.h (projects/ascon-core/sim/gen_vectors.py, KAT chính thức Ascon-AEAD128).
#include <stdint.h>
#include <generated/csr.h>

#define ASCON_VECTORS_DATA
#include "ascon_vectors.h"

// ascon_ip_decrypt() (khai báo trong ascon_vectors.h): giải mã ct + kiểm tag của một vector bằng IP, ghi plaintext vào
// pt (v->ct_len byte), *auth = cờ auth của IP. Trả 1 khi IP chạy xong, 0 khi treo hoặc lỗi bắt tay. Các phép liền nhau,
// không reset giữa chừng.
void ascon_check(void);

static void hput(char c)
{
    while (uart_txfull_read())
        ;
    uart_rxtx_write(c);
}

static void hputs(const char *s)
{
    while (*s)
        hput(*s++);
}

static void hhex(uint32_t v)
{
    for (int i = 28; i >= 0; i -= 4)
        hput("0123456789abcdef"[(v >> i) & 15]);
}

// Không dùng phép chia (CPU có thể không có DIV): trừ dần từng lũy thừa 10.
static void hdec(uint32_t v)
{
    static const uint32_t p10[] = {1000000000u, 100000000u, 10000000u, 1000000u, 100000u, 10000u, 1000u, 100u, 10u, 1u};
    int started = 0;
    for (int i = 0; i < 10; i++) {
        char d = '0';
        while (v >= p10[i]) {
            v -= p10[i];
            d++;
        }
        if (d != '0' || started || i == 9) {
            hput(d);
            started = 1;
        }
    }
}

static uint8_t pt_buf[64];

// info: 0x1nn = vector nn treo/lỗi, 0x2nn = sai plaintext, 0x3nn = sai auth.
static int run_vectors(uint32_t *info)
{
    for (uint32_t i = 0; i < ASCON_N_VECTORS; i++) {
        const struct ascon_vec *v = &ascon_vectors[i];
        int auth = -1;
        for (uint32_t k = 0; k < sizeof(pt_buf); k++)
            pt_buf[k] = 0xa5;
        if (!ascon_ip_decrypt(v, pt_buf, &auth)) {
            *info = 0x100u + i;
            return 0;
        }
        for (uint32_t k = 0; k < v->ct_len; k++)
            if (pt_buf[k] != v->pt[k]) {
                *info = 0x200u + i;
                return 0;
            }
        if (auth != v->auth) {
            *info = 0x300u + i;
            return 0;
        }
    }
    return 1;
}

// Chu kỳ của một phép giải mã chuẩn (ASCON_BENCH_VECTOR), gồm driver, đo bằng timer0 đếm lùi.
static uint32_t bench(void)
{
    const struct ascon_vec *v = &ascon_vectors[ASCON_BENCH_VECTOR];
    int auth;
    timer0_en_write(0);
    timer0_reload_write(0);
    timer0_load_write(0xffffffffu);
    timer0_en_write(1);
    timer0_update_value_write(1);
    uint32_t t0 = timer0_value_read();
    int ok = ascon_ip_decrypt(v, pt_buf, &auth);
    timer0_update_value_write(1);
    uint32_t t1 = timer0_value_read();
    timer0_en_write(0);
    return ok ? t0 - t1 : 0xffffffffu;
}

void ascon_check(void)
{
    uint32_t info = 0;
    int ok = run_vectors(&info);
    hputs("ascon test: ");
    if (ok) {
        hputs("ok\n");
    } else {
        hputs("FAIL 0x");
        hhex(info);
        hput('\n');
    }
    hputs("ascon cycles: ");
    hdec(ok ? bench() : 0xffffffffu);
    hput('\n');
}
