// *************************************************************************
//
// Copyright 2020 Xilinx, Inc.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.
//
// *************************************************************************
`timescale 1ns/1ps
module cmac_subsystem #(
  parameter int CMAC_ID     = 0,
  parameter int MIN_PKT_LEN = 64,
  parameter int MAX_PKT_LEN = 1518
) (
  input          s_axil_awvalid,
  input   [31:0] s_axil_awaddr,
  output         s_axil_awready,
  input          s_axil_wvalid,
  input   [31:0] s_axil_wdata,
  output         s_axil_wready,
  output         s_axil_bvalid,
  output   [1:0] s_axil_bresp,
  input          s_axil_bready,
  input          s_axil_arvalid,
  input   [31:0] s_axil_araddr,
  output         s_axil_arready,
  output         s_axil_rvalid,
  output  [31:0] s_axil_rdata,
  output   [1:0] s_axil_rresp,
  input          s_axil_rready,

  input          s_axis_cmac_tx_tvalid,
  input  [511:0] s_axis_cmac_tx_tdata,
  input   [63:0] s_axis_cmac_tx_tkeep,
  input          s_axis_cmac_tx_tlast,
  input          s_axis_cmac_tx_tuser_err,
  output         s_axis_cmac_tx_tready,

  output         m_axis_cmac_rx_tvalid,
  output [511:0] m_axis_cmac_rx_tdata,
  output  [63:0] m_axis_cmac_rx_tkeep,
  output         m_axis_cmac_rx_tlast,
  output         m_axis_cmac_rx_tuser_err,

`ifdef __synthesis__
  input    [3:0] gt_rxp,
  input    [3:0] gt_rxn,
  output   [3:0] gt_txp,
  output   [3:0] gt_txn,
  input          gt_refclk_p,
  input          gt_refclk_n,

`ifdef __au45n__
  input          dual0_gt_ref_clk_p,
  input          dual0_gt_ref_clk_n,
  input          dual1_gt_ref_clk_p,
  input          dual1_gt_ref_clk_n,
`endif

  output         cmac_clk,
`else
  output         m_axis_cmac_tx_sim_tvalid,
  output [511:0] m_axis_cmac_tx_sim_tdata,
  output  [63:0] m_axis_cmac_tx_sim_tkeep,
  output         m_axis_cmac_tx_sim_tlast,
  output         m_axis_cmac_tx_sim_tuser_err,
  input          m_axis_cmac_tx_sim_tready,

  input          s_axis_cmac_rx_sim_tvalid,
  input  [511:0] s_axis_cmac_rx_sim_tdata,
  input   [63:0] s_axis_cmac_rx_sim_tkeep,
  input          s_axis_cmac_rx_sim_tlast,
  input          s_axis_cmac_rx_sim_tuser_err,

  output reg     cmac_clk,
`endif

  input          mod_rstn,
  output         mod_rst_done,
  input          axil_aclk
);

  wire         axil_aresetn;
  wire         cmac_rstn;

  wire         axil_cmac_awvalid;
  wire  [31:0] axil_cmac_awaddr;
  wire         axil_cmac_awready;
  wire  [31:0] axil_cmac_wdata;
  wire         axil_cmac_wvalid;
  wire         axil_cmac_wready;
  wire   [1:0] axil_cmac_bresp;
  wire         axil_cmac_bvalid;
  wire         axil_cmac_bready;
  wire  [31:0] axil_cmac_araddr;
  wire         axil_cmac_arvalid;
  wire         axil_cmac_arready;
  wire  [31:0] axil_cmac_rdata;
  wire   [1:0] axil_cmac_rresp;
  wire         axil_cmac_rvalid;
  wire         axil_cmac_rready;

  wire         axil_qsfp_awvalid;
  wire  [31:0] axil_qsfp_awaddr;
  wire         axil_qsfp_awready;
  wire  [31:0] axil_qsfp_wdata;
  wire         axil_qsfp_wvalid;
  wire         axil_qsfp_wready;
  wire   [1:0] axil_qsfp_bresp;
  wire         axil_qsfp_bvalid;
  wire         axil_qsfp_bready;
  wire  [31:0] axil_qsfp_araddr;
  wire         axil_qsfp_arvalid;
  wire         axil_qsfp_arready;
  wire  [31:0] axil_qsfp_rdata;
  wire   [1:0] axil_qsfp_rresp;
  wire         axil_qsfp_rvalid;
  wire         axil_qsfp_rready;

  wire         axis_cmac_tx_tvalid;
  wire [511:0] axis_cmac_tx_tdata;
  wire  [63:0] axis_cmac_tx_tkeep;
  wire         axis_cmac_tx_tlast;
  wire         axis_cmac_tx_tuser_err;
  wire         axis_cmac_tx_tready;

  wire         axis_cmac_rx_tvalid;
  wire [511:0] axis_cmac_rx_tdata;
  wire  [63:0] axis_cmac_rx_tkeep;
  wire         axis_cmac_rx_tlast;
  wire         axis_cmac_rx_tuser_err;

  // link_monitor taps and controls
  wire         mon_rx_status;
  wire         mon_rx_aligned;
  wire         mon_rx_aligned_err;
  wire  [19:0] mon_rx_block_lock;
  wire  [19:0] mon_rx_synced;
  wire   [3:0] mon_rsfec_am_lock;
  wire         mon_rsfec_lane_align;
  wire         mon_rsfec_hi_ser;
  wire         mon_rx_local_fault;
  wire         mon_rx_remote_fault;
  wire         mon_rx_internal_local_fault;
  wire         mon_rx_received_local_fault;
  wire         mon_rx_hi_ber;
  wire   [3:0] mon_gt_rxresetdone;
  wire   [3:0] mon_gt_txresetdone;
  wire   [3:0] mon_gt_powergood;
  wire   [3:0] ctl_gt_txinhibit;
  wire   [3:0] ctl_gt_rxcdrhold;
  wire   [3:0] ctl_gt_rxlpmen;
  wire   [3:0] ctl_gt_rxdfelpmreset;
  wire         ctl_gtwiz_reset_rx_datapath;
  wire         tx_hold;

  // TX hold (experiment 2): stop accepting new packets from the shell while
  // tx_hold is set. Only applied between packets, so the CMAC never sees a
  // packet stall midway (which it would flag as a TX underflow).
  reg          tx_in_pkt;
  wire         tx_gate = tx_hold && !tx_in_pkt;
  wire         gated_tx_tvalid = s_axis_cmac_tx_tvalid && !tx_gate;
  wire         gated_tx_tready;

  always @(posedge cmac_clk) begin
    if (!cmac_rstn) begin
      tx_in_pkt <= 1'b0;
    end
    else if (gated_tx_tvalid && gated_tx_tready) begin
      tx_in_pkt <= !s_axis_cmac_tx_tlast;
    end
  end

  assign s_axis_cmac_tx_tready = gated_tx_tready && !tx_gate;

  // Reset is clocked by the 125MHz AXI-Lite clock
  generic_reset #(
    .NUM_INPUT_CLK  (2),
    .RESET_DURATION (100)
  ) reset_inst (
    .mod_rstn     (mod_rstn),
    .mod_rst_done (mod_rst_done),
    .clk          ({cmac_clk, axil_aclk}),
    .rstn         ({cmac_rstn, axil_aresetn})
  );

  cmac_subsystem_address_map address_map_inst (
    .s_axil_awvalid      (s_axil_awvalid),
    .s_axil_awaddr       (s_axil_awaddr),
    .s_axil_awready      (s_axil_awready),
    .s_axil_wvalid       (s_axil_wvalid),
    .s_axil_wdata        (s_axil_wdata),
    .s_axil_wready       (s_axil_wready),
    .s_axil_bvalid       (s_axil_bvalid),
    .s_axil_bresp        (s_axil_bresp),
    .s_axil_bready       (s_axil_bready),
    .s_axil_arvalid      (s_axil_arvalid),
    .s_axil_araddr       (s_axil_araddr),
    .s_axil_arready      (s_axil_arready),
    .s_axil_rvalid       (s_axil_rvalid),
    .s_axil_rdata        (s_axil_rdata),
    .s_axil_rresp        (s_axil_rresp),
    .s_axil_rready       (s_axil_rready),

    .m_axil_cmac_awvalid (axil_cmac_awvalid),
    .m_axil_cmac_awaddr  (axil_cmac_awaddr),
    .m_axil_cmac_awready (axil_cmac_awready),
    .m_axil_cmac_wvalid  (axil_cmac_wvalid),
    .m_axil_cmac_wdata   (axil_cmac_wdata),
    .m_axil_cmac_wready  (axil_cmac_wready),
    .m_axil_cmac_bvalid  (axil_cmac_bvalid),
    .m_axil_cmac_bresp   (axil_cmac_bresp),
    .m_axil_cmac_bready  (axil_cmac_bready),
    .m_axil_cmac_arvalid (axil_cmac_arvalid),
    .m_axil_cmac_araddr  (axil_cmac_araddr),
    .m_axil_cmac_arready (axil_cmac_arready),
    .m_axil_cmac_rvalid  (axil_cmac_rvalid),
    .m_axil_cmac_rdata   (axil_cmac_rdata),
    .m_axil_cmac_rresp   (axil_cmac_rresp),
    .m_axil_cmac_rready  (axil_cmac_rready),

    .m_axil_qsfp_awvalid (axil_qsfp_awvalid),
    .m_axil_qsfp_awaddr  (axil_qsfp_awaddr),
    .m_axil_qsfp_awready (axil_qsfp_awready),
    .m_axil_qsfp_wvalid  (axil_qsfp_wvalid),
    .m_axil_qsfp_wdata   (axil_qsfp_wdata),
    .m_axil_qsfp_wready  (axil_qsfp_wready),
    .m_axil_qsfp_bvalid  (axil_qsfp_bvalid),
    .m_axil_qsfp_bresp   (axil_qsfp_bresp),
    .m_axil_qsfp_bready  (axil_qsfp_bready),
    .m_axil_qsfp_arvalid (axil_qsfp_arvalid),
    .m_axil_qsfp_araddr  (axil_qsfp_araddr),
    .m_axil_qsfp_arready (axil_qsfp_arready),
    .m_axil_qsfp_rvalid  (axil_qsfp_rvalid),
    .m_axil_qsfp_rdata   (axil_qsfp_rdata),
    .m_axil_qsfp_rresp   (axil_qsfp_rresp),
    .m_axil_qsfp_rready  (axil_qsfp_rready),

    .aclk                (axil_aclk),
    .aresetn             (axil_aresetn)
  );

  // Link-recovery monitor and cut control, in the window that held a
  // placeholder QSFP28 register block (CMAC base + 0x2000)
  link_monitor link_monitor_inst (
    .s_axil_awvalid                      (axil_qsfp_awvalid),
    .s_axil_awaddr                       (axil_qsfp_awaddr),
    .s_axil_awready                      (axil_qsfp_awready),
    .s_axil_wvalid                       (axil_qsfp_wvalid),
    .s_axil_wdata                        (axil_qsfp_wdata),
    .s_axil_wready                       (axil_qsfp_wready),
    .s_axil_bvalid                       (axil_qsfp_bvalid),
    .s_axil_bresp                        (axil_qsfp_bresp),
    .s_axil_bready                       (axil_qsfp_bready),
    .s_axil_arvalid                      (axil_qsfp_arvalid),
    .s_axil_araddr                       (axil_qsfp_araddr),
    .s_axil_arready                      (axil_qsfp_arready),
    .s_axil_rvalid                       (axil_qsfp_rvalid),
    .s_axil_rdata                        (axil_qsfp_rdata),
    .s_axil_rresp                        (axil_qsfp_rresp),
    .s_axil_rready                       (axil_qsfp_rready),

    .stat_rx_status                      (mon_rx_status),
    .stat_rx_aligned                     (mon_rx_aligned),
    .stat_rx_aligned_err                 (mon_rx_aligned_err),
    .stat_rx_block_lock                  (mon_rx_block_lock),
    .stat_rx_synced                      (mon_rx_synced),
    .stat_rx_rsfec_am_lock               (mon_rsfec_am_lock),
    .stat_rx_rsfec_lane_alignment_status (mon_rsfec_lane_align),
    .stat_rx_rsfec_hi_ser                (mon_rsfec_hi_ser),
    .stat_rx_local_fault                 (mon_rx_local_fault),
    .stat_rx_remote_fault                (mon_rx_remote_fault),
    .stat_rx_internal_local_fault        (mon_rx_internal_local_fault),
    .stat_rx_received_local_fault        (mon_rx_received_local_fault),
    .stat_rx_hi_ber                      (mon_rx_hi_ber),
    .rx_frame_ok                         (axis_cmac_rx_tvalid && axis_cmac_rx_tlast && !axis_cmac_rx_tuser_err),
    .tx_frame_done                       (axis_cmac_tx_tvalid && axis_cmac_tx_tready && axis_cmac_tx_tlast),

    .gt_rxresetdone                      (mon_gt_rxresetdone),
    .gt_txresetdone                      (mon_gt_txresetdone),
    .gt_powergood                        (mon_gt_powergood),

    .gt_txinhibit                        (ctl_gt_txinhibit),
    .gt_rxcdrhold                        (ctl_gt_rxcdrhold),
    .gt_rxlpmen                          (ctl_gt_rxlpmen),
    .gt_rxdfelpmreset                    (ctl_gt_rxdfelpmreset),
    .gtwiz_reset_rx_datapath             (ctl_gtwiz_reset_rx_datapath),
    .tx_hold                             (tx_hold),

    .cmac_clk                            (cmac_clk),
    .cmac_rstn                           (cmac_rstn),
    .axil_aclk                           (axil_aclk),
    .axil_aresetn                        (axil_aresetn)
  );

  axi_stream_register_slice #(
    .TDATA_W (512),
    .TUSER_W (1),
    .MODE    ("full")
  ) tx_slice_inst (
    .s_axis_tvalid (gated_tx_tvalid),
    .s_axis_tdata  (s_axis_cmac_tx_tdata),
    .s_axis_tkeep  (s_axis_cmac_tx_tkeep),
    .s_axis_tlast  (s_axis_cmac_tx_tlast),
    .s_axis_tid    (0),
    .s_axis_tdest  (0),
    .s_axis_tuser  (s_axis_cmac_tx_tuser_err),
    .s_axis_tready (gated_tx_tready),

    .m_axis_tvalid (axis_cmac_tx_tvalid),
    .m_axis_tdata  (axis_cmac_tx_tdata),
    .m_axis_tkeep  (axis_cmac_tx_tkeep),
    .m_axis_tlast  (axis_cmac_tx_tlast),
    .m_axis_tid    (),
    .m_axis_tdest  (),
    .m_axis_tuser  (axis_cmac_tx_tuser_err),
    .m_axis_tready (axis_cmac_tx_tready),

    .aclk          (cmac_clk),
    .aresetn       (cmac_rstn)
  );

  axi_stream_register_slice #(
    .TDATA_W (512),
    .TUSER_W (1),
    .MODE    ("full")
  ) rx_slice_inst (
    .s_axis_tvalid (axis_cmac_rx_tvalid),
    .s_axis_tdata  (axis_cmac_rx_tdata),
    .s_axis_tkeep  (axis_cmac_rx_tkeep),
    .s_axis_tlast  (axis_cmac_rx_tlast),
    .s_axis_tid    (0),
    .s_axis_tdest  (0),
    .s_axis_tuser  (axis_cmac_rx_tuser_err),
    .s_axis_tready (),

    .m_axis_tvalid (m_axis_cmac_rx_tvalid),
    .m_axis_tdata  (m_axis_cmac_rx_tdata),
    .m_axis_tkeep  (m_axis_cmac_rx_tkeep),
    .m_axis_tlast  (m_axis_cmac_rx_tlast),
    .m_axis_tid    (),
    .m_axis_tdest  (),
    .m_axis_tuser  (m_axis_cmac_rx_tuser_err),
    .m_axis_tready (1'b1),

    .aclk          (cmac_clk),
    .aresetn       (cmac_rstn)
  );

`ifdef __synthesis__
  cmac_subsystem_cmac_wrapper #(
    .CMAC_ID (CMAC_ID)
  ) cmac_wrapper_inst (
    .gt_rxp              (gt_rxp),
    .gt_rxn              (gt_rxn),
    .gt_txp              (gt_txp),
    .gt_txn              (gt_txn),

`ifdef __au45n__
    .dual0_gt_ref_clk_p (dual0_gt_ref_clk_p),
    .dual0_gt_ref_clk_n (dual0_gt_ref_clk_n),
    .dual1_gt_ref_clk_p (dual1_gt_ref_clk_p),
    .dual1_gt_ref_clk_n (dual1_gt_ref_clk_n),
`endif

    .s_axil_awaddr       (axil_cmac_awaddr),
    .s_axil_awvalid      (axil_cmac_awvalid),
    .s_axil_awready      (axil_cmac_awready),
    .s_axil_wdata        (axil_cmac_wdata),
    .s_axil_wvalid       (axil_cmac_wvalid),
    .s_axil_wready       (axil_cmac_wready),
    .s_axil_bresp        (axil_cmac_bresp),
    .s_axil_bvalid       (axil_cmac_bvalid),
    .s_axil_bready       (axil_cmac_bready),
    .s_axil_araddr       (axil_cmac_araddr),
    .s_axil_arvalid      (axil_cmac_arvalid),
    .s_axil_arready      (axil_cmac_arready),
    .s_axil_rdata        (axil_cmac_rdata),
    .s_axil_rresp        (axil_cmac_rresp),
    .s_axil_rvalid       (axil_cmac_rvalid),
    .s_axil_rready       (axil_cmac_rready),

    .s_axis_tx_tvalid    (axis_cmac_tx_tvalid),
    .s_axis_tx_tdata     (axis_cmac_tx_tdata),
    .s_axis_tx_tkeep     (axis_cmac_tx_tkeep),
    .s_axis_tx_tlast     (axis_cmac_tx_tlast),
    .s_axis_tx_tuser_err (axis_cmac_tx_tuser_err),
    .s_axis_tx_tready    (axis_cmac_tx_tready),

    .m_axis_rx_tvalid    (axis_cmac_rx_tvalid),
    .m_axis_rx_tdata     (axis_cmac_rx_tdata),
    .m_axis_rx_tkeep     (axis_cmac_rx_tkeep),
    .m_axis_rx_tlast     (axis_cmac_rx_tlast),
    .m_axis_rx_tuser_err (axis_cmac_rx_tuser_err),

    .gt_refclk_p         (gt_refclk_p),
    .gt_refclk_n         (gt_refclk_n),
    .cmac_clk            (cmac_clk),
    .cmac_sys_reset      (~axil_aresetn),

    .mon_rx_status               (mon_rx_status),
    .mon_rx_aligned              (mon_rx_aligned),
    .mon_rx_aligned_err          (mon_rx_aligned_err),
    .mon_rx_block_lock           (mon_rx_block_lock),
    .mon_rx_synced               (mon_rx_synced),
    .mon_rsfec_am_lock           (mon_rsfec_am_lock),
    .mon_rsfec_lane_align        (mon_rsfec_lane_align),
    .mon_rsfec_hi_ser            (mon_rsfec_hi_ser),
    .mon_rx_local_fault          (mon_rx_local_fault),
    .mon_rx_remote_fault         (mon_rx_remote_fault),
    .mon_rx_internal_local_fault (mon_rx_internal_local_fault),
    .mon_rx_received_local_fault (mon_rx_received_local_fault),
    .mon_rx_hi_ber               (mon_rx_hi_ber),
    .mon_gt_rxresetdone          (mon_gt_rxresetdone),
    .mon_gt_txresetdone          (mon_gt_txresetdone),
    .mon_gt_powergood            (mon_gt_powergood),

    .ctl_gt_txinhibit            (ctl_gt_txinhibit),
    .ctl_gt_rxcdrhold            (ctl_gt_rxcdrhold),
    .ctl_gt_rxlpmen              (ctl_gt_rxlpmen),
    .ctl_gt_rxdfelpmreset        (ctl_gt_rxdfelpmreset),
    .ctl_gtwiz_reset_rx_datapath (ctl_gtwiz_reset_rx_datapath),

    .axil_aclk           (axil_aclk)
  );
`else // !`ifdef __synthesis__
  generate begin: cmac_sim
    if (CMAC_ID == 0) begin
      initial begin
        cmac_clk = 1'b1;
        forever #1552ps cmac_clk = ~cmac_clk;
      end
    end
    else begin
      initial begin
        // Assume a random phase shift with CMAC-0 clock 
        cmac_clk = 1'b0;
        #(1ps * ($urandom % 3103));
        cmac_clk = 1'b1;
        forever #1552ps cmac_clk = ~cmac_clk;
      end
    end

    // CMAC registers do not exist in simulation
    axi_lite_slave #(
      .REG_ADDR_W (13),
      .REG_PREFIX (16'hC000 + (CMAC_ID << 8)) // C000 -> CMAC0, C100 -> CMAC1
    ) cmac_reg_inst (
      .s_axil_awvalid (axil_cmac_awvalid),
      .s_axil_awaddr  (axil_cmac_awaddr),
      .s_axil_awready (axil_cmac_awready),
      .s_axil_wvalid  (axil_cmac_wvalid),
      .s_axil_wdata   (axil_cmac_wdata),
      .s_axil_wready  (axil_cmac_wready),
      .s_axil_bvalid  (axil_cmac_bvalid),
      .s_axil_bresp   (axil_cmac_bresp),
      .s_axil_bready  (axil_cmac_bready),
      .s_axil_arvalid (axil_cmac_arvalid),
      .s_axil_araddr  (axil_cmac_araddr),
      .s_axil_arready (axil_cmac_arready),
      .s_axil_rvalid  (axil_cmac_rvalid),
      .s_axil_rdata   (axil_cmac_rdata),
      .s_axil_rresp   (axil_cmac_rresp),
      .s_axil_rready  (axil_cmac_rready),

      .aclk           (axil_aclk),
      .aresetn        (axil_aresetn)
    );
  end: cmac_sim
  endgenerate

  assign m_axis_cmac_tx_sim_tvalid    = axis_cmac_tx_tvalid;
  assign m_axis_cmac_tx_sim_tdata     = axis_cmac_tx_tdata;
  assign m_axis_cmac_tx_sim_tkeep     = axis_cmac_tx_tkeep;
  assign m_axis_cmac_tx_sim_tlast     = axis_cmac_tx_tlast;
  assign m_axis_cmac_tx_sim_tuser_err = axis_cmac_tx_tuser_err;
  assign axis_cmac_tx_tready          = m_axis_cmac_tx_sim_tready;

  assign axis_cmac_rx_tvalid          = s_axis_cmac_rx_sim_tvalid;
  assign axis_cmac_rx_tdata           = s_axis_cmac_rx_sim_tdata;
  assign axis_cmac_rx_tkeep           = s_axis_cmac_rx_sim_tkeep;
  assign axis_cmac_rx_tlast           = s_axis_cmac_rx_sim_tlast;
  assign axis_cmac_rx_tuser_err       = s_axis_cmac_rx_sim_tuser_err;

  // No CMAC in simulation: report a healthy, aligned link
  assign mon_rx_status                = 1'b1;
  assign mon_rx_aligned               = 1'b1;
  assign mon_rx_aligned_err           = 1'b0;
  assign mon_rx_block_lock            = 20'hFFFFF;
  assign mon_rx_synced                = 20'hFFFFF;
  assign mon_rsfec_am_lock            = 4'hF;
  assign mon_rsfec_lane_align         = 1'b1;
  assign mon_rsfec_hi_ser             = 1'b0;
  assign mon_rx_local_fault           = 1'b0;
  assign mon_rx_remote_fault          = 1'b0;
  assign mon_rx_internal_local_fault  = 1'b0;
  assign mon_rx_received_local_fault  = 1'b0;
  assign mon_rx_hi_ber                = 1'b0;
  assign mon_gt_rxresetdone           = 4'hF;
  assign mon_gt_txresetdone           = 4'hF;
  assign mon_gt_powergood             = 4'hF;
`endif

endmodule: cmac_subsystem
