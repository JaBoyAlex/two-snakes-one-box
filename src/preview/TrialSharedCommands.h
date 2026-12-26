#pragma once
#include <array>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <optional>
#include <string>

#include <span>
#include <cstring>
#include "ReplayPacket.h"
#include "TrialDisplayBus.h"
#include "TrialFifoBootstrap.h"

namespace TrialFifoStream
{
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;

inline u64 Timestamp()
{
  return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now().time_since_epoch())
      .count();
}

inline bool Publish(const std::filesystem::path& partial, const std::filesystem::path& complete)
{
  std::error_code status;
  std::filesystem::rename(partial, complete, status);
  return !status;
}

inline constexpr u32 PacketCount = TrialLongDisplayBus::FrameCount;
inline constexpr u32 PacketCapacity = 16 * 1024 * 1024;
inline constexpr u32 ConsumerCount = 2;
inline constexpr u32 RingSlots = 16;

struct SharedStreams
{
  volatile LONG terminal;
  volatile LONG bootstrap_size;
  volatile LONG retired[ConsumerCount];
};
struct PacketState
{
  volatile LONG tag;
  volatile LONG length;
};
static_assert(sizeof(SharedStreams) == 16);
static_assert(sizeof(PacketState) == 8);
inline constexpr u32 MappingPageSize = 4096;
inline constexpr size_t HeaderCapacity(u32 slots)
{
  return (sizeof(SharedStreams) + size_t(slots) * sizeof(PacketState) + MappingPageSize - 1) /
         MappingPageSize * MappingPageSize;
}

// One display confirmation can span multiple notifications. Never start
// another full polling interval when only a partial interval remains.
inline constexpr DWORD ConfirmationWaitMs(Clock::duration remaining)
{
  using namespace std::chrono;
  if (remaining <= Clock::duration::zero())
    return 0;
  return remaining >= milliseconds(16) ? 16 : static_cast<DWORD>(ceil<milliseconds>(remaining).count());
}
static_assert(ConfirmationWaitMs(std::chrono::milliseconds(24)) == 16);
static_assert(ConfirmationWaitMs(std::chrono::milliseconds(8)) == 8);
static_assert(ConfirmationWaitMs(std::chrono::microseconds(1)) == 1);
static_assert(ConfirmationWaitMs(Clock::duration::zero()) == 0);

class LongSharedCommandMapping
{
public:
  LongSharedCommandMapping(const char* name, unsigned consumer)
  {
    if (!name || !*name || consumer >= ConsumerCount)
      return;
    if (std::getenv("TSB_TEST_FIFO_COMMAND_RING"))
      m_slot_count = RingSlots;
    m_mapping = OpenFileMappingA(FILE_MAP_ALL_ACCESS, FALSE, name);
    if (!m_mapping)
      return;
    m_header_bytes = HeaderCapacity(m_slot_count);
    const auto mapping_bytes = m_header_bytes + size_t(m_slot_count) * PacketCapacity;
    m_data = static_cast<u8*>(MapViewOfFile(m_mapping, FILE_MAP_ALL_ACCESS, 0, 0, mapping_bytes));
    if (!m_data)
      return;
    for (unsigned index = 0; index < ConsumerCount; ++index)
    {
      if (index != consumer)
        continue;
      const auto event_name = std::string(name) + "-r" + std::to_string(index);
      m_events[index] = CreateEventA(nullptr, FALSE, FALSE, event_name.c_str());
      if (!m_events[index])
        return;
    }
    if (m_slot_count == RingSlots)
    {
      const std::string event_name = std::string(name) + "-retired";
      m_retired = CreateEventA(nullptr, FALSE, FALSE, event_name.c_str());
      if (!m_retired)
        return;
    }
    m_valid = true;
  }

  ~LongSharedCommandMapping()
  {
    for (HANDLE event : m_events)
      if (event)
        CloseHandle(event);
    if (m_retired)
      CloseHandle(m_retired);
    if (m_data)
      UnmapViewOfFile(m_data);
    if (m_mapping)
      CloseHandle(m_mapping);
  }
  LongSharedCommandMapping(const LongSharedCommandMapping&) = delete;
  LongSharedCommandMapping& operator=(const LongSharedCommandMapping&) = delete;

  bool Valid() const { return m_valid; }

  void Retire(u32 sequence, unsigned consumer)
  {
    if (Valid() && m_retired && consumer < ConsumerCount && SupportsSequence(sequence))
    {
      InterlockedExchange(&State()->retired[consumer], static_cast<LONG>(sequence));
      SetEvent(m_retired);
    }
  }

  LONG Terminal() const { return InterlockedCompareExchange(&State()->terminal, 0, 0); }
  std::span<const u8> Ready(u32 sequence) const
  {
    if (!Valid() || !SupportsSequence(sequence))
      return {};
    auto& slot = Entry(sequence);
    const auto tag = static_cast<LONG>(sequence + 1);
    if (InterlockedCompareExchange(&slot.tag, 0, 0) != tag)
      return {};
    const auto length = InterlockedCompareExchange(&slot.length, 0, 0);
    if (length <= 0 || length > PacketCapacity ||
        InterlockedCompareExchange(&slot.tag, 0, 0) != tag)
      return {};
    return {Slot(sequence), static_cast<size_t>(length)};
  }
  bool WaitUntil(unsigned consumer, Time deadline) const
  {
    const DWORD timeout = ConfirmationWaitMs(deadline - Clock::now());
    return timeout && Wait(consumer, timeout);
  }

  bool Wait(unsigned consumer, DWORD timeout = 16) const
  {
    if (!Valid() || consumer >= ConsumerCount || !m_events[consumer])
      return false;
    const auto result = WaitForSingleObject(m_events[consumer], timeout);
    return result == WAIT_OBJECT_0 || result == WAIT_TIMEOUT;
  }

private:
  SharedStreams* State() const { return reinterpret_cast<SharedStreams*>(m_data); }

  bool SupportsSequence(u32 sequence) const
  {
    // Leave zero as the unpublished tag. The ring never indexes by total capture length.
    return m_retired ? sequence < static_cast<u32>(std::numeric_limits<LONG>::max())
                     : sequence < m_slot_count;
  }

  PacketState& Entry(u32 sequence) const
  {
    auto* list = reinterpret_cast<PacketState*>(m_data + sizeof(SharedStreams));
    return list[sequence % m_slot_count];
  }

  u8* Slot(u32 number) const
  {
    return m_data + m_header_bytes + size_t(number % m_slot_count) * PacketCapacity;
  }

  HANDLE m_mapping{};
  HANDLE m_retired{};
  u32 m_slot_count{PacketCount};
  size_t m_header_bytes{};
  std::array<HANDLE, ConsumerCount> m_events{};
  u8* m_data{};
  bool m_valid{};
};
} // namespace TrialFifoStream
