# Kịch bản trình bày: Flow thiết kế số có agent AI trên CHIA

Theo file `BaoCao_CHIA_DESLab.pptx`, 13 slide, khoảng 8 phút (từ 5 đến 10 phút tuỳ chỗ dừng). Thời gian trong ngoặc là thời lượng gợi ý. Chữ nghiêng là ghi chú cho người nói, không đọc lên. Phần cuối có bảng thuật ngữ và các lệnh trong slide.

---

**Slide 1. Bìa (10 giây)**
Em chào thầy, em là Phan Thành Nhân. Đề tài của em là flow thiết kế số có agent AI chạy trên framework CHIA.

**Slide 2. Tổng quan: mục tiêu và các thiết kế thử nghiệm (50 giây)**
CHIA là framework của UC Berkeley, chia việc cho các máy qua Ray, mỗi tool chạy trong một container Docker riêng. Em dùng nó để chạy trọn flow mã nguồn mở từ Sim qua FPGA tới ASIC. Sau mỗi bước có một gate, tức điều kiện đạt hay không đạt. Agent AI là Claude: nó đề xuất thay đổi, CHIA đo lại bằng tool thật rồi nhận hoặc loại.
Em thử trên ba thiết kế: ALU 8 bit là demo chính, ASCON để kiểm tra flow dùng lại được cho thiết kế mới, và một SoC RISC-V dựng bằng LiteX.
Agent cố cải thiện ba thứ: ở Sim là thêm phép kiểm, ở FPGA là timing và công suất, ở ASIC là diện tích và công suất.

**Slide 3. Cấu trúc cluster CHIA (30 giây)**
Cluster gồm máy head và sáu khối container, mỗi khối gom một nhóm tool: Verilator, Vivado, OpenROAD, LiteX và Claude. Tool cài một lần trên host rồi mount vào khối. Mọi khối đọc ghi chung một thư mục, nên file bước trước sinh ra thì bước sau dùng được ngay.

**Slide 4. Flow chạy và gate của từng bước (50 giây)**
Sim chạy trước: lint không lỗi và testbench PASS thì mới đi tiếp. Sau đó tách hai nhánh, vì tối ưu cho FPGA có thể không có lợi cho ASIC.
FPGA phải đạt timing, tức WNS và WHS không âm, và mô phỏng lại trên netlist sau route phải PASS. ASIC chạy sáu bước của OpenROAD từ synth tới finish, rồi bốn phép kiểm DRC, LVS, STA, GLS chạy song song. Đây là chỗ CHIA rút thời gian: với ASCON, chạy song song mất 41,7 giây, chạy lần lượt mất 72,4 giây.
Phần cứng không đổi thì flow dùng lại kết quả cũ, không đo lại.

**Slide 5. Project cần khai báo gì (20 giây)**
Muốn đưa một thiết kế vào, người dùng chỉ cần RTL, testbench tự kiểm và file `project.yaml`. Script và constraint cho từng tool do flow tự sinh. Testbench theo năm quy ước, quan trọng nhất là tự in `RESULT: PASS` và chỉ đọc cổng DUT, để chạy lại được trên netlist.

**Slide 6. Vòng agent và luật nhận (50 giây)**
Mỗi vòng, flow chép bản tốt nhất, Claude sửa những file được phép, sửa ngoài phạm vi thì CHIA khôi phục. Sau đó đo lại bằng tool thật, kiểm gate, rồi so với bản tốt nhất. Vòng được nhận thành bản tốt nhất cho vòng tiếp theo.
Agent không được đụng RTL, clock hay constraint, chỉ sửa testbench, firmware và cấu hình tool. Nghĩa là nó tối ưu cách kiểm tra và cách build, còn thiết kế giữ nguyên. Với SoC, một chỉ số được kém tối đa 5 % nếu phần lợi gấp ít nhất 5 lần.

**Slide 7. Thiết kế và baseline của ALU 8 bit (30 giây)**
ALU có hai bản: NoCG dùng clock enable, CG dùng clock gating. Kết quả đi ngược nhau: trên FPGA, CG kém hơn, WNS bằng 0 và có 2 cảnh báo critical. Trên ASIC, CG lại ít cell hơn và công suất thấp hơn, 0,324 so với 0,368 mW. Cả hai bản đều sạch DRC, LVS, GLS.

**Slide 8. Agent trên ALU (50 giây)**
Ở Sim, agent phủ hết bin functional ở cả hai bản. Ở FPGA, agent tự nhận ra WNS bằng 0 chỉ vì latch mượn thời gian, rồi đổi gated clock sang clock enable của flop: hết cảnh báo critical, WNS lên 0,524 ns, công suất giảm 21,3 %. Ở ASIC, agent chỉ sửa `config.mk` mà die của NoCG giảm 38,4 %, như hai ảnh layout cùng tỉ lệ. Mọi vòng đều qua đủ gate.

**Slide 9. Chạy ALU trên board Arty A7-100T (20 giây)**
ALU chạy thật trên board qua một wrapper riêng ở 100 MHz, nạp bitstream qua JTAG. Chế độ tự kiểm dùng LFSR và MISR in chữ ký qua UART. Chế độ bấm tay so với mô hình tham chiếu: 24 lần bấm đều PASS.

**Slide 10. Thử với lõi ASCON mà không sửa flow (30 giây)**
ASCON là lõi chưa từng chạy qua CHIA. Em chỉ đưa vào RTL, testbench và khoảng 20 dòng yaml, không sửa flow. Nó đi hết ba bước trong 13,3 phút. Agent tăng coverage ở cả line, toggle, branch, còn vòng FPGA và ASIC bị loại vì làm xấu chỉ số.

**Slide 11. Kiến trúc SoC LiteX và trình tự boot (40 giây)**
SoC gồm CPU VexRiscv, boot ROM, SRAM, UART, timer và SPI ra thẻ microSD, nối qua bus Wishbone. Khi reset, boot ROM khởi động thẻ, đọc firmware, kiểm tra rồi chép vào SRAM và chạy. Firmware nằm ngoài chip nên đổi firmware không phải đo lại phần cứng ASIC.

**Slide 12. SoC: baseline và chạy trên board (40 giây)**
Ở ASIC, SRAM là hai macro có sẵn của sky130, chiếm phần lớn diện tích cell, chính là hai khối hồng trong layout. Baseline đi đủ gate trong 55,3 phút. Trên board thật, em nạp bitstream qua JTAG, ghi firmware vào thẻ SD, bấm reset: UART in đủ bốn phép kiểm và `CHIA FW DONE`.

**Slide 13. SoC: agent ở Sim, FPGA, ASIC và giới hạn (60 giây)**
Ở Sim, agent phát hiện ngắt phần mềm MSIP không tới vì RTL nối cứng về 0, và tự sửa firmware để vượt qua: branch coverage tăng 13,5 %. Ở FPGA, vòng 1 tốt hơn cả WNS lẫn công suất nên được nhận. Vòng 2 bị loại vì lợi chưa đủ 5 lần hại. Ở ASIC, die giảm 38,4 %, đổi lại công suất tăng 3 %, nằm trong luật cho phép.
Về giới hạn: flow chưa đủ để tape-out, STA mới có hai corner, chưa có SDF, LEC, CDC. Công suất ASIC tính vector-less, DRC và LVS bỏ qua bên trong macro, và agent mới chạy mỗi cấu hình một lần. Việc tiếp theo là cho agent tối ưu RTL của SoC trong giới hạn cho phép.
Em xin hết, cảm ơn thầy.

---

*Cần rút xuống 5 phút: lướt slide 5 và 9 mỗi slide một câu, ở slide 8 và 13 mỗi phần chỉ nói một ví dụ.*

## Câu hỏi có thể gặp

- **Agent có làm flow nhanh hơn không?** Không. Agent tự làm vòng "sửa, chạy lại, so số" thay người. Chạy song song là của CHIA: lần agent SoC ngày 10/12 có 36 task, tối đa 5 task chạy cùng lúc, tổng 124,2 phút.
- **Chạy nhiều thiết kế cùng lúc được không?** Kiến trúc cho phép, vì Ray giao task theo tài nguyên, nhưng em chưa chạy thử nên chưa có số.
- **SoC từ 271 phút xuống 55,3 phút là nhờ agent à?** Không. Phần lớn là nhờ đổi thiết kế, đưa firmware ra thẻ SD và chỉnh density.
- **188,7 MHz (slide 7) với 100 MHz (slide 9) khác nhau sao?** 188,7 MHz là bản build trong flow, còn board chạy một wrapper riêng ở 100 MHz.
- **Công suất FPGA và ASIC so được không?** Không. FPGA tính từ SAIF lấy từ mô phỏng, ASIC tính vector-less.
- **Agent có sửa RTL không?** Hiện tại thì không, RTL bị khoá. Đó là việc tiếp theo.

---

## Thuật ngữ trong slide

### Flow và CHIA

| Thuật ngữ | Nghĩa | Slide |
|---|---|---|
| CHIA | Framework của UC Berkeley để co-design phần cứng và phần mềm; giao việc qua Ray, mỗi tool chạy trong một container Docker | 2, 3 |
| Ray | Thư viện chia task cho nhiều máy theo tài nguyên | 3 |
| Docker, container | Môi trường đóng gói chạy tool tách biệt | 2, 3 |
| Head | Máy điều phối: chạy Ray head, script `flow/run.py`, trang status | 3 |
| Khối (block) | Một container gom một nhóm tool: sim, verilator, vivado, asic, litex, claude | 3 |
| Host, mount | Máy thật; gắn thư mục của host vào container để tool chỉ cài một lần | 3 |
| Flow | Chuỗi bước Sim → FPGA → ASIC chạy tự động | 2, 4 |
| Gate | Điều kiện đạt/không đạt sau mỗi bước; chưa qua thì không đi tiếp | 2, 4, 6 |
| Baseline | Lần chạy bản gốc, chưa có agent sửa; là mốc để so sánh | 4, 7, 10, 12 |
| Sign-off | Bộ kiểm tra cuối trước khi coi thiết kế là xong (DRC, LVS, STA, GLS) | 8, 13 |
| Tape-out | Gửi layout đi sản xuất chip | 13 |
| gen | Bước sinh SoC (chỉ SoC): LiteX sinh Verilog, GCC dịch firmware | 4, 12 |
| Hash nguồn phần cứng | Mã băm của RTL và cấu hình; không đổi thì không đo lại | 4 |
| OOC (out-of-context) | Build FPGA riêng khối, không nối ra chân chip, không ra bitstream | 10 |
| Wrapper board | Vỏ nối thiết kế ra chân thật của board (clock, switch, UART), chỉ dùng khi nạp board | 9, 12 |

### Mô phỏng (Sim)

| Thuật ngữ | Nghĩa | Slide |
|---|---|---|
| RTL | Mã mô tả phần cứng (Verilog/SystemVerilog) | 5, 6 |
| Testbench | Mã tạo tín hiệu vào và tự kiểm đầu ra | 5, 6 |
| DUT | Thiết kế đang được kiểm (device under test) | 5 |
| Lint | Kiểm lỗi cú pháp và cách viết dễ sai, chưa cần mô phỏng | 4 |
| Verilator | Tool mô phỏng Verilog mã nguồn mở | 3, 5 |
| Coverage | Mức testbench phủ thiết kế. line: số dòng code đã chạy; toggle: số bit đã đổi 0↔1; branch: số nhánh if/case đã đi qua; bin functional: số trường hợp chức năng tự định nghĩa đã gặp | 4, 7, 8, 10, 13 |
| Functional coverage, FCOV | Coverage theo các trường hợp chức năng do người viết testbench định nghĩa | 4, 8 |
| VCD | File ghi dạng sóng tín hiệu | 4 |
| Seed | Hạt giống sinh số ngẫu nhiên; cùng seed thì chạy lại ra đúng kết quả cũ | 7 |
| `.svh` / `.vh` | File chứa kiểu và hằng dùng chung | 5, 10 |
| GSR | Reset toàn chip của netlist Xilinx; testbench phải giữ reset ≥ 100 ns | 5 |

### FPGA

| Thuật ngữ | Nghĩa | Slide |
|---|---|---|
| Vivado | Bộ tool FPGA của AMD/Xilinx | 3 |
| Synth, place & route | Tổng hợp RTL thành cổng, đặt vào chip, rồi nối dây | 4 |
| Netlist | Thiết kế sau tổng hợp, dạng danh sách cell và dây nối | 4, 5 |
| LUT, FF | Bảng tra làm logic và flip-flop làm phần tử nhớ của FPGA | 2, 8, 9, 13 |
| WNS | Worst negative slack: thời gian dư của đường chậm nhất; ≥ 0 là đạt timing | 2, 4, 7, 8, 13 |
| WHS | Worst hold slack: như WNS nhưng cho ràng buộc hold; ≥ 0 là đạt | 4, 9 |
| Methodology critical | Cảnh báo nghiêm trọng của Vivado về cách viết clock và constraint; TIMING-14 báo có latch trên đường clock | 4, 7, 8 |
| Latch borrow | Latch "mượn" thời gian của chu kỳ sau, làm WNS trông như bằng 0 | 8 |
| SAIF | File ghi mức chuyển mạch của từng tín hiệu từ mô phỏng; Vivado dùng để tính công suất động | 4, 6, 7, 12, 13 |
| `build.tcl` | Script Vivado của project; agent được sửa ở bước FPGA | 6, 8 |
| Checksum route | Mã kiểm tra kết quả route; trùng bản cũ nghĩa là agent không đổi được gì | 6 |
| Bitstream | File cấu hình nạp vào FPGA | 9, 12 |
| JTAG | Cổng và cáp để nạp bitstream | 9, 12 |
| Arty A7-100T | Board FPGA của Digilent, chip Artix-7 | 9, 12 |

### ASIC

| Thuật ngữ | Nghĩa | Slide |
|---|---|---|
| sky130hd | Thư viện cell của công nghệ 130 nm SkyWater, mã nguồn mở | 4 |
| PDK | Bộ dữ liệu của công nghệ: luật layout, mô hình transistor, thư viện cell | 6 |
| Yosys, OpenROAD, KLayout | Tool tổng hợp, place & route, và xem/kiểm layout | 3 |
| ORFS | OpenROAD-flow-scripts, bộ script chạy ASIC | 4 |
| `config.mk` | File cấu hình ORFS; agent được sửa ở bước ASIC | 6, 8 |
| SDC | File constraint timing (clock, độ trễ vào ra) | 4, 6 |
| Floorplan, place, CTS, route, finish | Chia diện tích chip, đặt cell, dựng cây clock, nối dây, xuất kết quả | 4 |
| GDS | File layout cuối cùng | 4 |
| Cell | Một cổng logic hoặc flip-flop; có thể nói số cell hoặc diện tích cell (µm²) | 7, 12 |
| Die | Toàn bộ diện tích chip, gồm cả chỗ trống | 7, 8, 13 |
| Utilization | Tỉ lệ diện tích cell trên lõi; tăng thì die nhỏ lại nhưng route khó hơn | 8, 12, 13 |
| Density | Mật độ đặt cell khi place | 8 |
| Buffer CTS, buffer clock | Cell đệm trong cây phân phối clock | 7, 13 |
| DRC | Kiểm layout theo luật sản xuất; 0 vi phạm là sạch | 4, 7, 12 |
| Deck efabless | Bộ luật DRC của efabless, dùng cho SoC có macro | 12 |
| Antenna | Dây dài tích điện khi sản xuất có thể hỏng transistor; 0 vi phạm là đạt | 4, 7 |
| LVS | So layout với netlist xem có khớp không | 4, 7, 12 |
| STA | Phân tích timing tĩnh; kết quả là slack setup và hold. "STA ≥ 0" nghĩa là slack ≥ 0 | 4, 12 |
| Setup, hold | Hai ràng buộc timing: dữ liệu đến kịp trước cạnh clock, và giữ đủ lâu sau cạnh clock | 12 |
| Corner tt, OCV ±10 % | tt: transistor điển hình; OCV: cộng độ lệch ±10 % trên cùng chip cho chắc | 4, 12, 13 |
| GLS | Mô phỏng lại testbench trên netlist cổng để xem thiết kế sau tổng hợp còn đúng không | 4, 7, 12 |
| Vector-less | Tính công suất bằng xác suất chuyển mạch giả định, không dùng mô phỏng | 12, 13 |
| Macro | Khối dựng sẵn đặt vào chip như một ô lớn, ví dụ SRAM sky130 | 11, 12 |
| Blackbox | Coi macro như hộp kín: chỉ kiểm chân nối, không kiểm bên trong | 12 |
| SDF, LEC, CDC | SDF: file trễ thật dùng cho GLS; LEC: kiểm tương đương logic giữa hai netlist; CDC: kiểm tín hiệu đi qua các miền clock | 13 |

### Thiết kế

| Thuật ngữ | Nghĩa | Slide |
|---|---|---|
| ALU | Khối số học và logic | 2, 7 |
| Pipeline 2 tầng | Phép tính chia hai chu kỳ clock, có thanh ghi ở giữa | 2, 7 |
| NoCG | No clock gating: enable = 0 thì mux đưa giá trị cũ về flop, clock vẫn chạy | 2, 7, 8 |
| CG, ICG | Clock gating: tắt hẳn clock tới flop; ICG là cell chuyên làm việc này an toàn | 2, 7, 8 |
| LFSR, MISR | LFSR sinh dãy số giả ngẫu nhiên; MISR nén chuỗi kết quả thành một chữ ký | 9 |
| ASCON, AEAD, tag | Thuật toán mã hoá nhẹ; AEAD vừa mã hoá vừa xác thực bằng tag | 2, 10 |
| SoC | System on chip: CPU, bộ nhớ, ngoại vi trên một chip | 2, 11 |
| LiteX | Framework sinh SoC bằng Python | 2, 3, 11 |
| VexRiscv, RV32I | CPU RISC-V 32 bit; RV32I là tập lệnh cơ bản, không có nhân/chia | 2, 11 |
| Wishbone, CSR | Chuẩn bus nối CPU với bộ nhớ và ngoại vi; CSR là thanh ghi điều khiển ngoại vi | 11 |
| Boot ROM, SRAM | ROM chứa code chạy đầu tiên khi reset; SRAM là bộ nhớ đọc ghi chứa firmware khi chạy | 2, 11 |
| Firmware | Phần mềm chạy trên CPU của SoC | 2, 6, 11 |
| UART | Cổng nối tiếp để in kết quả ra máy tính | 9, 11, 12 |
| SPI, SCK, sector | SPI là giao tiếp nối tiếp với thẻ SD; SCK là clock của SPI; sector là khối 512 byte trên thẻ | 11, 12 |
| Magic CHIA | Chuỗi nhận dạng ở đầu ảnh firmware; boot ROM kiểm trước khi chép | 11 |
| BOOT FAIL | Thông báo boot ROM in ra khi không đọc được firmware hợp lệ | 11 |
| MSIP | Ngắt phần mềm của RISC-V; trong SoC này bị nối cứng về 0 | 13 |
| Reset đồng bộ 2 flop | Tín hiệu reset đi qua 2 flip-flop để đồng bộ với clock | 11 |

### Agent

| Thuật ngữ | Nghĩa | Slide |
|---|---|---|
| Agent AI, Claude Code | Claude tự đọc báo cáo, sửa file được phép, rồi để CHIA đo lại | 2, 3, 6 |
| Vòng (round), r1/r2 | Một lần agent sửa và được đo; sim-r1 là vòng 1 của Sim, fpga-r2 là vòng 2 của FPGA | 8, 13 |
| Khôi phục (revert) | CHIA đặt lại những file agent sửa ngoài phạm vi | 6 |
| Luật nhận | Vòng phải tốt hơn ít nhất một chỉ số, các chỉ số khác không kém quá ngưỡng | 6 |
| Đổi chác (SoC) | Một chỉ số được kém tối đa 5 % nếu phần lợi gấp ít nhất 5 lần tổng phần kém | 6, 13 |
| Vòng tham chiếu (r0) | Đo lại bản tốt nhất khi phần cứng đã khác baseline, làm mốc cho các vòng sau | 6 |
| `soc/knobs.json` | Các tuỳ chọn cấu hình SoC agent được đổi ở bước FPGA/ASIC | 6 |
| Không tất định | Chạy lại cùng đề bài, agent có thể ra cách sửa khác | 13 |

## Các lệnh trong slide

| Lệnh | Khi chạy sẽ làm gì | Slide |
|---|---|---|
| `python flow/new.py projects/<p> --top <mod> ...` | Tạo project: chép RTL và testbench, viết `project.yaml`, kiểm module top và DUT có đúng không. Chưa chạy tool nào | 5 |
| `python flow/run.py projects/<p> baseline` | Gửi job lên CHIA, mở trang status, chạy gen (SoC), Sim, FPGA, ASIC với đủ gate. Qua hết thì in `KẾT QUẢ: OK` | 5 |
| `python flow/run.py projects/<p> agent --rounds 2` | Lấy baseline OK mới nhất làm mốc; mỗi bước Sim, FPGA, ASIC chạy tối đa 2 vòng agent, nhận hoặc loại theo luật | 5 |
| `python flow/run.py projects/<p> board` | Build bitstream với wrapper board, chạy GLS trên wrapper, kiểm timing; SoC thì tạo thêm ảnh firmware cho thẻ SD | 5, 9 |
| `vivado -mode batch ... program_jtag.tcl ... fpga_top.bit` | Trên máy cắm board: nạp bitstream vào FPGA qua JTAG | 9 |
| `python flow/clean_runs.py --only <p>` | Liệt kê các lần chạy cũ và dung lượng; thêm `--yes` mới xoá thật | 5 |
