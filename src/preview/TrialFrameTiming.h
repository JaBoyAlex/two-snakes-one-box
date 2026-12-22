#pragma once
#include "TrialFrameHistory.h"
#include <limits>

class TrialFrameTiming
{
public:
  explicit TrialFrameTiming(const char* display) : m_history(display, "-original-timing") {}

  bool Publish(unsigned frame, std::uint64_t tick, std::optional<std::uint64_t> cut)
  {
    return m_history.Publish(frame, {tick, cut.value_or(Unavailable)});
  }

  auto Read(unsigned frame) const { return m_history.Read(frame); }

  static std::optional<std::uint64_t> Cut(const std::optional<TrialFrameHistory::Sample>& sample)
  {
    return sample && sample->flags != Unavailable ? std::optional{sample->flags} : std::nullopt;
  }

private:
  static constexpr auto Unavailable = std::numeric_limits<std::uint64_t>::max();
  TrialFrameHistory m_history;
};
