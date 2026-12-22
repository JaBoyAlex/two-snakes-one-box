#pragma once

#include <array>
#include <string>
#include <windows.h>

class PoseReaderExit
{
public:
  static constexpr unsigned LaneCount = 2;

  explicit PoseReaderExit(const char* command_mapping)
  {
    if (!command_mapping || !*command_mapping)
      return;
    for (unsigned index = 0; index < LaneCount; ++index)
    {
      const auto name =
          std::string(command_mapping) + "-detached-pose-" + std::to_string(index + 1);
      m_events[index] = CreateEventA(nullptr, TRUE, FALSE, name.c_str());
    }
  }

  PoseReaderExit(const PoseReaderExit&) = delete;
  PoseReaderExit& operator=(const PoseReaderExit&) = delete;

  ~PoseReaderExit()
  {
    for (auto event : m_events)
      if (event)
        CloseHandle(event);
  }

  bool Detached(unsigned lane) const
  {
    return lane && lane <= LaneCount && m_events[lane - 1] &&
           WaitForSingleObject(m_events[lane - 1], 0) == WAIT_OBJECT_0;
  }

  bool Signal(unsigned lane) const
  {
    return lane && lane <= LaneCount && m_events[lane - 1] && SetEvent(m_events[lane - 1]);
  }

private:
  std::array<HANDLE, LaneCount> m_events{};
};
