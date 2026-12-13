#pragma once

#include <algorithm>
#include <cstdint>
#include <optional>

namespace twin_snakes
{
// A supplemental frame must leave room for the next original's submission.
constexpr bool PoseFitsBeforeOriginal(std::uint64_t pose_us, std::uint64_t original_us,
                                      std::uint64_t minimum_interval_us)
{
  return pose_us < original_us && original_us - pose_us > minimum_interval_us;
}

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

constexpr std::uint64_t RefreshSlotDeadline(std::uint64_t origin_us,
                                            std::uint64_t refresh_millihertz,
                                            std::uint64_t slot)
{
  return origin_us + (slot * RefreshUnits + refresh_millihertz / 2) / refresh_millihertz;
}

// Give a missed later pose one opportunity on the last refresh before its original.
constexpr std::optional<std::uint64_t> LatePoseRetryDeadline(std::uint64_t origin_us,
                                                             std::uint64_t refresh_millihertz,
                                                             std::uint64_t pose_slot,
                                                             std::uint64_t original_slot,
                                                             std::uint64_t now_us,
                                                             std::uint64_t minimum_interval_us)
{
  if (refresh_millihertz == 0 || original_slot <= pose_slot || original_slot - pose_slot <= 1)
    return std::nullopt;

  const auto deadline = RefreshSlotDeadline(origin_us, refresh_millihertz, original_slot - 1);
  const auto original = RefreshSlotDeadline(origin_us, refresh_millihertz, original_slot);
  if (now_us >= deadline || !PoseFitsBeforeOriginal(deadline, original, minimum_interval_us))
    return std::nullopt;
  return deadline;
}

// Prefer one midpoint between originals when guest time advances by two refreshes.
// The caller passes zero elapsed time across clock discontinuities.
constexpr std::uint64_t NextDoubledOriginalSlot(std::uint64_t projected_us,
                                               std::uint64_t published_us,
                                               std::uint64_t advance_limit_us,
                                               std::uint64_t origin_us,
                                               std::uint64_t refresh_millihertz,
                                               std::uint64_t previous_slot,
                                               std::uint64_t guest_elapsed_us)
{
  // Allow 0.05 refreshes of variation in the measured guest interval.
  constexpr auto min_interval = 2 * RefreshUnits - RefreshUnits / 20;
  constexpr auto max_interval = 2 * RefreshUnits + RefreshUnits / 20;
  if (guest_elapsed_us >= (min_interval + refresh_millihertz - 1) / refresh_millihertz &&
      guest_elapsed_us <= max_interval / refresh_millihertz)
  {
    const auto preferred_slot = previous_slot + 2;
    const auto deadline_us = RefreshSlotDeadline(origin_us, refresh_millihertz, preferred_slot);
    const auto earliest_us = published_us - std::min(published_us, advance_limit_us);
    const auto period_us = (RefreshUnits + refresh_millihertz - 1) / refresh_millihertz;
    if (deadline_us >= earliest_us && deadline_us <= published_us + period_us / 2)
      return preferred_slot;
  }
  return NextOriginalSlot(projected_us, origin_us, refresh_millihertz, previous_slot);
}
}  // namespace twin_snakes
