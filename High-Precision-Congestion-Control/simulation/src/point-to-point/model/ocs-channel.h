#ifndef OCS_CHANNEL_H
#define OCS_CHANNEL_H

#include <vector>
#include <map>
#include <utility>
#include "qbb-channel.h"

namespace ns3 {

/**
 * An optical circuit switch (OCS) modelled as a channel.
 *
 * Any number of QbbNetDevices attach to it, one per port. A port map says
 * which port each port is currently connected to; a port with no entry is
 * dark. The switch has no buffering: a packet transmitted on a connected port
 * arrives at its peer after the propagation delay, and a packet transmitted on
 * a dark port is lost.
 *
 * A reconfiguration breaks every circuit whose endpoints change, waits the
 * switching time, then establishes the new circuits. Devices are told when
 * the light they receive disappears (SignalLoss) and reappears
 * (SignalDetect); what they do about it is the NIC's link state machine.
 */
class OcsChannel : public QbbChannel {
public:
	typedef std::vector<std::pair<uint32_t, uint32_t> > CircuitList; // pairs of node ids

	static TypeId GetTypeId (void);
	OcsChannel ();

	virtual void Attach (Ptr<QbbNetDevice> device);
	virtual bool TransmitStart (Ptr<Packet> p, Ptr<QbbNetDevice> src, Time txTime);
	virtual uint32_t GetNDevices (void) const;
	virtual Ptr<NetDevice> GetDevice (uint32_t i) const;

	// Circuits that exist at the start of the simulation. The links are up immediately.
	void SetInitialCircuits (const CircuitList &circuits);
	// Reconfigure to the given circuit set at an absolute time. Ports not named go dark.
	// If noticeGuard > 0, hosts whose circuit will change are told that long in advance.
	void ScheduleReconfig (Time at, const CircuitList &circuits, Time noticeGuard);

	int32_t GetPeerPort (uint32_t port) const;
	uint64_t m_dropsDark;     // packets transmitted into a dark port
	uint64_t m_dropsInFlight; // packets in flight when their circuit was broken

private:
	std::vector<int32_t> ToPortMap (const CircuitList &circuits) const;
	std::string Describe (const CircuitList &circuits) const;
	void Notice (CircuitList circuits);
	void Reconfigure (CircuitList circuits);
	void Establish (uint32_t a, uint32_t b, uint64_t gen);
	void Deliver (Ptr<Packet> p, uint32_t srcPort, uint32_t dstPort, uint64_t epoch);

	Time m_switchTime;
	std::vector<Ptr<QbbNetDevice> > m_ports;
	std::map<uint32_t, uint32_t> m_node2port;
	std::vector<int32_t> m_peer;   // established peer port, -1 if dark
	std::vector<uint64_t> m_epoch; // bumped every time a port's circuit is broken
	uint64_t m_gen;                // reconfiguration generation
};

} // namespace ns3

#endif /* OCS_CHANNEL_H */
