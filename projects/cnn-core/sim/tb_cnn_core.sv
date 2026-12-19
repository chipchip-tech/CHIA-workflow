`timescale 1ns/1ps
// tb_cnn_core.sv - testbench tự kiểm của cnn_core (tham số mặc định: ảnh rộng 128, 8 kênh).
// Vector từ model/cnn_model.py (sim/cnn_vectors.svh): 13 ảnh (1 ảnh bỏ dở giữa hàng 3), kết quả so từng pixel theo
// thứ tự ra.
// Chỉ đọc cổng của DUT (dùng lại được cho GLS trên netlist), giữ reset 100 ns (GSR của netlist Xilinx).
// In "[PASS] frame ..." cho từng ảnh có kết quả, "ALL FRAMES PASSED" khi đủ mọi ảnh và đúng số kết quả, "[FAIL] ..." khi sai.
module tb_cnn_core;
    `include "cnn_vectors.svh"

    reg clk = 1'b0, rst = 1'b1;
    always #5 clk = ~clk;

    reg         w_we = 1'b0;
    reg  [6:0]  w_addr = 7'd0;
    reg  [15:0] w_data = 16'd0;
    reg  [2:0]  ch_sel = 3'd0;
    reg         start = 1'b0;
    reg         input_valid = 1'b0;
    reg  [7:0]  input_data = 8'd0;
    wire        output_valid;
    wire [7:0]  output_data;

    cnn_core dut (.clk(clk), .rst(rst), .w_we(w_we), .w_addr(w_addr), .w_data(w_data), .ch_sel(ch_sel), .start(start),
                  .input_valid(input_valid), .input_data(input_data), .output_valid(output_valid),
                  .output_data(output_data));

    // ---- Theo dõi luồng ra: so với EXP theo thứ tự, báo PASS từng ảnh ----
    integer got = 0, errors = 0, frame_out = 0, frame_err = 0, frame_end = 0, cur = 0;
    always @(negedge clk) begin
        if (!rst && output_valid === 1'b1) begin
            if (got >= N_EXP) begin
                errors = errors + 1;
                $display("[FAIL] extra output %0d = %0d", got, output_data);
            end else if (output_data !== EXP[got]) begin
                errors = errors + 1;
                frame_err = frame_err + 1;
                if (errors <= 10)
                    $display("[FAIL] frame %0d output %0d: got %0d, expected %0d", cur, got - (frame_end - F_NEXP[cur]),
                             output_data, EXP[got]);
            end
            got = got + 1;
            if (cur < N_FRAMES && got == frame_end) begin
                if (frame_err == 0)
                    $display("[PASS] frame %0d (channel %0d, %0d rows): %0d outputs match", cur, F_CH[cur], F_H[cur],
                             F_NEXP[cur]);
                frame_err = 0;
                cur = cur + 1;
                while (cur < N_FRAMES && F_NEXP[cur] == 0) begin   // ảnh bỏ dở: không có kết quả
                    $display("[PASS] frame %0d (channel %0d, aborted): no outputs", cur, F_CH[cur]);
                    cur = cur + 1;
                end
                if (cur < N_FRAMES)
                    frame_end = frame_end + F_NEXP[cur];
            end
        end
    end

    // ---- Kích thích ----
    reg [15:0] lfsr = 16'hace1;
    task automatic tick();
        @(posedge clk);
        #1;
    endtask

    task automatic load_weights(input bit set_b);
        int n = set_b ? N_WB : N_WA;
        for (int i = 0; i < n; i++) begin
            w_we = 1'b1;
            w_addr = set_b ? WB_ADDR[i][6:0] : WA_ADDR[i][6:0];
            w_data = set_b ? WB_DATA[i] : WA_DATA[i];
            tick();
        end
        w_we = 1'b0;
    endtask

    integer f, p, pix = 0, n_pix;
    bit b_loaded = 0;
    initial begin
        load_vectors();
        frame_end = F_NEXP[0];
        if ($test$plusargs("vcd")) begin $dumpfile("wave.vcd"); $dumpvars(0, tb_cnn_core); end
        #100;                               // giữ reset 100 ns
        tick();
        rst = 1'b0;
        tick();
        load_weights(0);
        for (f = 0; f < N_FRAMES; f++) begin
            if (F_SET[f] == 1 && !b_loaded) begin
                load_weights(1);
                b_loaded = 1;
            end
            if (!F_B2B[f]) begin
                repeat (6) tick();
            end
            // Ảnh thường: xung start riêng rồi mới tới pixel. Ảnh b2b: start cùng chu kỳ với pixel đầu, ngay sau pixel
            // cuối của ảnh trước.
            ch_sel = F_CH[f][2:0];
            if (!F_B2B[f]) begin
                start = 1'b1;
                tick();
                start = 1'b0;
            end
            n_pix = F_NPIX[f];
            for (p = 0; p < n_pix; p++) begin
                if (F_GAPS[f]) begin
                    lfsr = {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
                    while (lfsr[1:0] == 2'b00) begin  // khoảng 1/4 số chu kỳ không có pixel
                        input_valid = 1'b0;
                        tick();
                        lfsr = {lfsr[14:0], lfsr[15] ^ lfsr[13] ^ lfsr[12] ^ lfsr[10]};
                    end
                end
                start = (F_B2B[f] && p == 0) ? 1'b1 : 1'b0;
                input_valid = 1'b1;
                input_data = PIX[pix];
                pix = pix + 1;
                tick();
                start = 1'b0;
            end
            input_valid = 1'b0;
            input_data = 8'hxx;
        end
        repeat (20) tick();
        if (errors == 0 && got == N_EXP && cur == N_FRAMES) begin
            $display("[PASS] all %0d outputs of %0d frames match the model", N_EXP, N_FRAMES);
            $display("ALL FRAMES PASSED");
        end else begin
            $display("[FAIL] errors=%0d outputs=%0d/%0d frames=%0d/%0d", errors, got, N_EXP, cur, N_FRAMES);
        end
        $display("SIMULATION COMPLETED");
        $finish;
    end

    initial begin
        #5ms;
        $display("[FAIL] timeout");
        $finish;
    end
endmodule
