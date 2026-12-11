#pragma once

#include <algorithm>
#include <cstdint>

namespace twin_snakes
{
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
