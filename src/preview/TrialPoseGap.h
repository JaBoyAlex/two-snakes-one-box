#pragma once

#include <cstdint>
#include <cstdlib>

inline std::uint64_t TrialPoseGapTicks(bool combat_room_guard, bool camera_guard)
{
  const bool extend_combat_limit =
      combat_room_guard && camera_guard && std::getenv("TSOB_OCELOT_THREE_FIELD_POSE") != nullptr;
  constexpr std::uint64_t ticks_per_ms = 486000;
  return (extend_combat_limit ? 60 : 50) * ticks_per_ms;
}
