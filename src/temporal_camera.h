#pragma once

#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>

namespace twin_snakes
{
struct TemporalCameraStep
{
  std::array<double, 3> translation;
  double basis_delta;
  std::uint64_t guest_ticks;
};

// Preserve the first large move. Later steps can retain history if the view is
// still rotating gently and moving in almost the same direction at lower speed.
inline bool ContinuesTemporalCameraPan(const TemporalCameraStep& previous,
                                       const TemporalCameraStep& current)
{
  constexpr double large_move_squared = 128.0 * 128.0;
  constexpr double direction_cosine = 0.98;
  constexpr double maximum_basis_delta = 0.25;
  constexpr double basis_tolerance = 0.002;
  const auto regular_period = [](std::uint64_t ticks) {
    return ticks >= 4'000'000 && ticks <= 10'000'000;
  };
  if (!regular_period(previous.guest_ticks) || !regular_period(current.guest_ticks) ||
      !std::isfinite(previous.basis_delta) || !std::isfinite(current.basis_delta) ||
      current.basis_delta > maximum_basis_delta ||
      current.basis_delta > previous.basis_delta + basis_tolerance)
  {
    return false;
  }

  double previous_squared = 0.0;
  double current_squared = 0.0;
  double dot = 0.0;
  for (std::size_t axis = 0; axis < previous.translation.size(); ++axis)
  {
    const double before = previous.translation[axis];
    const double after = current.translation[axis];
    previous_squared += before * before;
    current_squared += after * after;
    dot += before * after;
  }
  const double period_ratio = static_cast<double>(current.guest_ticks) /
                              static_cast<double>(previous.guest_ticks);
  return std::isfinite(previous_squared) && std::isfinite(current_squared) &&
         current_squared > large_move_squared && current_squared <= previous_squared &&
         current_squared <= previous_squared * period_ratio * period_ratio && dot > 0.0 &&
         dot / std::sqrt(previous_squared) / std::sqrt(current_squared) >= direction_cosine;
}
}  // namespace twin_snakes
