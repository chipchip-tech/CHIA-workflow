// cnn_check.c - phép kiểm CỐ ĐỊNH của lõi CNN trong SoC (harness của bước agent integrate, 19/12/2026).
// Agent không sửa file này (flow so sha256 với projects/<project>/soc/integrate/fw/). Firmware của project/agent:
//   - hiện thực cnn_ip_load() và cnn_ip_run() (driver của wrapper soc/<soc.ext>, khai báo trong cnn_vectors.h), dùng
//     phần cứng (coverage dòng của RTL IP được kiểm, tính tích chập bằng phần mềm không qua gate);
//   - gọi cnn_check() trong main() trước dòng soc.done.
// Nạp 2 kênh, chạy 3 lần (ảnh A kênh 0, ảnh A kênh 1, ảnh B kênh 0; ảnh 32x32 sinh bằng xorshift32), so checksum của
// 900 kết quả mỗi lần với model (projects/cnn-core/model/cnn_model.py --soc-h). In "cnn test: ok" (hoặc
// "cnn test: FAIL 0x<info>" và "cnn sum: <checksum nhận được>") rồi "cnn cycles: <số>" = chu kỳ của lần chạy đầu
// (cnn_ip_run, gồm driver; sim.metrics cnn_cycles, agent.perf).
#include <stdint.h>
#include <generated/csr.h>

#define CNN_VECTORS_DATA
#include "cnn_vectors.h"

void cnn_check(void);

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

static int8_t img_buf[CNN_W * CNN_H];
static uint8_t out_buf[CNN_OUT];

// xorshift32, pixel = byte thấp (có dấu). Trùng xorshift_img() của model.
static void make_img(uint32_t x)
{
    for (uint32_t i = 0; i < CNN_W * CNN_H; i++) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        img_buf[i] = (int8_t)(uint8_t)x;
    }
}

// h = rotl(h, 5) ^ b, rồi XOR số byte. Trùng checksum() của model.
static uint32_t out_sum(void)
{
    uint32_t h = 0x811c9dc5u;
    for (uint32_t i = 0; i < CNN_OUT; i++)
        h = ((h << 5) | (h >> 27)) ^ out_buf[i];
    return h ^ CNN_OUT;
}

static uint32_t cyc_now(void)
{
    timer0_update_value_write(1);
    return timer0_value_read();
}

// info: 0x1cc = nạp kênh cc lỗi, 0x2nn = lần chạy nn treo/lỗi, 0x3nn = lần chạy nn sai checksum.
static int run_all(uint32_t *info, uint32_t *sum, uint32_t *cycles)
{
    for (uint32_t ch = 0; ch < 2; ch++)
        if (!cnn_ip_load(ch, &cnn_chans[ch])) {
            *info = 0x100u + ch;
            return 0;
        }
    int img = -1;
    timer0_en_write(0);
    timer0_reload_write(0);
    timer0_load_write(0xffffffffu);
    timer0_en_write(1);
    for (uint32_t r = 0; r < CNN_N_RUNS; r++) {
        const struct cnn_run *run = &cnn_runs[r];
        if (run->img != img) {
            img = run->img;
            make_img(cnn_seeds[img]);
        }
        for (uint32_t k = 0; k < CNN_OUT; k++)
            out_buf[k] = 0xa5;
        uint32_t t0 = cyc_now();
        int ok = cnn_ip_run(run->ch, img_buf, out_buf);
        uint32_t t1 = cyc_now();
        if (r == 0)
            *cycles = t0 - t1;
        if (!ok) {
            *info = 0x200u + r;
            return 0;
        }
        *sum = out_sum();
        if (*sum != run->sum) {
            *info = 0x300u + r;
            return 0;
        }
    }
    timer0_en_write(0);
    return 1;
}

void cnn_check(void)
{
    uint32_t info = 0, sum = 0, cycles = 0xffffffffu;
    int ok = run_all(&info, &sum, &cycles);
    hputs("cnn test: ");
    if (ok) {
        hputs("ok\n");
    } else {
        hputs("FAIL 0x");
        hhex(info);
        hputs("\ncnn sum: ");
        hhex(sum);
        hput('\n');
    }
    hputs("cnn cycles: ");
    hdec(ok ? cycles : 0xffffffffu);
    hput('\n');
}
