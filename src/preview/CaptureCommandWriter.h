#pragma once

#include <array>
#include <atomic>
#include <cstring>
#include <limits>
#include <span>
#include <vector>

#include <windows.h>

#include "Common/Hash.h"
#include "TrialFifoStream.h"
#include "TrialDisplayBus.h"
#include "TrialFifoBootstrap.h"
#include "PoseReaderExit.h"
#include "ProducerSpans.h"

namespace TrialFifoStream
{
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

class Cursor
{
public:
  explicit Cursor(std::span<const u8> bytes) : m_remaining(bytes) {}
  std::span<const u8> Take(size_t count)
  {
    if (count > m_remaining.size())
      return {};
    const auto piece = m_remaining.first(count);
    m_remaining = m_remaining.subspan(count);
    return piece;
  }
  template <class T> bool ReadValue(T& v)
  {
    const auto bytes = Take(sizeof(v));
    if (bytes.empty())
      return false;
    std::memcpy(&v, bytes.data(), sizeof(v));
    return true;
  }

  std::span<const u8> Remaining() const { return m_remaining; }

private:
  std::span<const u8> m_remaining;
};

struct SharedPacket
{
  std::span<const u8> commands;
  Cursor updates;
  u32 count;
  u64 source_us;
};

inline std::optional<SharedPacket> DecodeShared(std::span<const u8> bytes, u32 sequence)
{
  Cursor input(bytes);
  u32 magic{}, number{}, length{}, count{};
  u64 stamp{};
  if (!input.ReadValue(magic) || magic != MAGIC || !input.ReadValue(number) || number != sequence ||
      !input.ReadValue(stamp) || !input.ReadValue(length) || !input.ReadValue(count) ||
      count > MAX_UPDATES)
    return std::nullopt;
  const auto commands = input.Take(length);
  if (commands.empty())
    return std::nullopt;
  return SharedPacket{commands, std::move(input), count, stamp};
}

class PackedUpdateCommandMapping
{
public:
  PackedUpdateCommandMapping(const char* name, bool writer, unsigned consumer = 0)
      : m_detached(writer ? name : nullptr)
  {
    if (std::getenv("TSB_TEST_FIFO_COMMAND_RING"))
      m_slot_count = RingSlots;
    m_commit_on_demand = std::getenv("TSB_TEST_FIFO_RESERVE_COMMAND_MAPPING") != nullptr;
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
      if (!writer && index != consumer)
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
    if (writer && m_retired && TrialFifoBootstrap::Enabled())
    {
      for (auto& sequence : State()->retired)
        InterlockedExchange(&sequence, -1);
    }
    if (writer && m_commit_on_demand)
      m_committed.resize(m_slot_count);
    m_valid = true;
  }

  ~PackedUpdateCommandMapping()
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
  PackedUpdateCommandMapping(const PackedUpdateCommandMapping&) = delete;
  PackedUpdateCommandMapping& operator=(const PackedUpdateCommandMapping&) = delete;

  bool Valid() const { return m_valid; }

  bool AllReadersDetached() const
  {
    static const unsigned active_readers =
        std::getenv("TSB_TEST_FIFO_SINGLE_POSE") ? 1 : ConsumerCount;
    for (unsigned reader = 1; reader <= active_readers; ++reader)
    {
      if (!m_detached.Detached(reader))
        return false;
    }
    return true;
  }

  bool Write(u32 number, u64 source_us, const FifoFrameInfo& frame)
  {
    if (!Valid() || !SupportsSequence(number) || (number == 0 && !TrialFifoBootstrap::Enabled()) ||
        frame.fifoData.empty() || frame.fifoData.size() > PacketCapacity ||
        frame.memoryUpdates.size() > MAX_UPDATES)
      return false;

    u64 total = 24 + frame.fifoData.size() + 16 * frame.memoryUpdates.size();
    for (const auto& update : frame.memoryUpdates)
      total += update.data.size();
    if (total > PacketCapacity || !CommitSlot(number, static_cast<size_t>(total)))
      return false;
    if (!WaitForFreeSlot(number))
      return false;
    const ProducerSpans::Scope trace(ProducerSpans::Kind::PacketWrite);
    InterlockedExchange(&Entry(number).tag, 0);
    u8* const start = Slot(number);
    u8* output = start;
    const auto put = [&output](auto value)
    {
      std::memcpy(output, &value, sizeof(value));
      output += sizeof(value);
    };
    const auto bytes = [&output](std::span<const u8> value)
    {
      if (!value.empty())
        std::memcpy(output, value.data(), value.size());
      output += value.size();
    };
    put(MAGIC);
    put(number);
    put(source_us);
    put(static_cast<u32>(frame.fifoData.size()));
    put(static_cast<u32>(frame.memoryUpdates.size()));
    bytes(frame.fifoData);
    for (const auto& update : frame.memoryUpdates)
    {
      put(update.fifoPosition);
      put(update.address);
      put(static_cast<u32>(update.type));
      put(static_cast<u32>(update.data.size()));
      bytes(update.data);
    }
    Publish(number, start, output);
    return true;
  }

  template <typename Resolve>
  bool WriteResolved(u32 number, u64 source_us, std::span<const u8> commands, Resolve&& resolve)
  {
    constexpr u32 header_size = 24;
    constexpr u32 update_header_size = 16;
    if (!Valid() || number == 0 || !SupportsSequence(number) || commands.empty() ||
        commands.size() > PacketCapacity - header_size)
    {
      std::fprintf(stderr,
                   "[gx packet failure] sequence=%u command_bytes=%zu capacity=%u valid=%u\n",
                   number, commands.size(), PacketCapacity, static_cast<unsigned>(Valid()));
      return false;
    }
    if (!WaitForFreeSlot(number) || !CommitSlot(number, header_size + commands.size()))
      return false;
    const ProducerSpans::Scope trace(ProducerSpans::Kind::PacketWrite);
    InterlockedExchange(&Entry(number).tag, 0);
    u8* const start = Slot(number);
    u8* output = start;
    const auto put = [&output](auto value)
    {
      std::memcpy(output, &value, sizeof(value));
      output += sizeof(value);
    };
    put(MAGIC);
    put(number);
    put(source_us);
    put(static_cast<u32>(commands.size()));
    u8* const count_field = output;
    put(u32{0});
    std::memcpy(output, commands.data(), commands.size());
    output += commands.size();
    u32 count = 0;
    const auto emit =
        [&](u32 position, u32 address, MemoryUpdate::Type kind, std::span<const u8> bytes)
    {
      const auto capacity = static_cast<size_t>(start + PacketCapacity - output);
      if (count >= MAX_UPDATES || capacity < update_header_size ||
          bytes.size() > capacity - update_header_size || position > commands.size())
      {
        std::fprintf(stderr,
                     "[gx packet update failure] sequence=%u update_count=%u remaining=%zu"
                     " position=%u command_bytes=%zu bytes=%zu kind=%u address=%08x\n",
                     number, count, capacity, position, commands.size(), bytes.size(),
                     static_cast<unsigned>(kind), address);
        return false;
      }
      if (!CommitSlot(number,
                      static_cast<size_t>(output - start) + update_header_size + bytes.size()))
        return false;
      put(position);
      put(address);
      put(static_cast<u32>(kind));
      put(static_cast<u32>(bytes.size()));
      std::memcpy(output, bytes.data(), bytes.size());
      output += bytes.size();
      ++count;
      return true;
    };
    if (!resolve(emit))
      return false;
    std::memcpy(count_field, &count, sizeof(count));
    Publish(number, start, output);
    return true;
  }

  bool WritePackedUpdates(u32 number, u64 source_us, std::span<const u8> commands,
                          std::span<const u8> updates, u32 count, u32 last_position)
  {
    constexpr size_t header_size = 24;
    constexpr size_t record_header_size = 16;
    if (!Valid() || number == 0 || !SupportsSequence(number) || commands.empty() ||
        commands.size() > PacketCapacity - header_size || count > MAX_UPDATES ||
        last_position > commands.size() || updates.size() < size_t(count) * record_header_size ||
        (count == 0 && !updates.empty()) ||
        updates.size() > PacketCapacity - header_size - commands.size())
      return false;

    const size_t packet_size = header_size + commands.size() + updates.size();
    if (!WaitForFreeSlot(number) || !CommitSlot(number, packet_size))
      return false;
    const ProducerSpans::Scope trace(ProducerSpans::Kind::PacketWrite);
    InterlockedExchange(&Entry(number).tag, 0);
    u8* const start = Slot(number);
    u8* output = start;
    const auto put = [&output](auto value)
    {
      std::memcpy(output, &value, sizeof(value));
      output += sizeof(value);
    };
    put(MAGIC);
    put(number);
    put(source_us);
    put(static_cast<u32>(commands.size()));
    put(count);
    std::memcpy(output, commands.data(), commands.size());
    output += commands.size();
    if (!updates.empty())
      std::memcpy(output, updates.data(), updates.size());
    Publish(number, start, start + packet_size);
    return true;
  }

  void SetTerminal(LONG terminal)
  {
    if (m_data)
    {
      if (m_commit_on_demand)
      {
        size_t committed = m_header_bytes;
        for (const auto bytes : m_committed)
          committed += bytes;
        std::fprintf(stderr, "[gx command map] committed=%zu address_space=%zu\n", committed,
                     m_header_bytes + size_t(m_slot_count) * PacketCapacity);
      }
      InterlockedExchange(&State()->terminal, terminal);
      WakeConsumers();
    }
  }

  void Retire(u32 sequence, unsigned consumer)
  {
    if (m_retired)
    {
      InterlockedExchange(&State()->retired[consumer], static_cast<LONG>(sequence));
      SetEvent(m_retired);
    }
  }

  LONG Terminal() const { return InterlockedCompareExchange(&State()->terminal, 0, 0); }
  bool SlotWaitTimedOut() const { return m_slot_wait_timed_out; }

  void BoundRetiredDrain()
  {
    // Give readers time to finish ordinary warmup while bounding a stall on a
    // ring whose replacement has already been requested.
    m_retired_drain_deadline.store(Clock::now() + std::chrono::seconds(2),
                                   std::memory_order_relaxed);
  }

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
  bool Wait(unsigned consumer) const
  {
    const auto result = WaitForSingleObject(m_events[consumer], 16);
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

  bool CommitSlot(u32 number, size_t used)
  {
    if (!m_commit_on_demand)
      return true;
    size_t& committed = m_committed[number % m_slot_count];
    if (used <= committed)
      return true;
    constexpr size_t step = 64 * 1024;
    static_assert(PacketCapacity % step == 0);
    const size_t pages = (used + step - 1) / step * step;
    const ProducerSpans::Scope trace(ProducerSpans::Kind::PacketSlotCommit);
    if (!VirtualAlloc(Slot(number) + committed, pages - committed, MEM_COMMIT, PAGE_READWRITE))
    {
      std::fprintf(stderr, "[gx command commit failure] sequence=%u bytes=%zu error=%lu\n", number,
                   pages, GetLastError());
      return false;
    }
    committed = pages;
    return true;
  }

  bool WaitForFreeSlot(u32 number)
  {
    m_slot_wait_timed_out = false;
    static const bool recording_only =
        std::getenv("TSB_TEST_FIFO_CAPTURE_WITHOUT_READERS") != nullptr;
    if (recording_only || !m_retired || number < m_slot_count ||
        (number == m_slot_count && !TrialFifoBootstrap::Enabled()))
      return true;
    const ProducerSpans::Scope trace(ProducerSpans::Kind::PacketSlotWait);
    const auto previous = static_cast<LONG>(number - m_slot_count);
    const auto deadline = Clock::now() + std::chrono::seconds(8);
    for (;;)
    {
      static const unsigned active_readers =
          std::getenv("TSB_TEST_FIFO_SINGLE_POSE") ? 1 : ConsumerCount;
      bool available = true;
      for (unsigned reader = 0; reader < active_readers; ++reader)
        available &= InterlockedCompareExchange(&State()->retired[reader], 0, 0) >= previous ||
                     m_detached.Detached(reader + 1);
      if (available)
        return true;
      if (Terminal() < 0)
        return false;
      const auto now = Clock::now();
      if (now >= deadline || now >= m_retired_drain_deadline.load(std::memory_order_relaxed))
      {
        m_slot_wait_timed_out = true;
        return false;
      }
      if (WaitForSingleObject(m_retired, 16) == WAIT_FAILED)
        return false;
    }
  }

  void Publish(u32 number, const u8* start, const u8* end)
  {
    const auto size = static_cast<u32>(end - start);
    static const bool audit = std::getenv("TSB_TEST_FIFO_COMMAND_RING_AUDIT") != nullptr;
    if (audit)
    {
      // The first 16 bytes contain identifiers and the host enqueue time.
      const u64 digest = Common::GetHash64(start + 16, size - 16, 0);
      std::fprintf(stderr, "[gx packet output] sequence=%u size=%u checksum=%016llx\n", number,
                   size, static_cast<unsigned long long>(digest));
    }
    if (number == 0)
      InterlockedExchange(&State()->bootstrap_size, static_cast<LONG>(size));
    auto& slot = Entry(number);
    InterlockedExchange(&slot.length, static_cast<LONG>(size));
    InterlockedExchange(&slot.tag, static_cast<LONG>(number + 1));
    WakeConsumers();
  }
  void WakeConsumers()
  {
    for (HANDLE event : m_events)
      if (event)
        SetEvent(event);
  }

  HANDLE m_mapping{};
  HANDLE m_retired{};
  PoseReaderExit m_detached;
  u32 m_slot_count{PacketCount};
  size_t m_header_bytes{};
  bool m_commit_on_demand{};
  std::vector<size_t> m_committed;
  std::array<HANDLE, ConsumerCount> m_events{};
  u8* m_data{};
  bool m_valid{};
  bool m_slot_wait_timed_out{};
  std::atomic<Clock::time_point> m_retired_drain_deadline{Clock::time_point::max()};
};
} // namespace TrialFifoStream
