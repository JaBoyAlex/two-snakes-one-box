#pragma once

#include <cstdint>

namespace twin_snakes
{
// Uses original-frame timestamps from the video thread to budget optional renders.
class GuestSpeedGuard
{
public:
  constexpr GuestSpeedGuard() = default;
  constexpr explicit GuestSpeedGuard(bool hold_on_start) : m_holding(hold_on_start) {}

  constexpr bool Observe(std::uint64_t source_us, std::uint64_t guest_ticks, bool restored_clock)
  {
    if (!m_has_anchor || restored_clock || source_us <= m_last_source_us ||
        guest_ticks < m_last_guest_ticks)
    {
      StartWindow(source_us, guest_ticks);
      m_slow_windows = 0;
      return m_holding;
    }

    m_last_source_us = source_us;
    m_last_guest_ticks = guest_ticks;
    const unsigned window_frames = m_holding ? 48 : 16;
    if (++m_samples < window_frames)
      return m_holding;

    constexpr std::uint64_t guest_ticks_per_us = 486;
    const auto wall_us = source_us - m_window_source_us;
    const auto guest_us = (guest_ticks - m_window_guest_ticks) / guest_ticks_per_us;
    StartWindow(source_us, guest_ticks);
    if (!guest_us || guest_us > 2'000'000 || wall_us > 2'000'000)
    {
      m_slow_windows = 0;
      return m_holding;
    }

    if (m_holding)
    {
      m_holding = guest_us * 100 < wall_us * 98;
    }
    else
    {
      m_slow_windows = guest_us * 100 < wall_us * 93 ? m_slow_windows + 1 : 0;
      if (m_slow_windows == 2)
      {
        m_holding = true;
        m_slow_windows = 0;
      }
    }
    return m_holding;
  }

private:
  constexpr void StartWindow(std::uint64_t source_us, std::uint64_t guest_ticks)
  {
    m_has_anchor = true;
    m_window_source_us = m_last_source_us = source_us;
    m_window_guest_ticks = m_last_guest_ticks = guest_ticks;
    m_samples = 0;
  }

  std::uint64_t m_window_source_us{}, m_last_source_us{};
  std::uint64_t m_window_guest_ticks{}, m_last_guest_ticks{};
  unsigned m_samples = 0;
  unsigned m_slow_windows = 0;
  bool m_has_anchor = false;
  bool m_holding = false;
};
}  // namespace twin_snakes
