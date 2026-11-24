#ifndef LINK_EVENT_LOG_H
#define LINK_EVENT_LOG_H

#include <cstdio>
#include <string>

namespace ns3 {

/**
 * A single, optional text log of link-layer and RDMA recovery events.
 *
 * Every line is "<time_ns> <text>". The log is shared by the OCS channel
 * (OCS ...), the NIC link state machine (NIC ...) and the RDMA transport
 * (RDMA ...). Nothing is written until Open() is called.
 */
class LinkEventLog {
public:
	static void Open(const std::string &path);
	static void Close();
	static bool Enabled();
	static void Log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
private:
	static FILE *m_file;
};

} // namespace ns3

#endif /* LINK_EVENT_LOG_H */
