`timescale 1ns/1ps
`include "ascon_pkg.svh"  // data_t, D_* (cũng dùng khi mô phỏng trên netlist)

module tb_ascon_core;

  // Parameters matching default configuration
  localparam int CCW = 32;
  localparam int CCWD8 = CCW / 8;

  // Clock and Reset Signals
  logic              clk;
  logic              rst;

  // DUT Interface Signals
  logic [CCW-1:0]    key;
  logic              key_valid;
  logic              key_ready;

  logic [CCW-1:0]    bdi;
  logic [CCWD8-1:0]  bdi_valid;
  logic              bdi_ready;
  data_t             bdi_type;
  logic              bdi_eot;
  logic              bdi_eoi;
  logic              start;

  logic [CCW-1:0]    bdo;
  logic              bdo_valid;
  logic              bdo_ready;
  logic [3:0]        bdo_type;   // vector, not data_t: the netlist port is a plain [3:0] (gate-level sim)
  logic              bdo_eot;

  logic              auth;
  logic              auth_valid;

  // Instantiate DUT
  ascon_core u_ascon_core (
    .clk        (clk),
    .rst        (rst),
    .key        (key),
    .key_valid  (key_valid),
    .key_ready  (key_ready),
    .bdi        (bdi),
    .bdi_valid  (bdi_valid),
    .bdi_ready  (bdi_ready),
    .bdi_type   (bdi_type),
    .bdi_eot    (bdi_eot),
    .bdi_eoi    (bdi_eoi),
    .start      (start),
    .bdo        (bdo),
    .bdo_valid  (bdo_valid),
    .bdo_ready  (bdo_ready),
    .bdo_type   (bdo_type),
    .bdo_eot    (bdo_eot),
    .auth       (auth),
    .auth_valid (auth_valid)
  );

  // 100 MHz Clock Generation
  always #5 clk = ~clk;

  // =========================================================================
  // TASK: LOAD KEY (Little Endian: Byte 0 -> key[7:0])
  // =========================================================================
  // NOTE: ascon_full.sv's ascon_core has no `mode` port/mode_t type (it's a
  // decrypt-only core). Instead, the IDLE->LD_KEY transition is kicked off
  // by a single-cycle `start` pulse, asserted here together with the first
  // key word / key_valid.
  task automatic send_key(input logic [7:0] key_in[16]);
    integer k, kk;
    logic [CCW-1:0] key_tmp;
    bit first_beat;
    begin
      k = 0;
      first_beat = 1'b1;
      while (k < 16) begin
        key_tmp = '0;
        for (kk = 0; kk < CCWD8 && (k + kk) < 16; kk++) begin
          key_tmp[kk*8 +: 8] = key_in[k + kk];
        end

        @(negedge clk);
        key       = key_tmp;
        key_valid = 1'b1;
        start     = first_beat; // pulse start while core is still in IDLE

        @(posedge clk);

        first_beat = 1'b0;

        if (key_ready) begin
          k = k + CCWD8;
        end
      end

      @(negedge clk);
      key       = '0;
      key_valid = 1'b0;
      start     = 1'b0;
    end
  endtask

  // =========================================================================
  // TASK: SEND BDI DATA (Little Endian: Byte 0 -> bdi[7:0])
  // =========================================================================
  task automatic send_data(
    input logic [7:0] data_in[],
    input data_t      d_type,
    input logic       is_eoi
  );
    integer d, dd, dlen;
    logic [CCW-1:0]   bdi_tmp;
    logic [CCWD8-1:0] valid_tmp;
    begin
      dlen = data_in.size();
      d = 0;

      if (dlen == 0) begin
        @(negedge clk);
        bdi       = '0;
        bdi_valid = '0;
        bdi_type  = d_type;
        bdi_eot   = 1'b1;
        bdi_eoi   = is_eoi;
        @(posedge clk);
      end else begin
        while (d < dlen) begin
          bdi_tmp   = '0;
          valid_tmp = '0;
          for (dd = 0; dd < CCWD8 && (d + dd) < dlen; dd++) begin
            bdi_tmp[dd*8 +: 8] = data_in[d + dd];
            valid_tmp[dd]     = 1'b1;
          end

          @(negedge clk);
          bdi       = bdi_tmp;
          bdi_valid = valid_tmp;
          bdi_type  = d_type;
          bdi_eot   = ((d + CCWD8) >= dlen) ? 1'b1 : 1'b0;
          bdi_eoi   = (((d + CCWD8) >= dlen) && is_eoi) ? 1'b1 : 1'b0;

          @(posedge clk);

          if (bdi_valid != 0 && bdi_ready) begin
            d = d + CCWD8;
          end
        end
      end

      @(negedge clk);
      bdi       = '0;
      bdi_valid = '0;
      bdi_type  = D_INVALID;
      bdi_eot   = 1'b0;
      bdi_eoi   = 1'b0;
    end
  endtask

  // =========================================================================
  // TASK: RECEIVE BDO DATA (Little Endian: Byte 0 <- bdo[7:0])
  // =========================================================================
  task automatic receive_data(
    input  data_t      d_type,
    input  integer     len,
    output logic [7:0] data_out[]
  );
    integer r, i;
    begin
      data_out = new[len];
      r = 0;
      @(negedge clk);
      bdo_ready = 1'b1;

      while (r < len) begin
        @(posedge clk);
        if (bdo_valid && (bdo_type == d_type)) begin
          for (i = 0; i < CCWD8 && (r + i) < len; i++) begin
            data_out[r + i] = bdo[i*8 +: 8];
          end
          r = r + CCWD8;
        end
      end

      @(negedge clk);
      bdo_ready = 1'b0;
    end
  endtask

  // Wait for the core to finish: auth_valid rises in the same cycle the FSM returns to IDLE (VER_TAG -> IDLE).
  // Only ports are used (no u_ascon_core.fsm_q), so the testbench also runs on synthesized netlists.
  task automatic wait_for_idle();
    begin
      @(posedge clk);
      while (!auth_valid) @(posedge clk);
      $display("[%0t ns] [LOG] Core response: auth_valid asserted, FSM back in IDLE state.", $time);
    end
  endtask

  // Helper function to print Byte array in Hex format
  function automatic void print_hex_array(string label, input logic [7:0] arr[]);
    $write("  %-22s: 0x", label);
    for (int i = 0; i < arr.size(); i++) begin
      $write("%02h", arr[i]);
    end
    $write("\n");
  endfunction

  // Helper function for comparison and result reporting
  function automatic void compare_result(
    input string step_name,
    input logic [7:0] actual[],
    input logic [7:0] expected[]
  );
    bit match = 1;
    if (actual.size() != expected.size()) begin
      match = 0;
    end else begin
      for (int i = 0; i < actual.size(); i++) begin
        if (actual[i] !== expected[i]) match = 0;
      end
    end

    if (match) begin
      $display("  [PASS] %s: MATCH!", step_name);
    end else begin
      $display("  [FAIL] %s: MISMATCH!", step_name);
      $write("    Expected: ");
      for (int i = 0; i < expected.size(); i++) $write("%02h ", expected[i]);
      $write("\n    Actual:   ");
      for (int i = 0; i < actual.size(); i++) $write("%02h ", actual[i]);
      $write("\n");
    end
  endfunction

  // =========================================================================
  // VECTORS (15/12/2026): ascon_vectors.svh do gen_vectors.py sinh từ KAT chính thức Ascon-AEAD128 (SP 800-232) và một
  // mô hình tham chiếu độc lập với lõi. Mỗi vector: nạp key (xung start), nonce, AD, ciphertext (nhận plaintext), tag;
  // các phép giải mã chạy liền nhau, không reset giữa chừng. Đoạn rỗng không gửi: eoi đặt ở word cuối của đoạn có dữ
  // liệu cuối cùng (nonce khi AD và message đều rỗng), như firmware.
  // =========================================================================
  int n_vec_pass = 0;
  int n_vec_run  = 0;

  function automatic void hex2bytes(input string h, output logic [7:0] b[]);
    int v;
    b = new[h.len() / 2];
    for (int i = 0; i < b.size(); i++) begin
      void'($sscanf(h.substr(2 * i, 2 * i + 1), "%h", v));
      b[i] = v[7:0];
    end
  endfunction

  task automatic run_vector(input string name, input string key_h, input string npub_h, input string ad_h,
                            input string ct_h, input string tag_h, input string pt_h, input logic exp_auth);
    logic [7:0] k[], npub[], ad[], ct[], tag[], pt[], pt_out[];
    logic [7:0] key_bytes[16];
    bit ok;
    hex2bytes(key_h, k); hex2bytes(npub_h, npub); hex2bytes(ad_h, ad);
    hex2bytes(ct_h, ct); hex2bytes(tag_h, tag); hex2bytes(pt_h, pt);
    for (int i = 0; i < 16; i++) key_bytes[i] = k[i];
    n_vec_run++;
    $display("\n[%0t ns] --- vector %s: AD %0d byte, CT %0d byte, expected auth %0d ---", $time, name, ad.size(),
             ct.size(), exp_auth);

    send_key(key_bytes);
    send_data(npub, D_NONCE, (ad.size() == 0) && (ct.size() == 0));
    if (ad.size() != 0) send_data(ad, D_AD, ct.size() == 0);
    if (ct.size() != 0) begin
      fork
        send_data(ct, D_MSG, 1'b1);
        #1 receive_data(D_MSG, ct.size(), pt_out);
      join
    end else begin
      pt_out = new[0];
    end
    send_data(tag, D_TAG, 1'b0);
    wait_for_idle();

    ok = 1;
    print_hex_array("Plaintext (Actual)", pt_out);
    print_hex_array("Plaintext (Expected)", pt);
    compare_result($sformatf("Decrypted Plaintext Match (%s)", name), pt_out, pt);
    if (pt_out.size() != pt.size()) ok = 0;
    else for (int i = 0; i < pt.size(); i++) if (pt_out[i] !== pt[i]) ok = 0;
    if (auth_valid && (auth == exp_auth)) begin
      $display("  [PASS] Tag Verification (%s): auth=%0d as expected", name, auth);
    end else begin
      $display("  [FAIL] Tag Verification (%s): auth_valid=%b auth=%b, expected auth=%b", name, auth_valid, auth,
               exp_auth);
      ok = 0;
    end
    if (ok) n_vec_pass++;
  endtask

`include "ascon_vectors.svh"

  // =========================================================================
  // MAIN TESTBENCH EXECUTION
  // =========================================================================
  initial begin
    $dumpfile("tb_ascon_core.vcd");
    $dumpvars(0, tb_ascon_core);

    // Initial reset sequence
    clk       = 1'b0;
    rst       = 1'b0;
    key       = '0;
    key_valid = 1'b0;
    bdi       = '0;
    bdi_valid = '0;
    bdi_type  = D_INVALID;
    bdi_eot   = 1'b0;
    bdi_eoi   = 1'b0;
    start     = 1'b0;
    bdo_ready = 1'b0;

    // Hold reset for 100 ns before any stimulus: in gate-level simulation of the Xilinx netlist every flop is held in
    // global reset (GSR, glbl.v) for the first 100 ns, as in Vivado-generated testbenches ("wait 100 ns for global
    // reset to finish"). Same behaviour in RTL simulation, only later.
    #100;
    rst = 1'b1;
    #20;

    $display("==========================================================================");
    $display("   ASCON-AEAD128 DECRYPTION & TAG VERIFICATION: %0d KNOWN-ANSWER VECTORS", N_VECTORS);
    $display("==========================================================================");
    // The core is decrypt-only: each vector feeds the known-correct ciphertext/tag (or a corrupted tag) into the
    // decrypt/verify path and checks the recovered plaintext and the auth flag. eoi marks the last input word the
    // core absorbs (ciphertext, or AD/nonce when later segments are empty); the tag carries eot only.
    run_all_vectors();

    #100;
    $display("\n==========================================================================");
    if (n_vec_pass == N_VECTORS && n_vec_run == N_VECTORS)
      $display(" ALL VECTORS PASSED: %0d/%0d", n_vec_pass, N_VECTORS);
    else
      $display(" [FAIL] VECTORS: %0d/%0d passed", n_vec_pass, N_VECTORS);
    $display(" ASCON-AEAD128 CORE RTL SIMULATION COMPLETED!");
    $display("==========================================================================");
    $finish;
  end

endmodule
