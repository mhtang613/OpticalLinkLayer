#include <sstream>
#include "ns3/simulator.h"
#include "ns3/packet.h"
#include "ns3/node.h"
#include "ns3/log.h"
#include "ocs-channel.h"
#include "qbb-net-device.h"
#include "link-event-log.h"

NS_LOG_COMPONENT_DEFINE ("OcsChannel");

namespace ns3 {

NS_OBJECT_ENSURE_REGISTERED (OcsChannel);

TypeId OcsChannel::GetTypeId (void)
{
	static TypeId tid = TypeId ("ns3::OcsChannel")
		.SetParent<QbbChannel> ()
		.AddConstructor<OcsChannel> ()
		.AddAttribute ("SwitchTime", "Time the OCS takes to move a circuit; the affected ports are dark for this long",
				TimeValue (MilliSeconds (50)),
				MakeTimeAccessor (&OcsChannel::m_switchTime),
				MakeTimeChecker ())
		;
	return tid;
}

OcsChannel::OcsChannel ()
	: QbbChannel (), m_dropsDark (0), m_dropsInFlight (0), m_gen (0)
{
}

void OcsChannel::Attach (Ptr<QbbNetDevice> device)
{
	NS_ASSERT (device != 0);
	uint32_t node = device->GetNode ()->GetId ();
	NS_ASSERT_MSG (m_node2port.find (node) == m_node2port.end (), "OcsChannel: one port per node");
	m_node2port[node] = m_ports.size ();
	m_ports.push_back (device);
	m_peer.push_back (-1);
	m_epoch.push_back (0);
}

uint32_t OcsChannel::GetNDevices (void) const
{
	return m_ports.size ();
}

Ptr<NetDevice> OcsChannel::GetDevice (uint32_t i) const
{
	return m_ports[i];
}

int32_t OcsChannel::GetPeerPort (uint32_t port) const
{
	return m_peer[port];
}

std::vector<int32_t> OcsChannel::ToPortMap (const CircuitList &circuits) const
{
	std::vector<int32_t> map (m_ports.size (), -1);
	for (uint32_t i = 0; i < circuits.size (); i++){
		std::map<uint32_t, uint32_t>::const_iterator a = m_node2port.find (circuits[i].first);
		std::map<uint32_t, uint32_t>::const_iterator b = m_node2port.find (circuits[i].second);
		NS_ASSERT_MSG (a != m_node2port.end () && b != m_node2port.end (), "OcsChannel: circuit names a node with no OCS port");
		NS_ASSERT_MSG (a->second != b->second, "OcsChannel: circuit connects a port to itself");
		NS_ASSERT_MSG (map[a->second] == -1 && map[b->second] == -1, "OcsChannel: a port appears in two circuits");
		map[a->second] = b->second;
		map[b->second] = a->second;
	}
	return map;
}

std::string OcsChannel::Describe (const CircuitList &circuits) const
{
	std::ostringstream oss;
	for (uint32_t i = 0; i < circuits.size (); i++)
		oss << (i ? "," : "") << circuits[i].first << "-" << circuits[i].second;
	if (circuits.empty ())
		oss << "none";
	return oss.str ();
}

void OcsChannel::SetInitialCircuits (const CircuitList &circuits)
{
	std::vector<int32_t> map = ToPortMap (circuits);
	m_peer = map;
	LinkEventLog::Log ("OCS INIT circuits=%s", Describe (circuits).c_str ());
	for (uint32_t i = 0; i < m_ports.size (); i++){
		if (m_peer[i] >= 0)
			m_ports[i]->OcsInitialUp (m_ports[m_peer[i]]);
	}
}

void OcsChannel::ScheduleReconfig (Time at, const CircuitList &circuits, Time noticeGuard)
{
	ToPortMap (circuits); // validate now, not in the middle of the run
	Time now = Simulator::Now ();
	NS_ASSERT_MSG (at >= now, "OcsChannel: reconfiguration scheduled in the past");
	if (noticeGuard > Time (0)){
		Time noticeAt = at - noticeGuard > now ? at - noticeGuard : now;
		Simulator::Schedule (noticeAt - now, &OcsChannel::Notice, this, circuits);
	}
	Simulator::Schedule (at - now, &OcsChannel::Reconfigure, this, circuits);
}

void OcsChannel::Notice (CircuitList circuits)
{
	std::vector<int32_t> target = ToPortMap (circuits);
	for (uint32_t i = 0; i < m_ports.size (); i++){
		if (m_peer[i] >= 0 && target[i] != m_peer[i])
			m_ports[i]->ReconfigNotice ();
	}
}

void OcsChannel::Reconfigure (CircuitList circuits)
{
	std::vector<int32_t> target = ToPortMap (circuits);
	m_gen++;
	LinkEventLog::Log ("OCS CMD gen=%lu circuits=%s switch_time_ns=%lu", (unsigned long)m_gen, Describe (circuits).c_str (), (unsigned long)m_switchTime.GetNanoSeconds ());

	// break every established circuit that is not kept
	for (uint32_t i = 0; i < m_ports.size (); i++){
		if (m_peer[i] >= 0 && target[i] != m_peer[i]){
			m_peer[i] = -1;
			m_epoch[i]++;
			LinkEventLog::Log ("OCS BREAK node=%u", m_ports[i]->GetNode ()->GetId ());
			m_ports[i]->SignalLoss ();
		}
	}
	// establish the new circuits after the switching time
	for (uint32_t i = 0; i < m_ports.size (); i++){
		if (target[i] > (int32_t)i && m_peer[i] != target[i])
			Simulator::Schedule (m_switchTime, &OcsChannel::Establish, this, i, (uint32_t)target[i], m_gen);
	}
}

void OcsChannel::Establish (uint32_t a, uint32_t b, uint64_t gen)
{
	if (gen != m_gen) // superseded by a later reconfiguration
		return;
	m_peer[a] = b;
	m_peer[b] = a;
	LinkEventLog::Log ("OCS CONNECT a=%u b=%u", m_ports[a]->GetNode ()->GetId (), m_ports[b]->GetNode ()->GetId ());
	m_ports[a]->SignalDetect (m_ports[b]);
	m_ports[b]->SignalDetect (m_ports[a]);
}

bool OcsChannel::TransmitStart (Ptr<Packet> p, Ptr<QbbNetDevice> src, Time txTime)
{
	std::map<uint32_t, uint32_t>::const_iterator it = m_node2port.find (src->GetNode ()->GetId ());
	NS_ASSERT (it != m_node2port.end ());
	uint32_t i = it->second;
	if (m_peer[i] < 0){
		// light goes into a dark port; the sender cannot tell
		m_dropsDark++;
		return true;
	}
	uint32_t j = m_peer[i];
	Simulator::ScheduleWithContext (m_ports[j]->GetNode ()->GetId (), txTime + m_delay,
			&OcsChannel::Deliver, this, p, i, j, m_epoch[i]);
	return true;
}

void OcsChannel::Deliver (Ptr<Packet> p, uint32_t srcPort, uint32_t dstPort, uint64_t epoch)
{
	if (m_peer[srcPort] != (int32_t)dstPort || m_epoch[srcPort] != epoch){
		m_dropsInFlight++; // the circuit was broken while the packet was in flight
		return;
	}
	m_ports[dstPort]->Receive (p);
}

} // namespace ns3
