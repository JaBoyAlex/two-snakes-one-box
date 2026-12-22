#pragma once

#include <cstdint>
#include <cstdlib>
#include <limits>

namespace TrialCaptureLimits
{
#ifndef TSOB_TRIAL_FRAME_COUNT
#define TSOB_TRIAL_FRAME_COUNT 4800
#endif
constexpr unsigned FrameCount = TSOB_TRIAL_FRAME_COUNT;

static inline bool Continuous()
{
  static const bool enabled = std::getenv("TSOB_CONTINUOUS_PLAYTEST") != nullptr;
  return enabled;
}

static inline unsigned SessionLimit()
{
  // A live session is limited only by the signed sequence space used by the shared queues.
  // Leave room for the original and the two pose slots in the compositor's flat index.
  constexpr unsigned max_live_frames = std::numeric_limits<std::int32_t>::max() / 3;
  static const unsigned replay_frames = []
  {
    const char* value = std::getenv("TSOB_TEST_CAPTURE_LENGTH");
    char* end = nullptr;
    const auto count = value ? std::strtoul(value, &end, 10) : 0;
    return count && count <= FrameCount && end && !*end ? static_cast<unsigned>(count) : FrameCount;
  }();
  return Continuous() ? max_live_frames : replay_frames;
}

static inline bool TraceFrames()
{
  static const bool enabled = !Continuous() || std::getenv("TSOB_CONTINUOUS_TRACE") != nullptr;
  return enabled;
}
} // namespace TrialCaptureLimits
