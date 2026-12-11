#pragma once

#include <algorithm>
#include <cstdint>

namespace twin_snakes
{
// Re-anchor at the newly published original when the guest changes clock epochs.
constexpr std::uint64_t ProjectOriginalDeadline(std::uint64_t published_us,
                                                std::uint64_t advance_limit_us,
                                                std::uint64_t previous_deadline_us,
                                                std::uint64_t guest_us,
                                                std::uint64_t previous_guest_us,
                                                bool restored_clock)
{
  if (restored_clock || guest_us < previous_guest_us || previous_deadline_us >= published_us)
    return published_us;

  const auto elapsed_us = guest_us - previous_guest_us;
  const auto earliest_deadline_us = published_us - std::min(advance_limit_us, published_us);
  const auto deadline_us =
      previous_deadline_us + std::min(elapsed_us, published_us - previous_deadline_us);
  return std::max(deadline_us, earliest_deadline_us);
}

// Microseconds multiplied by millihertz give one billion units per refresh.
inline constexpr std::uint64_t RefreshUnits = 1'000'000'000;

constexpr std::uint64_t NextOriginalSlot(std::uint64_t projected_us, std::uint64_t origin_us,
                                         std::uint64_t refresh_millihertz,
                                         std::uint64_t previous_slot)
{
  const auto elapsed_us = std::max(projected_us, origin_us) - origin_us;
  // Round once so a projection just short of the next slot can still use it.
  const auto nearest = (elapsed_us * refresh_millihertz + RefreshUnits / 2) / RefreshUnits;
  return std::max(previous_slot + 1, nearest);
}
}  // namespace twin_snakes
