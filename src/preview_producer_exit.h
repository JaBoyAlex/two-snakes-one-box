#pragma once

#include <string>
#include <windows.h>

namespace twin_snakes
{
// The supervisor signals the event after the producer exits. It can also be watched
// directly so a worker can wait for the first scene even during a long menu session.
class PreviewProducerExit
{
public:
  explicit PreviewProducerExit(const char* display_mapping, DWORD supervisor_id = 0)
  {
    if (display_mapping && *display_mapping)
    {
      const auto name = std::string(display_mapping) + "-producer-stopped";
      m_event = OpenEventA(SYNCHRONIZE, FALSE, name.c_str());
    }
    if (supervisor_id)
      m_supervisor = OpenProcess(SYNCHRONIZE, FALSE, supervisor_id);
  }

  ~PreviewProducerExit()
  {
    if (m_event)
      CloseHandle(m_event);
    if (m_supervisor)
      CloseHandle(m_supervisor);
  }

  PreviewProducerExit(const PreviewProducerExit&) = delete;
  PreviewProducerExit& operator=(const PreviewProducerExit&) = delete;

  bool IsAvailable() const { return m_event != nullptr; }
  bool HasSupervisor() const { return m_event && m_supervisor; }

  bool WaitForSignal(DWORD timeout_ms) const
  {
    if (HasSupervisor())
    {
      const HANDLE handles[] = {m_event, m_supervisor};
      const DWORD result = WaitForMultipleObjects(2, handles, FALSE, timeout_ms);
      return result == WAIT_OBJECT_0 || result == WAIT_OBJECT_0 + 1;
    }
    const HANDLE handle = m_event ? m_event : m_supervisor;
    return handle && WaitForSingleObject(handle, timeout_ms) == WAIT_OBJECT_0;
  }

  bool IsSignaled() const { return WaitForSignal(0); }

private:
  HANDLE m_event = nullptr;
  HANDLE m_supervisor = nullptr;
};
}  // namespace twin_snakes
