#pragma once

#include <array>
#include <bit>
#include <cstdint>
#include <optional>
#include <string>
#include <windows.h>

// One producer publishes in order. Delayed consumers only use a slot while its frame tag matches.
class TrialFrameHistory
{
public:
  static constexpr unsigned Capacity = 128;

  struct Sample
  {
    std::uint64_t value;
    std::uint64_t flags;
  };

  TrialFrameHistory(const char* display, const char* suffix)
  {
    if (!display || !*display)
      return;
    const auto name = std::string(display) + suffix;
    m_mapping = CreateFileMappingA(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(Data),
                                   name.c_str());
    if (m_mapping)
      m_data =
          static_cast<Data*>(MapViewOfFile(m_mapping, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Data)));
  }

  TrialFrameHistory(const TrialFrameHistory&) = delete;
  TrialFrameHistory& operator=(const TrialFrameHistory&) = delete;
  ~TrialFrameHistory()
  {
    if (m_data)
      UnmapViewOfFile(m_data);
    if (m_mapping)
      CloseHandle(m_mapping);
  }

  bool CanPublish(unsigned frame) const { return m_data && Load(m_data->published) == frame; }

  bool Publish(unsigned frame, Sample sample)
  {
    if (!CanPublish(frame))
      return false;
    auto& entry = m_data->entries[frame % Capacity];
    const auto tag = std::uint64_t{frame} + 1;
    Store(entry.tag, 0);
    Store(entry.value, sample.value);
    Store(entry.flags, sample.flags);
    Store(entry.tag, tag);
    Store(m_data->published, tag);
    return true;
  }

  std::optional<Sample> Read(unsigned frame) const
  {
    if (!m_data)
      return std::nullopt;
    auto& entry = m_data->entries[frame % Capacity];
    const auto tag = std::uint64_t{frame} + 1;
    if (Load(entry.tag) != tag)
      return std::nullopt;
    const Sample sample{Load(entry.value), Load(entry.flags)};
    // A reader that overlapped a wrap must discard the payload, even if its own loads succeeded.
    if (Load(entry.tag) != tag)
      return std::nullopt;
    return sample;
  }

private:
  struct alignas(8) Entry
  {
    volatile LONG64 tag;
    volatile LONG64 value;
    volatile LONG64 flags;
  };

  struct Data
  {
    volatile LONG64 published;
    std::array<Entry, Capacity> entries;
  };
  static_assert(sizeof(Data) <= 4096);

  static std::uint64_t Load(volatile LONG64& value)
  {
    return std::bit_cast<std::uint64_t>(InterlockedCompareExchange64(&value, 0, 0));
  }

  static void Store(volatile LONG64& value, std::uint64_t sample)
  {
    InterlockedExchange64(&value, std::bit_cast<LONG64>(sample));
  }

  HANDLE m_mapping{};
  Data* m_data{};
};

class TrialLongOriginalTicks
{
public:
  explicit TrialLongOriginalTicks(const char* display) : m_history(display, "-original-ticks-v2") {}

  bool Record(unsigned frame, std::uint64_t tick) { return m_history.Publish(frame, {tick, 0}); }

  std::uint64_t Read(unsigned frame) const
  {
    const auto sample = m_history.Read(frame);
    return sample ? sample->value : 0;
  }

private:
  TrialFrameHistory m_history;
};

class TrialLongFrameRooms
{
public:
  explicit TrialLongFrameRooms(const char* display) : m_history(display, "-original-rooms-v2") {}

  bool Publish(unsigned frame, std::uint64_t room, bool allow_pose, bool restored = false,
               unsigned segment = 0)
  {
    const auto flags = (std::uint64_t{segment} << SegmentShift) | (allow_pose ? PoseAllowed : 0) |
                       (restored ? RestoredVideo : 0);
    return m_history.Publish(frame, {room, flags});
  }

  unsigned CaptureSegmentAt(unsigned frame) const
  {
    const auto sample = m_history.Read(frame);
    return sample ? static_cast<unsigned>(sample->flags >> SegmentShift) : 0;
  }

  bool RestoredVideoAt(unsigned frame) const
  {
    const auto sample = m_history.Read(frame);
    return sample && (sample->flags & RestoredVideo);
  }

  std::optional<bool> Changed(unsigned frame) const
  {
    if (!frame)
      return std::nullopt;
    const auto previous = m_history.Read(frame - 1);
    const auto current = m_history.Read(frame);
    if (!previous || !current || !previous->value || !current->value)
      return std::nullopt;
    return previous->value != current->value;
  }

  bool AllowsPose(unsigned frame) const
  {
    if (!frame)
      return false;
    const auto previous = m_history.Read(frame - 1);
    const auto current = m_history.Read(frame);
    return previous && (previous->flags & PoseAllowed) && current && (current->flags & PoseAllowed);
  }

private:
  static constexpr std::uint64_t PoseAllowed = 1;
  static constexpr std::uint64_t RestoredVideo = 2;
  static constexpr unsigned SegmentShift = 2;
  TrialFrameHistory m_history;
};
