# BF3 PDDR register: field reference

Extracted from NVIDIA's open-source register database in the mstflint repository (github.com/Mellanox/mstflint, commit 7bc7293, file `tools_layouts/adb/prm/hca/ext/register_access_table.adb`). Descriptions are NVIDIA's, lightly cleaned. The BF3 runs mstflint 4.21, so a few fields may differ.

Page numbers (`page_select`): 0 Operational info, 1 Troubleshooting info, 2 Phy info, 3 Module info, 6 Link down info, 8 Link up info, 9 Module latched flags, 0xb Link partner info, 0xe CPO module info, 0xf Link health / FEC measure, 0x10 APSU info.

Offsets are within the page; in `mstreg` output add 0x8 (the page data starts at byte 8 of the register).

## Page 0: Operational info

| Field | Offset.bit | Bits | Meaning |
|---|---|---|---|
| `neg_mode_active` | 0x0.16 | 4 | 0: protocol_was_not_negotiated - (force mode); 1: MLPN_rev0_negotiated; 2: CL73_Ethernet_negotiated; 3: Protocol_according_to_Parallel_detect - (remote port in force mode); 4: Standard_IB_negotiated |
| `proto_active` | 0x0.20 | 4 | Active protocol:Bit 0: InfiniBandBit 2: EthernetBit 3: NVLink |
| `resilink_fec_ind` | 0x0.28 | 1 | Valid only for resilink link is operational, otherwise ignored.When cleared, fec_mode_active will represent the Ethernet equivalent FEC of the resilink protocol.When set, fec_mode_active will represent the Resilink FEC protocol |
| `ib_phy_fsm_state` | 0x4.8 | 8 | FW IB state machine:0x; 0: IB_AN_FSM_DISABLED0x; 1: IB_AN_FSM_INITIALY0x; 2: IB_AN_FSM_RCVR_CFG0x; 3: IB_AN_FSM_CFG_TEST0x; 4: IB_AN_FSM_WAIT_RMT_TEST0x; 5: IB_AN_FSM_WAIT_CFG_ENHANCED0x; 6: IB_AN_FSM_CFG_IDLE0x; 7: IB_AN_FSM_LINK_UP0x; 8: IB_AN_FSM_POLLING |
| `eth_an_fsm_state` | 0x4.16 | 8 | Ethernet (CL73) Auto-negotiation FSM state:0x; 0: ETH_AN_FSM_ENABLE0x; 1: ETH_AN_FSM_XMIT_DISABLE0x; 2: ETH_AN_FSM_ABILITY_DETECT0x; 3: ETH_AN_FSM_ACK_DETECT0x; 4: ETH_AN_FSM_COMPLETE_ACK0x; 5: ETH_AN_FSM_AN_GOOD_CHECK0x; 6: ETH_AN_FSM_AN_GOOD0x; 7: ETH_AN_FSM_NEXT_PAGE_WAIT |
| `phy_mngr_fsm_state` | 0x4.24 | 8 | FW Phy Manager FSM state:0: Disabled; 1: Open_port; 2: Polling; 3: Active; 4: Close_port; 5: Phy_up; 6: Sleep; 7: Rx_disable; 8: Signal_detect; 9: Receiver_detect; 10: Sync_peer; 11: Negotiation; 12: Training; 13: SubFSM_active; 14: Protocol_Detect; 15: Unkown; 16: Reserved; 17: Waiting_state |
| `phy_manager_link_enabled` | 0x8.0 | 32 | For IB: PDDR - Phy Manager Link Enabled IB LayoutFor Ethernet: PDDR - Phy Manager Link Enabled Eth LayoutFor NVLink: PDDR - Phy Manager Link Enable NVLink Layout |
| `core_to_phy_link_enabled` | 0xc.0 | 32 | For IB: PDDR - Core2phy Link Enabled IB LayoutFor Ethernet: PDDR - Core2phy Link Enabled Eth LayoutFor NVLink: PDDR - Core2phy Link Enabled NVLink Layout |
| `cable_proto_cap` | 0x10.0 | 32 | For IB: PDDR - Cable Cap IB LayoutFor Ethernet: PDDR - Cable Cap Eth LayoutFor NVLink: PDDR - Cable Cap NVLink Layout |
| `link_active` | 0x14.0 | 32 | For IB: PDDR - Link Active IB LayoutFor Ethernet: PDDR - Link Active Eth LayoutFor NVLink: PDDR - Link Active NVLink Layout |
| `loopback_mode` | 0x18.0 | 18 | 0: No_loopback_active; 1: Phy_remote_loopback; 2: Phy_local_loopback -When set the port's egress traffic is looped back to the receiver and the port transmitter is disabled.4: External_local_loopback -Enables the port's transmitter to link with the port's receiver using an external loopback connector. |
| `pri_or_sec` | 0x18.14 | 2 | Indicates for Mode B links if the port was chosen as primary or secondary during linkup.0: Not_supported_or_not_chosen_yet.1: Primary; 2: Secondary |
| `fec_mode_request` | 0x1c.0 | 22 | FEC mode request.See . |
| `fec_mode_active` | 0x1c.16 | 22 | FEC mode active; 0: No_FEC1: Firecode_FEC2: Standard_RS_FEC - RS(528,514); 3: Standard_LL_RS_FEC - RS(271,257); 4: Interleaved_Quad_RS_FEC - (544,514)   Quad_KP4_FEC5: Interleaved_Quad_RS_FEC_PLR - 546,516) Quad_KP4_FEC6: Interleaved_Standard_RS-FEC - (544,514); 7: Standard_RS_KP4_FEC - (544,514); 8: Interleaved_Octet_RS_FEC_PLR -(546,516) Octet_KP4_FEC9: Ethernet_Consortium_LL_50G_RS_FEC- (272,257+1); 10: Interleaved_Ethernet_Consortium_LL_50G_RS_FEC - (272,257+1); 11: Interleaved_Standard_RS_FEC_PLR - (544,514); 12: RS-FEC - (544,514) + PLR- [Internal]13: LL-FEC - (271,257) + PLR- [Internal]14: Ethernet_Consortium_LL_50G_RS_FEC_PLR - (272,257+1) [Internal]15: Interleaved_Ethernet_Consortium_LL_50G_RS_FEC_PLR - (272,257+1) [Internal]16: Interleaved_Double_RS_Half_KP4_FEC_PLR - (288,258); 17: Interleaved_Quad_RS_Half_KP4_FEC_PLR - (288,258); 18: Interleaved_Octet_RS_Half_KP4_FEC_PLR - (288,258) |
| `eth_100g_fec_support` | 0x20.0 | 4 | FEC 100G (25Gb/s per lane) supported FEC include override masking, should reflect current phy configuration after link is upBit 0 - No FECBit 2 - Standard RS-FEC - RS(528,514) |
| `eth_25g_50g_fec_support` | 0x20.4 | 4 | FEC 25G/50G (25Gb/s per lane) supported FEC include override masking, should reflect current phy configuration after link is upBit 0 - No FECBit 1 - Firecode FECBit 2 - Standard RS-FEC - RS(528,514) |
| `profile_fec_in_use` | 0x20.16 | 22 | The profile that has been selected:Bit 0 - IB spec / legacy (See profiles description)Bit 1 - internal ports (Backplane)Bit 2 - Passive copper - ShortBit 3 - Passive copper - MediumBit 4 - Passive copper - LongBit 5 - Active optics / copper short reach (<20m)Bit 6 - Optics long reach (>20m)Bit 7 - NO-FECBit 8 - FEC-ON |
| `pd_link_enabled` | 0x24.0 | 32 | For IB: PDDR - Parallel Detect Link Enabled IB LayoutFor Ethernet: PDDR - Parallel Detect Link Enabled Eth Layout |
| `phy_hst_link_enabled` | 0x28.0 | 32 | For IB: PDDR - HST Link Enabled IB LayoutFor Ethernet: PDDR - HST Link Enabled Eth LayoutFor NVLink: PDDR - HST Link Enabled NVLink Layout |
| `eth_an_link_enabled` | 0x2c.0 | 32 | PDDR - ETH AN Link Enabled Eth Layout |
| `link_health` | 0x38.0 | 4 | Aggregated sticky link health status for the port.0: disabled - not supported or no metric associated; 1: attention - one or more associated metrics crossed a threshold (sticky); 2: healthy - at least one metric is active and none have crossed a threshold; 3: not_monitored - physical link is not up, FW is not evaluating metrics |
| `attention_trigger` | 0x38.5 | 8 | The metric type that caused the link health status to transition to Attention. Valid only when link_health = 1 (Attention).0: N/A — no trigger active/supported or not enabled; 1: PLR_Tx_BW_Loss; 2: Recovery_BW_Loss; 3: Effective_BER4: symbol_error_count; 5: Raw_BER6: PLR_Rx_BW_Loss; 7: Port_total_BW_Loss; 8: Link_down_count; 9: Symbol_BERNote: The field will be cleared when a new link-up flow is initiated or on a link_health_clear command. |
| `attention_trigger_metric` | 0x38.13 | 7 | The index of the metric that caused the link health status to transition to Attention. Valid only when link_health = 1 (Attention).0: N/A — no trigger active/supported or not enabled; 1: metric; 12: metric; 23: metric; 34: metric; 45: metric; 56: metric; 67: metric; 78: metric; 89: metric; 910: metric; 1011: metric; 1112: metric; 1213: metric; 1314: metric; 1415: metric15Note: The field will be cleared when a new link-up flow is initiated or on a link_health_clear command. |
| `link_health_config_changed` | 0x38.20 | 1 | Indicates whether the current Attention state reflects the current or a previously modified link health metrics configuration. Valid only when link_health = 1 (Attention).0: Attention reflects a threshold crossing under the current configuration; 1: Attention was triggered under a previous configuration; one or more associated metric parameters have since been modifiedNote: The field will be cleared when a new link-up flow is initiated or on a link_health_clear command. |
| `test_mode_fsm_state` | 0x38.24 | 8 | Test mode FSM state exposure is supported only if PCAM.feature_cap_mask bit 120 is set.Mode B links test mode FSM0: Disable - this state is shared by Mode A links and Mode B links test mode FSM1: Open_lane; 2: Idle_mode_b; 3: Close_lane- Mode A links test mode FSM4: Receiver_detect; 5: Idle_mode_a; 6: Signal_detect; 7: Auto_fix_reversal_polarity; 8: Tuning_in_progress |
| `local_host_class` | 0x3c.0 | 3 | Local host class - Insertion loss; 0: Unspecified; 1: Host nominal (HN) - 4.45 to 13.95 dB2: Host low (HL) - 4.45 to 8.95 dB3: Host high (HH) - 4.55 to 18.5 dB4-7: Reserved |
| `remote_host_class` | 0x3c.4 | 3 | Remote host class - Insertion loss; 0: Unspecified; 1: Host nominal (HN) - 4.45 to 13.95 dB2: Host low (HL) - 4.45 to 8.95 dB3: Host high (HH) - 4.55 to 18.5 dB4-7: Reserved |
| `channel_diff_loss` | 0x3c.8 | 5 | Channel differential loss in dB. The highest loss between receivers and transmitters. |

## Page 2: Phy info

| Field | Offset.bit | Bits | Meaning |
|---|---|---|---|
| `port_notifications` | 0x0.0 | 8 | Port notifications bit maskBit 0 - Link partner advertised capabilitiesBit 1 - Speed degradation |
| `negotiation_mask` | 0x0.8 | 8 | Bit 0: eth_base_pageBit 1: ib_base_pageBit 2: ib_base_page_rev; 2 - XDR onwardsBit 3: ConsortiumBit 4: MLPN_rev0Bit 5: MLPN_rev1Bit 6: NLPN_rev2 |
| `remote_device_type` | 0x0.24 | 8 | Remote device type:0 - Unknown (3rd party, Force, legacy MLPN); 1 - CX42 - CX4_LX3 - CX54 - CX5_LX5 - CX66 - CX6_LX7 - CX6_DX8 - CX79 - Bluefield-210 - CX811 - Bluefield-312 - CX913 - CX1014-99 Reserved; 100 - SwitchIB101 - Spectrum; 102 - SwitchIB-2103 - Quantum; 104 - Spectrum-2105 - Spectrum-3106 - Quantum-2107 - Spectrum-4108 -Quantum-3109 - NVLink6 Switch; 110 - Spectrum-5111 - Spectrum-6112 - NVLink7 Switch; 113 - NVLink8 Switch; 114 - Spectrum-7115-199 -Reserved; 200 - GB100 (OR 102/200); 201 - GR100202 - GR150203 - Feinmann; 204 - GB10 - fusion; 205 - Rubin - fusion206-255 - Reserved |
| `lp_ib_revision` | 0x4.0 | 8 | Link partner IB TS revision |
| `ib_revision` | 0x4.8 | 8 | IB TS revision |
| `num_of_negotiation_attempts` | 0x4.16 | 22 | Negotiation attempt counter |
| `phy_manager_disable_mask` | 0x8.0 | 36 | Phy manager disable bit mask:Bit 0 - Module not present (module absence/cage power off)Bit 1 - PAOS commandBit 2 - MAD IB PortInfo down commandBit 3 - Long range cable (Non Mellanox)Bit 4 - Verification commandBit 5 - ekey commandBit 6 - High power - cable require higher power than allowed.Bit 7 - Unknown Identifier (Module)Bit 8 - PAOS up onceBit 9 - Stamping failureBit 10 - Calibration not doneBit 11 - Module LockingBit 12 - Cable lockingBit 13 - Power budget exceededBit 14 - Interrupt Event / Module TempBit 15 - TEC flow / module bring up issueBit 17 - SerDes task abort failedBit 18 - Default state is disable |
| `hw_link_phy_state` | 0x8.24 | 8 | IBP HW FSM Reflected State:0x; 10: sleeping_delay0x; 11: sleeping_quiet0x; 20: polling_active0x; 21: polling_quiet0x; 30: disable0x; 31: update_retimer0x; 40: config_debounce0x; 41: config_receiver0x; 42: config_wait_remote0x; 43: config_tx_reverse_lanes0x; 44: config_enhanced0x; 45: config_test0x; 46: confg_wait_remote_test0x; 47: config_wait_cfg_enhanced0x; 48: config_idle0x; 50: linkup0x; 51: Linkup_Tx_Idle0x; 52: Linkup_Tx_Empty-Recovery0x; 60: recover_retrain0x; 61: recover_wait_remote0x; 62: recover_idle0x; 63: Local_down_cmd0x; 64: Remote_down_cmd0x; 65: uphy_recovery_send_ts10x; 66: uphy_recovery_send_pam20x; 67: uphy_recovery_send_pam40x; 68: uphy_recovery_peq0x; 70: test- Force Modes0x; 80: Force_send_ts; 1 - command may be given only on disable state0x; 90: Force_send_ts20xA0: Force_Sent_Idle0xB0: Force_send_ts_Mlnx0xC0: Force_send_ts30xD0: Force_LinkUp- L10xE0: Go_To_Quiet0xE1: Retimer_Align0xE2: Quiet_Entry0xE3: Quiet0xE4: Wake0xE5: Wake_Tx_Sleep00xE6: Send_Announce0xE7: Tx_HS0xE8: Wait_For_Cdr_Lock |
| `pcs_phy_state` | 0xc.0 | 32 | PCS HW state:Bits 0-7: Block lock (one bit per lane)Bits 8-15: AM lock (one bit per lane)Bits 16-23: FEC lock (one bit per lane)Bits 24: Align_statusBits 25: Hi_BERBits 26: Hi_SER |
| `lp_proto_enabled` | 0x10.0 | 32 | IB ports:Link partner advertised speeds (first TS3)See ib_link_speed_enabled encoding.Ethernet ports:Link partner advertised Ethernet protocols active state: see PTYS.lp_advertise |
| `lp_fec_mode_request` | 0x14.0 | 22 | Reserved when negotiation wasn't performed according to port_notifications.Link partner advertised capabilities value.Advertised link partner FEC mode request |
| `lp_fec_mode_support` | 0x14.16 | 22 | Reserved when negotiation wasn't performed according to port_notifications.Link partner advertised capabilities value.Advertised link partner FEC mode supportBit 0 - No FECBit 1 - Firecode FECBit 2 - Standard RS-FEC - RS(528,514)Bit 3 - Standard LL RS-FEC - RS(271,257)Bit 4 - Mellanox Strong RS-FEC - RS(277,257)Bit 5 - Mellanox LL RS-FEC - RS(163,155)Bit 6 - ReservedBit 7 - Standard RS-FEC (544,514)Bit 8 - Zero Latency FECBit 12 - RS-FEC (544,514) + PLRBit 13 - LL-FEC (271,257) + PLR |
| `ib_last_link_down_reason` | 0x18.0 | 32 | Bit 0 - heartbeat_ack_receivedBit 1 - heartbeat_send_receivedBit 2 - heartbeat_errBit 3 - tx_width_reduction_done_1xBit 4 - tx_width_reduction_done_fullBit 5 - rx_width_reduction_done_1xBit 6 - rx_width_reduction_done_fullBit 7 - width_reduction_timeoutBit 8 - ibl_link_retrainBit 9 - rx_comskp_timeoutBit 10 - fifo_full_errBit 11 - ts_at_linkupBit 12 - minor_threshold_reachedBit 13 - link_failBit 14 - rx_eb_full_rBit 15 - rx_8_10_lane_errBit 16 - llr_link_retrain_setBit 17 - fc_timeoutBit 18 - phy_errorBit 19 - lli_errBit 20 - excessive_buffer_errBit 21 - remote_initBit 22 - plr_retry_expiredBit 23 - port_didnt_exit_plr_syncBit 24 - eq_failedBits 31-24 - Reserved |
| `eth_last_link_down_lane` | 0x1c.24 | 32 | Bit 0 - block_lock_failedBit 1 - skip_detectedBit 2 - fec_sync_failedBit 3 - fec_block_syncBit 4 - fec_block_sync_lost |
| `speed_deg_db` | 0x24.0 | 32 | Bit 0 - Speed degradation database ValidBit 1 - Speed degradation SerDes Rx database validBIts 3-2 - reservedBit 4 - rx_reversalBit 5 - tx_reversalBit 7-6 - reservedBits 11:8 - failed_qdr/fdr; 10 - bit per lane.Bits 15:12 - failed_fdr - bit per lane.Bits 19:16- failed_edr - bit per lane.Bits 24:20 - peer_failed_testBits 26-25 - reservedBit 27 - first_test_speed |
| `degrade_grade_lane0` | 0x28.0 | 36 | Valid only when port_notifications.Speed degradation is asserted |
| `degrade_grade_lane1` | 0x2c.0 | 36 | (see above) |
| `degrade_grade_lane2` | 0x30.0 | 36 | (see above) |
| `degrade_grade_lane3` | 0x34.0 | 36 | (see above) |
| `num_of_presets_tested_lane7` | 0x38.0 | 5 | (see above) |
| `num_of_presets_tested_lane6` | 0x38.8 | 5 | (see above) |
| `num_of_presets_tested_lane5` | 0x38.16 | 5 | (see above) |
| `num_of_presets_tested_lane4` | 0x38.24 | 5 | presets tested in TX tuning flow counter or in KR Startup |
| `kr_startup_debug_indications_5` | 0x3c.0 | 22 | (see above) |
| `kr_startup_debug_indications_4` | 0x3c.16 | 22 | kr_startup_debug_indication_<i> bit mask:Bit 0: Local_frame_lockBit 1: Remote_frame_lockBit 2: Local_Frame_lock_timer_expiredBit 3: Remote_Frame_lock_timer_expiredBit 4: Local_receiver_readyBit 5: Remote_receiver_readyBit 6: max_wait_timer_expiredBit 7: Wait_timer_doneBit 8: Hold_off_timer_expiredBit 9: link_fail_inhibit_timer_expired |
| `kr_startup_debug_indications_7` | 0x40.0 | 22 | (see above) |
| `kr_startup_debug_indications_6` | 0x40.16 | 22 | kr_startup_debug_indication_<i> bit mask:Bit 0: Local_frame_lockBit 1: Remote_frame_lockBit 2: Local_Frame_lock_timer_expiredBit 3: Remote_Frame_lock_timer_expiredBit 4: Local_receiver_readyBit 5: Remote_receiver_readyBit 6: max_wait_timer_expiredBit 7: Wait_timer_doneBit 8: Hold_off_timer_expiredBit 9: link_fail_inhibit_timer_expired |
| `num_of_presets_tested_lane3` | 0x44.0 | 5 | (see above) |
| `num_of_presets_tested_lane2` | 0x44.8 | 5 | (see above) |
| `num_of_presets_tested_lane1` | 0x44.16 | 5 | (see above) |
| `num_of_presets_tested_lane0` | 0x44.24 | 5 | presets tested in TX tuning flow counter or in KR Startup |
| `kr_startup_fsm_lane` | 0x48.24 | 64 | Per lane KR startup state:0: KR_FSM_INITIALIZE1: KR_FSM_SEND_TRAINING2: KR_FSM_TRAIN_LOCAL_TX3: KR_FSM_TRAIN_LOCAL_RX4: KR_FSM_TRAIN_REMOTE5: KR_FSM_LINK_READY6: KR_FSM_SEND_DATA7: KR_FSM_NVLT8: KR_ABORT9: KR_TIMEOUT10: KR_FSM_IN_IDLE |
| `eth_an_debug_indication` | 0x50.0 | 32 | eth_an_debug bit mask:Bit 0 - Force link upBit 1 - No HCDBit 2 - Entered ACK_detectBit 3 - Entered GoodBit 4 - Entered Good_CheckBit 5 - Entered Extra_tuneBit 6 - Entered Fix_ReversalsBit 7 - Entered Next_PageBit 8 - Entered Sub-FSM FailBit 9 - Tuning timeoutBit 10 - No markers detected (during Good check)Bit 11 - Do KR-startupBits 15:18 - KR startup failure mask |
| `ib_phy_fsm_state_trace` | 0x54.0 | 22 | FW IB state machine:HDR GenBit 0 - entered IB_AN_FSM_DISABLEDBit 1 - entered IB_AN_FSM_INITIALYBit 2 - entered IB_AN_FSM_RCVR_CFGBit 3 - entered IB_AN_FSM_CFG_TESTBit 4 - entered IB_AN_FSM_WAIT_RMT_TESTBit 5 - entered IB_AN_FSM_WAIT_CFG_ENHANCEDBit 6 - entered IB_AN_FSM_CFG_IDLEBit 7 - entered IB_AN_FSM_LINK_UPBit 8 - Failed from CFG_IDLENDR Gen:Bit 0 - entered IB_AN_FSM_DISABLEDBit 1 - entered IB_AN_FSM_POLLINGBit 2 - entered IB_AN_FSM_INITIALYBit 3 - entered IB_AN_FSM_CFG_TESTBit 4 - entered IB_AN_FSM_WAIT_RMT_TESTBit 5 - entered IB_AN_FSM_WAIT_CFG_ENHANCEDBit 6 - entered IB_AN_FSM_CFG_IDLEBit 7 - entered IB_AN_FSM_SYNC_CHECKBit 8 - entered IB_AN_FSM_LINK_UPBit 9 - Failed from CFG_IDLEBit 10 - peer requested KRBit 11 - speed degradation needed - "best_grade" didn't reach threshold |
| `rounds_waited_for_peer_to_end_test` | 0x54.16 | 5 |  |
| `eth_an_watchdog_cnt` | 0x54.21 | 2 | counts ETH Watchdog was performed (and closed the IB fsm). |
| `fall_from_cfg_idle_cdr_cnt` | 0x54.23 | 3 | count falls from Cfg_idle (before linkup) due cdr not lock |
| `fall_from_cfg_idle_cnt` | 0x54.26 | 3 | count falls from Cfg_idle (before linkup) due amps lock on PLU |
| `cdr_not_locked_cnt` | 0x54.29 | 3 | count the cdr not locked after EQ |
| `kr_startup_debug_indications_1` | 0x58.0 | 22 | (see above) |
| `kr_startup_debug_indications_0` | 0x58.16 | 22 | kr_startup_debug_indication_<i> bit mask:Bit 0: Local_frame_lockBit 1: Remote_frame_lockBit 2: Local_Frame_lock_timer_expiredBit 3: Remote_Frame_lock_timer_expiredBit 4: Local_receiver_readyBit 5: Remote_receiver_readyBit 6: max_wait_timer_expiredBit 7: Wait_timer_doneBit 8: Hold_off_timer_expiredBit 9: link_fail_inhibit_timer_expired |
| `kr_startup_debug_indications_3` | 0x5c.0 | 22 | (see above) |
| `kr_startup_debug_indications_2` | 0x5c.16 | 22 | kr_startup_debug_indication_<i> bit mask:Bit 0: Local_frame_lockBit 1: Remote_frame_lockBit 2: Local_Frame_lock_timer_expiredBit 3: Remote_Frame_lock_timer_expiredBit 4: Local_receiver_readyBit 5: Remote_receiver_readyBit 6: max_wait_timer_expiredBit 7: Wait_timer_doneBit 8: Hold_off_timer_expiredBit 9: link_fail_inhibit_timer_expired |
| `tx_tuning_stages_lane` | 0x60.28 | 32 | Stages mask per lane:Bit 0: Single_preset_stageBit 1: multiple_preset_stageBit 2: LMS |
| `plu_tx_pwrup` | 0x64.0 | 8 | (see above) |
| `plu_rx_pwrup` | 0x64.8 | 8 | PLU power up status per lane |
| `plu_tx_polarity` | 0x64.16 | 8 | (see above) |
| `plu_rx_polarity` | 0x64.24 | 8 | Configured PLU polarity per lane |
| `irisc_status` | 0x68.0 | 4 |  |
| `ib_cfg_delay_timeout` | 0x68.4 | 2 | 0 - Default as defined in IB Spec.1 - Override default with 64msec timeout for all speeds.2 - Reserved; 3 - Reserved |
| `sd_valid` | 0x68.6 | 1 | when set, signal_detected has valid value. |
| `plu_tx_speed` | 0x68.8 | 4 | (see above) |
| `plu_rx_speed` | 0x68.12 | 4 | PLU configured speed: |
| `signal_detected` | 0x68.24 | 8 | valid only when sd_valid is setBitmask per lane.When set signal has been detected on the lane |
| `stamping_reason` | 0x6c.0 | 32 | Bit 0: com_codes_is_zeroBit 1: rx_cdr_check_force_modeBit 2: com_code_complianceBit 3: eth_56g_stampedBit 4: non_mlx_qsfp_transceiverBit 5: non_mlx_sfp_transceiverBit 6: ib_comp_codesBit 7: edr_compBit 8: fdr_comp |
| `kr_frame_lock_tuning_failure_events_count` | 0x70.0 | 32 | Number of times that fast tuning (50ms) for KR lock failed to achieve frame lock. |
| `kr_full_tuning_failure_count` | 0x74.0 | 32 | Number of times that full tuning (0.5sec/3sec) for KR full tuning flow failed to achieve desire SI performance |
| `pm_debug_indication` | 0x78.0 | 22 | Bit 0: phy_test_modeBit 1: force_mode_en |
| `ib_debug_indication` | 0x78.16 | 22 | Bit 0: cause_plr_tx_max_outstanding_cells |
| `pm_catastrophic_enum` | 0x7c.0 | 7 | Phy Manager catastrophic enum |
| `pm_cat_val` | 0x7c.7 | 1 | When set, indicates the pm_catastrophic_enum is valid |
| `an_catastrophic_enum` | 0x7c.8 | 7 | Auto-neg catastrophic enum |
| `an_cat_val` | 0x7c.15 | 1 | When set, indicates the an_catastrophic_enum is valid |
| `hst_catastrophic_enum` | 0x7c.16 | 7 | HST catastrophic enum |
| `hst_cat_val` | 0x7c.23 | 1 | When set, indicates the hst_catastrophic_enum is valid |
| `pd_catastrophic_enum` | 0x7c.24 | 7 | Parallel Detect catastrophic enum |
| `pd_cat_val` | 0x7c.31 | 1 | When set, indicates the pd_catastrophic_enum is valid |
| `pd_debug_indication` | 0x80.0 | 32 | Bit 0: speed_change_high_speed_moduleBit 1: False_positive_signal_detectBit 2: Nv2nv_forceBit 3: bad_kr_maskBit 4: kr_mlx_peerBit 5: entered_signal_detectBit 6: entered_rate_configBit 7: entered_activate_sunfsmBit 8: entered_doneBit 9: entered_subfsm_fail |
| `pd_count` | 0x84.0 | 6 | Parallel detect cycles counter |
| `fp_signal_detect_count` | 0x84.8 | 6 | False Positive signal detect count |
| `hst_mismatch_reason` | 0x84.16 | 2 | 0: speed; 1: FEC2: precoding; 3: Gray coding |
| `psi_collision2` | 0x84.22 | 5 | FSM 2 to call sub fsm of PSI that caused collisionsee fsm_mask in debug page for FSM numbering |
| `psi_collision1` | 0x84.27 | 5 | FSM 1 to call sub fsm of PSI that caused collisionsee fsm_mask in debug page for FSM numbering |
| `nlpn_debug_ind_mask` | 0x88.0 | 8 | Bit 0: nonce_match_failBit 1: timeout - rst cause idle in nplnBit 2: hs_negBit 3: dme_neg |
| `phy2mod_speed_req` | 0x8c.0 | 32 | phy 2 module requested speed, aka speed_apsel_valuebitmask according to PTYS.ext_ethernet_protocol for ETH speedsor ib_ext_protocols for IB speeds |
| `phy2mod_deactivate_lanes` | 0x90.0 | 8 | Bitmask per lane for phy2mod deactivate request status.0 - allow DP activation; 1 - Deactivate module DP |
| `phy2mod_ack_lanes` | 0x90.8 | 8 | Bitmask per lane for phy2mod request status.0 - ack; 1 - nack |
| `one_pll_mod` | 0x90.29 | 1 | indicates module has one pll for all lanes of the module. |
| `no_dme_mod` | 0x90.30 | 1 | no_dme_module indicates module doesn't support low speed signaling such as 312.5 MB/s for DME ETH AN signaling or SDR (2.5 GB/s) for IB low speed AN. |
| `eeprom_prsnt` | 0x90.31 | 1 | eeprom present indication |
| `rx_bypass_mux_plt0` | 0x94.0 | 2 | 1 bit per each split; 1-enabled; 0-Bypass (No MacSec) |
| `rx_bypass_mux_plt1` | 0x94.2 | 2 | 1 bit per each split; 1-enabled; 0-Bypass (No MacSec) |
| `tx_bypass_mux_plt0` | 0x94.4 | 2 | 1 bit per each split; 1-enabled; 0-Bypass (No MacSec) |
| `tx_bypass_mux_plt1` | 0x94.6 | 2 | 1 bit per each split; 1-enabled; 0-Bypass (No MacSec) |
| `reconciliation_mux_plt0` | 0x94.8 | 2 | 1 bit per each split; 1-enabled; 0-Bypass (No MacSec) |
| `reconciliation_mux_plt1` | 0x94.10 | 2 | 1 bit per each split; 1-enabled; 0-Bypass (No MacSec) |
| `macsec_en_plt0_s0` | 0x94.12 | 1 | MacSec enabled plt0 split 0 |
| `macsec_en_plt0_s1` | 0x94.13 | 1 | MacSec enabled plt0 split 1 |
| `macsec_en_plt1_s0` | 0x94.14 | 1 | MacSec enabled plt1 split 0 |
| `macsec_en_plt1_s1` | 0x94.15 | 1 | MacSec enabled plt1 split 1 |
| `cnt_rx_frame_received_ok_s0` | 0x94.16 | 4 | MacSec Engine Wrapper, debug counter |
| `cnt_rx_frame_received_ok_s1` | 0x94.20 | 4 | MacSec Engine Wrapper, debug counter |
| `port_xmit_pkts_inc_s0` | 0x94.24 | 4 | MacSec Engine Wrapper, debug counter |
| `port_xmit_pkts_inc_s1` | 0x94.28 | 4 | MacSec Engine Wrapper, debug counter |
| `plr_rtt_ndr_4x_kp4_threshold` | 0x98.0 | 22 | rtt threshold in 1 ns units for NDR_4x speeds with KP4 FEC |
| `plr_rtt_hdr_threshold` | 0x98.16 | 22 | rtt threshold in 1 ns units for HDR speeds |
| `plr_rtt_ndr_2x_kp4_threshold` | 0x9c.0 | 22 | rtt threshold in 1 ns units for NDR_2x speeds with KP4 FEC |
| `plr_rtt_xdr_1x_kp4_threshold` | 0x9c.16 | 22 | rtt threshold in 1 ns units for XDR_1x speeds with KP4 FEC |
| `plr_rtt_ndr_2x_ell_threshold` | 0xa0.0 | 22 | rtt threshold in 1 ns units for NDR_2x speeds with ELL FEC |
| `plr_rtt_ndr_4x_ell_threshold` | 0xa0.16 | 22 | rtt threshold in 1 ns units for NDR_4x speeds with ELL FEC |
| `plr_rtt_xdr_1x_ell_threshold` | 0xa4.0 | 22 | rtt threshold in 1 ns units for XDR_1x speeds with ELL FEC |
| `plr_rtt_xdr_2x_kp4_threshold` | 0xa4.16 | 22 | rtt threshold in 1 ns units for XDR_2x speeds with KP4 FEC |
| `nv_link_generation` | 0xa8.0 | 5 | Device NV-Link Generation:0: nv_link_51: nv_link_62: nv_link_73: nv_link_8 |
| `plr_rtt_xdr_2x_ell_threshold` | 0xa8.16 | 22 | rtt threshold in 1 ns units for XDR_2x speeds with ELL FEC |
| `mode_b_fsm_state_lane_0` | 0xc0.0 | 4 | (see above) |
| `mode_b_fsm_state_lane_1` | 0xc0.4 | 4 | Mode B FSM state for lane[i]:0: STATE_0 1: STATE_1 2: STATE_2 3: STATE_3 4: STATE_4 Note: this FSM is applicable only to mode B links. |
| `apsu_oper` | 0xcc.0 | 2 | APSU (ILT/RTS) operational mode; 1: APSU enabled; 2: APSU disabled |
| `hop_count_oper` | 0xcc.3 | 2 | Hop count for TRO operational mode; 1: Hop count enabled; 2: Hop count disabled |
| `lt_peer_det_oper` | 0xcc.6 | 2 | Link Training peer detection operation mode; 1: Peer detection enabled; 2: Peer detection disabled |
| `nlut_oper` | 0xcc.9 | 2 | nLUT operational mode.1: nLUT enabled; 2: nLUT disabled |
| `training_en_oper` | 0xcc.12 | 2 | Control the training_en coperational mode; 1: Training enabled; 2: Training disabled |

## Page 6: Link down info

| Field | Offset.bit | Bits | Meaning |
|---|---|---|---|
| `down_blame` | 0x0.0 | 4 | Which receiver caused last link down:0: Unknown; 1: Local_phy; 2: Remote_phy |
| `down_intent` | 0x0.4 | 4 | For the last link down reason, indicates if the link drop was intentional (e.g port down command, cable unplug etc...) or unintentional (e.g Bad SI).down_intent is updated on the link drop according to local reason information and updated again on LinkUp according to local + peer down reason (only if negotiation took place during linkup flow); 0: Unknown; 1: intentional; 2: unintentional |
| `local_reason_opcode` | 0x4.0 | 8 | (see above) |
| `recovery_entry_reason` | 0x4.16 | 8 | Opcode of link down reason for local / remote side / last successful recovery entry reason:Recovery entry reason supported only if PCAM.feature_cap_mask bit 117 is set; 0: No_link_down_indication; 1: Unknown_reason; 2: Hi_BER3: Block_Lock_loss; 4: Alignment_loss; 5: FEC_sync_loss; 6: PLL_lock_loss; 7: FIFO_overflow; 8: false_SKIP_condition; 9: Minor_Error_threshold_exceeded; 10: Physical_layer_retransmission_timeout; 11: Heartbeat_errors; 12: Link_Layer_credit_monitoring_watchdog; 13: Link_Layer_integrity_threshold_exceeded; 14: Link_Layer_buffer_overrun; 15: Down_by_outband_command_with_healthy_link; 16: Down_by_outband_command_for_link_with_hi_ber; 17: Down_by_inband_command_with_healthy_link; 18: Down_by_inband_command_for_link_with_hi_ber; 19: Down_by_verification_GW20: Received_Remote_Fault; 21: Received_TS122: Down_by_management_command; 23: Cable_was_unplugged; 24: Cable_access_issue; 25: Cable_Thermal_shutdown; 26: Current_issue; 27: Power_budget; 28: Fast_recovery_raw_ber; 29: Fast_recovery_effective_ber; 30: Fast_recovery_symbol_ber; 31: Fast_recovery_credit_watchdog; 32: Peer_side_down_to_sleep_state; 33: Peer_side_down_to_disable_state; 34: Peer_side_down_to_disable_and_port_lock; 35: Peer_side_down_due_to_thermal_event; 36: Peer_side_down_due_to_force_event; 37: Peer_side_down_due_to_reset_event; 38: Reset_no_power_cycle; 39: Fast_recovery_tx_plr_trigger; 40: Down_due_to_HW_force_event; 42: L1_exit_failure; 43: too_many_link_error_recoveries; 44: Down_due_to_contain_mode; 45: BW_loss_threshold_exceeded; 46: ELS_laser_fault; 47: Hi_SER48: down_by_nmx_adminstate_cmd; 49: flua_ber_below_threshold_in_guard_time; 50: Received_Local_Fault; 51: Received_Link_Interruption; 52: Manual_debug_mode; 53: command_triggered_recovery; 58: Recovery_BW_loss_threshold_exceeded; 59: Peer_side_down_due_to_contain_mode; 60: module_unexpected_reset_or_low_power; 61: Down_due_to_contain_mode_rx; 62: Down_due_to_contain_mode_tx; 64: serdes_uphy_fatal_indication; 65: serdes_ophy_fatal_indication; 66: down_due_to_rs_fec_consec_bad_cw_threshold_exceeded |
| `remote_reason_opcode` | 0x8.0 | 8 | (see above) |
| `e2e_reason_opcode` | 0xc.0 | 8 | see local_reason_opcode for local reason opcodefor remote reason opcode: local_reason_opcode+100 |
| `ts1_opcode` | 0xc.12 | 4 | TS1 opcode describes the reason the peer requested to ramp down the link:0x; 8: TS1.Sleep0x; 9: TS1.Disable0xA: TS1.PortLock0xB: TS1.Thermal0xC: TS1.Clean0xD : TS1.Force0xE: TS1.reset_reqNote: This field is valid in case the local_reason_opcode = 21 or 32-38 |
| `l1_failure_reason` | 0xc.16 | 4 | 0: no_info_or_no_l1_failure; 1: HW_timeout; 2: FW_timeout; 3: Recovery_failure |
| `last_recovery_state` | 0xc.20 | 4 | last unsuccessful recovery event state; 0: no_info; 1: Retrain - no local receiver lock; 2: WaitRMT - local receiver locked, peer not locked; 3: IDLE - both local and remote transmitter locked; 8: Serdes_recovery; 9: Fix_reversals; 10: recovery_phyUp |
| `num_of_symbol_ber_alarms` | 0x10.0 | 22 | Number of Symbol BER Windows that crossed alarm threshold |
| `last_raw_ber_magnitude` | 0x10.16 | 8 | (see above) |
| `last_raw_ber_coef` | 0x10.24 | 4 | Last raw BER window calculated.Raw_BER = raw_ber_coef*10^(-raw_ber_magnitude) |
| `cons_raw_norm_ber` | 0x10.28 | 4 | Number of last consecutive normal Raw BER windows |
| `max_raw_ber_magnitude` | 0x14.0 | 8 | (see above) |
| `max_raw_ber_coef` | 0x14.8 | 4 | Maximal raw BER window calculated.Raw_BER = raw_ber_coef*10^(-raw_ber_magnitude) |
| `min_raw_ber_magnitude` | 0x14.16 | 8 | (see above) |
| `min_raw_ber_coef` | 0x14.24 | 4 | Minimal raw BER window calculated.Raw_BER = raw_ber_coef*10^(-raw_ber_magnitude) |
| `num_of_raw_ber_alarms` | 0x18.0 | 22 | Number of Raw BER Windows that crossed alarm threshold |
| `num_of_eff_ber_alarms` | 0x18.16 | 22 | Number of Effective BER Windows that crossed alarm threshold |
| `time_to_link_down_to_disable` | 0x1c.0 | 32 | Time in msec to link down to disable state, once a paos down is set or a link down event occurs.If the phy manager state is different then disable the timer will return 0. |
| `time_to_link_down_to_rx_loss` | 0x20.0 | 32 | Time in msec to link down to rx disable state, once a link down event occurs.If the phy manager state is different then rx disable the timer will return 0. |
| `min_eff_ber_magnitude` | 0x24.0 | 8 | (see above) |
| `min_eff_ber_coef` | 0x24.8 | 4 | Minimal effective BER window calculated.Effective_BER = eff_ber_coef*10^(-eff_ber_magnitude) |
| `last_eff_ber_magnitude` | 0x24.16 | 8 | (see above) |
| `last_eff_ber_coef` | 0x24.24 | 4 | Last effective BER window calculated.Effective_BER = eff_ber_coef*10^(-eff_ber_magnitude) |
| `cons_eff_norm_ber` | 0x24.28 | 4 | Number of last consecutive normal Effective BER windows |
| `max_eff_ber_magnitude` | 0x28.0 | 8 | (see above) |
| `max_eff_ber_coef` | 0x28.8 | 4 | Maximal effective BER window calculated.Effective_BER = eff_ber_coef*10^(-eff_ber_magnitude) |
| `max_symbol_ber_magnitude` | 0x28.16 | 8 | (see above) |
| `max_symbol_ber_coef` | 0x28.24 | 4 | Maximal symbol BER window calculated.Effective_BER = symbol_ber_coef*10^(-symbol_ber_magnitude) |
| `cons_symbol_norm_ber` | 0x28.28 | 4 | Number of last consecutive normal Symbol BER windows |
| `min_symbol_ber_magnitude` | 0x2c.0 | 8 | (see above) |
| `min_symbol_ber_coef` | 0x2c.8 | 4 | Minimal symbol BER window calculated.Effective_BER = symbol_ber_coef*10^(-symbol_ber_magnitude) |
| `last_symbol_ber_magnitude` | 0x2c.16 | 8 | (see above) |
| `last_symbol_ber_coef` | 0x2c.24 | 4 | Last symbol BER window calculated.Effective_BER = symbol_ber_coef*10^(-symbol_ber_magnitude) |
| `hi_ser_counter` | 0x30.0 | 8 | Number of hi_ser events since last clear |
| `pcs_phy_state_latched` | 0x34.0 | 32 | PCS HW state on link-down, latched:Bits 0-7: Block lock (one bit per lane) - No FEC modeBits 8-15: AM lock (one bit per lane) - RS FEC modeBits 16-23: FEC lock (one bit per lane) - FC FEC modeBit 24: Align_statusBit 25: Hi_BERBit 26: Hi_SERBits 30:27: ReservedBit 31: Active. When set the value of the pcs_phy_state_latched is valid |
| `apsu_restart_reason_opcode` | 0x38.0 | 8 | Opcode for APSU restart reason.0: apsu_restarted_due_to_fail; 1: apsu_restarted_due_to_link_fail |

## Page 8: Link up info

| Field | Offset.bit | Bits | Meaning |
|---|---|---|---|
| `up_reason_mng` | 0x0.0 | 4 | invalid port access severity; 0 - No down command / unknown; 1 - BMC force linkup; 2 - WOL force linkup; 3 - ASN.1 force link up |
| `up_reason_drv` | 0x0.8 | 4 | invalid port access severity; 0 - No down command / unknown; 1 - Up by at least one of the hosts |
| `up_reason_pwr` | 0x0.16 | 4 | invalid port access severity; 0 - No down command / unknown; 1 - Keep link up on boot; 2 - Keep link up Eth/IB3 - Keep link up on standby |
| `time_to_link_up` | 0x4.0 | 32 | Time in msec to link up from disable until phy up state.While the phy manager did not reach phy up state the timer will return 0.The timer resets to 0 in one of the following cases:When moving to disable or rx disable state.2. When moving from active or phy up to polling state, while working at force mode. |
| `fast_link_up_status` | 0x8.0 | 4 | Indicates if fast link-up was performed in the link:0: Unknown; 1: Fast Link-UP was performed.2: Regular link-up flow was performed due to changes in cable; 3: Regular link-up flow was performed due to changes in protocol (speed or FEC); 4: Regular link-up flow was performed due to a non-fastbootable FW version (PCNR is not supported); 5: Regular link-up performed due to MLPN flow; 6: Regular link-up performed due to PCNR.tuning_override configuration while port was in “down” state.7: Invalid fastboot data struct (0xCAFECAFE magic value is not present. For example, SW reset was executed before finish saving data during PCNR flow); 8: fast link-up timeout; 9: fast link-up flaps issue; 10: fast link-up failed during link-up |
| `time_to_link_up_phy_up_to_active` | 0xc.0 | 32 | Ethernet:Time in msec to link up from phy up until active state.While the phy manager did not reach active state the timer will return 0.The timer resets to 0 in one of the following cases:When moving to disable or rx disable state.2. When moving from active or phy up to polling state, while working at force mode.IB:Time in msec from entering recovery state until back to Active state in case of successful recovery |
| `time_to_link_up_sd_to_phy_up` | 0x10.0 | 32 | Ethernet onlyTime in msec to link up from signal detect until phy up state.While the phy manager did not reach phy up state the timer will return 0.The timer resets to 0 in one of the following cases:When moving to disable or rx disable state.2. When moving from active or phy up to polling state, while working at force mode. |
| `time_to_link_up_disable_to_sd` | 0x14.0 | 32 | Ethernet:Time in msec to link up from disable until signal detect state.While the phy manager did not reach signal detect state the timer will return 0.The timer resets to 0 in one of the following cases:When moving to disable or rx disable state.2. When moving from active or phy up to polling state, while working at force mode. IB:Time in msec to link up from disable until partner is detected (exit of Signal detect/receiver detect states). |
| `time_to_link_up_disable_to_pd` | 0x18.0 | 32 | Ethernet onlyTime in msec to link up from disable until protocol detect state.While the phy manager did not reach protocol detect state the timer will return 0.The timer resets to 0 in one of the following cases:When moving to disable or rx disable state.2. When moving from active or phy up to polling state, while working at force mode. |
| `time_of_module_conf_done_up` | 0x1c.0 | 32 | Time in msec of phy2mod command response of module conf done in port up case |
| `time_of_module_conf_done_down` | 0x20.0 | 32 | Time in msec of phy2mod command response of module conf done in port down case |
| `time_logical_init_to_active` | 0x24.0 | 32 | Time in mSec that it takes for the port logical state to transition from init to an active state.The timer reset to 0 ONLY when the logical port state goes down. |
| `total_time_pcs_local_fault` | 0x28.0 | 32 | Total time in sec of PCS state of Local Fault |
| `total_time_pcs_remote_fault` | 0x2c.0 | 32 | Total time in sec of PCS state of Remote Fault |
| `time_on_last_hi_ser` | 0x30.0 | 32 | Time duration of last hi_ser event.value reset every new hi_ser event. |
| `last_phy_data_groups_collection_time` | 0x34.0 | 22 | Duration of last phy data collection period conducted by FW Phy following a single timeline event trigger. This indicates the overall duration it took to complete the FW Phy data collection thread.Value is reset every new data collection trigger. If in the last trigger there was no requirement to collect FW Phy data field should return 0.Value is in units of 1 [msec] |
| `last_data_groups_collection_time` | 0x34.16 | 22 | Duration of last data collection period conducted by FW Phy following a single timeline event trigger. This indicates the overall duration it took to complete all different collection threads.Value is reset every new data collection trigger.Value is in units of 1 [msec] |
| `last_module_data_groups_collection_time` | 0x38.0 | 22 | Duration of last module data collection period conducted by FW Phy following a single timeline event trigger. This indicates the overall duration it took to complete the System Module data collection thread.Value is reset every new data collection trigger. If in the last trigger there was no requirement to collect module data field should return 0.Value is in units of 1 [msec] |
| `last_serdes_data_groups_collection_time` | 0x38.16 | 22 | Duration of last SerDes data collection period conducted by FW Phy following a single timeline event trigger. This indicates the overall duration it took to complete the FW Serdes data collection thread.Value is reset every new data collection trigger. If in the last trigger there was no requirement to collect UPHY data field should return 0.Value is in units of 1 [msec] |
| `apsu_total_time` | 0x40.0 | 18 | Duration of the last APSU until data is transmitted in seconds |
| `apsu_ilt_time` | 0x40.16 | 18 | Duration of the last link training function of APSU in seconds |

