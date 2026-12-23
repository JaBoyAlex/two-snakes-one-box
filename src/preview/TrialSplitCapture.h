#pragma once

#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <string_view>

namespace TrialSplitCapture
{
inline thread_local std::uint32_t last_original{};
inline thread_local std::uint64_t last_original_tick{};
inline thread_local std::uint32_t playback_offset{};
inline thread_local bool capture_started{};
inline thread_local unsigned capture_segment{};

inline bool TwoSegments()
{
  static const bool enabled = std::getenv("TSOB_SPLIT_DUAL_CAPTURE") != nullptr;
  return enabled;
}

inline bool RoomTriggered()
{
  static const bool enabled = TwoSegments() && std::getenv("TSOB_SPLIT_ROOM_TRIGGER") != nullptr;
  return enabled;
}

struct RoomRoute
{
  std::string_view before;
  std::string_view cutscene;
  std::string_view after;
};

inline bool DockToHeliport()
{
  static const bool enabled = []
  {
    const char* route = std::getenv("TSOB_SPLIT_ROOM_ROUTE");
    return route && std::string_view(route) == "dock-heliport";
  }();
  return enabled;
}

inline const RoomRoute& TransitionRoute()
{
  static constexpr RoomRoute pursuit{"area27b", "demo27b", "area27b"};
  static constexpr RoomRoute dock_to_heliport{"area01a", "demo02a", "area02a"};
  return DockToHeliport() ? dock_to_heliport : pursuit;
}

inline std::uint64_t LateCaptureTick()
{
  static const auto tick = []
  {
    const auto* value = std::getenv("TSOB_SPLIT_LATE_XFB_START");
    return value ? std::strtoull(value, nullptr, 10) : 0ull;
  }();
  return tick;
}

inline std::uint32_t EarlyCaptureEnd()
{
  static const auto sequence = []
  {
    const auto* value = std::getenv("TSOB_SPLIT_EARLY_FRAME_END");
    return value ? static_cast<std::uint32_t>(std::strtoul(value, nullptr, 10)) : 0u;
  }();
  return sequence;
}

inline bool Enabled()
{
  static const bool enabled = std::getenv("TSOB_SPLIT_NATIVE_ORIGINALS") != nullptr;
  return enabled;
}

inline std::uint64_t OriginalStart()
{
  static const std::uint64_t tick = []
  {
    const auto* value = std::getenv("TSOB_SPLIT_ORIGINAL_START");
    return value ? std::strtoull(value, nullptr, 10) : 0ull;
  }();
  return tick;
}
} // namespace TrialSplitCapture
