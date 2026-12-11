# Rút gọn chữ trên docs/BaoCao_CHIA.pptx (bản người dùng sửa tay): thay đoạn văn của vài text box, giữ định dạng đoạn đầu.
# Chạy: python3 src/vi_trim.py <vào.pptx> <ra.pptx>
import copy, sys
from pptx import Presentation
from pptx.oxml.ns import qn

T = {
 "Sim luôn chạy trước": ["Sim chạy trước, là gate cho mọi thay đổi.",
   "FPGA và ASIC tách nhánh từ Sim; tối ưu cho nhánh này thường không có lợi cho nhánh kia (ALU CG).",
   "Kết quả gắn với hash nguồn phần cứng: đã đo thì không đo lại."],
 "FPGA: chạy chính testbench": ["FPGA: testbench Sim chạy trên netlist sau route (GLS), ghi SAIF để tính công suất.",
   "ASIC: synth -> finish lần lượt, rồi DRC ‖ LVS ‖ STA ‖ GLS song song; GLS chạy 5 kiểu giá trị đầu.",
   "Baseline: timing FPGA chưa đạt chỉ là cảnh báo; ở vòng agent là gate."],
 "flow/run.py gửi job": ["Trang tự làm mới: bước đang chạy, gate, timeline theo khối, bảng số.",
   "Số ghi vào results/baseline.json, agent.json; vòng agent thêm compare.md."],
 "Khoá: RTL": ["Khoá RTL, part, clock, nguồn, PDK, SDC; sửa ngoài phạm vi bị hoàn lại.",
   "SoC nhận đổi chác: mỗi chỉ số kém ≤ 5 % và lợi ≥ 5 × tổng phần kém. ALU, ASCON chấm Pareto chặt.",
   "FPGA loại vòng trùng checksum route. Phần cứng khác baseline thì đo lại ở vòng r0."],
 "8 phép, pipeline 2 tầng, cờ": ["8 phép, pipeline 2 tầng, cờ zero, carry, valid.",
   "NoCG: en = 0 thì mux giữ giá trị cũ.", "CG: ICG (ASIC: sky130_fd_sc_hd__dlclkp), clock dừng hẳn.",
   "Testbench: seed 1, 20 000 chu kỳ, en 30 %."],
 "Chỉ sửa config.mk. NoCG": ["Agent chỉ sửa config.mk. NoCG r2: utilization 65, density 0,80, die −38,4 %.",
   "CG r1 nhận (công suất −20,4 %); r2 loại (công suất +2,7 %).", "Mọi vòng đều qua đủ gate sign-off."],
 "Wrapper board riêng": ["Vỏ board riêng ở 100 MHz, nạp bitstream qua JTAG.",
   "SW3 = 0: tự kiểm LFSR + MISR, in chữ ký qua UART.",
   "SW3 = 1: chọn phép bằng switch, so với mô hình tham chiếu."],
 "Lõi chưa từng chạy": ["Lõi mới với CHIA: chỉ RTL, testbench, project.yaml khoảng 20 dòng; không sửa flow/.",
   "Testbench sửa 3 chỗ theo quy ước: tách .svh, chờ auth_valid, reset 100 ns."],
 "Agent 1 vòng: sim-r1": ["Agent 1 vòng: sim-r1 nhận; fpga-r1 loại (WNS 1,29 -> 0,71 ns); asic-r1 loại (cell +4,8 %)."],
 "gen (khối litex)": ["gen: LiteX sinh Verilog, GCC RISC-V dịch firmware và boot ROM.",
   "Testbench do flow sinh: UART, mô hình thẻ SD, reset giữa chừng.",
   "ASIC: SRAM là 2 macro sky130_sram; DRC, LVS coi macro là blackbox.",
   "SAIF FPGA chạy tải cố định nên công suất chỉ đổi theo phần cứng."],
 "Đã kiểm trên phần cứng": ["Đã kiểm trên board: khởi động thẻ SD, SPI 12,5 MHz, firmware chạy trong SRAM, UART hai chiều."],
 "sim-r1 hỏng": ["sim-r1 hỏng: ngắt MSIP không tới (RTL nối cứng 0) và quá giới hạn chu kỳ. sim-r2 sửa cả hai: line +3,4 %, branch +13,5 %."],
 "fpga-r1 tốt hơn": ["fpga-r2 loại: LUT+FF −1,7 % nhưng WNS mất 0,8 % chu kỳ, lợi chưa đủ 5 lần hại."],
 "asic-r1: utilization": ["asic-r1: utilization 40 -> 55; die −27,2 %, công suất +4,3 % (nhận theo đổi chác).",
   "asic-r2: utilization 65, đổi buffer CTS; tổng die −38,4 %, công suất +3,0 %."],
 "Chưa sign-off tape-out": ["Chưa đủ sign-off tape-out: STA 2 corner, GLS không SDF, chưa LEC, CDC.",
   "Công suất ASIC tính vector-less.", "SoC: không kiểm DRC/LVS bên trong macro; chưa pad ring, PLL, DFT.",
   "Agent không tất định; mỗi cấu hình chạy một lần."],
 "Tối ưu RTL của SoC": ["Tối ưu RTL SoC, giữ cổng, bản đồ bộ nhớ, boot thẻ SD và mọi gate.",
   "Sau đó: CRC ảnh firmware, công suất từ GLS, SDF, LEC.", "Cluster nhiều máy: có kế hoạch, chưa chạy."],
}

prs = Presentation(sys.argv[1]); used = set()
for s in prs.slides:
    for sh in s.shapes:
        if not sh.has_text_frame:
            continue
        txt = sh.text_frame.text
        for k, new in T.items():
            if txt.startswith(k):
                body = sh.text_frame._txBody
                ps = body.findall(qn("a:p")); tpl = ps[0]
                for p in ps:
                    body.remove(p)
                for t in new:
                    p = copy.deepcopy(tpl)
                    rs = p.findall(qn("a:r"))
                    for r in rs[1:]:
                        p.remove(r)
                    rs[0].find(qn("a:t")).text = t
                    body.append(p)
                used.add(k)
miss = set(T) - used
assert not miss, miss
prs.save(sys.argv[2])
