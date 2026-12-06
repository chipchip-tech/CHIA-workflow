# litex-soc và bước gen LiteX: lịch sử và bẫy

Nạp tự động khi làm việc với file trong thư mục này. Chuyển nguyên văn từ `CLAUDE.md` gốc (mục nhánh `demo`) ngày 06/12/2026.

**Bước gen (01/12/2026, thử trong sandbox, chưa chạy trên cluster):** `soc.framework: litex` trong `project.yaml` thêm
bước gen (khối litex, `flow/tasks_gen.py` + `flow/kit/soc/litex_gen.py`) trước Sim; flow sinh testbench UART, PASS khi
BIOS tới `litex>`. Project mẫu `projects/litex-soc/` (cấu hình mặc định: VexRiscv, ROM 128 KiB, SRAM 8 KiB): sandbox
`KẾT QUẢ: OK`, boot 30,9 triệu chu kỳ, sim 47 s. Toggle coverage tắt cho SoC (chậm 19 lần). FPGA (ooc)/ASIC cho SoC
bật bằng `steps` (litex-soc khai báo đủ 4 bước). Chạy thật 01/12/2026: gen, Sim PASS, FPGA OOC 100 MHz WNS 1,163 ns nhưng GLS xsim
quá 600 s (BIOS 30,9 triệu chu kỳ, ước lượng 10 giờ); `gls_timeout_s` nâng lên 12 giờ, ASIC chưa chạy.
