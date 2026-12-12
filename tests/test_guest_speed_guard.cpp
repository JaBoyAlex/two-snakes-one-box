#include "../src/guest_speed_guard.h"

using twin_snakes::GuestSpeedGuard;

constexpr bool HoldsUntilGameSpeedRecovers()
{
  GuestSpeedGuard guard;
  std::uint64_t source_us = 0;
  std::uint64_t guest_ticks = 0;
  if (guard.Observe(source_us, guest_ticks, false))
    return false;

  for (int i = 0; i < 32; ++i)
  {
    source_us += 20'000;
    guest_ticks += 16'667 * 486;
    if (guard.Observe(source_us, guest_ticks, false) != (i == 31))
      return false;
  }

  // An explicit load resets the timing window, including when guest ticks move forward.
  source_us += 3'000'000;
  guest_ticks += 486'000'000;
  if (!guard.Observe(source_us, guest_ticks, true))
    return false;

  for (int i = 0; i < 48; ++i)
  {
    source_us += 16'667;
    guest_ticks += 16'667 * 486;
    if (guard.Observe(source_us, guest_ticks, false) != (i < 47))
      return false;
  }
  return true;
}

constexpr bool DiscontinuityClearsTheSlowWindowCount()
{
  GuestSpeedGuard guard;
  constexpr std::uint64_t load_tick = (16 * 16'667 + 2'000) * 486;
  const auto observe_slow_frames = [&guard](std::uint64_t start_us, std::uint64_t start_tick) {
    for (std::uint64_t i = 1; i <= 16; ++i)
    {
      if (guard.Observe(start_us + i * 20'000, start_tick + i * 16'667 * 486, false))
        return false;
    }
    return true;
  };
  return !guard.Observe(0, 0, false) && observe_slow_frames(0, 0) &&
         !guard.Observe(340'000, load_tick, true) && observe_slow_frames(340'000, load_tick);
}

static_assert(HoldsUntilGameSpeedRecovers());
static_assert(DiscontinuityClearsTheSlowWindowCount());

constexpr bool ColdStartWaitsForNormalGameSpeed()
{
  GuestSpeedGuard guard{true};
  if (!guard.Observe(0, 0, false))
    return false;
  for (std::uint64_t frame = 1; frame <= 48; ++frame)
  {
    if (!guard.Observe(frame * 20'000, frame * 16'667 * 486, false))
      return false;
  }
  for (std::uint64_t frame = 1; frame <= 48; ++frame)
  {
    if (guard.Observe(48 * 20'000 + frame * 16'667, (48 + frame) * 16'667 * 486, false) !=
        (frame < 48))
      return false;
  }
  return true;
}

static_assert(ColdStartWaitsForNormalGameSpeed());

int main()
{
  return 0;
}
