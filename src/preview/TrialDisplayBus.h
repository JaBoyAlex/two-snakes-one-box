#pragma once

#include "TrialCaptureLimits.h"

#include "TrialRenderScale.h"

#include <windows.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <thread>

namespace TrialLongDisplayBus
{
constexpr uint32_t LaneCount = 3;
constexpr uint32_t FrameCount = TrialCaptureLimits::FrameCount;
inline const size_t Storage = size_t(640 * 528 * 4) * TrialRender::Scale() * TrialRender::Scale();

enum class PixelFormat : uint32_t
{
  Yuyv,
  Rgba8,
};

inline bool ValidImage(PixelFormat format, uint32_t width, uint32_t height, uint32_t stride)
{
  if (!width || !height || uint64_t(stride) * height > Storage)
    return false;
  switch (format)
  {
  case PixelFormat::Yuyv:
    return width % 2 == 0 && uint64_t(stride) >= uint64_t(width) * 2;
  case PixelFormat::Rgba8:
    return uint64_t(stride) >= uint64_t(width) * 4;
  }
  return false;
}

struct Frame
{
  volatile LONG ready;
  uint32_t width;
  uint32_t height;
  uint32_t stride;
  PixelFormat format;
  float display_aspect;
  uint64_t source_us;
  uint64_t guest_ticks;
  std::byte* Pixels() { return reinterpret_cast<std::byte*>(this + 1); }
  const std::byte* Pixels() const { return reinterpret_cast<const std::byte*>(this + 1); }
};

static_assert(offsetof(Frame, source_us) == 24);
static_assert(sizeof(Frame) == 40);
constexpr uint32_t ReusableSlots = 24;
constexpr uint32_t HeaderSize = 4096;

struct Transfer
{
  volatile LONG retired[LaneCount];
  volatile LONG closed;
  volatile LONG initialized;
  volatile LONG original_failed;
  uint32_t slots;
  uint32_t sparse;
  uint64_t payload_capacity;
  // Optional hint in the reserved header. Zero leaves the producer schedule unchanged.
  volatile LONG fixed_display_millihertz;
};
static_assert(sizeof(Transfer) <= HeaderSize);
static_assert(HeaderSize % alignof(Frame) == 0);

class Mapping
{
public:
  Mapping(const char* name, bool create) : m_owner(create)
  {
    if (!name || !*name)
      return;
    if (create)
    {
      // The full 6,400-frame layout would exceed the low DWORD passed to
      // CreateFileMapping. Keep that configuration on the bounded ring even
      // if a launcher omits its sparse allocation switch.
      const bool reuse = TrialRender::Scale() != 1 || std::getenv("TSB_TEST_DISPLAY_REUSE_IMAGES");
      m_sparse = std::getenv("TSOB_SPARSE_FRAME_BUFFER") != nullptr ||
                 (!reuse && MapSize(FrameCount) > MAXDWORD);
      if (m_sparse || reuse)
        m_slots = ReusableSlots;
      m_bytes = MapSize(m_slots);
      if (m_bytes > MAXDWORD)
        return;
      const DWORD protection = PAGE_READWRITE | (m_sparse ? SEC_RESERVE : SEC_COMMIT);
      m_handle = CreateFileMappingA(INVALID_HANDLE_VALUE, nullptr, protection, 0,
                                    static_cast<DWORD>(m_bytes), name);
      if (!m_handle || GetLastError() == ERROR_ALREADY_EXISTS)
        return;
    }
    else
    {
      m_handle = OpenFileMappingA(FILE_MAP_ALL_ACCESS, FALSE, name);
      if (!m_handle)
        return;
    }
    m_data = static_cast<std::byte*>(MapViewOfFile(m_handle, FILE_MAP_ALL_ACCESS, 0, 0, m_bytes));
    if (!m_data)
      return;
    const bool initialized = create ? Initialize() : ReadLayout();
    if (!initialized)
    {
      std::fputs("[display memory] could not initialize the shared frame layout\n", stderr);
      UnmapViewOfFile(m_data);
      m_data = nullptr;
      return;
    }

    if (m_data && m_use_frame_event)
    {
      const auto signal_name = std::string(name) + "-frame-ready";
      m_frame_ready = create ? CreateEventA(nullptr, FALSE, FALSE, signal_name.c_str())
                             : OpenEventA(EVENT_MODIFY_STATE, FALSE, signal_name.c_str());
    }
  }

  ~Mapping()
  {
    if (m_data)
    {
      if (m_owner)
        InterlockedExchange(&State()->closed, 1);
      UnmapViewOfFile(m_data);
    }
    if (m_frame_ready)
      CloseHandle(m_frame_ready);
    if (m_handle)
      CloseHandle(m_handle);
  }

  Mapping(const Mapping&) = delete;
  Mapping& operator=(const Mapping&) = delete;

  bool Valid() const { return m_data && (!m_use_frame_event || m_frame_ready); }
  void SetFixedDisplayRate(uint64_t rate)
  {
    if (Valid() && m_owner)
      InterlockedExchange(&State()->fixed_display_millihertz,
                          rate <= LONG_MAX ? static_cast<LONG>(rate) : 0);
  }

  uint32_t FixedDisplayRate() const
  {
    if (!Valid())
      return 0;
    const auto rate = InterlockedCompareExchange(&State()->fixed_display_millihertz, 0, 0);
    return rate > 0 ? static_cast<uint32_t>(rate) : 0;
  }

  bool HasReleased(unsigned lane, uint32_t sequence)
  {
    return Valid() && Reusing() && lane < LaneCount && sequence < LONG_MAX &&
           InterlockedCompareExchange(&State()->retired[lane], 0, 0) >=
               static_cast<LONG>(sequence + 1);
  }

  bool Reusing() const { return m_slots == ReusableSlots; }

  bool WaitForFrame(DWORD event_timeout_ms, DWORD poll_ms) const
  {
    if (InterlockedCompareExchange(&State()->original_failed, 0, 0))
      return false;
    if (!m_frame_ready)
    {
      std::this_thread::sleep_for(std::chrono::milliseconds(poll_ms));
      return true;
    }
    const auto result = WaitForSingleObject(m_frame_ready, event_timeout_ms);
    return (result == WAIT_OBJECT_0 || result == WAIT_TIMEOUT) &&
           !InterlockedCompareExchange(&State()->original_failed, 0, 0);
  }

  void SignalOriginalFailure()
  {
    InterlockedExchange(&State()->original_failed, 1);
    if (m_frame_ready)
      SetEvent(m_frame_ready);
  }

  bool PreparePayload(unsigned lane, uint32_t sequence, size_t bytes)
  {
    if (!Valid() || lane >= LaneCount || bytes > Storage)
      return false;
    if (!m_sparse)
      return true;
    const auto index = lane * m_slots + sequence % m_slots;
    auto& committed = m_committed_payload[index];
    if (bytes <= committed)
      return true;
    if (!VirtualAlloc(Slot(lane, sequence)->Pixels(), bytes, MEM_COMMIT, PAGE_READWRITE))
    {
      if (lane == 0)
        SignalOriginalFailure();
      return false;
    }
    committed = bytes;
    return true;
  }

  void ReportCommit(const char* sample) const
  {
    size_t offset = 0;
    size_t committed = 0;
    while (offset < m_bytes)
    {
      MEMORY_BASIC_INFORMATION info{};
      if (!VirtualQuery(m_data + offset, &info, sizeof(info)) || info.AllocationBase != m_data ||
          !info.RegionSize)
        return;
      const auto length = std::min<size_t>(m_bytes - offset, info.RegionSize);
      if (info.State == MEM_COMMIT)
        committed += length;
      offset += length;
    }
    std::printf("frame_mapping,%s,%u,%zu,%zu\n", sample, m_sparse ? 1 : 0, m_bytes, committed);
  }

  void Commit(Frame& frame, uint32_t sequence)
  {
    InterlockedExchange(&frame.ready, static_cast<LONG>(sequence + 1));
    // One notification can cover several ready frames. The reader checks each lane before waiting.
    if (m_frame_ready)
      SetEvent(m_frame_ready);
  }

  const Frame* Ready(unsigned lane, uint32_t sequence) const
  {
    if (!Valid() || lane >= LaneCount)
      return nullptr;
    const auto* frame = Slot(lane, sequence);
    return InterlockedCompareExchange(const_cast<volatile LONG*>(&frame->ready), 0, 0) ==
                   static_cast<LONG>(sequence + 1)
               ? frame
               : nullptr;
  }

  Frame* Acquire(unsigned lane, uint32_t sequence)
  {
    if (!Valid() || lane >= LaneCount)
      return nullptr;
    if (Reusing() && sequence >= m_slots)
    {
      const auto retired = static_cast<LONG>(sequence - m_slots + 1);
      const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(3);
      while (InterlockedCompareExchange(&State()->retired[lane], 0, 0) < retired)
      {
        if (InterlockedCompareExchange(&State()->closed, 0, 0) ||
            std::chrono::steady_clock::now() >= deadline)
          return nullptr;
        Sleep(1);
      }
    }
    return Slot(lane, sequence);
  }

  void ReleaseThrough(unsigned lane, uint32_t sequence)
  {
    if (!Valid() || lane >= LaneCount || !Reusing())
      return;
    const auto retired = static_cast<LONG>(sequence + 1);
    auto* progress = &State()->retired[lane];
    if (InterlockedCompareExchange(progress, 0, 0) < retired)
      InterlockedExchange(progress, retired);
  }

private:
  static constexpr LONG LayoutVersion = 0x31424654;

  static size_t MapSize(unsigned slots)
  {
    return HeaderSize + LaneCount * slots * (sizeof(Frame) + Storage);
  }

  bool Initialize()
  {
    if (m_sparse)
    {
      if (!VirtualAlloc(m_data, HeaderSize, MEM_COMMIT, PAGE_READWRITE))
        return false;
      for (unsigned lane = 0; lane < LaneCount; ++lane)
      {
        for (unsigned slot = 0; slot < m_slots; ++slot)
        {
          if (!VirtualAlloc(Slot(lane, slot), sizeof(Frame), MEM_COMMIT, PAGE_READWRITE))
            return false;
        }
      }
    }
    State()->slots = m_slots;
    State()->sparse = m_sparse ? 1 : 0;
    State()->payload_capacity = Storage;
    InterlockedExchange(&State()->initialized, LayoutVersion);
    return true;
  }

  bool ReadLayout()
  {
    MEMORY_BASIC_INFORMATION header{};
    if (!VirtualQuery(m_data, &header, sizeof(header)) || header.State != MEM_COMMIT ||
        header.RegionSize < sizeof(Transfer) ||
        InterlockedCompareExchange(&State()->initialized, 0, 0) != LayoutVersion)
      return false;
    m_slots = State()->slots;
    m_sparse = State()->sparse != 0;
    m_bytes = MapSize(m_slots);
    return State()->payload_capacity == Storage &&
           (m_slots == ReusableSlots || (!m_sparse && m_slots == FrameCount));
  }

  Frame* Slot(unsigned lane, uint32_t sequence) const
  {
    const auto slot = lane * m_slots + sequence % m_slots;
    return reinterpret_cast<Frame*>(m_data + HeaderSize + slot * (sizeof(Frame) + Storage));
  }

  Transfer* State() const { return reinterpret_cast<Transfer*>(m_data); }
  HANDLE m_handle{};
  HANDLE m_frame_ready{};
  const bool m_use_frame_event = std::getenv("TSB_TEST_DISPLAY_FRAME_EVENT") != nullptr;
  std::byte* m_data{};
  unsigned m_slots{FrameCount};
  size_t m_bytes{};
  std::array<size_t, LaneCount * ReusableSlots> m_committed_payload{};
  bool m_owner{};
  bool m_sparse{};
};

inline uint64_t Microseconds()
{
  return std::chrono::duration_cast<std::chrono::microseconds>(
             std::chrono::steady_clock::now().time_since_epoch())
      .count();
}

struct Capture
{
  const uint8_t* pixels{};
  uint32_t width{};
  uint32_t height{};
  uint32_t stride{};
  PixelFormat format{};
  uint64_t source_us{};
  uint64_t guest_ticks{};
};

inline thread_local Capture last_xfb;

struct PoseOutput
{
  uint32_t sequence;
  bool checked{};
  bool retired{};
  bool omitted_capture{};
};
inline thread_local PoseOutput* current_pose_output{};

inline bool RetiredPoseOutput()
{
  auto* output = current_pose_output;
  if (!output)
    return false;
  if (!output->checked)
  {
    output->checked = true;
    static const char* name = std::getenv("TSB_TEST_DISPLAY_BUS");
    static const char* lane = std::getenv("TSB_TEST_DISPLAY_LANE");
    static const unsigned lane_number = lane ? std::strtoul(lane, nullptr, 10) : 0;
    if (name && lane_number > 0 && lane_number < LaneCount)
    {
      static Mapping image_bus(name, false);
      output->retired = image_bus.HasReleased(lane_number, output->sequence);
    }
  }
  output->omitted_capture |= output->retired;
  return output->retired;
}

inline bool Active()
{
  static const bool enable = std::getenv("TSB_TEST_DISPLAY_BUS") != nullptr;
  return enable;
}

inline void Remember(const uint8_t* source, uint32_t width, uint32_t height, uint32_t stride,
                     uint64_t ticks, PixelFormat format = PixelFormat::Yuyv)
{
  last_xfb = {source, width, height, stride, format, Microseconds(), ticks};
}

inline Mapping& OutputMapping()
{
  static Mapping mapping(std::getenv("TSB_TEST_DISPLAY_BUS"), false);
  return mapping;
}

inline void Publish(uint32_t sequence, float display_aspect = 0.0f)
{
  static const char* name = std::getenv("TSB_TEST_DISPLAY_BUS");
  static const char* lane = std::getenv("TSB_TEST_DISPLAY_LANE");
  static const unsigned lane_number = lane ? std::strtoul(lane, nullptr, 10) : LaneCount;
  if (!name || lane_number >= LaneCount || sequence >= TrialCaptureLimits::SessionLimit())
    return;
  auto& mapping = OutputMapping();
  const auto xfb = last_xfb;
  last_xfb = {};
  if (!mapping.Valid() || !xfb.pixels || !ValidImage(xfb.format, xfb.width, xfb.height, xfb.stride))
  {
    std::fprintf(stderr,
                 "[gx display bus] missing or invalid XFB lane=%u seq=%u size=%ux%u stride=%u\n",
                 lane_number, sequence, xfb.width, xfb.height, xfb.stride);
    return;
  }
  auto* slot = mapping.Acquire(lane_number, sequence);
  if (!slot)
  {
    std::fprintf(stderr, "[gx display bus] image consumer stalled at lane %u sequence %u\n",
                 lane_number, sequence);
    if (lane_number == 0)
      mapping.SignalOriginalFailure();
    return;
  }
  const size_t payload_bytes = size_t(xfb.stride) * xfb.height;
  if (!mapping.PreparePayload(lane_number, sequence, payload_bytes))
  {
    std::fprintf(stderr, "[display memory] payload commit failed at lane %u sequence %u\n",
                 lane_number, sequence);
    return;
  }
  auto& frame = *slot;
  frame.width = xfb.width;
  frame.height = xfb.height;
  frame.stride = xfb.stride;
  frame.format = xfb.format;
  frame.display_aspect = display_aspect;
  frame.source_us = xfb.source_us;
  frame.guest_ticks = xfb.guest_ticks;
  std::memcpy(frame.Pixels(), xfb.pixels, payload_bytes);
  mapping.Commit(frame, sequence);
  static const bool suppress_source_hash = TrialCaptureLimits::Continuous() &&
                                           std::getenv("TSOB_TEST_SUPPRESS_SOURCE_CHECKSUM");
  if (lane_number == 0 && suppress_source_hash)
    return;
  uint64_t check = 14695981039346656037ull;
  const auto byte_count = size_t(xfb.stride) * xfb.height;
  for (size_t i = 0; i < byte_count; i += 89)
  {
    check ^= xfb.pixels[i];
    check *= 1099511628211ull;
  }
  std::fprintf(stderr,
               "[gx display bus] lane=%u seq=%u host_us=%llu guest_ticks=%llu width=%u height=%u "
               "checksum=%016llx\n",
               lane_number, sequence, static_cast<unsigned long long>(xfb.source_us),
               static_cast<unsigned long long>(xfb.guest_ticks), xfb.width, xfb.height,
               static_cast<unsigned long long>(check));
}
} // namespace TrialLongDisplayBus
