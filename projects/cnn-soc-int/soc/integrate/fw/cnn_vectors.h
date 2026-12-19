/* cnn_vectors.h - SINH BỞI projects/cnn-core/model/cnn_model.py --soc-h, không sửa tay.
 * Phép kiểm cố định cnn_check.c của lõi CNN trong SoC: ảnh 32x32 sinh bằng xorshift32, 2 kênh, so checksum. */
#ifndef CNN_VECTORS_H
#define CNN_VECTORS_H
#include <stdint.h>

#define CNN_W 32
#define CNN_H 32
#define CNN_OUT ((CNN_W - 2) * (CNN_H - 2))

/* Một kênh ra: 9 trọng số INT8 (hàng trên trước, trái sang phải), scale 16 bit, shift 0..31.
 * out(y, x) = min((relu(sum w[i*3+j] * img(y+i, x+j)) * scale) >> shift, 127). */
struct cnn_chan {
    int8_t w[9];
    uint16_t scale;
    uint8_t shift;
};

/* Driver của SoC hiện thực (harness cnn_check.c gọi):
 *   cnn_ip_load: nạp trọng số của kênh ch (0 hoặc 1) vào IP; trả 1 khi xong.
 *   cnn_ip_run: chạy ảnh img (CNN_H x CNN_W pixel INT8 có dấu, quét hàng) qua IP với kênh ch đã nạp, ghi CNN_OUT
 *   kết quả (0..127, quét hàng) vào out; trả 1 khi đủ kết quả, 0 khi treo hoặc thiếu/thừa kết quả.
 * Hai kênh được nạp một lần ở đầu; các lần chạy liền nhau, không reset giữa chừng. */
int cnn_ip_load(uint32_t ch, const struct cnn_chan *c);
int cnn_ip_run(uint32_t ch, const int8_t *img, uint8_t *out);

/* Dữ liệu: chỉ file định nghĩa CNN_VECTORS_DATA (harness cnn_check.c) mới có. */
#ifdef CNN_VECTORS_DATA
static const struct cnn_chan cnn_chans[2] = {
    {{-83, -80, 20, 70, 22, -13, 53, -121, -45}, 35536, 23},
    {{77, -109, -82, 89, -52, -7, -122, -98, -53}, 32796, 23},
};
static const uint32_t cnn_seeds[2] = {0x1234abcdu, 0x0badf00du};
struct cnn_run {
    uint8_t img, ch;
    uint32_t sum;
};
#define CNN_N_RUNS 3
static const struct cnn_run cnn_runs[CNN_N_RUNS] = {
    {0, 0, 0xfe232170u},
    {0, 1, 0x480a4f42u},
    {1, 0, 0xa10b6348u},
};
#endif

#endif
