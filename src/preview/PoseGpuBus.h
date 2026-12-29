#pragma once

#include "TrialRenderScale.h"

#include <windows.h>

#include <array>
#include <cstdint>
#include <string>

namespace PoseGpu
{
constexpr unsigned LaneCount = 2;
constexpr unsigned SlotsPerLane = 6;
inline const unsigned Width = 512 * TrialRender::Scale();
inline const unsigned Height = 448 * TrialRender::Scale();
constexpr LONG SlotFree = 0;
constexpr LONG SlotWriting = 1;
constexpr LONG SlotPending = 2;

inline uint64_t Timestamp()
{
  LARGE_INTEGER count{}, frequency{};
  QueryPerformanceCounter(&count);
  QueryPerformanceFrequency(&frequency);
  const auto ticks = static_cast<uint64_t>(count.QuadPart);
  const auto per_second = static_cast<uint64_t>(frequency.QuadPart);
  return ticks / per_second * 1'000'000u + ticks % per_second * 1'000'000u / per_second;
}

struct FrameContext
{
  uint32_t sequence = UINT32_MAX;
  uint64_t source_us = 0;
};
inline thread_local FrameContext frame_context{};

struct Slot
{
  volatile LONG state;
  uint32_t sequence;
  uint64_t source_us;
  uint64_t producer_us;
  uint64_t expected_digest;
  uintptr_t texture;
};

struct Shared
{
  volatile LONG ready;
  DWORD consumer;
  LUID adapter;
  std::array<std::array<Slot, SlotsPerLane>, LaneCount> lanes;
};

class Bus
{
public:
  Bus(const char* name, bool create)
  {
    if (!name)
      return;
    m_mapping = create ? CreateFileMappingA(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0,
                                            sizeof(Shared), name)
                       : OpenFileMappingA(FILE_MAP_ALL_ACCESS, FALSE, name);
    if (!m_mapping)
      return;
    if (create && GetLastError() == ERROR_ALREADY_EXISTS)
      return;
    data =
        static_cast<Shared*>(MapViewOfFile(m_mapping, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Shared)));
    if (create)
    {
      // Older private writers require this event when importing a texture.
      // The display waits on the frame-ready event in TrialDisplayBus.
      const auto signal = std::string(name) + "-any-pose";
      m_legacy_event = CreateEventA(nullptr, FALSE, FALSE, signal.c_str());
    }
  }

  ~Bus()
  {
    if (m_legacy_event)
      CloseHandle(m_legacy_event);
    if (data)
      UnmapViewOfFile(data);
    if (m_mapping)
      CloseHandle(m_mapping);
  }

  Bus(const Bus&) = delete;
  Bus& operator=(const Bus&) = delete;

  Shared* data{};

private:
  HANDLE m_mapping{};
  HANDLE m_legacy_event{};
};
} // namespace PoseGpu
