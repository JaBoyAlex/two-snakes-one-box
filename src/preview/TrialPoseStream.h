#pragma once

#include <string>
#include <windows.h>

namespace TrialPoseStream
{
inline std::string Suffix(unsigned segment)
{
  if (segment < 2)
    return segment == 1 ? "-late" : "";
  return "-restore-" + std::to_string(segment);
}

class RestartSignal
{
public:
  explicit RestartSignal(const char* mapping)
  {
    if (mapping && *mapping)
    {
      const auto name = std::string(mapping) + "-pose-restart";
      m_event = CreateEventA(nullptr, TRUE, FALSE, name.c_str());
    }
  }

  ~RestartSignal()
  {
    if (m_event)
      CloseHandle(m_event);
  }

  RestartSignal(const RestartSignal&) = delete;
  RestartSignal& operator=(const RestartSignal&) = delete;

  bool Signal() const { return m_event && SetEvent(m_event); }
  bool IsSignaled() const { return m_event && WaitForSingleObject(m_event, 0) == WAIT_OBJECT_0; }

private:
  HANDLE m_event{};
};
} // namespace TrialPoseStream
