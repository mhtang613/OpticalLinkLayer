#include <cstdio>
#include <cstdarg>
#include <ns3/simulator.h>
#include "link-event-log.h"

namespace ns3 {

FILE *LinkEventLog::m_file = NULL;

void LinkEventLog::Open(const std::string &path){
	Close();
	m_file = fopen(path.c_str(), "w");
}

void LinkEventLog::Close(){
	if (m_file != NULL){
		fclose(m_file);
		m_file = NULL;
	}
}

bool LinkEventLog::Enabled(){
	return m_file != NULL;
}

void LinkEventLog::Log(const char *fmt, ...){
	if (m_file == NULL)
		return;
	fprintf(m_file, "%lu ", (unsigned long)Simulator::Now().GetTimeStep());
	va_list args;
	va_start(args, fmt);
	vfprintf(m_file, fmt, args);
	va_end(args);
	fputc('\n', m_file);
	fflush(m_file);
}

} // namespace ns3
