#pragma once

#include <algorithm>
#include <cstdint>

namespace twin_snakes
{
// A paused guest can repeat a tick. The host timestamp must always advance.
// Do not use a gap beyond the speed guard's sampling horizon for pose history.
constexpr bool FrameClockDiscontinuity(std::uint64_t source_us, std::uint64_t guest_ticks,
                                       std::uint64_t previous_us, std::uint64_t previous_ticks)
{
  constexpr std::uint64_t max_gap_us = 2'000'000;
  return source_us <= previous_us || guest_ticks < previous_ticks ||
         source_us - previous_us > max_gap_us || guest_ticks - previous_ticks > max_gap_us * 486;
}

// Uses original-frame timestamps from the video thread to budget optional renders.
class GuestSpeedGuard
{
public:
  static constexpr unsigned slow_percent = 93;
  static constexpr unsigned recovery_percent = 98;

  constexpr GuestSpeedGuard() = default;
  constexpr explicit GuestSpeedGuard(bool hold_on_start) : m_holding(hold_on_start) {}

  // True only on the observation that proved eight sustained slow fields.
  constexpr bool EnteredSevereHold() const { return m_severe_entry; }

  constexpr bool IsApproachingHold() const
  {
    return !m_holding && m_slow_windows != 0 && !m_stall_explains_slow_window;
  }

  // Reconsider only the optional earlier pose during catch-up. Leave the
  // slow-window count intact so a second slowdown still triggers a full hold.
  constexpr bool ShouldShedEarlierPose() const
  {
    if (!IsApproachingHold())
      return HasSevereFirstWindow();
    const auto guest_us = (m_last_guest_ticks - m_window_guest_ticks) / 486;
    const auto wall_us = m_last_source_us - m_window_source_us;
    if (m_samples < 6 || guest_us < 100'000 || wall_us >= guest_us)
      return true;
    const auto recovered = guest_us - wall_us;
    return recovered * 2 < m_deficit_us || recovered + 16'683 < m_deficit_us;
  }

  // A severe first half-window can shed one optional render before the
  // normal speed decision. Discount the largest delay to tolerate a hitch.
  constexpr bool HasSevereFirstWindow() const
  {
    if (m_holding || m_slow_windows || m_samples < 4)
      return false;
    const auto guest_us = (m_last_guest_ticks - m_window_guest_ticks) / 486;
    const auto wall_us = m_last_source_us - m_window_source_us;
    return SevereSlowdown(guest_us, wall_us);
  }

  constexpr bool Observe(std::uint64_t source_us, std::uint64_t guest_ticks, bool restored_clock,
                         std::uint64_t stall_excess_us = 0)
  {
    constexpr std::uint64_t guest_ticks_per_us = 486;
    m_severe_entry = false;
    if (!m_has_anchor || restored_clock ||
        FrameClockDiscontinuity(source_us, guest_ticks, m_last_source_us, m_last_guest_ticks))
    {
      StartWindow(source_us, guest_ticks);
      ResetFieldRun();
      m_slow_windows = 0;
      m_deficit_us = 0;
      return m_holding;
    }

    // A severe run can straddle two sampling windows. Count only consecutive
    // late NTSC fields, independently of the regular window boundaries.
    const auto fields = m_holding ? FieldPressure::None :
        ObserveField(source_us - m_last_source_us, guest_ticks - m_last_guest_ticks);
    if (fields == FieldPressure::Emergency)
    {
      StartWindow(source_us, guest_ticks);
      m_slow_windows = 0;
      m_deficit_us = 0;
      m_severe_entry = true;
      m_holding = true;
      return true;
    }

    // A restart can briefly slow two windows before the guest catches up.
    // Only count continuous intervals towards early recovery. Loads, pauses
    // and cold starts retain the full recovery window.
    if (m_holding && m_deficit_us)
    {
      const auto interval = (guest_ticks - m_last_guest_ticks) / guest_ticks_per_us;
      if (!interval || interval > 50'050 || source_us - m_last_source_us > 50'050)
        m_deficit_us = 0;
    }
    // Track unreported hitches in both windows before reducing optional work.
    if (!m_holding)
    {
      const auto wall_step = source_us - m_last_source_us;
      const auto guest_step = (guest_ticks - m_last_guest_ticks) / guest_ticks_per_us;
      m_worst_excess_us =
          std::max(m_worst_excess_us, wall_step - std::min(wall_step, guest_step));
    }
    m_longest_stall_us =
        std::max(m_longest_stall_us, std::min(stall_excess_us, source_us - m_last_source_us));
    m_last_source_us = source_us;
    m_last_guest_ticks = guest_ticks;
    const auto wall_us = source_us - m_window_source_us;
    const auto guest_us = (guest_ticks - m_window_guest_ticks) / guest_ticks_per_us;
    if (m_holding && m_deficit_us)
    {
      // Four consecutive samples within 1 ms of the pre-slowdown clock
      // exclude short bursts that overshoot while making up the deficit.
      const auto target = wall_us + m_deficit_us;
      const auto residual = std::max(guest_us, target) - std::min(guest_us, target);
      m_settled = residual <= 1'000 ? m_settled + 1 : 0;
      if (m_settled >= 4 && guest_us >= 533'333 && wall_us >= 450'000)
      {
        StartWindow(source_us, guest_ticks);
        m_deficit_us = 0;
        m_holding = false;
        return false;
      }
    }
    const std::uint64_t window_us = m_holding ? 800'000 : speed_window_us;
    // Keep the same guest-time window at different render cadences. Bound the host wait
    // when the guest is barely advancing, and require several intervals for each decision.
    // If the reduced budget still delivers under 75% speed for half a
    // window, protect the game clock without waiting for the other half.
    const bool severe = IsApproachingHold() && SevereSlowdown(guest_us, wall_us);
    if (++m_samples < 4 || (!severe && guest_us < window_us && wall_us < 2 * window_us))
      return m_holding;

    const auto wall_without_stall_us = wall_us - m_longest_stall_us;
    StartWindow(source_us, guest_ticks);

    // Repeated samples with no guest progress still count once the host window expires.
    if (m_holding)
    {
      m_deficit_us = 0;
      m_holding = guest_us * 100 < wall_us * recovery_percent;
    }
    else
    {
      m_slow_windows = guest_us * 100 < wall_us * slow_percent ? m_slow_windows + 1 : 0;
      m_deficit_us = m_slow_windows ? m_deficit_us + wall_us - guest_us : 0;
      // One stall can explain a slow window. Keep counting the full wall time for sustained holds.
      m_stall_explains_slow_window =
          m_slow_windows != 0 && guest_us * 100 >= wall_without_stall_us * slow_percent;
      if (m_slow_windows == 2)
      {
        // The regular guard already suspended presentation. A full run of
        // slow fields ending here also settles the recorder's recovery probe.
        m_severe_entry = fields == FieldPressure::Sustained;
        ResetFieldRun();
        m_holding = true;
        m_slow_windows = 0;
      }
    }
    return m_holding;
  }

private:
  constexpr void ResetFieldRun()
  {
    m_field_samples = 0;
    m_field_wall_us = m_field_peak_us = 0;
  }

  enum class FieldPressure { None, Sustained, Emergency };

  constexpr FieldPressure ObserveField(std::uint64_t wall_us, std::uint64_t ticks)
  {
    constexpr std::uint64_t field = 8'108'100;
    if (ticks != field || wall_us * 486 * 80 <= field * 100 || wall_us > 100'000)
    {
      ResetFieldRun();
      return FieldPressure::None;
    }
    m_field_wall_us += wall_us;
    m_field_peak_us = std::max(m_field_peak_us, wall_us);
    if (++m_field_samples < 8)
      return FieldPressure::None;

    // Only the emergency threshold can independently suspend presentation.
    const auto adjusted_ticks = (m_field_wall_us - m_field_peak_us) * 486;
    ResetFieldRun();
    if (7 * field * 100 < adjusted_ticks * 55)
      return FieldPressure::Emergency;
    return 7 * field * 100 < adjusted_ticks * 75 ? FieldPressure::Sustained : FieldPressure::None;
  }

  unsigned m_field_samples = 0;
  std::uint64_t m_field_wall_us = 0, m_field_peak_us = 0;

  static constexpr std::uint64_t speed_window_us = 266'666;

  constexpr bool SevereSlowdown(std::uint64_t guest_us, std::uint64_t wall_us) const
  {
    return guest_us >= speed_window_us / 2 && guest_us * 100 < (wall_us - m_worst_excess_us) * 75;
  }

  constexpr void StartWindow(std::uint64_t source_us, std::uint64_t guest_ticks)
  {
    m_has_anchor = true;
    m_window_source_us = m_last_source_us = source_us;
    m_window_guest_ticks = m_last_guest_ticks = guest_ticks;
    m_longest_stall_us = 0;
    m_worst_excess_us = 0;
    m_settled = 0;
    m_samples = 0;
  }

  std::uint64_t m_window_source_us{}, m_last_source_us{};
  std::uint64_t m_window_guest_ticks{}, m_last_guest_ticks{};
  std::uint64_t m_longest_stall_us = 0;
  std::uint64_t m_worst_excess_us = 0;
  unsigned m_samples = 0;
  unsigned m_slow_windows = 0;
  unsigned m_settled = 0;
  std::uint64_t m_deficit_us = 0;
  bool m_severe_entry = false;
  bool m_has_anchor = false;
  bool m_holding = false;
  bool m_stall_explains_slow_window = false;
};

// The regular speed guard spans both active recording and recovery. Measure
// the first few half-windows of a fresh stream separately so time spent
// catching up on originals cannot mask an immediately overloaded recorder.
class RecordingStartupGuard
{
public:
  constexpr bool Observe(bool recording, std::uint64_t source_us, std::uint64_t guest_ticks)
  {
    if (!recording)
    {
      *this = {};
      return false;
    }
    if (m_done)
      return false;
    if (!m_started)
    {
      m_started = true;
      m_last_us = source_us;
      m_last_tick = guest_ticks;
      return false;
    }

    // Pauses, restores and loading gaps are not evidence of recording cost.
    if (source_us <= m_last_us || source_us - m_last_us > 100'000 ||
        guest_ticks <= m_last_tick || guest_ticks - m_last_tick > 100'000 * 486)
    {
      m_done = true;
      return false;
    }
    const auto wall = source_us - m_last_us;
    const auto ticks = guest_ticks - m_last_tick;
    m_last_us = source_us;
    m_last_tick = guest_ticks;
    m_wall_us += wall;
    m_ticks += ticks;
    m_worst_us = std::max(m_worst_us, wall - std::min(wall, ticks / 486));
    // Only accelerate the decision on an uninterrupted 59.94 Hz startup.
    // Count fields below 80% speed independently of the worst delay.
    constexpr std::uint64_t field = 8'108'100;
    if (!m_halves && ticks == field && wall * 486 * 80 > field * 100)
      ++m_slow_fields;
    if (ticks != field)
      m_regular_fields = false;
    constexpr std::uint64_t half_window_ticks = 486'000'000ull * 2 / 15;
    if (++m_samples < 4 || m_ticks < half_window_ticks)
      return false;

    // Discount one hitch per half-window. Two severe halves are enough.
    // Three consecutive slow halves also establish persistent pressure,
    // even when the recorder is just above the severe threshold.
    const auto adjusted_ticks = (m_wall_us - m_worst_us) * 486;
    const bool severe = m_ticks * 100 < adjusted_ticks * 85;
    const bool slow = m_ticks * 100 < adjusted_ticks * GuestSpeedGuard::slow_percent;
    // One or two large stalls cannot qualify. Even with the worst excess
    // removed, seven slow fields must leave the opening below 75% speed.
    const bool overloaded = !m_halves && m_regular_fields && m_samples == 8 &&
                            m_slow_fields >= 7 && m_ticks * 100 < adjusted_ticks * 75;
    const bool retire = overloaded || (severe && m_first_severe) || (slow && m_halves == 2);
    m_done = retire || !slow;
    m_first_severe = !m_halves && severe;
    ++m_halves;
    m_samples = 0;
    m_wall_us = m_ticks = m_worst_us = 0;
    return retire;
  }

private:
  std::uint64_t m_last_us{}, m_last_tick{}, m_wall_us{}, m_ticks{}, m_worst_us{};
  unsigned m_samples{};
  unsigned m_halves{}, m_slow_fields{};
  bool m_regular_fields = true;
  bool m_started{}, m_first_severe{}, m_done{};
};

// Checks whether the recorder can keep its stream while supplemental output is held.
// The original-frame speed guard continues to decide when supplemental output resumes.
class RecordingPressureProbe
{
public:
  enum class Decision
  {
    Inactive,
    Measuring,
    KeepRecording,
    Retire,
  };

  constexpr Decision Observe(bool output_held, std::uint64_t source_us, std::uint64_t guest_ticks,
                             bool severe_entry = false)
  {
    if (!output_held)
    {
      m_active = false;
      return Decision::Inactive;
    }

    // The field guard already discounted the worst stall and confirmed a
    // sustained slowdown on entry. Avoid recording through another probe.
    if (severe_entry)
    {
      m_active = false;
      return Decision::Retire;
    }
    if (!m_active)
    {
      m_active = true;
      StartWindow(source_us, guest_ticks);
      return Decision::Measuring;
    }
    if (FrameClockDiscontinuity(source_us, guest_ticks, m_last_source_us, m_last_guest_ticks))
    {
      m_active = false;
      return Decision::Retire;
    }

    constexpr std::uint64_t ticks_per_us = 486;
    constexpr std::uint64_t guest_window_us = 266'666;
    constexpr std::uint64_t wall_window_us = 400'000;
    const auto host_step = source_us - m_last_source_us;
    const auto guest_step = (guest_ticks - m_last_guest_ticks) / ticks_per_us;
    m_worst_excess_us = std::max(m_worst_excess_us, host_step - std::min(host_step, guest_step));
    ++m_samples;
    m_last_source_us = source_us;
    m_last_guest_ticks = guest_ticks;
    const auto wall_us = source_us - m_start_source_us;
    const auto guest_us = (guest_ticks - m_start_guest_ticks) / ticks_per_us;
    if (guest_us < guest_window_us && wall_us < wall_window_us)
    {
      // During a severe sustained drop, stop recording two fields sooner
      // at NTSC cadence. A single long host stall cannot trigger this path.
      const auto adjusted_us = wall_us - m_worst_excess_us;
      if (m_samples >= 6 && guest_us >= 100'000 && guest_us * 100 < adjusted_us * 60)
        return Decision::Retire;
      // Draws are already held. If the game is still running
      // below 80% after half a window, stop early. Discount the largest
      // isolated delay and require four intervals even at lower cadences.
      if (m_samples >= 4 && guest_us >= guest_window_us / 2 &&
          guest_us * 100 < adjusted_us * 80)
        return Decision::Retire;
      return Decision::Measuring;
    }

    // A marginal window can recover while extra draws remain suspended.
    // Keep the original anchor so the host deadline cannot slide forward.
    if (guest_us * 100 < wall_us * GuestSpeedGuard::recovery_percent)
    {
      if (wall_us < wall_window_us && guest_us * 100 >= wall_us * GuestSpeedGuard::slow_percent)
        return Decision::Measuring;
      return Decision::Retire;
    }

    StartWindow(source_us, guest_ticks);
    return Decision::KeepRecording;
  }

private:
  constexpr void StartWindow(std::uint64_t source_us, std::uint64_t guest_ticks)
  {
    m_samples = 0;
    m_worst_excess_us = 0;
    m_start_source_us = m_last_source_us = source_us;
    m_start_guest_ticks = m_last_guest_ticks = guest_ticks;
  }

  std::uint64_t m_start_source_us = 0;
  std::uint64_t m_start_guest_ticks = 0;
  std::uint64_t m_last_source_us = 0;
  std::uint64_t m_last_guest_ticks = 0;
  std::uint64_t m_worst_excess_us = 0;
  unsigned m_samples = 0;
  bool m_active = false;
};
}  // namespace twin_snakes
