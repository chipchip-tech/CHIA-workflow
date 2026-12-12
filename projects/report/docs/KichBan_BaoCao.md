# Kịch bản trình bày: Flow thiết kế số có agent AI trên CHIA

Theo file `BaoCao_CHIA.pptx`, 20 slide, khoảng 8 phút (từ 5 đến 10 phút tuỳ chỗ dừng). Thời gian ghi trong ngoặc là thời lượng gợi ý. Slide nào ghi "lướt qua" thì chỉ nói một câu rồi chuyển. Chữ nghiêng là ghi chú cho người nói, không đọc lên.

---

**Slide 1. Bìa (10 giây)**
Em chào thầy, em là Phan Thành Nhân. Đề tài của em là flow thiết kế số có agent AI chạy trên framework CHIA.

**Slide 2. Mục tiêu và ba thiết kế (50 giây)**
CHIA là framework của UC Berkeley, chia việc cho các máy qua Ray, mỗi tool chạy trong một container Docker riêng. Em dùng nó để chạy trọn flow mã nguồn mở từ Sim qua FPGA tới ASIC. Sau mỗi bước có một gate, tức điều kiện đạt hay không đạt. Agent AI là Claude: nó đề xuất thay đổi, CHIA đo lại bằng tool thật rồi nhận hoặc loại.
Em thử trên ba thiết kế: ALU 8 bit là demo chính, ASCON để kiểm tra flow dùng lại được cho thiết kế mới, và một SoC RISC-V dựng bằng LiteX.

**Slide 3. Cấu trúc cluster CHIA (30 giây)**
Cluster gồm máy head và sáu khối container, mỗi khối gom một nhóm tool: Verilator, Vivado, OpenROAD, LiteX và Claude. Mọi khối đọc ghi chung một thư mục, nên file bước trước sinh ra thì bước sau dùng được ngay.

**Slide 4. Flow chạy (40 giây)**
Sim chạy trước: testbench PASS thì mới đi tiếp. Sau đó tách hai nhánh. FPGA phải đạt timing và mô phỏng lại trên netlist PASS. ASIC phải ra GDS, sạch DRC, LVS khớp, STA và GLS đạt. Bốn phép kiểm cuối của ASIC chạy song song, đây là chỗ CHIA rút thời gian: với ASCON, chạy song song mất 41,7 giây, chạy lần lượt mất 72,4 giây.

**Slide 5–7. Project, input/output, trang status (lướt qua, 20 giây)**
Muốn đưa một thiết kế vào, người dùng chỉ cần RTL, testbench tự kiểm và một file `project.yaml`, phần còn lại flow tự sinh. Mỗi lần chạy có trang status để theo dõi, mọi số đo ghi ra file.

**Slide 8–9. Vòng agent và luật nhận (50 giây)**
Mỗi vòng, agent sửa file được phép, CHIA đo lại, kiểm gate, rồi so với bản tốt nhất. Vòng được nhận thành điểm xuất phát cho vòng sau.
Agent không được đụng RTL, clock hay constraint, chỉ được sửa testbench, firmware và cấu hình tool. Nghĩa là nó tối ưu cách kiểm tra và cách build, còn thiết kế giữ nguyên. Vòng nào cũng phải tốt hơn ít nhất một chỉ số mà không làm chỉ số khác xấu đi quá mức cho phép.

**Slide 10. ALU baseline (30 giây)**
ALU có hai bản: NoCG dùng clock enable, CG dùng clock gating. Kết quả đi ngược nhau: trên FPGA, CG kém hơn, WNS bằng 0 và có cảnh báo critical; trên ASIC, CG lại ít cell và tốn ít công suất hơn. Vì vậy em tách FPGA và ASIC thành hai nhánh riêng.

**Slide 11–12. Agent trên ALU (50 giây)**
Ở Sim, agent thêm khoảng 10 đến 15 phép kiểm và phủ hết bin functional ở cả hai bản. Ở FPGA, agent tự nhận ra WNS bằng 0 chỉ vì latch mượn thời gian, rồi đổi sang clock enable: hết cảnh báo, công suất giảm 21,3 %. Ở ASIC, agent chỉ sửa `config.mk` mà die của NoCG giảm 38,4 %. Mọi vòng đều qua đủ gate.

**Slide 13. ALU trên board (20 giây)**
ALU chạy thật trên board Arty A7, cả chế độ tự kiểm lẫn bấm tay, đều PASS.

**Slide 14. ASCON (30 giây)**
ASCON là lõi chưa từng chạy với CHIA. Em chỉ đưa vào RTL, testbench và khoảng 20 dòng yaml, không sửa flow. Nó đi hết ba bước trong 13,3 phút. Agent tăng được coverage, còn hai vòng FPGA và ASIC bị loại vì làm xấu chỉ số.

**Slide 15–17. SoC LiteX (60 giây)**
SoC gồm CPU VexRiscv, boot ROM, SRAM, UART và SPI ra thẻ SD. Khi reset, boot ROM đọc firmware từ thẻ, chép vào SRAM rồi chạy. Vì firmware nằm ngoài chip nên đổi firmware không phải đo lại phần cứng ASIC.
Ở ASIC, SRAM là hai macro có sẵn của sky130, chiếm phần lớn diện tích. Baseline đi đủ gate trong 55,3 phút. Trên board thật, SoC boot từ thẻ SD và in đủ bốn phép kiểm.

**Slide 18–19. Agent trên SoC (40 giây)**
Ở Sim, agent phát hiện ngắt phần mềm không tới vì RTL nối cứng về 0, và tự sửa firmware để vượt qua: branch coverage tăng 13,5 %. Ở FPGA, vòng 1 tốt hơn cả WNS lẫn công suất. Ở ASIC, die giảm 38,4 %, đổi lại công suất tăng 3 %. Mức tăng này nằm trong luật đổi chác cho phép.

**Slide 20. Giới hạn và việc tiếp theo (30 giây)**
Flow này chưa đủ để tape-out: STA mới có hai corner, chưa có SDF, LEC, kiểm tra CDC, và agent mới chạy mỗi cấu hình một lần. Việc tiếp theo là cho agent tối ưu RTL của SoC trong giới hạn cho phép, và chạy cluster trên nhiều máy.
Em xin hết, cảm ơn thầy.

---

*Cần rút xuống 5 phút: bỏ slide 5–7 và 13, ở slide 11–12 và 18–19 mỗi phần chỉ nói một ví dụ. Có dư thời gian thì nói thêm luật nhận ở slide 9.*

## Câu hỏi có thể gặp

- **Agent có làm flow nhanh hơn không?** Không. Agent tự làm vòng "sửa, chạy lại, so số" thay người. Chạy song song là của CHIA: lần agent SoC ngày 10/12 có 36 task, tối đa 5 task chạy cùng lúc, tổng 124,2 phút.
- **Chạy nhiều thiết kế cùng lúc được không?** Kiến trúc cho phép, vì Ray giao task theo tài nguyên, nhưng em chưa chạy thử nên chưa có số.
- **SoC từ 271 phút xuống 55,3 phút là nhờ agent à?** Không. Phần lớn là nhờ đổi thiết kế, đưa firmware ra thẻ SD và chỉnh density.
- **188,7 MHz với 100 MHz khác nhau sao?** 188,7 MHz là bản build trong flow, còn board chạy một wrapper riêng ở 100 MHz.
- **Công suất FPGA và ASIC so được không?** Không. FPGA tính từ SAIF lấy từ mô phỏng, ASIC tính vector-less.
