#ifndef RDMA_HW_H
#define RDMA_HW_H

#include <ns3/rdma.h>
#include <ns3/rdma-queue-pair.h>
#include <ns3/node.h>
#include <ns3/custom-header.h>
#include "qbb-net-device.h"
#include <unordered_map>
#include <set>
#include <map>
#include <list>
#include "pint.h"

namespace ns3 {

struct RdmaInterfaceMgr{
	Ptr<QbbNetDevice> dev;
	Ptr<RdmaQueuePairGroup> qpGrp;

	RdmaInterfaceMgr() : dev(NULL), qpGrp(NULL) {}
	RdmaInterfaceMgr(Ptr<QbbNetDevice> _dev){
		dev = _dev;
	}
};

class RdmaHw : public Object {
public:

	static TypeId GetTypeId (void);
	RdmaHw();

	Ptr<Node> m_node;
	DataRate m_minRate;		//< Min sending rate
	uint32_t m_mtu;
	uint32_t m_cc_mode;
	double m_nack_interval;
	uint32_t m_chunk;
	uint32_t m_ack_interval;
	bool m_backto0;
	bool m_var_win, m_fast_react;
	bool m_rateBound;
	std::vector<RdmaInterfaceMgr> m_nic; // list of running nic controlled by this RdmaHw
	std::unordered_map<uint64_t, Ptr<RdmaQueuePair> > m_qpMap; // mapping from uint64_t to qp
	std::unordered_map<uint64_t, Ptr<RdmaRxQueuePair> > m_rxQpMap; // mapping from uint64_t to rx qp
	std::unordered_map<uint32_t, std::vector<int> > m_rtTable; // map from ip address (u32) to possible ECMP port (index of dev)

	// qp complete callback
	typedef Callback<void, Ptr<RdmaQueuePair> > QpCompleteCallback;
	QpCompleteCallback m_qpCompleteCallback;

	void SetNode(Ptr<Node> node);
	void Setup(QpCompleteCallback cb); // setup shared data and callbacks with the QbbNetDevice
	static uint64_t GetQpKey(uint32_t dip, uint16_t sport, uint16_t pg); // get the lookup key for m_qpMap
	Ptr<RdmaQueuePair> GetQp(uint32_t dip, uint16_t sport, uint16_t pg); // get the qp
	uint32_t GetNicIdxOfQp(Ptr<RdmaQueuePair> qp); // get the NIC index of the qp
	void AddQueuePair(uint64_t size, uint16_t pg, Ipv4Address _sip, Ipv4Address _dip, uint16_t _sport, uint16_t _dport, uint32_t win, uint64_t baseRtt, Callback<void> notifyAppFinish); // add a new qp (new send)
	void DeleteQueuePair(Ptr<RdmaQueuePair> qp);

	Ptr<RdmaRxQueuePair> GetRxQp(uint32_t sip, uint32_t dip, uint16_t sport, uint16_t dport, uint16_t pg, bool create); // get a rxQp
	uint32_t GetNicIdxOfRxQp(Ptr<RdmaRxQueuePair> q); // get the NIC index of the rxQp
	void DeleteRxQp(uint32_t dip, uint16_t pg, uint16_t dport);

	int ReceiveUdp(Ptr<Packet> p, CustomHeader &ch);
	int ReceiveCnp(Ptr<Packet> p, CustomHeader &ch);
	int ReceiveAck(Ptr<Packet> p, CustomHeader &ch); // handle both ACK and NACK
	int Receive(Ptr<Packet> p, CustomHeader &ch); // callback function that the QbbNetDevice should use when receive packets. Only NIC can call this function. And do not call this upon PFC

	void CheckandSendQCN(Ptr<RdmaRxQueuePair> q);
	int ReceiverCheckSeq(uint32_t seq, Ptr<RdmaRxQueuePair> q, uint32_t size);
	void AddHeader (Ptr<Packet> p, uint16_t protocolNumber);
	static uint16_t EtherToPpp (uint16_t protocol);

	void RecoverQueue(Ptr<RdmaQueuePair> qp);
	void QpComplete(Ptr<RdmaQueuePair> qp);
	void SetLinkDown(Ptr<QbbNetDevice> dev);

	/******************************
	 * Loss recovery, QP failure and connection rebuild
	 *****************************/
	// Local ACK timeout exponent, as on a real RNIC: the timer is
	// 4.096 us * 2^m_timeoutExp. 0 disables the timer (the original behaviour).
	uint32_t m_timeoutExp;
	uint32_t m_retryCnt;        // retries before a QP goes to error (0-7 on a real RNIC)
	uint32_t m_linkDownPolicy;  // 0: QPs survive link down. 1: QPs go to error on link down
	bool m_reconnect;           // rebuild the connection of a QP that went to error
	Time m_reconnectDelay;      // time to set a connection up once the peer is reachable
	uint32_t m_restartMode;     // 0: a rebuilt connection resends the whole message. 1: only what was not acknowledged
	bool m_suspendResume;       // schedule-driven suspend/resume of QPs around a reconfiguration
	// How suspend/resume is done.
	// 0: a per-QP suspend bit in the NIC. It holds the send queue at once and masks the retry timer.
	// 1: a host library on a commodity NIC. It can only stop handing work to the
	//    NIC; what the NIC already has keeps going and its retry timer keeps running.
	uint32_t m_suspendMode;
	uint64_t m_libChunk;        // bytes the host library keeps posted to the NIC ahead of the acknowledged point
	// Connections. With m_connSetup a message to a peer this host has no
	// connection to waits for one to be set up (needs the circuit, takes
	// m_reconnectDelay). A resident QP is a connection made ahead of time and kept.
	bool m_connSetup;
	std::set<uint32_t> m_connected; // peers (ip) this host has an established connection to
	void AddConnectedPeer(uint32_t dip, const char *why);
	void LibHold(Ptr<RdmaQueuePair> qp, const char *reason);

	/******************************
	 * Simulated connection management (RDMA_CM_SIM).
	 * Address resolution, the connection handshake, the peer probe and the
	 * controller's notice are messages; the per-step processing costs below
	 * are inputs, because the host software and NIC firmware are not simulated.
	 *****************************/
	struct CmParams {
		Time local;        // client: create the CM id, bind, resolve the route
		Time arpProc;      // kernel handling of one ARP packet
		Time createQp;     // create a queue pair
		Time modifyQp;     // one queue pair state transition (INIT, RTR or RTS)
		Time msgProc;      // handling of one connection-manager message
		Time arpRetrans;   // ARP retransmission interval (protocol setting)
		uint32_t arpSolicit; // ARP requests before resolution fails (protocol setting)
		Time reqTimeout;   // connection request retransmission timeout (protocol setting)
		uint32_t reqRetries; // connection request retries (protocol setting)
		Time probeProc;    // handling of one peer probe or reply
		Time probeRetry;   // probe again if no reply (agent setting)
		Time mgmtDelay;    // controller -> host delivery time of a reconfiguration notice
	} m_cm;
	bool m_cmSim;
	bool m_peerProbe;                 // learn who is at the other end of a new circuit by asking
	uint32_t m_confirmedPeer;         // ip of the peer the probe found, 0 = not known
	EventId m_probeEvent;
	std::set<uint32_t> m_neigh;       // resolved neighbours (ip); flushed on link down, as Linux does
	std::set<uint32_t> m_srvConn;     // peers (ip) with a server-side queue pair ready to receive
	struct CmServer { uint32_t token; int state; }; // state 1: setting up, 2: reply sent
	std::map<uint32_t, CmServer> m_cmServer;
	struct CmClient { int state; EventId timer; uint32_t tries; uint32_t token; Time start; CmClient() : state(0), tries(0), token(0) {} };
	std::map<uint32_t, CmClient> m_cmClient;
	uint32_t m_cmToken;
	uint64_t m_noQpDrops;             // data packets that arrived with no queue pair to receive them
	uint64_t m_ctrlSent, m_ctrlNotSent;
	void SetInitialPeer(uint32_t ip) { m_confirmedPeer = ip; }
	void SendCtrl(uint16_t type, uint32_t dip, uint32_t token);
	void ReceiveCtrl(CustomHeader &ch);
	void CtrlArrived(uint16_t type, uint32_t sip, uint32_t token);
	void CmStart(uint32_t dip);
	void CmResolveAddr(uint32_t dip, uint32_t token);
	void CmSendArp(uint32_t dip, uint32_t token);
	void CmAddrResolved(uint32_t dip);
	void CmSendReq(uint32_t dip, uint32_t token);
	void CmServerAccept(uint32_t sip, uint32_t token);
	void CmClientEstablished(uint32_t dip, uint32_t token);
	void CmFail(uint32_t dip, const char *reason, bool retry);
	void SendProbe();
	void AfterLinkUp(uint32_t nic_idx);
	void DoReconfigNotice(Ptr<QbbNetDevice> dev);
	Ptr<QbbNetDevice> OcsDev();
	void LibRelease(Ptr<RdmaQueuePair> qp);
	uint64_t m_wrongDstDrops;   // packets received that were addressed to another host
	uint32_t m_qpErrors;
	uint32_t m_flowsAbandoned;  // flows whose QP failed and was not rebuilt

	struct PendingConn {
		uint64_t id;
		uint64_t size;
		uint16_t pg;
		Ipv4Address sip, dip;
		uint16_t dport;
		uint32_t win;
		uint64_t baseRtt;
		Callback<void> notifyAppFinish;
		Time startTime;
		uint32_t reconnects;
		bool inProgress;
	};
	std::list<PendingConn> m_pendingConns;
	uint64_t m_nextConnId;
	uint16_t m_nextReconnPort;
	std::unordered_map<uint32_t, Time> m_awaitResume; // nic idx -> time its link came up, until RDMA makes progress
	uint32_t m_myIp;

	Time GetRetxTimeout() const;
	uint32_t GetMyIp();
	int GetNicIdxOfDev(Ptr<QbbNetDevice> dev);
	bool IsReachable(uint32_t dip); // link is up and, on an OCS, the circuit leads to dip
	Ptr<RdmaQueuePair> CreateQp(uint64_t size, uint16_t pg, Ipv4Address sip, Ipv4Address dip, uint16_t sport, uint16_t dport, uint32_t win, uint64_t baseRtt, Callback<void> notifyAppFinish);
	void ArmRetxTimer(Ptr<RdmaQueuePair> qp);
	void RetxTimerFired(Ptr<RdmaQueuePair> qp);
	void QpError(Ptr<RdmaQueuePair> qp, const char *reason);
	void SuspendQp(Ptr<RdmaQueuePair> qp, const char *reason);
	void ResumeQp(Ptr<RdmaQueuePair> qp);
	void SetLinkUp(Ptr<QbbNetDevice> dev);
	void ReconfigNotice(Ptr<QbbNetDevice> dev);
	void AddPendingConn(const PendingConn &pc);
	void TryPendingConns();
	void CompleteConn(uint64_t id);

	// call this function after the NIC is setup
	void AddTableEntry(Ipv4Address &dstAddr, uint32_t intf_idx);
	void ClearTable();
	void RedistributeQp();

	Ptr<Packet> GetNxtPacket(Ptr<RdmaQueuePair> qp); // get next packet to send, inc snd_nxt
	void PktSent(Ptr<RdmaQueuePair> qp, Ptr<Packet> pkt, Time interframeGap);
	void UpdateNextAvail(Ptr<RdmaQueuePair> qp, Time interframeGap, uint32_t pkt_size);
	void ChangeRate(Ptr<RdmaQueuePair> qp, DataRate new_rate);
	/******************************
	 * Mellanox's version of DCQCN
	 *****************************/
	double m_g; //feedback weight
	double m_rateOnFirstCNP; // the fraction of line rate to set on first CNP
	bool m_EcnClampTgtRate;
	double m_rpgTimeReset;
	double m_rateDecreaseInterval;
	uint32_t m_rpgThreshold;
	double m_alpha_resume_interval;
	DataRate m_rai;		//< Rate of additive increase
	DataRate m_rhai;		//< Rate of hyper-additive increase

	// the Mellanox's version of alpha update:
	// every fixed time slot, update alpha.
	void UpdateAlphaMlx(Ptr<RdmaQueuePair> q);
	void ScheduleUpdateAlphaMlx(Ptr<RdmaQueuePair> q);

	// Mellanox's version of CNP receive
	void cnp_received_mlx(Ptr<RdmaQueuePair> q);

	// Mellanox's version of rate decrease
	// It checks every m_rateDecreaseInterval if CNP arrived (m_decrease_cnp_arrived).
	// If so, decrease rate, and reset all rate increase related things
	void CheckRateDecreaseMlx(Ptr<RdmaQueuePair> q);
	void ScheduleDecreaseRateMlx(Ptr<RdmaQueuePair> q, uint32_t delta);

	// Mellanox's version of rate increase
	void RateIncEventTimerMlx(Ptr<RdmaQueuePair> q);
	void RateIncEventMlx(Ptr<RdmaQueuePair> q);
	void FastRecoveryMlx(Ptr<RdmaQueuePair> q);
	void ActiveIncreaseMlx(Ptr<RdmaQueuePair> q);
	void HyperIncreaseMlx(Ptr<RdmaQueuePair> q);

	/***********************
	 * High Precision CC
	 ***********************/
	double m_targetUtil;
	double m_utilHigh;
	uint32_t m_miThresh;
	bool m_multipleRate;
	bool m_sampleFeedback; // only react to feedback every RTT, or qlen > 0
	void HandleAckHp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch);
	void UpdateRateHp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool fast_react);
	void UpdateRateHpTest(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool fast_react);
	void FastReactHp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch);

	/**********************
	 * TIMELY
	 *********************/
	double m_tmly_alpha, m_tmly_beta;
	uint64_t m_tmly_TLow, m_tmly_THigh, m_tmly_minRtt;
	void HandleAckTimely(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch);
	void UpdateRateTimely(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool us);
	void FastReactTimely(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch);

	/**********************
	 * DCTCP
	 *********************/
	DataRate m_dctcp_rai;
	void HandleAckDctcp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch);

	/*********************
	 * HPCC-PINT
	 ********************/
	uint32_t pint_smpl_thresh;
	void SetPintSmplThresh(double p);
	void HandleAckHpPint(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch);
	void UpdateRateHpPint(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool fast_react);
};

} /* namespace ns3 */

#endif /* RDMA_HW_H */
