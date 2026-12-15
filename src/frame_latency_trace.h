// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <array>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <mutex>
#include <optional>
#include <string_view>

namespace FrameLatency
{
using Counter = std::uint64_t;

inline bool Enabled()
{
  static const bool enabled = [] {
    const char* value = std::getenv("TWIN_SNAKES_REFLEX_TRACE");
    return value && std::string_view(value) == "1";
  }();
  return enabled;
}

inline Counter NowUs()
{
  using namespace std::chrono;
  return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}

struct Poll
{
  Counter sequence{};
  Counter guest_tick{};
  Counter time_us{};
};

struct PadState
{
  std::uint16_t buttons;
  std::uint8_t stick_x;
  std::uint8_t stick_y;
};

struct ButtonChange
{
  Poll poll{};
  std::uint16_t before{};
  std::uint16_t after{};
};

struct StickChange
{
  Poll poll{};
  std::array<int, 2> direction{};
};

struct Original
{
  Counter xfb{};
  Counter guest_tick{};
  Counter copy_us{};
  Poll input{};
  ButtonChange button_change{};
  StickChange stick_change{};
  Counter state_generation{};
};

struct Submission
{
  Counter id{};
  Counter fence{};
  Counter queued_us{};
  Original original{};
};

// The trace window is longer than the Vulkan command ring. XFB records are looked
// up by exact texture identity, with evicted or stitched copies left unmatched.
inline constexpr unsigned capacity = 128;
inline std::mutex mutex;
inline Poll latest_poll;
inline ButtonChange latest_button_change;
inline StickChange latest_stick_change;
inline std::array<int, 2> latest_stick_direction{};
inline std::optional<std::uint16_t> latest_buttons;
inline Counter next_poll = 1;
inline Counter next_submission = 1;
inline Counter state_generation{};
inline std::array<Original, capacity> originals;
inline std::array<Submission, capacity> submissions;
inline thread_local Original active_present;

inline int StickDirection(std::uint8_t value, int previous)
{
  const int delta = static_cast<int>(value) - 128;
  if (delta >= 32)
    return 1;
  if (delta <= -32)
    return -1;
  return delta * previous > 24 ? previous : 0;
}

inline void ResetPad()
{
  latest_button_change = {};
  latest_stick_change = {};
  latest_stick_direction = {};
  latest_buttons.reset();
}

inline void RecordPoll(Counter tick, Counter started_us, Counter sampled_us, std::optional<PadState> pad)
{
  std::lock_guard lock(mutex);
  latest_poll = {next_poll++, tick, started_us};
  if (!pad)
  {
    ResetPad();
    return;
  }

  const Poll sampled{latest_poll.sequence, tick, sampled_us};
  const std::array direction{StickDirection(pad->stick_x, latest_stick_direction[0]),
                             StickDirection(pad->stick_y, latest_stick_direction[1])};
  if (latest_buttons)
  {
    if (pad->buttons != *latest_buttons)
      latest_button_change = {sampled, *latest_buttons, pad->buttons};
    if (direction != latest_stick_direction)
      latest_stick_change = {sampled, direction};
  }
  latest_buttons = pad->buttons;
  latest_stick_direction = direction;
}

inline void ResetGuest()
{
  if (!Enabled())
    return;
  std::lock_guard lock(mutex);
  latest_poll = {};
  ResetPad();
  originals.fill({});
  ++state_generation;
}

inline void RecordOriginal(Counter xfb, Counter guest_tick)
{
  const auto now = NowUs();
  std::lock_guard lock(mutex);
  const auto input = latest_poll.guest_tick <= guest_tick ? latest_poll : Poll{};
  const auto change =
      latest_button_change.poll.guest_tick <= guest_tick ? latest_button_change : ButtonChange{};
  const auto stick = latest_stick_change.poll.guest_tick <= guest_tick ? latest_stick_change : StickChange{};
  originals[xfb % capacity] = {xfb, guest_tick, now, input, change, stick, state_generation};
}

class PresentScope
{
public:
  explicit PresentScope(Counter xfb)
  {
    if (!xfb || !Enabled())
      return;
    std::lock_guard lock(mutex);
    const auto& candidate = originals[xfb % capacity];
    if (candidate.xfb == xfb)
      active_present = candidate;
  }

  ~PresentScope()
  {
    active_present = {};
  }

  PresentScope(const PresentScope&) = delete;
  PresentScope& operator=(const PresentScope&) = delete;
};

inline void SetPending(Counter fence)
{
  if (!active_present.xfb)
    return;
  const auto now = NowUs();
  std::lock_guard lock(mutex);
  submissions[fence % capacity] = {next_submission++, fence, now, active_present};
}

inline Submission TakePending(Counter fence)
{
  if (!Enabled())
    return {};
  std::lock_guard lock(mutex);
  auto& slot = submissions[fence % capacity];
  if (slot.fence != fence)
    return {};
  const auto result = slot;
  slot = {};
  return result;
}
}  // namespace FrameLatency
