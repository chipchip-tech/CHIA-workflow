# Kịch bản trình bày: Flow thiết kế số có agent AI trên CHIA

Theo file `BaoCao_CHIA.pptx`, 20 slide. Mỗi slide khoảng 1 phút, cả bài khoảng 20 phút. Chữ nghiêng là ghi chú cho người nói, không đọc lên.

---

## Slide 1. Bìa

Em chào thầy. Em là Phan Thành Nhân. Hôm nay em trình bày đề tài flow thiết kế số có agent AI, chạy trên framework CHIA.

Bài có ba phần. Đầu tiên em nói về cluster CHIA và flow. Sau đó là hai demo, ALU và ASCON. Cuối cùng là một SoC dựng bằng LiteX.

## Slide 2. Mục tiêu và ba thiết kế

Mục tiêu là chạy trọn flow thiết kế số bằng tool mã nguồn mở, từ mô phỏng qua FPGA tới ASIC, trên CHIA. CHIA là framework của UC Berkeley. Nó chia việc cho các máy qua Ray, mỗi tool chạy trong một container Docker riêng.

Sau mỗi bước có một gate, tức điều kiện đạt hay không đạt. Chưa qua gate thì không đi tiếp. Agent AI, ở đây là Claude, đề xuất thay đổi. CHIA chạy lại các tool thật để đo, rồi theo luật mà nhận hoặc loại thay đổi đó.

Em dùng ba thiết kế:
- ALU 8 bit là demo chính, có hai bản: NoCG dùng clock enable, CG dùng clock gating. Bản này đi đủ Sim, FPGA, ASIC, agent và chạy trên board.
- ASCON là lõi mã hoá. Em dùng nó để thử xem một thiết kế lạ có đưa vào flow được không mà không phải sửa flow.
- SoC LiteX có CPU RISC-V, chạy cả trên FPGA lẫn ASIC.

Agent cố cải thiện ba thứ. Ở Sim là thêm phép kiểm cho các trường hợp testbench chưa có. Ở FPGA là timing và công suất. Ở ASIC là diện tích và công suất. Vòng nào cũng phải tốt hơn ít nhất một chỉ số mà không làm các chỉ số khác xấu đi nhiều.

*Nếu bị hỏi: agent không làm flow chạy nhanh hơn. Phần song song là của CHIA (xem slide 4).*

## Slide 3. Cấu trúc cluster CHIA

Cluster có một máy head và sáu khối. Head là máy thật của em. Nó chạy Ray head, chạy script điều khiển `flow/run.py` và trang theo dõi.

Mỗi khối là một container, gom một nhóm tool:
- sim: Verilator, dùng để lint và build;
- verilator: chạy file mô phỏng;
- vivado: chạy FPGA;
- asic: Yosys, OpenROAD, KLayout;
- litex: sinh SoC;
- claude: nơi agent sửa file.

Tool cài một lần trên host rồi mount vào khối cần dùng. Mọi khối đọc ghi chung một thư mục chạy, nên khối này sinh ra file gì thì khối sau đọc được ngay.

## Slide 4. Flow chạy

Sim chạy trước và là gate cho mọi thay đổi: testbench phải PASS và lint không lỗi. Với SoC thì có thêm bước gen trước Sim.

Qua Sim xong, flow tách hai nhánh FPGA và ASIC, mỗi nhánh có gate riêng. FPGA phải đạt timing, nghĩa là WNS và WHS không âm, và mô phỏng lại trên netlist sau route phải PASS. ASIC phải ra được GDS, layout sạch DRC, LVS khớp với netlist, STA đạt và GLS PASS.

Bước ASIC gồm sáu task của OpenROAD chạy lần lượt, từ synth tới finish. Sau finish thì bốn phép kiểm DRC, LVS, STA, GLS chạy song song. Phần song song này là chỗ CHIA giúp rút thời gian. Ví dụ với ASCON, bốn phép kiểm chạy song song mất 41,7 giây, chạy lần lượt mất 72,4 giây.

Phần cứng không đổi thì flow dùng lại kết quả cũ, không đo lại.

## Slide 5. Project khai báo gì

Muốn đưa một thiết kế vào flow, người dùng chỉ cần ba thứ: RTL, testbench tự kiểm và file `project.yaml`. File yaml khai báo tên module, clock, part FPGA và đoạn mô tả cho agent. Script, constraint và file cấu hình cho từng tool đều do flow tự sinh.

Testbench theo năm quy ước. Quan trọng nhất là tự in `RESULT: PASS` hoặc `FAIL`, và chỉ đọc qua cổng của DUT. Nhờ vậy cùng một testbench chạy được cả trên netlist sau tổng hợp.

Bên phải là các lệnh chính: tạo project, chạy baseline, chạy agent, nạp board.

## Slide 6. Input, output và gate của từng bước

Bảng này tóm tắt mỗi bước cần gì, sinh ra gì và phải đạt gì.

Có hai điểm em muốn nói thêm. Ở FPGA, em chạy lại chính testbench Sim trên netlist sau route. Lần chạy đó vừa là GLS, vừa ghi lại hoạt động chuyển mạch của tín hiệu vào file SAIF để Vivado tính công suất động. Ở ASIC thì công suất tính kiểu vector-less, tức không dựa vào mô phỏng. Vì vậy số công suất FPGA và ASIC không so trực tiếp với nhau được.

Ở lần baseline, timing FPGA chưa đạt thì flow chỉ cảnh báo. Sang vòng agent thì nó thành gate thật.

## Slide 7. Theo dõi lần chạy

Khi chạy, `run.py` mở một trang status tự làm mới. Trên đó thấy bước nào đang chạy, gate nào đã qua và timeline task theo từng khối. Ảnh này là baseline của ALU NoCG.

Mọi số đo được ghi ra file JSON. Lần chạy agent có thêm bảng so sánh từng vòng.

## Slide 8. Vòng agent

Một vòng agent có sáu bước. Flow chép bản tốt nhất hiện có, rồi Claude sửa các file được phép. Sửa ra ngoài phạm vi thì CHIA khôi phục lại. Sau đó flow đo lại bằng tool thật, kiểm gate, rồi so với bản tốt nhất để nhận hay loại.

Vòng được nhận sẽ thành bản tốt nhất cho vòng sau và bước sau.

Agent nhận đề bài trong `TASK.md`, kèm báo cáo của bản tốt nhất và lịch sử các vòng trước. Sau mỗi vòng, nó tự viết lại là đã sửa gì và vì sao.

## Slide 9. Agent được sửa gì và luật nhận

Agent không được đụng vào RTL, part, clock, PDK hay constraint. Nó chỉ sửa testbench, firmware và cấu hình tool. Nói cách khác, agent tối ưu cách kiểm tra và cách build, còn thiết kế giữ nguyên.

Luật nhận theo từng bước:
- Sim: coverage phải tăng và không chỉ số nào giảm.
- FPGA: WNS và công suất không được kém đi, ít nhất một chỉ số phải tốt hơn.
- ASIC: mỗi chỉ số kém tối đa 1 %, và ít nhất một chỉ số tốt hơn trên 1 %.

Riêng SoC, em cho phép đổi chác. Một chỉ số được kém tối đa 5 % nếu phần lợi lớn gấp ít nhất 5 lần tổng phần kém.

## Slide 10. Thiết kế và chạy baseline của ALU 8 bit

ALU có 8 phép, pipeline 2 tầng. Bản NoCG dùng mux để giữ giá trị cũ khi enable bằng 0. Bản CG dùng cell ICG để tắt hẳn clock.

Baseline cho thấy hai bản đi ngược nhau. Trên FPGA, CG kém hơn: WNS bằng 0, có 2 cảnh báo methodology critical, công suất cao hơn. Trên ASIC, CG lại tốt hơn: ít cell hơn, công suất 0,324 so với 0,368 mW. Chiều ngược nhau này là lý do em tách FPGA và ASIC thành hai nhánh.

Ở cả hai bản, DRC, LVS, GLS đều sạch.

## Slide 11. Agent thêm phép kiểm và sửa cảnh báo clock gating trên FPGA

Ở Sim, sau một vòng, agent phủ hết bin functional ở cả hai bản. Nó thêm khoảng 10 đến 15 phép kiểm ở những chỗ testbench bỏ sót, như reset giữa lúc đang chạy hay đổi enable khi clock đang ở mức cao.

Ở FPGA, vòng đáng chú ý là CG r1. Agent tự nhận ra WNS bằng 0 chỉ vì latch mượn thời gian, rồi đổi gated clock sang clock enable của flop. Kết quả: hết cảnh báo critical, WNS lên 0,524 ns, công suất giảm 21,3 %. Ba vòng còn lại bị loại vì không tốt hơn.

## Slide 12. Agent giảm die ALU bằng cách chỉnh config

Ở ASIC, agent chỉ sửa `config.mk`. Với NoCG, nó tăng utilization và density, die giảm 38,4 %. Với CG, vòng 1 được nhận vì công suất giảm 20,4 %. Vòng 2 bị loại vì công suất tăng 2,7 %.

Bốn ảnh layout cùng tỉ lệ, nên nhìn là thấy die nhỏ đi. Mọi vòng, kể cả vòng bị loại, đều qua đủ gate.

## Slide 13. Chạy ALU trên board Arty A7-100T

ALU chạy thật trên board Arty qua một wrapper riêng ở 100 MHz. Con số 188,7 MHz ở slide trước là bản build trong flow, khác với bản chạy trên board.

Board có hai chế độ. Chế độ tự kiểm sinh dữ liệu bằng LFSR, gom kết quả bằng MISR, rồi in qua UART. Chế độ bấm tay chọn phép bằng switch và so với mô hình tham chiếu. Em bấm tay 24 lần, cả 24 lần đều PASS.

## Slide 14. Thử lõi ASCON mà không sửa flow

ASCON là một lõi chưa từng chạy với CHIA. Em chỉ đưa vào RTL, testbench và khoảng 20 dòng yaml, không sửa gì trong flow. Testbench phải sửa 3 chỗ cho đúng quy ước.

Baseline đi hết cả ba bước. Cả lần chạy mất 13,3 phút, trong đó route khoảng 10 phút. Agent chạy một vòng: ở Sim, coverage tăng ở cả line, toggle và branch như biểu đồ. Vòng FPGA và vòng ASIC đều bị loại vì làm xấu WNS hoặc số cell.

## Slide 15. Kiến trúc SoC sử dụng LiteX và trình tự boot

SoC dùng CPU VexRiscv bản tối giản, RV32I, chạy 100 MHz. Bus Wishbone 32 bit nối CPU với boot ROM 1 KiB, SRAM 4 KiB, UART, timer và bộ SPI ra thẻ microSD.

Trình tự boot thế này. Khi reset, CPU chạy boot ROM. Boot ROM khởi động thẻ SD ở 400 kHz, sau đó tăng lên 12,5 MHz để đọc firmware, kiểm tra rồi chép vào SRAM và nhảy tới đó. Firmware chạy bốn phép kiểm và in `CHIA FW DONE`.

Firmware nằm trên thẻ chứ không nằm trong chip. Nên đổi firmware thì không phải đo lại phần cứng ASIC.

## Slide 16. Gen SoC và chạy baseline

SoC có thêm bước gen: LiteX sinh Verilog, còn trình biên dịch RISC-V dịch firmware và boot ROM. Testbench cũng do flow sinh, có mô hình thẻ SD.

Ở ASIC, SRAM được thay bằng 2 macro SRAM có sẵn của sky130. DRC và LVS coi macro như hộp đen. Hai macro chiếm phần lớn diện tích cell, nên layout bên phải là hai khối hồng lớn.

Baseline OK sau 55,3 phút. Bước dài nhất là LVS, khoảng 30 phút.

## Slide 17. Chạy SoC trên board, boot từ thẻ SD

Em build bitstream, nạp qua JTAG, ghi firmware vào thẻ SD rồi bấm reset. UART in đủ bốn phép kiểm và `CHIA FW DONE`. Như vậy boot từ thẻ, chạy firmware trong SRAM và UART hai chiều đều đã kiểm trên phần cứng thật.

## Slide 18. Agent tìm ra lỗi ngắt và cải thiện WNS bước FPGA

Ở Sim, vòng 1 hỏng: ngắt phần mềm MSIP không tới vì trong RTL nó bị nối cứng về 0, và firmware chạy quá giới hạn chu kỳ. Ở vòng 2, agent tự sửa cả hai. Coverage line tăng 3,4 %, branch tăng 13,5 %.

Ở FPGA, vòng 1 được nhận vì cả WNS lẫn công suất đều tốt hơn. Vòng 2 bị loại: giảm được 1,7 % tài nguyên nhưng WNS mất 0,8 % chu kỳ, lợi chưa đủ gấp 5 lần hại.

## Slide 19. Thay đổi của SoC sau khi qua bước agent

Ở ASIC, agent tăng utilization qua hai vòng. Tổng cộng die giảm 38,4 %, từ khoảng 1,76 xuống 1,08 mm², đổi lại công suất tăng 3 %. Đây là trường hợp luật đổi chác cho nhận.

Hai ảnh layout cùng tỉ lệ: bản asic-r2 nhỏ hơn hẳn, hai macro vẫn giữ nguyên.

## Slide 20. Giới hạn và việc tiếp theo

Về giới hạn, flow này chưa đủ để tape-out. STA mới có hai corner, GLS chưa có SDF, chưa có LEC hay kiểm tra CDC. Công suất ASIC vẫn tính vector-less. Với SoC, em chưa kiểm DRC và LVS bên trong macro. Agent cũng không tất định, mà mỗi cấu hình em mới chạy một lần.

Việc tiếp theo là cho agent tối ưu RTL của SoC trong giới hạn cho phép, vẫn giữ cổng, bản đồ bộ nhớ và mọi gate. Sau đó là thêm CRC cho ảnh firmware, tính công suất từ GLS, SDF, LEC, và chạy cluster trên nhiều máy.

Phần trình bày của em đến đây là hết. Em cảm ơn thầy và mong nhận góp ý.

---

## Câu hỏi có thể gặp

- **Agent có làm flow nhanh hơn không?** Không. Agent tự làm vòng "sửa, chạy lại, so số" mà trước đây người phải làm tay. Chạy song song là của CHIA: lần agent SoC ngày 10/12 có 36 task, tối đa 5 task chạy cùng lúc, tổng 124,2 phút.
- **Chạy nhiều thiết kế cùng lúc được không?** Kiến trúc cho phép, vì Ray giao task theo tài nguyên, nhưng em chưa chạy thử nên chưa có số.
- **SoC từ 271 phút xuống 55,3 phút là nhờ agent à?** Không. Phần lớn là nhờ em đổi thiết kế, đưa firmware ra thẻ SD và chỉnh density.
- **Agent có sửa RTL không?** Hiện tại thì không. RTL bị khoá, đó là việc tiếp theo.
