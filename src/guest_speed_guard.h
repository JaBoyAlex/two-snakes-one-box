#pragma once

#include <algorithm>
#include <cstdint>

namespace twin_snakes
{
// Uses original-frame timestamps from the video thread to budget optional renders.
class GuestSpeedGuard
{
public:
  constexpr GuestSpeedGuard() = default;
  constexpr explicit GuestSpeedGuard(bool hold_on_start) : m_holding(hold_on_start) {}

  constexpr bool IsApproachingHold() const
  {
    return !m_holding && m_slow_windows != 0 && !m_stall_explains_slow_window;
  }

  constexpr bool Observe(std::uint64_t source_us, std::uint64_t guest_ticks, bool restored_clock,
                         std::uint64_t stall_excess_us = 0)
  {
    constexpr std::uint64_t guest_ticks_per_us = 486;
    constexpr std::uint64_t max_gap_us = 2'000'000;
    if (!m_has_anchor || restored_clock || source_us <= m_last_source_us ||
        guest_ticks < m_last_guest_ticks || source_us - m_last_source_us > max_gap_us ||
        guest_ticks - m_last_guest_ticks > max_gap_us * guest_ticks_per_us)
    {
      StartWindow(source_us, guest_ticks);
      m_slow_windows = 0;
      return m_holding;
    }

    m_longest_stall_us =
        std::max(m_longest_stall_us, std::min(stall_excess_us, source_us - m_last_source_us));
    m_last_source_us = source_us;
    m_last_guest_ticks = guest_ticks;
    const auto wall_us = source_us - m_window_source_us;
    const auto guest_us = (guest_ticks - m_window_guest_ticks) / guest_ticks_per_us;
    const std::uint64_t window_us = m_holding ? 800'000 : 266'666;
    // Keep the same guest-time window at different render cadences. Bound the host wait
    // when the guest is barely advancing, and require several intervals for each decision.
    if (++m_samples < 4 || (guest_us < window_us && wall_us < 2 * window_us))
      return m_holding;

    const auto wall_without_stall_us = wall_us - m_longest_stall_us;
    StartWindow(source_us, guest_ticks);
    if (!guest_us)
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
      // One stall can explain a slow window. Keep counting the full wall time for sustained holds.
      m_stall_explains_slow_window =
          m_slow_windows != 0 && guest_us * 100 >= wall_without_stall_us * 93;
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
    m_longest_stall_us = 0;
    m_samples = 0;
  }

  std::uint64_t m_window_source_us{}, m_last_source_us{};
  std::uint64_t m_window_guest_ticks{}, m_last_guest_ticks{};
  std::uint64_t m_longest_stall_us = 0;
  unsigned m_samples = 0;
  unsigned m_slow_windows = 0;
  bool m_has_anchor = false;
  bool m_holding = false;
  bool m_stall_explains_slow_window = false;
};
}  // namespace twin_snakes
