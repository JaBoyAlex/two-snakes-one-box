#pragma once

#include <string>
#include <windows.h>

namespace twin_snakes
{
// The supervisor signals this event only after the producer has exited. Consumers look
// for any remaining packet after observing the signal before they close their streams.
class PreviewProducerExit
{
public:
  explicit PreviewProducerExit(const char* display_mapping)
  {
    if (display_mapping && *display_mapping)
    {
      const auto name = std::string(display_mapping) + "-producer-stopped";
      m_event = OpenEventA(SYNCHRONIZE, FALSE, name.c_str());
    }
  }

  ~PreviewProducerExit()
  {
    if (m_event)
      CloseHandle(m_event);
  }

  PreviewProducerExit(const PreviewProducerExit&) = delete;
  PreviewProducerExit& operator=(const PreviewProducerExit&) = delete;

  bool IsAvailable() const { return m_event != nullptr; }
  bool IsSignaled() const { return m_event && WaitForSingleObject(m_event, 0) == WAIT_OBJECT_0; }

private:
  HANDLE m_event = nullptr;
};
}  // namespace twin_snakes
