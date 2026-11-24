#include <ns3/simulator.h>
#include <ns3/seq-ts-header.h>
#include <ns3/udp-header.h>
#include <ns3/ipv4-header.h>
#include "ns3/ppp-header.h"
#include "ns3/boolean.h"
#include "ns3/uinteger.h"
#include "ns3/double.h"
#include "ns3/data-rate.h"
#include "ns3/pointer.h"
#include "rdma-hw.h"
#include "ppp-header.h"
#include "qbb-header.h"
#include "cn-header.h"
#include "ns3/ipv4.h"
#include "link-event-log.h"

#define CTRL_PORT 65001 // UDP destination port of the simulated control messages

namespace ns3{

TypeId RdmaHw::GetTypeId (void)
{
	static TypeId tid = TypeId ("ns3::RdmaHw")
		.SetParent<Object> ()
		.AddAttribute("MinRate",
				"Minimum rate of a throttled flow",
				DataRateValue(DataRate("100Mb/s")),
				MakeDataRateAccessor(&RdmaHw::m_minRate),
				MakeDataRateChecker())
		.AddAttribute("Mtu",
				"Mtu.",
				UintegerValue(1000),
				MakeUintegerAccessor(&RdmaHw::m_mtu),
				MakeUintegerChecker<uint32_t>())
		.AddAttribute ("CcMode",
				"which mode of DCQCN is running",
				UintegerValue(0),
				MakeUintegerAccessor(&RdmaHw::m_cc_mode),
				MakeUintegerChecker<uint32_t>())
		.AddAttribute("NACK Generation Interval",
				"The NACK Generation interval",
				DoubleValue(500.0),
				MakeDoubleAccessor(&RdmaHw::m_nack_interval),
				MakeDoubleChecker<double>())
		.AddAttribute("L2ChunkSize",
				"Layer 2 chunk size. Disable chunk mode if equals to 0.",
				UintegerValue(0),
				MakeUintegerAccessor(&RdmaHw::m_chunk),
				MakeUintegerChecker<uint32_t>())
		.AddAttribute("L2AckInterval",
				"Layer 2 Ack intervals. Disable ack if equals to 0.",
				UintegerValue(0),
				MakeUintegerAccessor(&RdmaHw::m_ack_interval),
				MakeUintegerChecker<uint32_t>())
		.AddAttribute("L2BackToZero",
				"Layer 2 go back to zero transmission.",
				BooleanValue(false),
				MakeBooleanAccessor(&RdmaHw::m_backto0),
				MakeBooleanChecker())
		.AddAttribute("EwmaGain",
				"Control gain parameter which determines the level of rate decrease",
				DoubleValue(1.0 / 16),
				MakeDoubleAccessor(&RdmaHw::m_g),
				MakeDoubleChecker<double>())
		.AddAttribute ("RateOnFirstCnp",
				"the fraction of rate on first CNP",
				DoubleValue(1.0),
				MakeDoubleAccessor(&RdmaHw::m_rateOnFirstCNP),
				MakeDoubleChecker<double> ())
		.AddAttribute("ClampTargetRate",
				"Clamp target rate.",
				BooleanValue(false),
				MakeBooleanAccessor(&RdmaHw::m_EcnClampTgtRate),
				MakeBooleanChecker())
		.AddAttribute("RPTimer",
				"The rate increase timer at RP in microseconds",
				DoubleValue(1500.0),
				MakeDoubleAccessor(&RdmaHw::m_rpgTimeReset),
				MakeDoubleChecker<double>())
		.AddAttribute("RateDecreaseInterval",
				"The interval of rate decrease check",
				DoubleValue(4.0),
				MakeDoubleAccessor(&RdmaHw::m_rateDecreaseInterval),
				MakeDoubleChecker<double>())
		.AddAttribute("FastRecoveryTimes",
				"The rate increase timer at RP",
				UintegerValue(5),
				MakeUintegerAccessor(&RdmaHw::m_rpgThreshold),
				MakeUintegerChecker<uint32_t>())
		.AddAttribute("AlphaResumInterval",
				"The interval of resuming alpha",
				DoubleValue(55.0),
				MakeDoubleAccessor(&RdmaHw::m_alpha_resume_interval),
				MakeDoubleChecker<double>())
		.AddAttribute("RateAI",
				"Rate increment unit in AI period",
				DataRateValue(DataRate("5Mb/s")),
				MakeDataRateAccessor(&RdmaHw::m_rai),
				MakeDataRateChecker())
		.AddAttribute("RateHAI",
				"Rate increment unit in hyperactive AI period",
				DataRateValue(DataRate("50Mb/s")),
				MakeDataRateAccessor(&RdmaHw::m_rhai),
				MakeDataRateChecker())
		.AddAttribute("VarWin",
				"Use variable window size or not",
				BooleanValue(false),
				MakeBooleanAccessor(&RdmaHw::m_var_win),
				MakeBooleanChecker())
		.AddAttribute("FastReact",
				"Fast React to congestion feedback",
				BooleanValue(true),
				MakeBooleanAccessor(&RdmaHw::m_fast_react),
				MakeBooleanChecker())
		.AddAttribute("MiThresh",
				"Threshold of number of consecutive AI before MI",
				UintegerValue(5),
				MakeUintegerAccessor(&RdmaHw::m_miThresh),
				MakeUintegerChecker<uint32_t>())
		.AddAttribute("TargetUtil",
				"The Target Utilization of the bottleneck bandwidth, by default 95%",
				DoubleValue(0.95),
				MakeDoubleAccessor(&RdmaHw::m_targetUtil),
				MakeDoubleChecker<double>())
		.AddAttribute("UtilHigh",
				"The upper bound of Target Utilization of the bottleneck bandwidth, by default 98%",
				DoubleValue(0.98),
				MakeDoubleAccessor(&RdmaHw::m_utilHigh),
				MakeDoubleChecker<double>())
		.AddAttribute("RateBound",
				"Bound packet sending by rate, for test only",
				BooleanValue(true),
				MakeBooleanAccessor(&RdmaHw::m_rateBound),
				MakeBooleanChecker())
		.AddAttribute("MultiRate",
				"Maintain multiple rates in HPCC",
				BooleanValue(true),
				MakeBooleanAccessor(&RdmaHw::m_multipleRate),
				MakeBooleanChecker())
		.AddAttribute("SampleFeedback",
				"Whether sample feedback or not",
				BooleanValue(false),
				MakeBooleanAccessor(&RdmaHw::m_sampleFeedback),
				MakeBooleanChecker())
		.AddAttribute("TimelyAlpha",
				"Alpha of TIMELY",
				DoubleValue(0.875),
				MakeDoubleAccessor(&RdmaHw::m_tmly_alpha),
				MakeDoubleChecker<double>())
		.AddAttribute("TimelyBeta",
				"Beta of TIMELY",
				DoubleValue(0.8),
				MakeDoubleAccessor(&RdmaHw::m_tmly_beta),
				MakeDoubleChecker<double>())
		.AddAttribute("TimelyTLow",
				"TLow of TIMELY (ns)",
				UintegerValue(50000),
				MakeUintegerAccessor(&RdmaHw::m_tmly_TLow),
				MakeUintegerChecker<uint64_t>())
		.AddAttribute("TimelyTHigh",
				"THigh of TIMELY (ns)",
				UintegerValue(500000),
				MakeUintegerAccessor(&RdmaHw::m_tmly_THigh),
				MakeUintegerChecker<uint64_t>())
		.AddAttribute("TimelyMinRtt",
				"MinRtt of TIMELY (ns)",
				UintegerValue(20000),
				MakeUintegerAccessor(&RdmaHw::m_tmly_minRtt),
				MakeUintegerChecker<uint64_t>())
		.AddAttribute("DctcpRateAI",
				"DCTCP's Rate increment unit in AI period",
				DataRateValue(DataRate("1000Mb/s")),
				MakeDataRateAccessor(&RdmaHw::m_dctcp_rai),
				MakeDataRateChecker())
		.AddAttribute("PintSmplThresh",
				"PINT's sampling threshold in rand()%65536",
				UintegerValue(65536),
				MakeUintegerAccessor(&RdmaHw::pint_smpl_thresh),
				MakeUintegerChecker<uint32_t>())
		;
	return tid;
}

RdmaHw::RdmaHw(){
	m_timeoutExp = 0;
	m_retryCnt = 7;
	m_linkDownPolicy = 0;
	m_reconnect = false;
	m_reconnectDelay = Time(0);
	m_restartMode = 0;
	m_suspendResume = false;
	m_suspendMode = 0;
	m_libChunk = 1000000;
	m_connSetup = false;
	m_cmSim = false;
	m_peerProbe = false;
	m_confirmedPeer = 0;
	m_cmToken = 0;
	m_noQpDrops = 0;
	m_ctrlSent = m_ctrlNotSent = 0;
	m_cm.arpSolicit = 3;
	m_cm.reqRetries = 15;
	m_wrongDstDrops = 0;
	m_qpErrors = 0;
	m_flowsAbandoned = 0;
	m_nextConnId = 0;
	m_nextReconnPort = 50000;
	m_myIp = 0;
}

void RdmaHw::SetNode(Ptr<Node> node){
	m_node = node;
}
void RdmaHw::Setup(QpCompleteCallback cb){
	for (uint32_t i = 0; i < m_nic.size(); i++){
		Ptr<QbbNetDevice> dev = m_nic[i].dev;
		if (dev == NULL)
			continue;
		// share data with NIC
		dev->m_rdmaEQ->m_qpGrp = m_nic[i].qpGrp;
		// setup callback
		dev->m_rdmaReceiveCb = MakeCallback(&RdmaHw::Receive, this);
		dev->m_rdmaLinkDownCb = MakeCallback(&RdmaHw::SetLinkDown, this);
		dev->m_rdmaLinkUpCb = MakeCallback(&RdmaHw::SetLinkUp, this);
		dev->m_rdmaReconfigNoticeCb = MakeCallback(&RdmaHw::ReconfigNotice, this);
		dev->m_rdmaPktSent = MakeCallback(&RdmaHw::PktSent, this);
		// config NIC
		dev->m_rdmaEQ->m_rdmaGetNxtPkt = MakeCallback(&RdmaHw::GetNxtPacket, this);
	}
	// setup qp complete callback
	m_qpCompleteCallback = cb;
}

uint32_t RdmaHw::GetNicIdxOfQp(Ptr<RdmaQueuePair> qp){
	auto &v = m_rtTable[qp->dip.Get()];
	if (v.size() > 0){
		return v[qp->GetHash() % v.size()];
	}else{
		NS_ASSERT_MSG(false, "We assume at least one NIC is alive");
	}
}
uint64_t RdmaHw::GetQpKey(uint32_t dip, uint16_t sport, uint16_t pg){
	return ((uint64_t)dip << 32) | ((uint64_t)sport << 16) | (uint64_t)pg;
}
Ptr<RdmaQueuePair> RdmaHw::GetQp(uint32_t dip, uint16_t sport, uint16_t pg){
	uint64_t key = GetQpKey(dip, sport, pg);
	auto it = m_qpMap.find(key);
	if (it != m_qpMap.end())
		return it->second;
	return NULL;
}
void RdmaHw::AddQueuePair(uint64_t size, uint16_t pg, Ipv4Address sip, Ipv4Address dip, uint16_t sport, uint16_t dport, uint32_t win, uint64_t baseRtt, Callback<void> notifyAppFinish){
	if ((m_linkDownPolicy == 1 && m_reconnect && !IsReachable(dip.Get()))
		|| (m_connSetup && m_connected.count(dip.Get()) == 0)){
		// There is no connection to this peer to use: the NIC's QPs do not
		// survive link down, or this host never connected to the peer. One
		// has to be set up, which needs the link.
		PendingConn pc;
		pc.size = size; pc.pg = pg; pc.sip = sip; pc.dip = dip; pc.dport = dport;
		pc.win = win; pc.baseRtt = baseRtt; pc.notifyAppFinish = notifyAppFinish;
		pc.startTime = Simulator::Now(); pc.reconnects = 0;
		AddPendingConn(pc);
		return;
	}
	CreateQp(size, pg, sip, dip, sport, dport, win, baseRtt, notifyAppFinish);
}

Ptr<RdmaQueuePair> RdmaHw::CreateQp(uint64_t size, uint16_t pg, Ipv4Address sip, Ipv4Address dip, uint16_t sport, uint16_t dport, uint32_t win, uint64_t baseRtt, Callback<void> notifyAppFinish){
	// create qp
	Ptr<RdmaQueuePair> qp = CreateObject<RdmaQueuePair>(pg, sip, dip, sport, dport);
	qp->SetSize(size);
	qp->SetWin(win);
	qp->SetBaseRtt(baseRtt);
	qp->SetVarWin(m_var_win);
	qp->SetAppNotifyCallback(notifyAppFinish);
	qp->m_retryLeft = m_retryCnt;

	// add qp
	uint32_t nic_idx = GetNicIdxOfQp(qp);
	m_nic[nic_idx].qpGrp->AddQp(qp);
	uint64_t key = GetQpKey(dip.Get(), sport, pg);
	m_qpMap[key] = qp;

	// set init variables
	DataRate m_bps = m_nic[nic_idx].dev->GetDataRate();
	qp->m_rate = m_bps;
	qp->m_max_rate = m_bps;
	if (m_cc_mode == 1){
		qp->mlx.m_targetRate = m_bps;
	}else if (m_cc_mode == 3){
		qp->hp.m_curRate = m_bps;
		if (m_multipleRate){
			for (uint32_t i = 0; i < IntHeader::maxHop; i++)
				qp->hp.hopState[i].Rc = m_bps;
		}
	}else if (m_cc_mode == 7){
		qp->tmly.m_curRate = m_bps;
	}else if (m_cc_mode == 10){
		qp->hpccPint.m_curRate = m_bps;
	}

	LinkEventLog::Log("RDMA %u QP_NEW dst=%u sport=%u size=%lu", m_node->GetId(), (dip.Get() >> 8) & 0xffff, sport, (unsigned long)size);

	if (m_suspendResume && m_suspendMode == 1){
		// Host library: nothing is handed to the NIC for a peer there is no circuit to.
		qp->m_usePostLimit = true;
		if (IsReachable(dip.Get()))
			qp->m_postLimit = m_libChunk;
		else
			LibHold(qp, "no_circuit");
	}else if (m_suspendResume){
		// The host knows the circuit schedule: it does not send to a peer it has no circuit to.
		if (!IsReachable(dip.Get()))
			SuspendQp(qp, "no_circuit");
	}else if (m_timeoutExp > 0 && !m_nic[nic_idx].dev->IsLinkUp()){
		// The message is posted while the link is down. The NIC accepts it and
		// the first packet is lost; the QP finds out by timeout.
		qp->m_blackholed = true;
		ArmRetxTimer(qp);
	}

	// Notify Nic
	m_nic[nic_idx].dev->NewQp(qp);
	return qp;
}

void RdmaHw::DeleteQueuePair(Ptr<RdmaQueuePair> qp){
	// remove qp from the m_qpMap
	uint64_t key = GetQpKey(qp->dip.Get(), qp->sport, qp->m_pg);
	m_qpMap.erase(key);
}

Ptr<RdmaRxQueuePair> RdmaHw::GetRxQp(uint32_t sip, uint32_t dip, uint16_t sport, uint16_t dport, uint16_t pg, bool create){
	uint64_t key = ((uint64_t)dip << 32) | ((uint64_t)pg << 16) | (uint64_t)dport;
	auto it = m_rxQpMap.find(key);
	if (it != m_rxQpMap.end())
		return it->second;
	if (create){
		// create new rx qp
		Ptr<RdmaRxQueuePair> q = CreateObject<RdmaRxQueuePair>();
		// init the qp
		q->sip = sip;
		q->dip = dip;
		q->sport = sport;
		q->dport = dport;
		q->m_ecn_source.qIndex = pg;
		// store in map
		m_rxQpMap[key] = q;
		return q;
	}
	return NULL;
}
uint32_t RdmaHw::GetNicIdxOfRxQp(Ptr<RdmaRxQueuePair> q){
	auto &v = m_rtTable[q->dip];
	if (v.size() > 0){
		return v[q->GetHash() % v.size()];
	}else{
		NS_ASSERT_MSG(false, "We assume at least one NIC is alive");
	}
}
void RdmaHw::DeleteRxQp(uint32_t dip, uint16_t pg, uint16_t dport){
	uint64_t key = ((uint64_t)dip << 32) | ((uint64_t)pg << 16) | (uint64_t)dport;
	m_rxQpMap.erase(key);
}

int RdmaHw::ReceiveUdp(Ptr<Packet> p, CustomHeader &ch){
	uint8_t ecnbits = ch.GetIpv4EcnBits();

	uint32_t payload_size = p->GetSize() - ch.GetSerializedSize();

	if (m_cmSim && m_srvConn.count(ch.sip) == 0){
		// no queue pair has been set up to receive from this sender
		if (m_noQpDrops++ == 0)
			LinkEventLog::Log("RDMA %u DATA_NO_QP src=%u", m_node->GetId(), (ch.sip >> 8) & 0xffff);
		return 0;
	}
	// TODO find corresponding rx queue pair
	Ptr<RdmaRxQueuePair> rxQp = GetRxQp(ch.dip, ch.sip, ch.udp.dport, ch.udp.sport, ch.udp.pg, true);
	if (ecnbits != 0){
		rxQp->m_ecn_source.ecnbits |= ecnbits;
		rxQp->m_ecn_source.qfb++;
	}
	rxQp->m_ecn_source.total++;
	rxQp->m_milestone_rx = m_ack_interval;

	int x = ReceiverCheckSeq(ch.udp.seq, rxQp, payload_size);
	if (x == 1 || x == 2){ //generate ACK or NACK
		qbbHeader seqh;
		seqh.SetSeq(rxQp->ReceiverNextExpectedSeq);
		seqh.SetPG(ch.udp.pg);
		seqh.SetSport(ch.udp.dport);
		seqh.SetDport(ch.udp.sport);
		seqh.SetIntHeader(ch.udp.ih);
		if (ecnbits)
			seqh.SetCnp();

		Ptr<Packet> newp = Create<Packet>(std::max(60-14-20-(int)seqh.GetSerializedSize(), 0));
		newp->AddHeader(seqh);

		Ipv4Header head;	// Prepare IPv4 header
		head.SetDestination(Ipv4Address(ch.sip));
		head.SetSource(Ipv4Address(ch.dip));
		head.SetProtocol(x == 1 ? 0xFC : 0xFD); //ack=0xFC nack=0xFD
		head.SetTtl(64);
		head.SetPayloadSize(newp->GetSize());
		head.SetIdentification(rxQp->m_ipid++);

		newp->AddHeader(head);
		AddHeader(newp, 0x800);	// Attach PPP header
		// send
		uint32_t nic_idx = GetNicIdxOfRxQp(rxQp);
		m_nic[nic_idx].dev->RdmaEnqueueHighPrioQ(newp);
		m_nic[nic_idx].dev->TriggerTransmit();
	}
	return 0;
}

int RdmaHw::ReceiveCnp(Ptr<Packet> p, CustomHeader &ch){
	// QCN on NIC
	// This is a Congestion signal
	// Then, extract data from the congestion packet.
	// We assume, without verify, the packet is destinated to me
	uint32_t qIndex = ch.cnp.qIndex;
	if (qIndex == 1){		//DCTCP
		std::cout << "TCP--ignore\n";
		return 0;
	}
	uint16_t udpport = ch.cnp.fid; // corresponds to the sport
	uint8_t ecnbits = ch.cnp.ecnBits;
	uint16_t qfb = ch.cnp.qfb;
	uint16_t total = ch.cnp.total;

	uint32_t i;
	// get qp
	Ptr<RdmaQueuePair> qp = GetQp(ch.sip, udpport, qIndex);
	if (qp == NULL)
		std::cout << "ERROR: QCN NIC cannot find the flow\n";
	// get nic
	uint32_t nic_idx = GetNicIdxOfQp(qp);
	Ptr<QbbNetDevice> dev = m_nic[nic_idx].dev;

	if (qp->m_rate == 0)			//lazy initialization	
	{
		qp->m_rate = dev->GetDataRate();
		if (m_cc_mode == 1){
			qp->mlx.m_targetRate = dev->GetDataRate();
		}else if (m_cc_mode == 3){
			qp->hp.m_curRate = dev->GetDataRate();
			if (m_multipleRate){
				for (uint32_t i = 0; i < IntHeader::maxHop; i++)
					qp->hp.hopState[i].Rc = dev->GetDataRate();
			}
		}else if (m_cc_mode == 7){
			qp->tmly.m_curRate = dev->GetDataRate();
		}else if (m_cc_mode == 10){
			qp->hpccPint.m_curRate = dev->GetDataRate();
		}
	}
	return 0;
}

int RdmaHw::ReceiveAck(Ptr<Packet> p, CustomHeader &ch){
	uint16_t qIndex = ch.ack.pg;
	uint16_t port = ch.ack.dport;
	uint32_t seq = ch.ack.seq;
	uint8_t cnp = (ch.ack.flags >> qbbHeader::FLAG_CNP) & 1;
	int i;
	Ptr<RdmaQueuePair> qp = GetQp(ch.sip, port, qIndex);
	if (qp == NULL){
		std::cout << "ERROR: " << "node:" << m_node->GetId() << ' ' << (ch.l3Prot == 0xFC ? "ACK" : "NACK") << " NIC cannot find the flow\n";
		return 0;
	}

	uint32_t nic_idx = GetNicIdxOfQp(qp);
	Ptr<QbbNetDevice> dev = m_nic[nic_idx].dev;
	uint64_t una_before = qp->snd_una;
	if (m_ack_interval == 0)
		std::cout << "ERROR: shouldn't receive ack\n";
	else {
		if (!m_backto0){
			qp->Acknowledge(seq);
		}else {
			uint32_t goback_seq = seq / m_chunk * m_chunk;
			qp->Acknowledge(goback_seq);
		}
		if (qp->snd_una > una_before){
			// forward progress: reload the retry counter and restart the timer
			qp->m_retryLeft = m_retryCnt;
			qp->m_retxBase = Simulator::Now();
			if (qp->m_usePostLimit && !qp->m_libHeld){
				// the host library keeps the NIC supplied
				bool starved = qp->GetBytesLeft() == 0;
				qp->m_postLimit = qp->snd_una + m_libChunk;
				if (starved && qp->GetBytesLeft() > 0)
					dev->TriggerTransmit();
			}
			auto aw = m_awaitResume.find(nic_idx);
			if (aw != m_awaitResume.end()){
				LinkEventLog::Log("RDMA %u RESUMED dst=%u sport=%u after_link_up_ns=%lu", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport, (unsigned long)(Simulator::Now() - aw->second).GetNanoSeconds());
				m_awaitResume.erase(aw);
			}
		}
		if (qp->IsFinished()){
			QpComplete(qp);
		}
	}
	if (ch.l3Prot == 0xFD) // NACK
		RecoverQueue(qp);

	// handle cnp
	if (cnp){
		if (m_cc_mode == 1){ // mlx version
			cnp_received_mlx(qp);
		} 
	}

	if (m_cc_mode == 3){
		HandleAckHp(qp, p, ch);
	}else if (m_cc_mode == 7){
		HandleAckTimely(qp, p, ch);
	}else if (m_cc_mode == 8){
		HandleAckDctcp(qp, p, ch);
	}else if (m_cc_mode == 10){
		HandleAckHpPint(qp, p, ch);
	}
	// ACK may advance the on-the-fly window, allowing more packets to send
	dev->TriggerTransmit();
	return 0;
}

int RdmaHw::Receive(Ptr<Packet> p, CustomHeader &ch){
	if (ch.l3Prot == 0x11 && ch.udp.dport == CTRL_PORT){
		ReceiveCtrl(ch);
		return 0;
	}
	if (ch.dip != GetMyIp() && (ch.l3Prot == 0x11 || ch.l3Prot == 0xFF || ch.l3Prot == 0xFD || ch.l3Prot == 0xFC)){
		// Not for this host. On an OCS this is a sender still using its old circuit.
		m_wrongDstDrops++;
		return 0;
	}
	if (ch.l3Prot == 0x11){ // UDP
		ReceiveUdp(p, ch);
	}else if (ch.l3Prot == 0xFF){ // CNP
		ReceiveCnp(p, ch);
	}else if (ch.l3Prot == 0xFD){ // NACK
		ReceiveAck(p, ch);
	}else if (ch.l3Prot == 0xFC){ // ACK
		ReceiveAck(p, ch);
	}
	return 0;
}

int RdmaHw::ReceiverCheckSeq(uint32_t seq, Ptr<RdmaRxQueuePair> q, uint32_t size){
	uint32_t expected = q->ReceiverNextExpectedSeq;
	if (seq == expected){
		q->ReceiverNextExpectedSeq = expected + size;
		if (q->ReceiverNextExpectedSeq >= q->m_milestone_rx){
			q->m_milestone_rx += m_ack_interval;
			return 1; //Generate ACK
		}else if (q->ReceiverNextExpectedSeq % m_chunk == 0){
			return 1;
		}else {
			return 5;
		}
	} else if (seq > expected) {
		// Generate NACK
		if (Simulator::Now() >= q->m_nackTimer || q->m_lastNACK != expected){
			q->m_nackTimer = Simulator::Now() + MicroSeconds(m_nack_interval);
			q->m_lastNACK = expected;
			if (m_backto0){
				q->ReceiverNextExpectedSeq = q->ReceiverNextExpectedSeq / m_chunk*m_chunk;
			}
			return 2;
		}else
			return 4;
	}else {
		// Duplicate. 
		return 3;
	}
}
void RdmaHw::AddHeader (Ptr<Packet> p, uint16_t protocolNumber){
	PppHeader ppp;
	ppp.SetProtocol (EtherToPpp (protocolNumber));
	p->AddHeader (ppp);
}
uint16_t RdmaHw::EtherToPpp (uint16_t proto){
	switch(proto){
		case 0x0800: return 0x0021;   //IPv4
		case 0x86DD: return 0x0057;   //IPv6
		default: NS_ASSERT_MSG (false, "PPP Protocol number not defined!");
	}
	return 0;
}

void RdmaHw::RecoverQueue(Ptr<RdmaQueuePair> qp){
	qp->snd_nxt = qp->snd_una;
}

void RdmaHw::QpComplete(Ptr<RdmaQueuePair> qp){
	NS_ASSERT(!m_qpCompleteCallback.IsNull());
	if (m_cc_mode == 1){
		Simulator::Cancel(qp->mlx.m_eventUpdateAlpha);
		Simulator::Cancel(qp->mlx.m_eventDecreaseRate);
		Simulator::Cancel(qp->mlx.m_rpTimer);
	}

	Simulator::Cancel(qp->m_retxEvent);
	LinkEventLog::Log("RDMA %u QP_DONE dst=%u sport=%u size=%lu fct_ns=%lu timeouts=%u reconnects=%u", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport, (unsigned long)qp->m_size, (unsigned long)(Simulator::Now() - qp->startTime).GetNanoSeconds(), qp->m_timeouts, qp->m_reconnects);

	// This callback will log info
	// It may also delete the rxQp on the receiver
	m_qpCompleteCallback(qp);

	qp->m_notifyAppFinish();

	// delete the qp
	DeleteQueuePair(qp);
}

void RdmaHw::SetLinkDown(Ptr<QbbNetDevice> dev){
	printf("RdmaHw: node:%u a link down\n", m_node->GetId());
	int nic_idx = GetNicIdxOfDev(dev);
	if (nic_idx < 0)
		return;
	LinkEventLog::Log("RDMA %u LINK_DOWN", m_node->GetId());
	m_awaitResume.erase(nic_idx);
	if (m_cmSim){
		m_neigh.clear(); // Linux evicts neighbour entries when the carrier drops
		std::vector<uint32_t> inProgress;
		for (auto &kv : m_cmClient)
			if (kv.second.state >= 1 && kv.second.state <= 5)
				inProgress.push_back(kv.first);
		for (uint32_t i = 0; i < inProgress.size(); i++)
			CmFail(inProgress[i], "link_down", false);
	}
	if (m_peerProbe){
		m_confirmedPeer = 0;
		Simulator::Cancel(m_probeEvent);
	}
	std::vector<Ptr<RdmaQueuePair> > qps = m_nic[nic_idx].qpGrp->m_qps; // copy: QpError edits the group
	for (uint32_t i = 0; i < qps.size(); i++){
		Ptr<RdmaQueuePair> qp = qps[i];
		if (qp->IsFinished() || qp->m_state == RdmaQueuePair::QP_ERROR)
			continue;
		if (m_suspendResume && m_suspendMode == 1 && !qp->m_libHeld)
			LibHold(qp, "link_down"); // no notice came: the library reacts to the link event
		if (m_suspendResume && m_suspendMode == 1 && m_linkDownPolicy == 0
			&& qp->snd_nxt == qp->snd_una && qp->GetBytesLeft() == 0)
			continue; // held and drained: the NIC has nothing of this QP's to lose
		if (m_suspendResume && m_suspendMode == 0){
			if (qp->m_state == RdmaQueuePair::QP_ACTIVE)
				SuspendQp(qp, "link_down");
		}else if (m_linkDownPolicy == 1){
			QpError(qp, "LINK_DOWN");
		}else if (m_timeoutExp > 0){
			// The QP survives. Whatever it had in flight is lost and it learns that by timeout.
			qp->m_blackholed = true;
			if (qp->snd_nxt == qp->snd_una) // nothing in flight: its next packet is the one that is lost
				qp->m_retxBase = Simulator::Now();
			if (!qp->m_retxEvent.IsRunning())
				qp->m_retxEvent = Simulator::Schedule(GetRetxTimeout(), &RdmaHw::RetxTimerFired, this, qp);
		}
	}
}

void RdmaHw::SetLinkUp(Ptr<QbbNetDevice> dev){
	int nic_idx = GetNicIdxOfDev(dev);
	if (nic_idx < 0)
		return;
	Ptr<QbbNetDevice> peer = dev->GetOcsPeer();
	LinkEventLog::Log("RDMA %u LINK_UP peer=%d", m_node->GetId(), peer != 0 ? (int)peer->GetNode()->GetId() : -1);
	m_awaitResume[nic_idx] = Simulator::Now();
	if (m_peerProbe){
		// find out who is at the other end before using the circuit
		m_confirmedPeer = 0;
		SendProbe();
		return;
	}
	AfterLinkUp(nic_idx);
}

void RdmaHw::AfterLinkUp(uint32_t nic_idx){
	if (m_suspendResume){
		std::vector<Ptr<RdmaQueuePair> > qps = m_nic[nic_idx].qpGrp->m_qps;
		for (uint32_t i = 0; i < qps.size(); i++){
			Ptr<RdmaQueuePair> qp = qps[i];
			if (qp->IsFinished() || qp->m_state == RdmaQueuePair::QP_ERROR)
				continue;
			bool reachable = IsReachable(qp->dip.Get());
			if (m_suspendMode == 1){
				if (reachable && qp->m_libHeld)
					LibRelease(qp);
				else if (!reachable && !qp->m_libHeld)
					LibHold(qp, "no_circuit");
				continue;
			}
			if (reachable && qp->m_state == RdmaQueuePair::QP_SUSPENDED)
				ResumeQp(qp);
			else if (!reachable && qp->m_state == RdmaQueuePair::QP_ACTIVE)
				SuspendQp(qp, "no_circuit");
		}
	}
	TryPendingConns();
}

void RdmaHw::ReconfigNotice(Ptr<QbbNetDevice> dev){
	if (!m_suspendResume)
		return;
	if (m_cmSim && m_cm.mgmtDelay > Time(0)) // the controller's message takes time to arrive
		Simulator::Schedule(m_cm.mgmtDelay, &RdmaHw::DoReconfigNotice, this, dev);
	else
		DoReconfigNotice(dev);
}

void RdmaHw::DoReconfigNotice(Ptr<QbbNetDevice> dev){
	int nic_idx = GetNicIdxOfDev(dev);
	if (nic_idx < 0)
		return;
	LinkEventLog::Log("RDMA %u RECONFIG_NOTICE", m_node->GetId());
	std::vector<Ptr<RdmaQueuePair> > qps = m_nic[nic_idx].qpGrp->m_qps;
	for (uint32_t i = 0; i < qps.size(); i++){
		if (qps[i]->IsFinished() || qps[i]->m_state != RdmaQueuePair::QP_ACTIVE)
			continue;
		if (m_suspendMode == 1){
			if (!qps[i]->m_libHeld)
				LibHold(qps[i], "reconfig_notice");
		}else
			SuspendQp(qps[i], "reconfig_notice");
	}
}

Time RdmaHw::GetRetxTimeout() const{
	return NanoSeconds(4096ull << m_timeoutExp); // 4.096 us * 2^exp
}

uint32_t RdmaHw::GetMyIp(){
	if (m_myIp == 0)
		m_myIp = m_node->GetObject<Ipv4>()->GetAddress(1, 0).GetLocal().Get();
	return m_myIp;
}

int RdmaHw::GetNicIdxOfDev(Ptr<QbbNetDevice> dev){
	for (uint32_t i = 0; i < m_nic.size(); i++)
		if (m_nic[i].dev == dev)
			return i;
	return -1;
}

bool RdmaHw::IsReachable(uint32_t dip){
	if (m_peerProbe){
		Ptr<QbbNetDevice> d = OcsDev();
		return d != 0 && d->IsLinkUp() && m_confirmedPeer == dip;
	}
	auto it = m_rtTable.find(dip);
	if (it == m_rtTable.end() || it->second.empty())
		return false;
	// with one port per host there is one candidate; with ECMP any live one will do
	for (uint32_t k = 0; k < it->second.size(); k++){
		Ptr<QbbNetDevice> dev = m_nic[it->second[k]].dev;
		if (!dev->IsLinkUp())
			continue;
		if (!dev->IsLinkFsmEnabled())
			return true;
		Ptr<QbbNetDevice> peer = dev->GetOcsPeer();
		if (peer != 0 && peer->GetNode()->GetObject<Ipv4>()->GetAddress(1, 0).GetLocal().Get() == dip)
			return true;
	}
	return false;
}

void RdmaHw::ArmRetxTimer(Ptr<RdmaQueuePair> qp){
	if (m_timeoutExp == 0)
		return;
	qp->m_retxBase = Simulator::Now();
	if (!qp->m_retxEvent.IsRunning())
		qp->m_retxEvent = Simulator::Schedule(GetRetxTimeout(), &RdmaHw::RetxTimerFired, this, qp);
}

void RdmaHw::RetxTimerFired(Ptr<RdmaQueuePair> qp){
	if (qp->IsFinished() || qp->m_state != RdmaQueuePair::QP_ACTIVE)
		return;
	if (qp->snd_nxt == qp->snd_una && !qp->m_blackholed)
		return; // nothing outstanding; the next packet sent arms the timer again
	Time deadline = qp->m_retxBase + GetRetxTimeout();
	if (deadline > Simulator::Now()){
		// there was progress since the timer was set: it is not due yet
		qp->m_retxEvent = Simulator::Schedule(deadline - Simulator::Now(), &RdmaHw::RetxTimerFired, this, qp);
		return;
	}

	// a real timeout
	qp->m_timeouts++;
	uint32_t dst = (qp->dip.Get() >> 8) & 0xffff;
	if (qp->m_retryLeft == 0){
		LinkEventLog::Log("RDMA %u QP_TIMEOUT dst=%u sport=%u retry_left=0", m_node->GetId(), dst, qp->sport);
		QpError(qp, "RETRY_EXCEEDED");
		return;
	}
	qp->m_retryLeft--;
	uint32_t nic_idx = GetNicIdxOfQp(qp);
	Ptr<QbbNetDevice> dev = m_nic[nic_idx].dev;
	bool up = dev->IsLinkUp();
	LinkEventLog::Log("RDMA %u QP_TIMEOUT dst=%u sport=%u retry_left=%u link=%s", m_node->GetId(), dst, qp->sport, qp->m_retryLeft, up ? "up" : "down");
	qp->m_retxBase = Simulator::Now();
	qp->m_retxEvent = Simulator::Schedule(GetRetxTimeout(), &RdmaHw::RetxTimerFired, this, qp);
	RecoverQueue(qp); // go back to the oldest unacknowledged byte
	if (up){
		qp->m_blackholed = false;
		qp->m_nextAvail = Simulator::Now();
		dev->TriggerTransmit();
	}else{
		// the retransmission goes into a dead link too; a retry is used up all the same
		qp->m_blackholed = true;
	}
}

void RdmaHw::SuspendQp(Ptr<RdmaQueuePair> qp, const char *reason){
	qp->m_state = RdmaQueuePair::QP_SUSPENDED;
	Simulator::Cancel(qp->m_retxEvent); // the timer and the retry counter are frozen
	LinkEventLog::Log("RDMA %u QP_SUSPEND dst=%u sport=%u reason=%s", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport, reason);
}

void RdmaHw::ResumeQp(Ptr<RdmaQueuePair> qp){
	qp->m_state = RdmaQueuePair::QP_ACTIVE;
	qp->m_blackholed = false;
	RecoverQueue(qp); // resend from the oldest unacknowledged byte, without waiting for a timer
	qp->m_nextAvail = Simulator::Now();
	LinkEventLog::Log("RDMA %u QP_RESUME dst=%u sport=%u", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport);
	m_nic[GetNicIdxOfQp(qp)].dev->TriggerTransmit();
}

void RdmaHw::LibHold(Ptr<RdmaQueuePair> qp, const char *reason){
	// The library stops handing work to the NIC. What the NIC already has
	// (up to m_postLimit) is still sent, and the NIC's retry timer still runs.
	qp->m_libHeld = true;
	LinkEventLog::Log("RDMA %u QP_SUSPEND dst=%u sport=%u reason=%s mode=lib unacked=%lu posted_unsent=%lu", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport, reason, (unsigned long)(qp->snd_nxt - qp->snd_una), (unsigned long)qp->GetBytesLeft());
}

void RdmaHw::LibRelease(Ptr<RdmaQueuePair> qp){
	qp->m_libHeld = false;
	if (qp->snd_una + m_libChunk > qp->m_postLimit)
		qp->m_postLimit = qp->snd_una + m_libChunk;
	// A QP that lost packets is the NIC's to recover: the library cannot hurry its retry timer.
	LinkEventLog::Log("RDMA %u QP_RESUME dst=%u sport=%u mode=lib waits_for_timer=%d", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport, qp->m_blackholed ? 1 : 0);
	if (!qp->m_blackholed){
		qp->m_nextAvail = Simulator::Now();
		m_nic[GetNicIdxOfQp(qp)].dev->TriggerTransmit();
	}
}

void RdmaHw::AddConnectedPeer(uint32_t dip, const char *why){
	m_srvConn.insert(dip);
	m_neigh.insert(dip);
	m_cmClient[dip].state = 6;
	if (m_connected.insert(dip).second)
		LinkEventLog::Log("RDMA %u CONNECTED dst=%u how=%s", m_node->GetId(), (dip >> 8) & 0xffff, why);
}

void RdmaHw::QpError(Ptr<RdmaQueuePair> qp, const char *reason){
	if (qp->m_state == RdmaQueuePair::QP_ERROR)
		return;
	qp->m_state = RdmaQueuePair::QP_ERROR;
	m_connected.erase(qp->dip.Get()); // the connection is gone with the QP
	if (m_cmSim && m_cmClient[qp->dip.Get()].state == 6)
		m_cmClient[qp->dip.Get()].state = 0;
	m_qpErrors++;
	Simulator::Cancel(qp->m_retxEvent);
	if (m_cc_mode == 1){
		Simulator::Cancel(qp->mlx.m_eventUpdateAlpha);
		Simulator::Cancel(qp->mlx.m_eventDecreaseRate);
		Simulator::Cancel(qp->mlx.m_rpTimer);
	}
	LinkEventLog::Log("RDMA %u QP_ERROR dst=%u sport=%u reason=%s acked=%lu size=%lu", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport, reason, (unsigned long)qp->snd_una, (unsigned long)qp->m_size);

	// take the qp out of the NIC and the lookup table
	std::vector<Ptr<RdmaQueuePair> > &qps = m_nic[GetNicIdxOfQp(qp)].qpGrp->m_qps;
	for (uint32_t i = 0; i < qps.size(); i++){
		if (qps[i] == qp){
			qps.erase(qps.begin() + i);
			break;
		}
	}
	DeleteQueuePair(qp);

	if (!m_reconnect){
		LinkEventLog::Log("RDMA %u FLOW_ABANDONED dst=%u sport=%u", m_node->GetId(), (qp->dip.Get() >> 8) & 0xffff, qp->sport);
		m_flowsAbandoned++;
		qp->m_notifyAppFinish();
		return;
	}
	// the application rebuilds the connection and sends the message again
	PendingConn pc;
	pc.size = m_restartMode == 1 ? qp->m_size - qp->snd_una : qp->m_size;
	pc.pg = qp->m_pg; pc.sip = qp->sip; pc.dip = qp->dip; pc.dport = qp->dport;
	pc.win = qp->m_win; pc.baseRtt = qp->m_baseRtt; pc.notifyAppFinish = qp->m_notifyAppFinish;
	pc.startTime = qp->startTime; pc.reconnects = qp->m_reconnects + 1;
	AddPendingConn(pc);
}

void RdmaHw::AddPendingConn(const PendingConn &pc_in){
	PendingConn pc = pc_in;
	pc.id = m_nextConnId++;
	pc.inProgress = false;
	m_pendingConns.push_back(pc);
	LinkEventLog::Log("RDMA %u CONN_PENDING id=%lu dst=%u size=%lu", m_node->GetId(), (unsigned long)pc.id, (pc.dip.Get() >> 8) & 0xffff, (unsigned long)pc.size);
	TryPendingConns();
}

void RdmaHw::TryPendingConns(){
	if (m_cmSim){
		std::set<uint32_t> dips;
		for (auto &pc : m_pendingConns)
			dips.insert(pc.dip.Get());
		for (auto dip : dips){
			if (m_connected.count(dip)){
				// the connection exists: hand it the waiting messages
				for (auto it = m_pendingConns.begin(); it != m_pendingConns.end(); ){
					if (it->dip.Get() != dip){ it++; continue; }
					PendingConn pc = *it;
					it = m_pendingConns.erase(it);
					Ptr<RdmaQueuePair> qp = CreateQp(pc.size, pc.pg, pc.sip, pc.dip, m_nextReconnPort++, pc.dport, pc.win, pc.baseRtt, pc.notifyAppFinish);
					qp->startTime = pc.startTime;
					qp->m_reconnects = pc.reconnects;
				}
			}else if (!m_peerProbe || m_confirmedPeer == dip){
				// Without the probe the host does not know who is on the circuit: it just tries.
				CmStart(dip);
			}
		}
		return;
	}
	for (auto &pc : m_pendingConns){
		if (pc.inProgress || !IsReachable(pc.dip.Get()))
			continue;
		pc.inProgress = true;
		LinkEventLog::Log("RDMA %u CONN_START id=%lu dst=%u", m_node->GetId(), (unsigned long)pc.id, (pc.dip.Get() >> 8) & 0xffff);
		Simulator::Schedule(m_reconnectDelay, &RdmaHw::CompleteConn, this, pc.id);
	}
}

void RdmaHw::CompleteConn(uint64_t id){
	for (auto it = m_pendingConns.begin(); it != m_pendingConns.end(); it++){
		if (it->id != id)
			continue;
		if (!IsReachable(it->dip.Get())){
			// the link went away during connection setup: wait for it again
			it->inProgress = false;
			LinkEventLog::Log("RDMA %u CONN_FAILED id=%lu dst=%u", m_node->GetId(), (unsigned long)id, (it->dip.Get() >> 8) & 0xffff);
			return;
		}
		PendingConn pc = *it;
		m_pendingConns.erase(it);
		m_connected.insert(pc.dip.Get());
		uint16_t sport = m_nextReconnPort++; // a new connection is a new QP: new flow id at the receiver
		LinkEventLog::Log("RDMA %u CONN_DONE id=%lu dst=%u sport=%u", m_node->GetId(), (unsigned long)id, (pc.dip.Get() >> 8) & 0xffff, sport);
		Ptr<RdmaQueuePair> qp = CreateQp(pc.size, pc.pg, pc.sip, pc.dip, sport, pc.dport, pc.win, pc.baseRtt, pc.notifyAppFinish);
		qp->startTime = pc.startTime; // completion time is measured from the original post
		qp->m_reconnects = pc.reconnects;
		return;
	}
}

void RdmaHw::AddTableEntry(Ipv4Address &dstAddr, uint32_t intf_idx){
	uint32_t dip = dstAddr.Get();
	m_rtTable[dip].push_back(intf_idx);
}

void RdmaHw::ClearTable(){
	m_rtTable.clear();
}

void RdmaHw::RedistributeQp(){
	// clear old qpGrp
	for (uint32_t i = 0; i < m_nic.size(); i++){
		if (m_nic[i].dev == NULL)
			continue;
		m_nic[i].qpGrp->Clear();
	}

	// redistribute qp
	for (auto &it : m_qpMap){
		Ptr<RdmaQueuePair> qp = it.second;
		uint32_t nic_idx = GetNicIdxOfQp(qp);
		m_nic[nic_idx].qpGrp->AddQp(qp);
		// Notify Nic
		m_nic[nic_idx].dev->ReassignedQp(qp);
	}
}

Ptr<Packet> RdmaHw::GetNxtPacket(Ptr<RdmaQueuePair> qp){
	uint32_t payload_size = qp->GetBytesLeft();
	if (m_mtu < payload_size)
		payload_size = m_mtu;
	Ptr<Packet> p = Create<Packet> (payload_size);
	// add SeqTsHeader
	SeqTsHeader seqTs;
	seqTs.SetSeq (qp->snd_nxt);
	seqTs.SetPG (qp->m_pg);
	p->AddHeader (seqTs);
	// add udp header
	UdpHeader udpHeader;
	udpHeader.SetDestinationPort (qp->dport);
	udpHeader.SetSourcePort (qp->sport);
	p->AddHeader (udpHeader);
	// add ipv4 header
	Ipv4Header ipHeader;
	ipHeader.SetSource (qp->sip);
	ipHeader.SetDestination (qp->dip);
	ipHeader.SetProtocol (0x11);
	ipHeader.SetPayloadSize (p->GetSize());
	ipHeader.SetTtl (64);
	ipHeader.SetTos (0);
	ipHeader.SetIdentification (qp->m_ipid);
	p->AddHeader(ipHeader);
	// add ppp header
	PppHeader ppp;
	ppp.SetProtocol (0x0021); // EtherToPpp(0x800), see point-to-point-net-device.cc
	p->AddHeader (ppp);

	// update state
	qp->snd_nxt += payload_size;
	qp->m_ipid++;

	// return
	return p;
}

void RdmaHw::PktSent(Ptr<RdmaQueuePair> qp, Ptr<Packet> pkt, Time interframeGap){
	qp->lastPktSize = pkt->GetSize();
	if (m_timeoutExp > 0){
		if (qp->snd_nxt - qp->snd_una <= m_mtu) // first outstanding packet: the timer runs from now
			qp->m_retxBase = Simulator::Now();
		if (!qp->m_retxEvent.IsRunning())
			qp->m_retxEvent = Simulator::Schedule(GetRetxTimeout(), &RdmaHw::RetxTimerFired, this, qp);
	}
	UpdateNextAvail(qp, interframeGap, pkt->GetSize());
}

void RdmaHw::UpdateNextAvail(Ptr<RdmaQueuePair> qp, Time interframeGap, uint32_t pkt_size){
	Time sendingTime;
	if (m_rateBound)
		sendingTime = interframeGap + Seconds(qp->m_rate.CalculateTxTime(pkt_size));
	else
		sendingTime = interframeGap + Seconds(qp->m_max_rate.CalculateTxTime(pkt_size));
	qp->m_nextAvail = Simulator::Now() + sendingTime;
}

void RdmaHw::ChangeRate(Ptr<RdmaQueuePair> qp, DataRate new_rate){
	#if 1
	Time sendingTime = Seconds(qp->m_rate.CalculateTxTime(qp->lastPktSize));
	Time new_sendintTime = Seconds(new_rate.CalculateTxTime(qp->lastPktSize));
	qp->m_nextAvail = qp->m_nextAvail + new_sendintTime - sendingTime;
	// update nic's next avail event
	uint32_t nic_idx = GetNicIdxOfQp(qp);
	m_nic[nic_idx].dev->UpdateNextAvail(qp->m_nextAvail);
	#endif

	// change to new rate
	qp->m_rate = new_rate;
}

#define PRINT_LOG 0
/******************************
 * Mellanox's version of DCQCN
 *****************************/
void RdmaHw::UpdateAlphaMlx(Ptr<RdmaQueuePair> q){
	#if PRINT_LOG
	//std::cout << Simulator::Now() << " alpha update:" << m_node->GetId() << ' ' << q->mlx.m_alpha << ' ' << (int)q->mlx.m_alpha_cnp_arrived << '\n';
	//printf("%lu alpha update: %08x %08x %u %u %.6lf->", Simulator::Now().GetTimeStep(), q->sip.Get(), q->dip.Get(), q->sport, q->dport, q->mlx.m_alpha);
	#endif
	if (q->mlx.m_alpha_cnp_arrived){
		q->mlx.m_alpha = (1 - m_g)*q->mlx.m_alpha + m_g; 	//binary feedback
	}else {
		q->mlx.m_alpha = (1 - m_g)*q->mlx.m_alpha; 	//binary feedback
	}
	#if PRINT_LOG
	//printf("%.6lf\n", q->mlx.m_alpha);
	#endif
	q->mlx.m_alpha_cnp_arrived = false; // clear the CNP_arrived bit
	ScheduleUpdateAlphaMlx(q);
}
void RdmaHw::ScheduleUpdateAlphaMlx(Ptr<RdmaQueuePair> q){
	q->mlx.m_eventUpdateAlpha = Simulator::Schedule(MicroSeconds(m_alpha_resume_interval), &RdmaHw::UpdateAlphaMlx, this, q);
}

void RdmaHw::cnp_received_mlx(Ptr<RdmaQueuePair> q){
	q->mlx.m_alpha_cnp_arrived = true; // set CNP_arrived bit for alpha update
	q->mlx.m_decrease_cnp_arrived = true; // set CNP_arrived bit for rate decrease
	if (q->mlx.m_first_cnp){
		// init alpha
		q->mlx.m_alpha = 1;
		q->mlx.m_alpha_cnp_arrived = false;
		// schedule alpha update
		ScheduleUpdateAlphaMlx(q);
		// schedule rate decrease
		ScheduleDecreaseRateMlx(q, 1); // add 1 ns to make sure rate decrease is after alpha update
		// set rate on first CNP
		q->mlx.m_targetRate = q->m_rate = m_rateOnFirstCNP * q->m_rate;
		q->mlx.m_first_cnp = false;
	}
}

void RdmaHw::CheckRateDecreaseMlx(Ptr<RdmaQueuePair> q){
	ScheduleDecreaseRateMlx(q, 0);
	if (q->mlx.m_decrease_cnp_arrived){
		#if PRINT_LOG
		printf("%lu rate dec: %08x %08x %u %u (%0.3lf %.3lf)->", Simulator::Now().GetTimeStep(), q->sip.Get(), q->dip.Get(), q->sport, q->dport, q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
		#endif
		bool clamp = true;
		if (!m_EcnClampTgtRate){
			if (q->mlx.m_rpTimeStage == 0)
				clamp = false;
		}
		if (clamp)
			q->mlx.m_targetRate = q->m_rate;
		q->m_rate = std::max(m_minRate, q->m_rate * (1 - q->mlx.m_alpha / 2));
		// reset rate increase related things
		q->mlx.m_rpTimeStage = 0;
		q->mlx.m_decrease_cnp_arrived = false;
		Simulator::Cancel(q->mlx.m_rpTimer);
		q->mlx.m_rpTimer = Simulator::Schedule(MicroSeconds(m_rpgTimeReset), &RdmaHw::RateIncEventTimerMlx, this, q);
		#if PRINT_LOG
		printf("(%.3lf %.3lf)\n", q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
		#endif
	}
}
void RdmaHw::ScheduleDecreaseRateMlx(Ptr<RdmaQueuePair> q, uint32_t delta){
	q->mlx.m_eventDecreaseRate = Simulator::Schedule(MicroSeconds(m_rateDecreaseInterval) + NanoSeconds(delta), &RdmaHw::CheckRateDecreaseMlx, this, q);
}

void RdmaHw::RateIncEventTimerMlx(Ptr<RdmaQueuePair> q){
	q->mlx.m_rpTimer = Simulator::Schedule(MicroSeconds(m_rpgTimeReset), &RdmaHw::RateIncEventTimerMlx, this, q);
	RateIncEventMlx(q);
	q->mlx.m_rpTimeStage++;
}
void RdmaHw::RateIncEventMlx(Ptr<RdmaQueuePair> q){
	// check which increase phase: fast recovery, active increase, hyper increase
	if (q->mlx.m_rpTimeStage < m_rpgThreshold){ // fast recovery
		FastRecoveryMlx(q);
	}else if (q->mlx.m_rpTimeStage == m_rpgThreshold){ // active increase
		ActiveIncreaseMlx(q);
	}else { // hyper increase
		HyperIncreaseMlx(q);
	}
}

void RdmaHw::FastRecoveryMlx(Ptr<RdmaQueuePair> q){
	#if PRINT_LOG
	printf("%lu fast recovery: %08x %08x %u %u (%0.3lf %.3lf)->", Simulator::Now().GetTimeStep(), q->sip.Get(), q->dip.Get(), q->sport, q->dport, q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
	#endif
	q->m_rate = (q->m_rate / 2) + (q->mlx.m_targetRate / 2);
	#if PRINT_LOG
	printf("(%.3lf %.3lf)\n", q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
	#endif
}
void RdmaHw::ActiveIncreaseMlx(Ptr<RdmaQueuePair> q){
	#if PRINT_LOG
	printf("%lu active inc: %08x %08x %u %u (%0.3lf %.3lf)->", Simulator::Now().GetTimeStep(), q->sip.Get(), q->dip.Get(), q->sport, q->dport, q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
	#endif
	// get NIC
	uint32_t nic_idx = GetNicIdxOfQp(q);
	Ptr<QbbNetDevice> dev = m_nic[nic_idx].dev;
	// increate rate
	q->mlx.m_targetRate += m_rai;
	if (q->mlx.m_targetRate > dev->GetDataRate())
		q->mlx.m_targetRate = dev->GetDataRate();
	q->m_rate = (q->m_rate / 2) + (q->mlx.m_targetRate / 2);
	#if PRINT_LOG
	printf("(%.3lf %.3lf)\n", q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
	#endif
}
void RdmaHw::HyperIncreaseMlx(Ptr<RdmaQueuePair> q){
	#if PRINT_LOG
	printf("%lu hyper inc: %08x %08x %u %u (%0.3lf %.3lf)->", Simulator::Now().GetTimeStep(), q->sip.Get(), q->dip.Get(), q->sport, q->dport, q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
	#endif
	// get NIC
	uint32_t nic_idx = GetNicIdxOfQp(q);
	Ptr<QbbNetDevice> dev = m_nic[nic_idx].dev;
	// increate rate
	q->mlx.m_targetRate += m_rhai;
	if (q->mlx.m_targetRate > dev->GetDataRate())
		q->mlx.m_targetRate = dev->GetDataRate();
	q->m_rate = (q->m_rate / 2) + (q->mlx.m_targetRate / 2);
	#if PRINT_LOG
	printf("(%.3lf %.3lf)\n", q->mlx.m_targetRate.GetBitRate() * 1e-9, q->m_rate.GetBitRate() * 1e-9);
	#endif
}

/***********************
 * High Precision CC
 ***********************/
void RdmaHw::HandleAckHp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch){
	uint32_t ack_seq = ch.ack.seq;
	// update rate
	if (ack_seq > qp->hp.m_lastUpdateSeq){ // if full RTT feedback is ready, do full update
		UpdateRateHp(qp, p, ch, false);
	}else{ // do fast react
		FastReactHp(qp, p, ch);
	}
}

void RdmaHw::UpdateRateHp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool fast_react){
	uint32_t next_seq = qp->snd_nxt;
	bool print = !fast_react || true;
	if (qp->hp.m_lastUpdateSeq == 0){ // first RTT
		qp->hp.m_lastUpdateSeq = next_seq;
		// store INT
		IntHeader &ih = ch.ack.ih;
		NS_ASSERT(ih.nhop <= IntHeader::maxHop);
		for (uint32_t i = 0; i < ih.nhop; i++)
			qp->hp.hop[i] = ih.hop[i];
		#if PRINT_LOG
		if (print){
			printf("%lu %s %08x %08x %u %u [%u,%u,%u]", Simulator::Now().GetTimeStep(), fast_react? "fast" : "update", qp->sip.Get(), qp->dip.Get(), qp->sport, qp->dport, qp->hp.m_lastUpdateSeq, ch.ack.seq, next_seq);
			for (uint32_t i = 0; i < ih.nhop; i++)
				printf(" %u %lu %lu", ih.hop[i].GetQlen(), ih.hop[i].GetBytes(), ih.hop[i].GetTime());
			printf("\n");
		}
		#endif
	}else {
		// check packet INT
		IntHeader &ih = ch.ack.ih;
		if (ih.nhop <= IntHeader::maxHop){
			double max_c = 0;
			bool inStable = false;
			#if PRINT_LOG
			if (print)
				printf("%lu %s %08x %08x %u %u [%u,%u,%u]", Simulator::Now().GetTimeStep(), fast_react? "fast" : "update", qp->sip.Get(), qp->dip.Get(), qp->sport, qp->dport, qp->hp.m_lastUpdateSeq, ch.ack.seq, next_seq);
			#endif
			// check each hop
			double U = 0;
			uint64_t dt = 0;
			bool updated[IntHeader::maxHop] = {false}, updated_any = false;
			NS_ASSERT(ih.nhop <= IntHeader::maxHop);
			for (uint32_t i = 0; i < ih.nhop; i++){
				if (m_sampleFeedback){
					if (ih.hop[i].GetQlen() == 0 && fast_react)
						continue;
				}
				updated[i] = updated_any = true;
				#if PRINT_LOG
				if (print)
					printf(" %u(%u) %lu(%lu) %lu(%lu)", ih.hop[i].GetQlen(), qp->hp.hop[i].GetQlen(), ih.hop[i].GetBytes(), qp->hp.hop[i].GetBytes(), ih.hop[i].GetTime(), qp->hp.hop[i].GetTime());
				#endif
				uint64_t tau = ih.hop[i].GetTimeDelta(qp->hp.hop[i]);;
				double duration = tau * 1e-9;
				double txRate = (ih.hop[i].GetBytesDelta(qp->hp.hop[i])) * 8 / duration;
				double u = txRate / ih.hop[i].GetLineRate() + (double)std::min(ih.hop[i].GetQlen(), qp->hp.hop[i].GetQlen()) * qp->m_max_rate.GetBitRate() / ih.hop[i].GetLineRate() /qp->m_win;
				#if PRINT_LOG
				if (print)
					printf(" %.3lf %.3lf", txRate, u);
				#endif
				if (!m_multipleRate){
					// for aggregate (single R)
					if (u > U){
						U = u;
						dt = tau;
					}
				}else {
					// for per hop (per hop R)
					if (tau > qp->m_baseRtt)
						tau = qp->m_baseRtt;
					qp->hp.hopState[i].u = (qp->hp.hopState[i].u * (qp->m_baseRtt - tau) + u * tau) / double(qp->m_baseRtt);
				}
				qp->hp.hop[i] = ih.hop[i];
			}

			DataRate new_rate;
			int32_t new_incStage;
			DataRate new_rate_per_hop[IntHeader::maxHop];
			int32_t new_incStage_per_hop[IntHeader::maxHop];
			if (!m_multipleRate){
				// for aggregate (single R)
				if (updated_any){
					if (dt > qp->m_baseRtt)
						dt = qp->m_baseRtt;
					qp->hp.u = (qp->hp.u * (qp->m_baseRtt - dt) + U * dt) / double(qp->m_baseRtt);
					max_c = qp->hp.u / m_targetUtil;

					if (max_c >= 1 || qp->hp.m_incStage >= m_miThresh){
						new_rate = qp->hp.m_curRate / max_c + m_rai;
						new_incStage = 0;
					}else{
						new_rate = qp->hp.m_curRate + m_rai;
						new_incStage = qp->hp.m_incStage+1;
					}
					if (new_rate < m_minRate)
						new_rate = m_minRate;
					if (new_rate > qp->m_max_rate)
						new_rate = qp->m_max_rate;
					#if PRINT_LOG
					if (print)
						printf(" u=%.6lf U=%.3lf dt=%u max_c=%.3lf", qp->hp.u, U, dt, max_c);
					#endif
					#if PRINT_LOG
					if (print)
						printf(" rate:%.3lf->%.3lf\n", qp->hp.m_curRate.GetBitRate()*1e-9, new_rate.GetBitRate()*1e-9);
					#endif
				}
			}else{
				// for per hop (per hop R)
				new_rate = qp->m_max_rate;
				for (uint32_t i = 0; i < ih.nhop; i++){
					if (updated[i]){
						double c = qp->hp.hopState[i].u / m_targetUtil;
						if (c >= 1 || qp->hp.hopState[i].incStage >= m_miThresh){
							new_rate_per_hop[i] = qp->hp.hopState[i].Rc / c + m_rai;
							new_incStage_per_hop[i] = 0;
						}else{
							new_rate_per_hop[i] = qp->hp.hopState[i].Rc + m_rai;
							new_incStage_per_hop[i] = qp->hp.hopState[i].incStage+1;
						}
						// bound rate
						if (new_rate_per_hop[i] < m_minRate)
							new_rate_per_hop[i] = m_minRate;
						if (new_rate_per_hop[i] > qp->m_max_rate)
							new_rate_per_hop[i] = qp->m_max_rate;
						// find min new_rate
						if (new_rate_per_hop[i] < new_rate)
							new_rate = new_rate_per_hop[i];
						#if PRINT_LOG
						if (print)
							printf(" [%u]u=%.6lf c=%.3lf", i, qp->hp.hopState[i].u, c);
						#endif
						#if PRINT_LOG
						if (print)
							printf(" %.3lf->%.3lf", qp->hp.hopState[i].Rc.GetBitRate()*1e-9, new_rate.GetBitRate()*1e-9);
						#endif
					}else{
						if (qp->hp.hopState[i].Rc < new_rate)
							new_rate = qp->hp.hopState[i].Rc;
					}
				}
				#if PRINT_LOG
				printf("\n");
				#endif
			}
			if (updated_any)
				ChangeRate(qp, new_rate);
			if (!fast_react){
				if (updated_any){
					qp->hp.m_curRate = new_rate;
					qp->hp.m_incStage = new_incStage;
				}
				if (m_multipleRate){
					// for per hop (per hop R)
					for (uint32_t i = 0; i < ih.nhop; i++){
						if (updated[i]){
							qp->hp.hopState[i].Rc = new_rate_per_hop[i];
							qp->hp.hopState[i].incStage = new_incStage_per_hop[i];
						}
					}
				}
			}
		}
		if (!fast_react){
			if (next_seq > qp->hp.m_lastUpdateSeq)
				qp->hp.m_lastUpdateSeq = next_seq; //+ rand() % 2 * m_mtu;
		}
	}
}

void RdmaHw::FastReactHp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch){
	if (m_fast_react)
		UpdateRateHp(qp, p, ch, true);
}

/**********************
 * TIMELY
 *********************/
void RdmaHw::HandleAckTimely(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch){
	uint32_t ack_seq = ch.ack.seq;
	// update rate
	if (ack_seq > qp->tmly.m_lastUpdateSeq){ // if full RTT feedback is ready, do full update
		UpdateRateTimely(qp, p, ch, false);
	}else{ // do fast react
		FastReactTimely(qp, p, ch);
	}
}
void RdmaHw::UpdateRateTimely(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool us){
	uint32_t next_seq = qp->snd_nxt;
	uint64_t rtt = Simulator::Now().GetTimeStep() - ch.ack.ih.ts;
	bool print = !us;
	if (qp->tmly.m_lastUpdateSeq != 0){ // not first RTT
		int64_t new_rtt_diff = (int64_t)rtt - (int64_t)qp->tmly.lastRtt;
		double rtt_diff = (1 - m_tmly_alpha) * qp->tmly.rttDiff + m_tmly_alpha * new_rtt_diff;
		double gradient = rtt_diff / m_tmly_minRtt;
		bool inc = false;
		double c = 0;
		#if PRINT_LOG
		if (print)
			printf("%lu node:%u rtt:%lu rttDiff:%.0lf gradient:%.3lf rate:%.3lf", Simulator::Now().GetTimeStep(), m_node->GetId(), rtt, rtt_diff, gradient, qp->tmly.m_curRate.GetBitRate() * 1e-9);
		#endif
		if (rtt < m_tmly_TLow){
			inc = true;
		}else if (rtt > m_tmly_THigh){
			c = 1 - m_tmly_beta * (1 - (double)m_tmly_THigh / rtt);
			inc = false;
		}else if (gradient <= 0){
			inc = true;
		}else{
			c = 1 - m_tmly_beta * gradient;
			if (c < 0)
				c = 0;
			inc = false;
		}
		if (inc){
			if (qp->tmly.m_incStage < 5){
				qp->m_rate = qp->tmly.m_curRate + m_rai;
			}else{
				qp->m_rate = qp->tmly.m_curRate + m_rhai;
			}
			if (qp->m_rate > qp->m_max_rate)
				qp->m_rate = qp->m_max_rate;
			if (!us){
				qp->tmly.m_curRate = qp->m_rate;
				qp->tmly.m_incStage++;
				qp->tmly.rttDiff = rtt_diff;
			}
		}else{
			qp->m_rate = std::max(m_minRate, qp->tmly.m_curRate * c); 
			if (!us){
				qp->tmly.m_curRate = qp->m_rate;
				qp->tmly.m_incStage = 0;
				qp->tmly.rttDiff = rtt_diff;
			}
		}
		#if PRINT_LOG
		if (print){
			printf(" %c %.3lf\n", inc? '^':'v', qp->m_rate.GetBitRate() * 1e-9);
		}
		#endif
	}
	if (!us && next_seq > qp->tmly.m_lastUpdateSeq){
		qp->tmly.m_lastUpdateSeq = next_seq;
		// update
		qp->tmly.lastRtt = rtt;
	}
}
void RdmaHw::FastReactTimely(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch){
}

/**********************
 * DCTCP
 *********************/
void RdmaHw::HandleAckDctcp(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch){
	uint32_t ack_seq = ch.ack.seq;
	uint8_t cnp = (ch.ack.flags >> qbbHeader::FLAG_CNP) & 1;
	bool new_batch = false;

	// update alpha
	qp->dctcp.m_ecnCnt += (cnp > 0);
	if (ack_seq > qp->dctcp.m_lastUpdateSeq){ // if full RTT feedback is ready, do alpha update
		#if PRINT_LOG
		printf("%lu %s %08x %08x %u %u [%u,%u,%u] %.3lf->", Simulator::Now().GetTimeStep(), "alpha", qp->sip.Get(), qp->dip.Get(), qp->sport, qp->dport, qp->dctcp.m_lastUpdateSeq, ch.ack.seq, qp->snd_nxt, qp->dctcp.m_alpha);
		#endif
		new_batch = true;
		if (qp->dctcp.m_lastUpdateSeq == 0){ // first RTT
			qp->dctcp.m_lastUpdateSeq = qp->snd_nxt;
			qp->dctcp.m_batchSizeOfAlpha = qp->snd_nxt / m_mtu + 1;
		}else {
			double frac = std::min(1.0, double(qp->dctcp.m_ecnCnt) / qp->dctcp.m_batchSizeOfAlpha);
			qp->dctcp.m_alpha = (1 - m_g) * qp->dctcp.m_alpha + m_g * frac;
			qp->dctcp.m_lastUpdateSeq = qp->snd_nxt;
			qp->dctcp.m_ecnCnt = 0;
			qp->dctcp.m_batchSizeOfAlpha = (qp->snd_nxt - ack_seq) / m_mtu + 1;
			#if PRINT_LOG
			printf("%.3lf F:%.3lf", qp->dctcp.m_alpha, frac);
			#endif
		}
		#if PRINT_LOG
		printf("\n");
		#endif
	}

	// check cwr exit
	if (qp->dctcp.m_caState == 1){
		if (ack_seq > qp->dctcp.m_highSeq)
			qp->dctcp.m_caState = 0;
	}

	// check if need to reduce rate: ECN and not in CWR
	if (cnp && qp->dctcp.m_caState == 0){
		#if PRINT_LOG
		printf("%lu %s %08x %08x %u %u %.3lf->", Simulator::Now().GetTimeStep(), "rate", qp->sip.Get(), qp->dip.Get(), qp->sport, qp->dport, qp->m_rate.GetBitRate()*1e-9);
		#endif
		qp->m_rate = std::max(m_minRate, qp->m_rate * (1 - qp->dctcp.m_alpha / 2));
		#if PRINT_LOG
		printf("%.3lf\n", qp->m_rate.GetBitRate() * 1e-9);
		#endif
		qp->dctcp.m_caState = 1;
		qp->dctcp.m_highSeq = qp->snd_nxt;
	}

	// additive inc
	if (qp->dctcp.m_caState == 0 && new_batch)
		qp->m_rate = std::min(qp->m_max_rate, qp->m_rate + m_dctcp_rai);
}

/*********************
 * HPCC-PINT
 ********************/
void RdmaHw::SetPintSmplThresh(double p){
       pint_smpl_thresh = (uint32_t)(65536 * p);
}
void RdmaHw::HandleAckHpPint(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch){
       uint32_t ack_seq = ch.ack.seq;
       if (rand() % 65536 >= pint_smpl_thresh)
               return;
       // update rate
       if (ack_seq > qp->hpccPint.m_lastUpdateSeq){ // if full RTT feedback is ready, do full update
               UpdateRateHpPint(qp, p, ch, false);
       }else{ // do fast react
               UpdateRateHpPint(qp, p, ch, true);
       }
}

void RdmaHw::UpdateRateHpPint(Ptr<RdmaQueuePair> qp, Ptr<Packet> p, CustomHeader &ch, bool fast_react){
       uint32_t next_seq = qp->snd_nxt;
       if (qp->hpccPint.m_lastUpdateSeq == 0){ // first RTT
               qp->hpccPint.m_lastUpdateSeq = next_seq;
       }else {
               // check packet INT
               IntHeader &ih = ch.ack.ih;
               double U = Pint::decode_u(ih.GetPower());

               DataRate new_rate;
               int32_t new_incStage;
               double max_c = U / m_targetUtil;

               if (max_c >= 1 || qp->hpccPint.m_incStage >= m_miThresh){
                       new_rate = qp->hpccPint.m_curRate / max_c + m_rai;
                       new_incStage = 0;
               }else{
                       new_rate = qp->hpccPint.m_curRate + m_rai;
                       new_incStage = qp->hpccPint.m_incStage+1;
               }
               if (new_rate < m_minRate)
                       new_rate = m_minRate;
               if (new_rate > qp->m_max_rate)
                       new_rate = qp->m_max_rate;
               ChangeRate(qp, new_rate);
               if (!fast_react){
                       qp->hpccPint.m_curRate = new_rate;
                       qp->hpccPint.m_incStage = new_incStage;
               }
               if (!fast_react){
                       if (next_seq > qp->hpccPint.m_lastUpdateSeq)
                               qp->hpccPint.m_lastUpdateSeq = next_seq; //+ rand() % 2 * m_mtu;
               }
       }
}

}

/******************************
 * Simulated connection management
 *****************************/
namespace {
enum { CT_ARP_REQ = 1, CT_ARP_REPLY, CT_CM_REQ, CT_CM_REP, CT_CM_RTU, CT_PROBE, CT_PROBE_REPLY };
const char *CtName(uint16_t t){
	static const char *n[] = {"?", "ARP_REQ", "ARP_REPLY", "CM_REQ", "CM_REP", "CM_RTU", "PROBE", "PROBE_REPLY"};
	return t <= 7 ? n[t] : "?";
}
}

namespace ns3 {

Ptr<QbbNetDevice> RdmaHw::OcsDev(){
	for (uint32_t i = 0; i < m_nic.size(); i++)
		if (m_nic[i].dev != 0)
			return m_nic[i].dev;
	return 0;
}

// Control messages travel over the circuit like any other packet: they take
// the link's time, and are lost if the circuit is dark or leads elsewhere.
void RdmaHw::SendCtrl(uint16_t type, uint32_t dip, uint32_t token){
	Ptr<QbbNetDevice> dev = OcsDev();
	uint32_t dst = (dip >> 8) & 0xffff;
	if (dev == 0 || !dev->IsLinkUp()){
		m_ctrlNotSent++;
		LinkEventLog::Log("RDMA %u CTRL_NOT_SENT type=%s dst=%u reason=link_down", m_node->GetId(), CtName(type), dst);
		return;
	}
	Ptr<Packet> p = Create<Packet>(64);
	SeqTsHeader seqTs;
	seqTs.SetSeq(token);
	seqTs.SetPG(0);
	p->AddHeader(seqTs);
	UdpHeader udpHeader;
	udpHeader.SetDestinationPort(CTRL_PORT);
	udpHeader.SetSourcePort(type);
	p->AddHeader(udpHeader);
	Ipv4Header ipHeader;
	ipHeader.SetSource(Ipv4Address(GetMyIp()));
	ipHeader.SetDestination(Ipv4Address(dip));
	ipHeader.SetProtocol(0x11);
	ipHeader.SetPayloadSize(p->GetSize());
	ipHeader.SetTtl(64);
	ipHeader.SetTos(0);
	p->AddHeader(ipHeader);
	AddHeader(p, 0x800);
	m_ctrlSent++;
	LinkEventLog::Log("RDMA %u CTRL_TX type=%s dst=%u", m_node->GetId(), CtName(type), type == CT_PROBE ? 65535u : dst);
	dev->RdmaEnqueueHighPrioQ(p);
	dev->TriggerTransmit();
}

void RdmaHw::ReceiveCtrl(CustomHeader &ch){
	uint16_t type = ch.udp.sport;
	// A probe and an ARP request are broadcasts; everything else must be addressed to this host.
	if (type == CT_ARP_REQ){
		if (ch.dip != GetMyIp())
			return; // asking for someone else: no answer
	}else if (type != CT_PROBE && ch.dip != GetMyIp()){
		m_wrongDstDrops++;
		return;
	}
	Time cost = (type == CT_ARP_REQ || type == CT_ARP_REPLY) ? m_cm.arpProc
		: (type == CT_PROBE || type == CT_PROBE_REPLY) ? m_cm.probeProc : Time(0); // CM messages are charged in their handlers
	Simulator::Schedule(cost, &RdmaHw::CtrlArrived, this, type, ch.sip, ch.udp.seq);
}

void RdmaHw::CtrlArrived(uint16_t type, uint32_t sip, uint32_t token){
	uint32_t src = (sip >> 8) & 0xffff;
	switch (type){
	case CT_ARP_REQ:
		m_neigh.insert(sip); // the request tells us the sender's address too
		SendCtrl(CT_ARP_REPLY, sip, token);
		break;
	case CT_ARP_REPLY: {
		m_neigh.insert(sip);
		CmClient &c = m_cmClient[sip];
		if (c.state == 2 && c.token == token){
			Simulator::Cancel(c.timer);
			LinkEventLog::Log("RDMA %u CM_STEP dst=%u step=addr_resolved", m_node->GetId(), src);
			CmAddrResolved(sip);
		}
		break;
	}
	case CT_CM_REQ: {
		CmServer &s = m_cmServer[sip];
		if (s.token == token && s.state == 1)
			break; // a retransmission of the request we are already working on
		if (s.token == token && s.state == 2){
			SendCtrl(CT_CM_REP, sip, token); // our reply was lost
			break;
		}
		s.token = token;
		s.state = 1;
		LinkEventLog::Log("RDMA %u CM_STEP src=%u step=req_received", m_node->GetId(), src);
		// handle the request, create a queue pair, take it to INIT, RTR and RTS
		Simulator::Schedule(m_cm.msgProc + m_cm.createQp + m_cm.modifyQp + m_cm.modifyQp + m_cm.modifyQp, &RdmaHw::CmServerAccept, this, sip, token);
		break;
	}
	case CT_CM_REP: {
		CmClient &c = m_cmClient[sip];
		if (c.token != token)
			break;
		if (c.state == 4){
			Simulator::Cancel(c.timer);
			c.state = 5;
			LinkEventLog::Log("RDMA %u CM_STEP dst=%u step=rep_received", m_node->GetId(), src);
			// handle the reply, take the queue pair to RTR and RTS
			c.timer = Simulator::Schedule(m_cm.msgProc + m_cm.modifyQp + m_cm.modifyQp, &RdmaHw::CmClientEstablished, this, sip, token);
		}else if (c.state == 6){
			SendCtrl(CT_CM_RTU, sip, token); // our ready-to-use was lost
		}
		break;
	}
	case CT_CM_RTU:
		LinkEventLog::Log("RDMA %u CM_STEP src=%u step=rtu_received", m_node->GetId(), src);
		break;
	case CT_PROBE:
		SendCtrl(CT_PROBE_REPLY, sip, token);
		break;
	case CT_PROBE_REPLY: {
		Ptr<QbbNetDevice> dev = OcsDev();
		if (!m_peerProbe || m_confirmedPeer != 0 || dev == 0 || !dev->IsLinkUp())
			break;
		m_confirmedPeer = sip;
		Simulator::Cancel(m_probeEvent);
		LinkEventLog::Log("RDMA %u PEER_CONFIRMED peer=%u", m_node->GetId(), src);
		AfterLinkUp(GetNicIdxOfDev(dev));
		break;
	}
	}
}

void RdmaHw::SendProbe(){
	Ptr<QbbNetDevice> dev = OcsDev();
	if (dev == 0 || !dev->IsLinkUp() || m_confirmedPeer != 0)
		return;
	SendCtrl(CT_PROBE, 0xffffffff, 0);
	m_probeEvent = Simulator::Schedule(m_cm.probeRetry, &RdmaHw::SendProbe, this);
}

// ---- client side ----
// states: 0 idle, 1 local setup, 2 resolving the address, 3 creating the queue pair,
//         4 request sent, 5 configuring the queue pair, 6 established
void RdmaHw::CmStart(uint32_t dip){
	CmClient &c = m_cmClient[dip];
	Ptr<QbbNetDevice> dev = OcsDev();
	if (c.state != 0 || dev == 0 || !dev->IsLinkUp())
		return;
	c.state = 1;
	c.token = ++m_cmToken;
	c.tries = 0;
	c.start = Simulator::Now();
	LinkEventLog::Log("RDMA %u CONN_START id=%u dst=%u", m_node->GetId(), c.token, (dip >> 8) & 0xffff);
	c.timer = Simulator::Schedule(m_cm.local, &RdmaHw::CmResolveAddr, this, dip, c.token);
}

void RdmaHw::CmResolveAddr(uint32_t dip, uint32_t token){
	CmClient &c = m_cmClient[dip];
	if (c.state != 1 || c.token != token)
		return;
	if (m_neigh.count(dip)){
		LinkEventLog::Log("RDMA %u CM_STEP dst=%u step=addr_cached", m_node->GetId(), (dip >> 8) & 0xffff);
		CmAddrResolved(dip);
		return;
	}
	c.state = 2;
	c.tries = 0;
	CmSendArp(dip, token);
}

void RdmaHw::CmSendArp(uint32_t dip, uint32_t token){
	CmClient &c = m_cmClient[dip];
	if (c.state != 2 || c.token != token)
		return;
	if (c.tries >= m_cm.arpSolicit){
		CmFail(dip, "addr_unresolved", true);
		return;
	}
	c.tries++;
	SendCtrl(CT_ARP_REQ, dip, token);
	c.timer = Simulator::Schedule(m_cm.arpRetrans, &RdmaHw::CmSendArp, this, dip, token);
}

void RdmaHw::CmAddrResolved(uint32_t dip){
	CmClient &c = m_cmClient[dip];
	c.state = 3;
	c.tries = 0;
	// create the queue pair and take it to INIT, then send the request
	c.timer = Simulator::Schedule(m_cm.createQp + m_cm.modifyQp, &RdmaHw::CmSendReq, this, dip, c.token);
}

void RdmaHw::CmSendReq(uint32_t dip, uint32_t token){
	CmClient &c = m_cmClient[dip];
	if ((c.state != 3 && c.state != 4) || c.token != token)
		return;
	if (c.state == 4 && c.tries > m_cm.reqRetries){
		CmFail(dip, "req_timeout", true);
		return;
	}
	if (c.state == 3)
		LinkEventLog::Log("RDMA %u CM_STEP dst=%u step=qp_created", m_node->GetId(), (dip >> 8) & 0xffff);
	c.state = 4;
	c.tries++;
	SendCtrl(CT_CM_REQ, dip, token);
	c.timer = Simulator::Schedule(m_cm.reqTimeout, &RdmaHw::CmSendReq, this, dip, token);
}

void RdmaHw::CmClientEstablished(uint32_t dip, uint32_t token){
	CmClient &c = m_cmClient[dip];
	if (c.state != 5 || c.token != token)
		return;
	c.state = 6;
	SendCtrl(CT_CM_RTU, dip, token);
	m_connected.insert(dip);
	LinkEventLog::Log("RDMA %u CONN_DONE id=%u dst=%u setup_ns=%lu", m_node->GetId(), token, (dip >> 8) & 0xffff, (unsigned long)(Simulator::Now() - c.start).GetNanoSeconds());
	TryPendingConns();
}

void RdmaHw::CmFail(uint32_t dip, const char *reason, bool retry){
	CmClient &c = m_cmClient[dip];
	Simulator::Cancel(c.timer);
	LinkEventLog::Log("RDMA %u CONN_FAILED id=%u dst=%u reason=%s", m_node->GetId(), c.token, (dip >> 8) & 0xffff, reason);
	c.state = 0;
	if (retry) // the application tries again
		Simulator::ScheduleNow(&RdmaHw::TryPendingConns, this);
}

// ---- server side ----
void RdmaHw::CmServerAccept(uint32_t sip, uint32_t token){
	CmServer &s = m_cmServer[sip];
	if (s.token != token || s.state != 1)
		return;
	s.state = 2;
	m_srvConn.insert(sip); // the queue pair can receive from now on
	LinkEventLog::Log("RDMA %u CM_STEP src=%u step=qp_ready", m_node->GetId(), (sip >> 8) & 0xffff);
	SendCtrl(CT_CM_REP, sip, token);
}

} // namespace ns3
