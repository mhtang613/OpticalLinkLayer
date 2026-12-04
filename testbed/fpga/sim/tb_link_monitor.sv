// Self-checking testbench for link_monitor (ID 0x4C4D0002).
// Emulates a CMAC link that drops after a cut (or on its own) and recovers in
// stages, and checks each MODE feature:
//   A. MODE 0x13 (TX hold during cut + until rx up, RX reset on restore): event
//      trace, cut length, stage timing, and rx_frame_seen with a frame still in
//      flight just after the cut starts (the bug seen on hardware).
//   B. MODE bit5 CDR hold until lock: released by the first AM lock.
//   C. MODE bit5 CDR hold: released by the CDR_HOLD_CYCLES timeout.
//   D. MODE bit5 on an unplanned link loss (no cut).
//   E. MODE bit6 fast watchdog: periodic RX resets only while not aligned.
// Run: see sim/run_sim.sh
`timescale 1ns/1ps
module tb_link_monitor;

  // Clocks: cmac 322.265625 MHz (3.103 ns), axil 125 MHz
  reg cmac_clk = 0, axil_aclk = 0;
  always #1.5515 cmac_clk = ~cmac_clk;
  always #4      axil_aclk = ~axil_aclk;
  reg cmac_rstn = 0, axil_aresetn = 0;

  // AXI-Lite
  reg         awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  reg  [31:0] awaddr = 0, wdata = 0, araddr = 0;
  wire        awready, wready, bvalid, arready, rvalid;
  wire  [1:0] bresp, rresp;
  wire [31:0] rdata;

  // Emulated CMAC status
  reg        st_status = 1, st_aligned = 1, st_fec_align = 1;
  reg [19:0] st_block = 20'hFFFFF, st_synced = 20'hFFFFF;
  reg  [3:0] st_am = 4'hF;
  reg        st_lf = 0, st_rf = 0;
  reg        rx_frame = 0, tx_frame = 0;
  reg  [3:0] gt_rxrd = 4'hF;

  wire [3:0] txinhibit, cdrhold, lpmen, dfereset;
  wire       rx_dp_reset, tx_hold;

  link_monitor #(.FIFO_DEPTH(512)) dut (
    .s_axil_awvalid (awvalid), .s_axil_awaddr (awaddr), .s_axil_awready (awready),
    .s_axil_wvalid  (wvalid),  .s_axil_wdata  (wdata),  .s_axil_wready  (wready),
    .s_axil_bvalid  (bvalid),  .s_axil_bresp  (bresp),  .s_axil_bready  (bready),
    .s_axil_arvalid (arvalid), .s_axil_araddr (araddr), .s_axil_arready (arready),
    .s_axil_rvalid  (rvalid),  .s_axil_rdata  (rdata),  .s_axil_rresp   (rresp),
    .s_axil_rready  (rready),

    .stat_rx_status (st_status), .stat_rx_aligned (st_aligned), .stat_rx_aligned_err (1'b0),
    .stat_rx_block_lock (st_block), .stat_rx_synced (st_synced),
    .stat_rx_rsfec_am_lock (st_am), .stat_rx_rsfec_lane_alignment_status (st_fec_align),
    .stat_rx_rsfec_hi_ser (1'b0), .stat_rx_local_fault (st_lf), .stat_rx_remote_fault (st_rf),
    .stat_rx_internal_local_fault (st_lf), .stat_rx_received_local_fault (1'b0),
    .stat_rx_hi_ber (1'b0), .rx_frame_ok (rx_frame), .tx_frame_done (tx_frame),
    .gt_rxresetdone (gt_rxrd), .gt_txresetdone (4'hF), .gt_powergood (4'hF),

    .gt_txinhibit (txinhibit), .gt_rxcdrhold (cdrhold), .gt_rxlpmen (lpmen),
    .gt_rxdfelpmreset (dfereset), .gtwiz_reset_rx_datapath (rx_dp_reset), .tx_hold (tx_hold),

    .cmac_clk (cmac_clk), .cmac_rstn (cmac_rstn), .axil_aclk (axil_aclk), .axil_aresetn (axil_aresetn)
  );

  localparam [31:0] R_ID = 32'h000, R_MODE = 32'h008, R_CUT = 32'h00C, R_CMD = 32'h010,
                    R_FIFO = 32'h01C, R_TS_LO = 32'h020, R_TS_HI = 32'h024, R_BITS = 32'h028,
                    R_TS_HZ = 32'h02C, R_CDR_HOLD = 32'h030, R_WD = 32'h034;

  task automatic axil_write(input [31:0] addr, input [31:0] data);
    @(posedge axil_aclk);
    awaddr <= 32'h2000 + addr; awvalid <= 1; wdata <= data; wvalid <= 1; bready <= 1;
    fork
      begin @(posedge axil_aclk); while (!awready) @(posedge axil_aclk); awvalid <= 0; end
      begin @(posedge axil_aclk); while (!wready)  @(posedge axil_aclk); wvalid  <= 0; end
    join
    while (!bvalid) @(posedge axil_aclk);
    @(posedge axil_aclk); bready <= 0;
  endtask

  task automatic axil_read(input [31:0] addr, output [31:0] data);
    @(posedge axil_aclk);
    araddr <= 32'h2000 + addr; arvalid <= 1; rready <= 1;
    @(posedge axil_aclk); while (!arready) @(posedge axil_aclk); arvalid <= 0;
    while (!rvalid) @(posedge axil_aclk);
    data = rdata;
    @(posedge axil_aclk); rready <= 0;
  endtask

  int errors = 0;
  task automatic check(input bit cond, input string msg);
    if (!cond) begin errors++; $display("FAIL: %s", msg); end
    else $display("ok:   %s", msg);
  endtask

  // -------------------------------------------------------------------------
  // Cycle counter and edge timestamps (cmac cycles)
  // -------------------------------------------------------------------------
  longint cyc = 0;
  always @(posedge cmac_clk) cyc <= cyc + 1;

  longint t_inh_rise, t_inh_fall, t_hold_rise, t_hold_fall, t_am_rise, t_aligned_rise;
  int inhibit_cycles, rx_reset_cycles, rx_reset_pulses, hold_rises, resets_while_aligned;
  reg inh_q = 0, hold_q = 0, rst_q = 0, am_q = 1, al_q = 1;
  always @(posedge cmac_clk) begin
    inh_q <= txinhibit[0]; hold_q <= cdrhold[0]; rst_q <= rx_dp_reset; am_q <= |st_am; al_q <= st_aligned;
    if (txinhibit[0]) inhibit_cycles++;
    if (rx_dp_reset) rx_reset_cycles++;
    if (txinhibit[0] && !inh_q) t_inh_rise = cyc;
    if (!txinhibit[0] && inh_q) t_inh_fall = cyc;
    if (cdrhold[0] && !hold_q) begin t_hold_rise = cyc; hold_rises++; end
    if (!cdrhold[0] && hold_q) t_hold_fall = cyc;
    if (|st_am && !am_q) t_am_rise = cyc;
    if (st_aligned && !al_q) t_aligned_rise = cyc;
    if (rx_dp_reset && !rst_q) begin
      rx_reset_pulses++;
      // st_aligned reaches the watchdog through one register: allow 4 cycles
      if (st_aligned && (cyc - t_aligned_rise) > 4) resets_while_aligned++;
    end
  end

  task automatic clear_stats();
    inhibit_cycles = 0; rx_reset_cycles = 0; rx_reset_pulses = 0; hold_rises = 0;
    resets_while_aligned = 0;
    t_inh_rise = -1; t_inh_fall = -1; t_hold_rise = -1; t_hold_fall = -1; t_am_rise = -1;
  endtask

  // -------------------------------------------------------------------------
  // Link model: on each cut, a frame still in flight arrives 50 cycles in, the
  // link drops 100 cycles in, and it recovers in stages after the cut ends:
  // AM lock after recover_delay, then +20 +10 +40 +50 +5 to rx_status, and a
  // first frame 200 cycles after that.
  // -------------------------------------------------------------------------
  int recover_delay = 300;

  task automatic link_down();
    st_status <= 0; st_aligned <= 0; st_fec_align <= 0; st_am <= 0; st_block <= 0; st_synced <= 0; st_lf <= 1;
  endtask

  task automatic link_recover();
    repeat (recover_delay) @(posedge cmac_clk); st_am <= 4'b0001;
    repeat (20)  @(posedge cmac_clk); st_am <= 4'b1111;
    repeat (10)  @(posedge cmac_clk); st_fec_align <= 1; st_block <= 20'hFFFFF;
    repeat (40)  @(posedge cmac_clk); st_synced <= 20'hFFFFF;
    repeat (50)  @(posedge cmac_clk); st_aligned <= 1; st_lf <= 0;
    repeat (5)   @(posedge cmac_clk); st_status <= 1;
    repeat (200) @(posedge cmac_clk); rx_frame <= 1; @(posedge cmac_clk); rx_frame <= 0;
  endtask

  initial begin : link_model
    forever begin
      @(posedge txinhibit[0]);
      repeat (50) @(posedge cmac_clk); rx_frame <= 1; @(posedge cmac_clk); rx_frame <= 0;
      repeat (49) @(posedge cmac_clk);
      link_down();
      @(negedge txinhibit[0]);
      link_recover();
    end
  end

  // TX side: emit a frame-done pulse every 50 cycles whenever not held
  initial begin : tx_model
    forever begin
      repeat (50) @(posedge cmac_clk);
      if (!tx_hold) begin tx_frame <= 1; @(posedge cmac_clk); tx_frame <= 0; end
    end
  end

  // tx_hold must release within 3 cycles of rx_status coming back (MODE bit1)
  int hold_violations = 0, hold_lag = 0;
  always @(posedge cmac_clk) begin
    if (cmac_rstn && tx_hold && !txinhibit[0] && st_status) hold_lag++;
    else hold_lag = 0;
    if (hold_lag > 3) hold_violations++;
  end

  task automatic do_cut(input int cycles, input int settle_axil);
    axil_write(R_CUT, cycles);
    axil_write(R_CMD, 32'h1);
    repeat (settle_axil) @(posedge axil_aclk);
  endtask

  reg [31:0] v, lo, hi, bits;
  longint t_prev;
  int n;
  int cut_start_ts, cut_end_ts, status_up_ts, frame_ts;
  localparam int CUT = 2000;

  initial begin
    repeat (20) @(posedge axil_aclk);
    axil_aresetn <= 1;
    repeat (5) @(posedge cmac_clk);
    cmac_rstn <= 1;
    repeat (200) @(posedge axil_aclk);

    axil_read(R_ID, v);     check(v == 32'h4C4D0002, $sformatf("ID = %08x", v));
    axil_read(R_TS_HZ, v);  check(v == 32'd322265625, "TS_HZ");
    axil_write(R_CDR_HOLD, 32'd12345); axil_read(R_CDR_HOLD, v); check(v == 12345, "CDR_HOLD_CYCLES readback");
    axil_write(R_WD, 32'd777);         axil_read(R_WD, v);       check(v == 777, "WD_CYCLES readback");
    axil_write(R_WD, 0);

    // ---------------------------------------------------------------- A
    $display("--- A: MODE 0x13, event trace, in-flight frame");
    clear_stats();
    axil_write(R_MODE, 32'h13);
    axil_read(R_MODE, v);   check(v == 32'h13, $sformatf("MODE readback = %0x", v));
    axil_write(R_CUT, CUT);
    axil_write(R_CMD, 32'h2);        // flush
    repeat (100) @(posedge axil_aclk);
    axil_read(R_FIFO, v);   check(v[12:0] == 1 && !v[31], $sformatf("one snapshot after flush (FIFO_STATUS=%08x)", v));
    axil_write(R_CMD, 32'h1);        // start cut
    repeat (2000) @(posedge axil_aclk);

    check(inhibit_cycles == CUT, $sformatf("TX inhibit lasted %0d cycles (expect %0d)", inhibit_cycles, CUT));
    check(rx_reset_cycles == 1024, $sformatf("RX datapath reset pulse %0d cycles on restore", rx_reset_cycles));
    check(hold_rises == 0, "no CDR hold with bits 2/5 clear");
    check(tx_hold == 0, "tx_hold released after recovery");
    check(hold_violations == 0, "tx_hold never outlived rx_status");

    axil_read(R_FIFO, v);
    $display("FIFO holds %0d events, overflow=%0d", v[12:0], v[31]);
    n = 0; t_prev = -1;
    cut_start_ts = -1; cut_end_ts = -1; status_up_ts = -1; frame_ts = -1;
    forever begin
      axil_read(R_TS_LO, lo);
      axil_read(R_TS_HI, hi);
      if (!hi[31]) break;
      axil_read(R_BITS, bits);   // pops
      $display("  ev %2d ts=%0d bits=%06x", n, {hi[15:0], lo}, bits[23:0]);
      if (t_prev >= 0 && {hi[15:0], lo} <= t_prev) begin errors++; $display("FAIL: timestamps not increasing"); end
      t_prev = {hi[15:0], lo};
      if (bits[15] && cut_start_ts < 0) cut_start_ts = lo;
      if (!bits[15] && cut_start_ts >= 0 && cut_end_ts < 0) cut_end_ts = lo;
      if (bits[0] && cut_end_ts >= 0 && status_up_ts < 0) status_up_ts = lo;
      if (bits[14] && cut_end_ts >= 0 && frame_ts < 0) frame_ts = lo;
      n++;
    end
    check(n >= 10, $sformatf("%0d events logged", n));
    check(cut_end_ts - cut_start_ts == CUT, $sformatf("cut length from timestamps = %0d", cut_end_ts - cut_start_ts));
    check(status_up_ts - cut_end_ts >= 425 && status_up_ts - cut_end_ts <= 430,
          $sformatf("rx_status up %0d cycles after restore (model: 425)", status_up_ts - cut_end_ts));
    check(frame_ts - status_up_ts >= 200 && frame_ts - status_up_ts <= 203,
          $sformatf("first RX frame %0d cycles after rx_status despite in-flight frame (model: 200)", frame_ts - status_up_ts));
    axil_read(R_TS_HI, hi); check(!hi[31], "FIFO empty after drain");

    // ---------------------------------------------------------------- B
    $display("--- B: MODE bit5, CDR hold released by AM lock");
    clear_stats();
    axil_write(R_MODE, 32'h20);
    axil_write(R_CDR_HOLD, 32'd100000);   // long timeout: AM lock must release it
    do_cut(CUT, 2000);
    check(hold_rises == 1, $sformatf("one CDR hold (%0d)", hold_rises));
    check(t_hold_rise - t_inh_rise >= 0 && t_hold_rise - t_inh_rise <= 2,
          $sformatf("hold starts %0d cycles after TX inhibit", t_hold_rise - t_inh_rise));
    check(t_hold_fall - t_am_rise >= 1 && t_hold_fall - t_am_rise <= 5,
          $sformatf("hold released %0d cycles after first AM lock", t_hold_fall - t_am_rise));
    check(t_hold_fall > t_inh_fall, "hold outlasts the cut");
    check(rx_reset_pulses == 0, "no RX resets in MODE 0x20");

    // ---------------------------------------------------------------- C
    $display("--- C: MODE bit5, CDR hold released by timeout");
    clear_stats();
    axil_write(R_CDR_HOLD, 32'd100);      // AM lock comes 300 cycles after restore
    do_cut(CUT, 2000);
    check(t_hold_fall - t_inh_fall >= 100 && t_hold_fall - t_inh_fall <= 106,
          $sformatf("hold released %0d cycles after restore (timeout 100)", t_hold_fall - t_inh_fall));
    check(t_hold_fall < t_am_rise, "released before AM lock");

    // ---------------------------------------------------------------- D
    $display("--- D: MODE bit5, unplanned link loss (no cut)");
    clear_stats();
    axil_write(R_CDR_HOLD, 32'd200);
    @(posedge cmac_clk); link_down();
    begin : d_wait
      longint t_drop; t_drop = cyc;
      repeat (1000) @(posedge cmac_clk);
      check(hold_rises == 1, $sformatf("hold engaged on link loss (%0d)", hold_rises));
      check(t_hold_rise - t_drop >= 1 && t_hold_rise - t_drop <= 5,
            $sformatf("hold starts %0d cycles after the link drops", t_hold_rise - t_drop));
      check(t_hold_fall - t_hold_rise >= 200 && t_hold_fall - t_hold_rise <= 206,
            $sformatf("hold lasts %0d cycles (timeout 200, no cut)", t_hold_fall - t_hold_rise));
    end
    recover_delay = 10; link_recover(); recover_delay = 300;
    repeat (200) @(posedge axil_aclk);
    check(hold_rises == 1, "no new hold while the link recovers");
    axil_write(R_MODE, 0);

    // ---------------------------------------------------------------- E
    $display("--- E: MODE bit6, fast watchdog");
    clear_stats();
    axil_write(R_WD, 32'd300);
    axil_write(R_MODE, 32'h40);
    repeat (500) @(posedge axil_aclk);
    check(rx_reset_pulses == 0, "no watchdog resets while aligned");
    do_cut(CUT, 2000);
    // Not aligned from cut+100 to cut+2425. Resets at about +400 and +1726
    // (period 300 + 1024-cycle pulse), the next would be at +3052: 2 resets
    check(rx_reset_pulses == 2,
          $sformatf("%0d watchdog resets while the link was down (expect 2)", rx_reset_pulses));
    check(resets_while_aligned == 0, "no watchdog reset while aligned");
    check(rx_reset_cycles == rx_reset_pulses * 1024, "each reset pulse is 1024 cycles");
    clear_stats();
    repeat (1000) @(posedge axil_aclk);
    check(rx_reset_pulses == 0, "watchdog quiet after recovery");
    axil_write(R_WD, 0);
    axil_write(R_MODE, 0);

    if (errors == 0) $display("TEST PASSED");
    else             $display("TEST FAILED: %0d errors", errors);
    $finish;
  end

  initial begin #5ms; $display("TEST FAILED: timeout"); $finish; end
endmodule
