// *************************************************************************
// link_monitor: link-recovery profiler and cut control for one CMAC port.
//
// Sits in the CMAC subsystem's former QSFP register window (CMAC base +
// 0x2000; system address 0xA000 for CMAC0, 0xE000 for CMAC1).
//
// Profiling: a free-running 48-bit counter on cmac_clk (322.265625 MHz,
// 3.103 ns/tick) timestamps every change of a 24-bit event vector built from
// CMAC and GT status. Each change is pushed as {timestamp, vector} into an
// async FIFO that the host drains over AXI-Lite.
//
// Cut control: GT TX inhibit, either level-controlled (CTRL.manual_cut) or
// timed in cmac_clk cycles (CUT_CYCLES + CMD.start_cut), so cut start and end
// are timestamped on the same clock as the observations.
//
// Recovery knobs for experiment 2 (MODE; all 0 = stock OpenNIC behavior):
//   bit0 hold_tx_during_cut   backpressure the TX path while the cut is active
//   bit1 hold_tx_until_rx_up  ...and keep holding until stat_rx_status is up
//   bit2 cdr_hold_during_cut  GT RXCDRHOLD while the cut is active
//   bit3 lpm_en               GT RX equalizer in LPM mode (stock: DFE)
//   bit4 rx_reset_on_restore  pulse gtwiz_reset_rx_datapath when the cut ends
//   bit5 cdr_hold_until_lock  GT RXCDRHOLD from RX link loss (or cut start)
//                             until the signal returns: released on the first
//                             RS-FEC AM lock rising edge after the hold began,
//                             or CDR_HOLD_CYCLES after the cut ends (after the
//                             hold began, if there was no cut), whichever is first
//   bit6 fast_watchdog        while rx_aligned is low, pulse
//                             gtwiz_reset_rx_datapath WD_CYCLES after the link
//                             drops and again WD_CYCLES after each pulse ends
//                             (the CMAC IP's own watchdog waits ~750 ms)
//
// Register map (byte offsets in this window):
//   0x000 RO  ID          0x4C4D0002 (0001: first build, MODE bits 0-4 only)
//   0x004 RW  CTRL        bit0 manual_cut
//   0x008 RW  MODE        see above
//   0x00C RW  CUT_CYCLES  timed-cut length in cmac_clk cycles (write before start)
//   0x010 WO  CMD         bit0 start_cut, bit1 flush (clear FIFO + overflow, then
//                         log one snapshot), bit2 rx_datapath_reset pulse,
//                         bit3 rxdfelpmreset pulse (needed after changing lpm_en)
//   0x014 RW  EV_MASK     bits whose changes create events (default all)
//   0x018 RO  LIVE        current event vector (synchronized, informational)
//   0x01C RO  FIFO_STATUS [12:0] entries available, [31] overflow since flush
//   0x020 RO  EV_TS_LO    head entry timestamp [31:0]
//   0x024 RO  EV_TS_HI    head entry timestamp [47:32] in [15:0]; [31] valid
//   0x028 RO  EV_BITS     head entry vector [23:0]; [31] valid. Reading POPS.
//   0x02C RO  TS_HZ       322265625
//   0x030 RW  CDR_HOLD_CYCLES  MODE bit5 release timeout, cmac_clk cycles (0: at once)
//   0x034 RW  WD_CYCLES   MODE bit6 period, cmac_clk cycles (0: disabled)
//
// Event vector bits:
//    0 rx_status            8 local_fault             16 tx_hold
//    1 rx_aligned           9 remote_fault            17 rsfec_hi_ser
//    2 block_lock (all 20) 10 internal_local_fault    18 rx_aligned_err
//    3 block_lock (any)    11 received_local_fault    19 rx_hi_ber
//    4 synced (all 20)     12 gt_rxresetdone (all 4)  20 gt_powergood (all 4)
//    5 rsfec_am_lock (all) 13 gt_txresetdone (all 4)  21 rx_reset_pulse active
//    6 rsfec_am_lock (any) 14 rx_frame_seen (good RX  22 tx_frame_seen (TX frame
//    7 rsfec_lane_align         frame since rx_status     since cut end)
//                               rose; cleared during
//                               the cut and while down)
//                          15 cut_active (TX inhibit) 23 cdr_hold active
// *************************************************************************
`timescale 1ns/1ps
module link_monitor #(
  parameter int FIFO_DEPTH = 4096
) (
  input         s_axil_awvalid,
  input  [31:0] s_axil_awaddr,
  output        s_axil_awready,
  input         s_axil_wvalid,
  input  [31:0] s_axil_wdata,
  output        s_axil_wready,
  output        s_axil_bvalid,
  output  [1:0] s_axil_bresp,
  input         s_axil_bready,
  input         s_axil_arvalid,
  input  [31:0] s_axil_araddr,
  output        s_axil_arready,
  output        s_axil_rvalid,
  output [31:0] s_axil_rdata,
  output  [1:0] s_axil_rresp,
  input         s_axil_rready,

  // CMAC status (cmac_clk domain)
  input         stat_rx_status,
  input         stat_rx_aligned,
  input         stat_rx_aligned_err,
  input  [19:0] stat_rx_block_lock,
  input  [19:0] stat_rx_synced,
  input   [3:0] stat_rx_rsfec_am_lock,
  input         stat_rx_rsfec_lane_alignment_status,
  input         stat_rx_rsfec_hi_ser,
  input         stat_rx_local_fault,
  input         stat_rx_remote_fault,
  input         stat_rx_internal_local_fault,
  input         stat_rx_received_local_fault,
  input         stat_rx_hi_ber,
  input         rx_frame_ok,    // pulse: good frame end on the RX stream
  input         tx_frame_done,  // pulse: frame end accepted on the TX stream

  // GT status (asynchronous to cmac_clk)
  input   [3:0] gt_rxresetdone,
  input   [3:0] gt_txresetdone,
  input   [3:0] gt_powergood,

  // Controls (cmac_clk domain)
  output  [3:0] gt_txinhibit,
  output  [3:0] gt_rxcdrhold,
  output  [3:0] gt_rxlpmen,
  output  [3:0] gt_rxdfelpmreset,
  output        gtwiz_reset_rx_datapath,
  output        tx_hold,

  input         cmac_clk,
  input         cmac_rstn,
  input         axil_aclk,
  input         axil_aresetn
);

  localparam int EV_W   = 24;
  localparam int TS_W   = 48;
  localparam int FIFO_W = TS_W + EV_W;
  localparam int CNT_W  = $clog2(FIFO_DEPTH) + 1;
  localparam int PULSE_CYCLES = 1024; // ~3.2 us: long enough for the GT reset helper (125 MHz)

  // -----------------------------------------------------------------------
  // AXI-Lite register access (axil_aclk)
  // -----------------------------------------------------------------------
  wire        reg_en;
  wire        reg_we;
  wire [31:0] reg_addr;
  wire [31:0] reg_din;
  reg  [31:0] reg_dout;

  axi_lite_register #(
    .CLOCKING_MODE ("common_clock"),
    .ADDR_W        (32),
    .DATA_W        (32)
  ) axil_reg_inst (
    .s_axil_awvalid (s_axil_awvalid),
    .s_axil_awaddr  (s_axil_awaddr),
    .s_axil_awready (s_axil_awready),
    .s_axil_wvalid  (s_axil_wvalid),
    .s_axil_wdata   (s_axil_wdata),
    .s_axil_wready  (s_axil_wready),
    .s_axil_bvalid  (s_axil_bvalid),
    .s_axil_bresp   (s_axil_bresp),
    .s_axil_bready  (s_axil_bready),
    .s_axil_arvalid (s_axil_arvalid),
    .s_axil_araddr  (s_axil_araddr),
    .s_axil_arready (s_axil_arready),
    .s_axil_rvalid  (s_axil_rvalid),
    .s_axil_rdata   (s_axil_rdata),
    .s_axil_rresp   (s_axil_rresp),
    .s_axil_rready  (s_axil_rready),

    .reg_en         (reg_en),
    .reg_we         (reg_we),
    .reg_addr       (reg_addr),
    .reg_din        (reg_din),
    .reg_dout       (reg_dout),

    .axil_aclk      (axil_aclk),
    .axil_aresetn   (axil_aresetn),
    .reg_clk        (axil_aclk),
    .reg_rstn       (axil_aresetn)
  );

  localparam [11:0] A_ID          = 12'h000;
  localparam [11:0] A_CTRL        = 12'h004;
  localparam [11:0] A_MODE        = 12'h008;
  localparam [11:0] A_CUT_CYCLES  = 12'h00C;
  localparam [11:0] A_CMD         = 12'h010;
  localparam [11:0] A_EV_MASK     = 12'h014;
  localparam [11:0] A_LIVE        = 12'h018;
  localparam [11:0] A_FIFO_STATUS = 12'h01C;
  localparam [11:0] A_EV_TS_LO    = 12'h020;
  localparam [11:0] A_EV_TS_HI    = 12'h024;
  localparam [11:0] A_EV_BITS     = 12'h028;
  localparam [11:0] A_TS_HZ       = 12'h02C;
  localparam [11:0] A_CDR_HOLD    = 12'h030;
  localparam [11:0] A_WD_CYCLES   = 12'h034;

  reg         r_manual_cut;
  reg   [6:0] r_mode;
  reg  [31:0] r_cut_cycles;
  reg  [31:0] r_cdr_hold_cycles;
  reg  [31:0] r_wd_cycles;
  reg  [EV_W-1:0] r_ev_mask;
  reg   [3:0] r_cmd;           // one-cycle pulses in axil_aclk

  wire [11:0] a = reg_addr[11:0];

  // FIFO read side (axil_aclk)
  wire [FIFO_W-1:0] fifo_dout;
  wire              fifo_empty;
  wire  [CNT_W-1:0] fifo_rd_count;
  wire              fifo_rd_rst_busy;
  wire              fifo_rd_en = reg_en && !reg_we && (a == A_EV_BITS) && !fifo_empty && !fifo_rd_rst_busy;
  wire              head_valid = !fifo_empty && !fifo_rd_rst_busy;

  wire [EV_W-1:0] live_axil;
  wire            overflow_axil;

  always @(posedge axil_aclk) begin
    if (!axil_aresetn) begin
      r_manual_cut <= 1'b0;
      r_mode       <= 0;
      r_cut_cycles <= 0;
      r_cdr_hold_cycles <= 0;
      r_wd_cycles  <= 0;
      r_ev_mask    <= {EV_W{1'b1}};
      r_cmd        <= 0;
      reg_dout     <= 0;
    end
    else begin
      r_cmd <= 0;
      if (reg_en && reg_we) begin
        case (a)
          A_CTRL:       r_manual_cut <= reg_din[0];
          A_MODE:       r_mode       <= reg_din[6:0];
          A_CUT_CYCLES: r_cut_cycles <= reg_din;
          A_CDR_HOLD:   r_cdr_hold_cycles <= reg_din;
          A_WD_CYCLES:  r_wd_cycles  <= reg_din;
          A_CMD:        r_cmd        <= reg_din[3:0];
          A_EV_MASK:    r_ev_mask    <= reg_din[EV_W-1:0];
          default: ;
        endcase
      end
      if (reg_en && !reg_we) begin
        case (a)
          A_ID:          reg_dout <= 32'h4C4D0002;
          A_CTRL:        reg_dout <= {31'b0, r_manual_cut};
          A_MODE:        reg_dout <= {25'b0, r_mode};
          A_CUT_CYCLES:  reg_dout <= r_cut_cycles;
          A_CDR_HOLD:    reg_dout <= r_cdr_hold_cycles;
          A_WD_CYCLES:   reg_dout <= r_wd_cycles;
          A_EV_MASK:     reg_dout <= {{(32-EV_W){1'b0}}, r_ev_mask};
          A_LIVE:        reg_dout <= {{(32-EV_W){1'b0}}, live_axil};
          A_FIFO_STATUS: reg_dout <= {overflow_axil, {(31-CNT_W){1'b0}}, head_valid ? fifo_rd_count : {CNT_W{1'b0}}};
          A_EV_TS_LO:    reg_dout <= fifo_dout[EV_W +: 32];
          A_EV_TS_HI:    reg_dout <= {head_valid, 15'b0, fifo_dout[EV_W+32 +: 16]};
          A_EV_BITS:     reg_dout <= {head_valid, {(31-EV_W){1'b0}}, fifo_dout[EV_W-1:0]};
          A_TS_HZ:       reg_dout <= 32'd322265625;
          default:       reg_dout <= 32'hDEADBEEF;
        endcase
      end
    end
  end

  // -----------------------------------------------------------------------
  // Clock-domain crossing: axil_aclk -> cmac_clk
  // -----------------------------------------------------------------------
  // Quasi-static settings (written by the host well before they are used)
  wire        manual_cut;
  wire  [6:0] mode;
  wire [31:0] cut_cycles;
  wire [31:0] cdr_hold_cycles;
  wire [31:0] wd_cycles;
  wire [EV_W-1:0] ev_mask;

  xpm_cdc_array_single #(
    .DEST_SYNC_FF   (3),
    .INIT_SYNC_FF   (1),
    .SRC_INPUT_REG  (1),
    .WIDTH          (1 + 7 + 32 + 32 + 32 + EV_W)
  ) cfg_cdc_inst (
    .src_clk  (axil_aclk),
    .src_in   ({r_manual_cut, r_mode, r_cut_cycles, r_cdr_hold_cycles, r_wd_cycles, r_ev_mask}),
    .dest_clk (cmac_clk),
    .dest_out ({manual_cut, mode, cut_cycles, cdr_hold_cycles, wd_cycles, ev_mask})
  );

  // Command pulses
  wire [3:0] cmd;
  genvar gi;
  generate for (gi = 0; gi < 4; gi++) begin: cmd_cdc
    xpm_cdc_pulse #(
      .DEST_SYNC_FF   (3),
    .INIT_SYNC_FF   (1),
      .REG_OUTPUT     (1),
      .RST_USED       (0)
    ) cmd_cdc_inst (
      .src_clk    (axil_aclk),
      .src_rst    (1'b0),
      .src_pulse  (r_cmd[gi]),
      .dest_clk   (cmac_clk),
      .dest_rst   (1'b0),
      .dest_pulse (cmd[gi])
    );
  end: cmd_cdc
  endgenerate

  wire cmd_start_cut  = cmd[0];
  wire cmd_flush      = cmd[1];
  wire cmd_rx_reset   = cmd[2];
  wire cmd_dfe_reset  = cmd[3];

  // GT status: asynchronous -> cmac_clk
  wire [3:0] rxresetdone_s, txresetdone_s, powergood_s;
  xpm_cdc_array_single #(
    .DEST_SYNC_FF   (3),
    .INIT_SYNC_FF   (1),
    .SRC_INPUT_REG  (0),
    .WIDTH          (12)
  ) gt_cdc_inst (
    .src_clk  (1'b0),
    .src_in   ({gt_rxresetdone, gt_txresetdone, gt_powergood}),
    .dest_clk (cmac_clk),
    .dest_out ({rxresetdone_s, txresetdone_s, powergood_s})
  );

  // -----------------------------------------------------------------------
  // cmac_clk domain: timestamp, cut control, knobs, event capture
  // -----------------------------------------------------------------------
  reg [TS_W-1:0] ts;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) ts <= 0;
    else            ts <= ts + 1'b1;
  end

  // Timed cut
  reg        timed_cut;
  reg [31:0] cut_left;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      timed_cut <= 1'b0;
      cut_left  <= 0;
    end
    else if (cmd_start_cut && !timed_cut && cut_cycles != 0) begin
      timed_cut <= 1'b1;
      cut_left  <= cut_cycles;
    end
    else if (timed_cut) begin
      if (cut_left == 1) timed_cut <= 1'b0;
      cut_left <= cut_left - 1'b1;
    end
  end

  wire cut_active = timed_cut | manual_cut;
  reg  cut_active_q;
  wire cut_start   = cut_active && !cut_active_q;
  wire cut_restore = !cut_active && cut_active_q;

  // Registered CMAC status (timing isolation from the hard block)
  reg        s_status, s_aligned, s_aligned_err, s_fec_align, s_hi_ser;
  reg        s_lf, s_rf, s_ilf, s_rlf, s_hi_ber;
  reg [19:0] s_block_lock, s_synced;
  reg  [3:0] s_am_lock;
  reg        s_rx_frame, s_tx_frame;
  always @(posedge cmac_clk) begin
    s_status      <= stat_rx_status;
    s_aligned     <= stat_rx_aligned;
    s_aligned_err <= stat_rx_aligned_err;
    s_block_lock  <= stat_rx_block_lock;
    s_synced      <= stat_rx_synced;
    s_am_lock     <= stat_rx_rsfec_am_lock;
    s_fec_align   <= stat_rx_rsfec_lane_alignment_status;
    s_hi_ser      <= stat_rx_rsfec_hi_ser;
    s_lf          <= stat_rx_local_fault;
    s_rf          <= stat_rx_remote_fault;
    s_ilf         <= stat_rx_internal_local_fault;
    s_rlf         <= stat_rx_received_local_fault;
    s_hi_ber      <= stat_rx_hi_ber;
    s_rx_frame    <= rx_frame_ok;
    s_tx_frame    <= tx_frame_done;
  end

  // Sticky "first frame" flags and the TX hold
  reg rx_frame_seen, tx_frame_seen, hold_until_up;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      cut_active_q  <= 1'b0;
      rx_frame_seen <= 1'b0;
      tx_frame_seen <= 1'b0;
      hold_until_up <= 1'b0;
    end
    else begin
      cut_active_q <= cut_active;

      // Clear for the whole outage, not just at cut start: frames in flight
      // just after the cut starts would otherwise set it again (seen on hw).
      if (cut_active || !s_status) rx_frame_seen <= 1'b0;
      else if (s_rx_frame)         rx_frame_seen <= 1'b1;

      if (cut_active)      tx_frame_seen <= 1'b0;
      else if (s_tx_frame) tx_frame_seen <= 1'b1;

      if (cut_start && mode[1])              hold_until_up <= 1'b1;
      else if (!cut_active && s_status)      hold_until_up <= 1'b0;
      else if (!mode[1])                     hold_until_up <= 1'b0;
    end
  end

  reg tx_hold_r;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) tx_hold_r <= 1'b0;
    else            tx_hold_r <= (mode[0] && cut_active) || hold_until_up;
  end
  assign tx_hold = tx_hold_r;

  // CDR hold until the signal returns (MODE bit5)
  reg        s_status_q, am_any_q;
  reg        cdr_hold_lt;
  reg [31:0] cdr_left;      // release countdown, runs once the cut has ended
  reg        cdr_armed;     // countdown loaded
  wire       status_fall = s_status_q && !s_status;
  wire       am_any_rise = !am_any_q && |s_am_lock;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      s_status_q  <= 1'b0;
      am_any_q    <= 1'b0;
      cdr_hold_lt <= 1'b0;
      cdr_left    <= 0;
      cdr_armed   <= 1'b0;
    end
    else begin
      s_status_q <= s_status;
      am_any_q   <= |s_am_lock;
      if (!mode[5]) begin
        cdr_hold_lt <= 1'b0;
        cdr_armed   <= 1'b0;
      end
      else if (!cdr_hold_lt) begin
        if (cut_start || status_fall) begin
          cdr_hold_lt <= 1'b1;
          cdr_armed   <= 1'b0;
        end
      end
      else begin
        // Held: release on the first AM lock edge, or when the countdown
        // (started once no cut is active) runs out.
        if (am_any_rise && !cut_active) begin
          cdr_hold_lt <= 1'b0;
        end
        else if (!cut_active) begin
          if (!cdr_armed) begin
            cdr_armed <= 1'b1;
            cdr_left  <= cdr_hold_cycles;
            if (cdr_hold_cycles == 0) cdr_hold_lt <= 1'b0;
          end
          else if (cdr_left <= 1) begin
            cdr_hold_lt <= 1'b0;
          end
          else begin
            cdr_left <= cdr_left - 1'b1;
          end
        end
      end
    end
  end

  reg [$clog2(PULSE_CYCLES):0] rx_rst_cnt, dfe_rst_cnt;   // stretched reset pulses (below)

  // Fast watchdog (MODE bit6): RX datapath reset every WD_CYCLES while not aligned
  reg [31:0] wd_left;
  reg        wd_fire;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      wd_left <= 0;
      wd_fire <= 1'b0;
    end
    else begin
      wd_fire <= 1'b0;
      // The countdown starts after each reset pulse ends, so the period is
      // WD_CYCLES + PULSE_CYCLES and resets never merge.
      if (!mode[6] || s_aligned || wd_cycles == 0 || rx_rst_cnt != 0) begin
        wd_left <= wd_cycles;
      end
      else if (wd_left <= 1) begin
        wd_fire <= 1'b1;
        wd_left <= wd_cycles;
      end
      else begin
        wd_left <= wd_left - 1'b1;
      end
    end
  end

  // Stretched reset pulses
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      rx_rst_cnt  <= 0;
      dfe_rst_cnt <= 0;
    end
    else begin
      if (cmd_rx_reset || (cut_restore && mode[4]) || wd_fire) rx_rst_cnt <= PULSE_CYCLES;
      else if (rx_rst_cnt != 0)                     rx_rst_cnt <= rx_rst_cnt - 1'b1;
      if (cmd_dfe_reset)                            dfe_rst_cnt <= PULSE_CYCLES;
      else if (dfe_rst_cnt != 0)                    dfe_rst_cnt <= dfe_rst_cnt - 1'b1;
    end
  end
  wire rx_reset_active = (rx_rst_cnt != 0);

  // GT controls (registered)
  reg [3:0] txinhibit_r, cdrhold_r, lpmen_r, dfelpmreset_r;
  reg       rx_dp_reset_r;
  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      txinhibit_r   <= 0;
      cdrhold_r     <= 0;
      lpmen_r       <= 0;
      dfelpmreset_r <= 0;
      rx_dp_reset_r <= 1'b0;
    end
    else begin
      txinhibit_r   <= {4{cut_active}};
      cdrhold_r     <= {4{(cut_active && mode[2]) || cdr_hold_lt}};
      lpmen_r       <= {4{mode[3]}};
      dfelpmreset_r <= {4{dfe_rst_cnt != 0}};
      rx_dp_reset_r <= rx_reset_active;
    end
  end
  assign gt_txinhibit            = txinhibit_r;
  assign gt_rxcdrhold            = cdrhold_r;
  assign gt_rxlpmen              = lpmen_r;
  assign gt_rxdfelpmreset        = dfelpmreset_r;
  assign gtwiz_reset_rx_datapath = rx_dp_reset_r;

  // Event vector
  wire [EV_W-1:0] ev = {
    cdrhold_r[0],            // 23
    tx_frame_seen,           // 22
    rx_reset_active,         // 21
    &powergood_s,            // 20
    s_hi_ber,                // 19
    s_aligned_err,           // 18
    s_hi_ser,                // 17
    tx_hold_r,               // 16
    cut_active,              // 15
    rx_frame_seen,           // 14
    &txresetdone_s,          // 13
    &rxresetdone_s,          // 12
    s_rlf,                   // 11
    s_ilf,                   // 10
    s_rf,                    //  9
    s_lf,                    //  8
    s_fec_align,             //  7
    |s_am_lock,              //  6
    &s_am_lock,              //  5
    &s_synced,               //  4
    |s_block_lock,           //  3
    &s_block_lock,           //  2
    s_aligned,               //  1
    s_status                 //  0
  };

  // FIFO reset (power-up and flush), then one snapshot entry
  reg  [4:0] flush_cnt;
  wire       fifo_rst = (flush_cnt != 0);
  wire       fifo_wr_rst_busy;
  wire       fifo_full;
  reg        snapshot_pending;
  reg        overflow;
  reg [EV_W-1:0] ev_q;
  reg        fifo_wr_en;
  reg [FIFO_W-1:0] fifo_din;

  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      flush_cnt        <= 5'd31;
      snapshot_pending <= 1'b1;
      overflow         <= 1'b0;
      ev_q             <= 0;
      fifo_wr_en       <= 1'b0;
      fifo_din         <= 0;
    end
    else begin
      fifo_wr_en <= 1'b0;
      ev_q       <= ev;
      if (cmd_flush) begin
        flush_cnt        <= 5'd31;
        snapshot_pending <= 1'b1;
        overflow         <= 1'b0;
      end
      else if (flush_cnt != 0) begin
        flush_cnt <= flush_cnt - 1'b1;
      end
      else if (!fifo_wr_rst_busy) begin
        if (snapshot_pending || ((ev ^ ev_q) & ev_mask) != 0) begin
          snapshot_pending <= 1'b0;
          if (!fifo_full) begin
            fifo_wr_en <= 1'b1;
            fifo_din   <= {ts, ev};
          end
          else begin
            overflow <= 1'b1;
          end
        end
      end
    end
  end

  xpm_fifo_async #(
    .FIFO_MEMORY_TYPE    ("block"),
    .FIFO_WRITE_DEPTH    (FIFO_DEPTH),
    .WRITE_DATA_WIDTH    (FIFO_W),
    .READ_DATA_WIDTH     (FIFO_W),
    .READ_MODE           ("fwft"),
    .FIFO_READ_LATENCY   (0),
    .RD_DATA_COUNT_WIDTH (CNT_W),
    .WR_DATA_COUNT_WIDTH (CNT_W),
    .CDC_SYNC_STAGES     (3),
    .USE_ADV_FEATURES    ("0400"), // rd_data_count
    .ECC_MODE            ("no_ecc"),
    .FULL_RESET_VALUE    (1)
  ) ev_fifo_inst (
    .rst           (fifo_rst),
    .wr_clk        (cmac_clk),
    .wr_en         (fifo_wr_en),
    .din           (fifo_din),
    .full          (fifo_full),
    .wr_rst_busy   (fifo_wr_rst_busy),
    .rd_clk        (axil_aclk),
    .rd_en         (fifo_rd_en),
    .dout          (fifo_dout),
    .empty         (fifo_empty),
    .rd_data_count (fifo_rd_count),
    .rd_rst_busy   (fifo_rd_rst_busy),
    .sleep         (1'b0),
    .injectsbiterr (1'b0),
    .injectdbiterr (1'b0),
    .prog_full     (),
    .wr_data_count (),
    .overflow      (),
    .wr_ack        (),
    .almost_full   (),
    .prog_empty    (),
    .underflow     (),
    .data_valid    (),
    .almost_empty  (),
    .sbiterr       (),
    .dbiterr       ()
  );

  // Informational status back to axil_aclk
  xpm_cdc_array_single #(
    .DEST_SYNC_FF   (3),
    .INIT_SYNC_FF   (1),
    .SRC_INPUT_REG  (1),
    .WIDTH          (EV_W + 1)
  ) live_cdc_inst (
    .src_clk  (cmac_clk),
    .src_in   ({overflow, ev}),
    .dest_clk (axil_aclk),
    .dest_out ({overflow_axil, live_axil})
  );

endmodule: link_monitor
