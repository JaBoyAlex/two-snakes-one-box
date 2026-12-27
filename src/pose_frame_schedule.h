#pragma once

#include "guest_speed_guard.h"
#include "refresh_grid.h"

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>
#include <string_view>

namespace twin_snakes
{
// Extend a combat gap only when room eligibility is established and camera history
// confirms the interval is continuous. An absent value means coverage is unknown.
constexpr bool PoseGapExceedsLimit(std::uint64_t gap_ticks, bool extend_combat_gap,
                                   std::optional<std::uint64_t> first_camera_cut)
{
  constexpr std::uint64_t ticks_per_ms = 486'000;
  const bool continuous_combat = extend_combat_gap && first_camera_cut == 0;
  return gap_ticks > (continuous_combat ? 60 : 50) * ticks_per_ms;
}

// A draw may use only a subset of the bound model. Keep one generation
// only. Each joint must still pass its own presence and age checks.
constexpr bool KeepPoseHistory(unsigned seen, unsigned total, unsigned conflicts,
                               bool conflicting_table, bool allow_partial)
{
  return seen && seen <= total && (allow_partial || seen == total) && !conflicts &&
         !conflicting_table;
}

struct PoseFramePlan
{
  static constexpr std::uint8_t ExtraLanes = (1u << 1) | (1u << 2);
  static constexpr std::uint8_t SlowGuest = 1u << 3;
  // The only extra slot lies midway between the original slots at a two-refresh gap.
  static constexpr std::uint8_t Midpoint = 1u << 4;
  static constexpr std::uint8_t RepeatedOriginal = 1u << 5;
  static constexpr std::uint8_t ReducedPoseBudget = 1u << 6;
  static constexpr std::uint8_t LateInterval = 1u << 7;

  std::uint64_t slot = 0;
  std::uint8_t flags = 0;

  constexpr bool UnderPressure() const { return (flags & SlowGuest) != 0; }
  constexpr bool UsesMidpoint() const { return (flags & Midpoint) != 0; }
  constexpr bool HoldsRepeatedOriginal() const { return (flags & RepeatedOriginal) != 0; }
  constexpr bool ShedsEarlierPose() const { return (flags & ReducedPoseBudget) != 0; }
  constexpr bool HoldsLateInterval() const { return (flags & LateInterval) != 0; }
  constexpr bool Excludes(unsigned lane) const
  {
    return lane >= 1 && lane <= 2 && (flags & (1u << lane)) != 0;
  }
};

// A withheld cutscene draw can feed a later image. Preserve its transform
// work, including during pressure recovery and repeated source frames.
constexpr bool CanSkipHeldPalette(std::string_view stage, unsigned lane, PoseFramePlan plan)
{
  return lane == 1 && stage.size() == 7 && stage.substr(0, 4) == "area" &&
         stage.find_first_not_of("0123456789abcdefghijklmnopqrstuvwxyz", 4) ==
             std::string_view::npos &&
         plan.Excludes(lane) && !plan.UnderPressure() && !plan.HoldsRepeatedOriginal() &&
         !plan.HoldsLateInterval() && !plan.ShedsEarlierPose();
}

// A packet can set up transforms for its successor after the last display
// copy. Never switch fraction halfway through those transforms. If lookahead
// timed out, the tail used the regular fraction and only that phase is safe.
class PreparedPosePhase
{
public:
  constexpr void Prepare(std::uint64_t original, bool midpoint)
  {
    m_midpoint_original = midpoint ? std::optional{original} : std::nullopt;
  }

  // An empty result withholds just the supplemental image. The worker must
  // still decode the packet and prepare the following interval.
  constexpr std::optional<bool> Consume(std::uint64_t original, bool first_packet,
                                        std::optional<PoseFramePlan> plan)
  {
    const bool prepared = !first_packet && m_midpoint_original == original;
    m_midpoint_original = std::optional<std::uint64_t>{};
    if (!plan || plan->Excludes(2) || prepared != plan->UsesMidpoint())
      return std::nullopt;
    return prepared;
  }

private:
  std::optional<std::uint64_t> m_midpoint_original;
};

inline constexpr std::uint64_t ThreeFieldPoseTicks = 3 * 8'108'100ull;

inline constexpr std::uint64_t BaselineSourceReserveUs = 40'000;

// Retire optional recording during a sustained cutscene slowdown.
// Ignore the worst interval so a single stall cannot stop a healthy stream.
// The normal guest speed guard still owns presentation and recovery.
class CutsceneCapturePressure
{
public:
  // A new scene can start with long intervals. It must not have to produce
  // two short intervals to clear a hold inherited from the previous scene.
  constexpr void BeginScene() { *this = CutsceneCapturePressure{}; }

  // Starting a new stream copies a full snapshot. After a pressure stop,
  // require three consecutive eight-interval measurements within 4 ms
  // of guest time. A single crossing during catch-up is not recovery.
  constexpr void HoldRestart()
  {
    m_recovering = true;
    m_history_count = m_history_next = 0;
    m_settled = 0;
  }

  constexpr bool RestartReady() const { return !m_recovering || m_settled >= 3; }

  constexpr bool Observe(bool recording, std::uint64_t source_us, std::uint64_t tick,
                         bool guard_startup = false)
  {
    // Direct restores can enter a 60 Hz scene before the long-gap guard has
    // four three-field samples. Reject sustained overload on this stream alone.
    const bool overloaded = m_startup.Observe(guard_startup && recording, source_us, tick);
    const bool valid = !FrameClockDiscontinuity(source_us, tick, m_source_us, m_tick);
    if (recording)
      m_recovering = false;
    else if (m_recovering)
      ObserveRestartClock(valid, source_us, tick);
    if (m_waiting)
    {
      // A single shorter interval can be bracketed by two long ones.
      const bool shorter = valid && tick > m_tick && tick - m_tick < ThreeFieldPoseTicks;
      if (recording || (shorter && m_short))
        m_waiting = false;
      m_short = shorter;
    }
    const bool following = recording && m_active && valid;
    const bool single = following && tick - m_tick == ThreeFieldPoseTicks / 3;
    const bool continuous = following && tick - m_tick == ThreeFieldPoseTicks;
    if (!single || source_us - m_source_us > 100'000)
      m_after_long_field = continuous && source_us - m_source_us <= 100'000;
    const bool field_pressure = ObserveFields(single, source_us - m_source_us);
    const bool mixed_pressure =
        ObserveMixed(following, source_us - m_source_us, tick - m_tick);
    const auto elapsed = continuous ? source_us - m_source_us : 0;
    m_active = recording;
    m_source_us = source_us;
    m_tick = tick;
    if (!continuous || overloaded || mixed_pressure)
    {
      ClearWindow();
      return overloaded || field_pressure || mixed_pressure;
    }
    m_total += elapsed;
    m_worst = std::max(m_worst, elapsed);
    if (++m_samples < 4)
      return false;
    constexpr auto guest_us = 3 * ThreeFieldPoseTicks / 486;
    const bool slow = guest_us * 100 < (m_total - m_worst) * GuestSpeedGuard::slow_percent;
    ClearWindow();
    if (slow)
    {
      m_waiting = true;
      m_short = false;
    }
    return slow;
  }

  constexpr bool WaitingForRecovery() const { return m_waiting; }

private:
  constexpr void ObserveRestartClock(bool valid, std::uint64_t source_us, std::uint64_t tick)
  {
    if (!valid || tick == m_tick || tick - m_tick > ThreeFieldPoseTicks ||
        source_us - m_source_us > 100'000)
    {
      HoldRestart();
      return;
    }

    m_history[m_history_next] = static_cast<std::int64_t>((source_us - m_source_us) * 486) -
                                static_cast<std::int64_t>(tick - m_tick);
    m_history_next = (m_history_next + 1) % m_history.size();
    if (m_history_count < m_history.size())
      ++m_history_count;
    if (m_history_count < m_history.size())
      return;

    std::int64_t drift = 0;
    for (auto delta : m_history)
      drift += delta;
    if (drift < -4'000 * 486 || drift > 4'000 * 486)
      m_settled = 0;
    else if (m_settled < 3)
      ++m_settled;
  }

  // A two-field scene can alternate three fields and one. Count the
  // actual guest time so a short catch-up offsets a preceding long delay.
  constexpr bool ObserveMixed(bool following, std::uint64_t us, std::uint64_t ticks)
  {
    constexpr auto field = ThreeFieldPoseTicks / 3;
    if (!following || us > 100'000 || !ticks || ticks > ThreeFieldPoseTicks || ticks % field)
    {
      m_mixed_count = m_mixed_next = 0;
      return false;
    }
    m_mixed[m_mixed_next] = {static_cast<std::int64_t>(us * 486) -
                                 static_cast<std::int64_t>(ticks),
                             static_cast<unsigned>(ticks / field)};
    m_mixed_next = (m_mixed_next + 1) % m_mixed.size();
    if (m_mixed_count < m_mixed.size())
      ++m_mixed_count;
    constexpr std::size_t short_window = 8;
    if (m_mixed_count < short_window)
      return false;

    constexpr auto reserve = static_cast<std::int64_t>(BaselineSourceReserveUs * 486);
    unsigned singles = 0, doubles = 0, late = 0;
    std::int64_t total = 0, peak = 0;
    for (std::size_t age = 0; age < m_mixed_count; ++age)
    {
      const auto index = (m_mixed_next + m_mixed.size() - 1 - age) % m_mixed.size();
      const auto& sample = m_mixed[index];
      singles += sample.fields == 1;
      doubles += sample.fields == 2;
      late += sample.excess > 2'000 * 486;
      total += sample.excess;
      peak = std::max(peak, sample.excess);
      if (age + 1 == short_window && doubles >= 3 && late >= 6 && total - peak > reserve)
        return true;
    }

    // Smaller, persistent delays can span multiple cadences. Count catch-up
    // time and discard the worst hitch before spending the same reserve.
    // Keep the single-field check local to one unbroken cadence. A lone
    // two-field boundary must not carry pressure into a new sequence.
    const bool sustained = singles == m_mixed.size() || doubles >= 3;
    return m_mixed_count == m_mixed.size() && sustained && late >= 10 && total - peak > reserve;
  }

  struct MixedInterval
  {
    std::int64_t excess;
    unsigned fields;
  };
  std::array<MixedInterval, 16> m_mixed{};
  std::size_t m_mixed_count = 0, m_mixed_next = 0;

  // During 59.94 Hz sequences the normal two-window decision can arrive
  // after the presentation reserve is exhausted. Use a sliding fifth of a
  // second and require widespread delay even after discounting one hitch.
  constexpr bool ObserveFields(bool consecutive, std::uint64_t elapsed)
  {
    if (!consecutive || elapsed > 100'000)
    {
      m_next_field = m_field_count = 0;
      return false;
    }
    m_fields[m_next_field] = elapsed;
    m_next_field = (m_next_field + 1) % m_fields.size();
    if (m_field_count < m_fields.size())
      ++m_field_count;
    if (m_field_count < 6 || (!m_after_long_field && m_field_count < m_fields.size()))
      return false;

    constexpr auto field_ticks = ThreeFieldPoseTicks / 3;
    std::uint64_t total = 0, peak = 0;
    unsigned slow = 0;
    for (std::size_t i = 0; i < m_field_count; ++i)
    {
      const auto us = m_fields[i];
      total += us;
      peak = std::max(peak, us);
      if (us * 486 * GuestSpeedGuard::slow_percent > field_ticks * 100)
        ++slow;
    }
    // A switch to single fields can exhaust the reserve before the first
    // full window. Require 75% of fields late and less than 85% speed
    // even after removing the worst interval. Keep the sliding test below.
    if (m_field_count < m_fields.size())
      return slow * 4 >= m_field_count * 3 &&
             total * 486 > m_field_count * field_ticks + BaselineSourceReserveUs * 486 &&
             (total - peak) * 486 * 85 > (m_field_count - 1) * field_ticks * 100;
    return slow >= 9 && (total - peak) * 486 >
                            (m_fields.size() - 1) * field_ticks + BaselineSourceReserveUs * 486;
  }

  std::array<std::int64_t, 8> m_history{};
  std::size_t m_history_count = 0, m_history_next = 0;
  std::size_t m_settled = 0;
  bool m_recovering = false;
  std::array<std::uint64_t, 12> m_fields{};
  std::size_t m_next_field = 0, m_field_count = 0;
  RecordingStartupGuard m_startup;
  bool m_waiting = false;
  bool m_short = false;

  constexpr void ClearWindow()
  {
    m_total = m_worst = 0;
    m_samples = 0;
  }

  bool m_after_long_field = false;
  bool m_active = false;
  std::uint64_t m_source_us = 0;
  std::uint64_t m_tick = 0;
  std::uint64_t m_total = 0;
  std::uint64_t m_worst = 0;
  unsigned m_samples = 0;
};

// A three-field NTSC gap is 50.05 ms. Only relax the ordinary 50 ms
// cutoff for that exact cadence, after both endpoints pass the room and
// actor checks. An absent camera sample cannot establish continuity.
constexpr bool CanExtendThreeFieldGap(std::uint64_t gap_ticks, bool endpoints_ready,
                                      std::optional<std::uint64_t> first_camera_cut)
{
  return endpoints_ready && gap_ticks == ThreeFieldPoseTicks && first_camera_cut == 0;
}

// After a failed texture offer, the worker's CPU readback can resemble
// a later original. Only decline the optional image. CPU-only
// playback and original deadlines must remain independent of the worker pool.
constexpr bool HoldUnpairedPose(unsigned lane, bool sharing_poses, bool shared_original,
                                bool shared_pose)
{
  return lane != 0 && sharing_poses && shared_original && !shared_pose;
}

// One instance per worker, reset for each cutscene recording. Count changed position
// matrices, not indexed loads or normal corrections. In the pursuit opening
// the first five multi-matrix intervals had near-duplicates of the next
// original. Continue replaying packets during this hold.
class CutsceneMotionWarmup
{
public:
  constexpr void BeginStream(std::uint32_t segment)
  {
    if (segment != m_segment)
    {
      m_segment = segment;
      m_previous = 0;
      m_count = 0;
    }
  }

  constexpr bool CanShow(std::uint32_t original, unsigned shifted_positions)
  {
    if (m_count == required)
      return shifted_positions != 0;
    if (original < m_previous || original - m_previous > 1)
      m_count = 0;
    if (shifted_positions < 2)
      m_count = 0;
    else if (original != m_previous || !m_count)
      ++m_count;
    m_previous = original;
    return m_count == required;
  }

private:
  static constexpr unsigned required = 6;
  std::uint32_t m_segment = 0;
  std::uint32_t m_previous = 0;
  unsigned m_count = 0;
};

// A new recording starts without the old stream's render history. Let the
// worker replay its packets, but keep cold three-field images off screen.
// Observe each original once before deciding either supplemental lane.
class PoseStreamHistory
{
public:
  constexpr void Observe(std::uint32_t segment, std::uint32_t original, bool restored)
  {
    if (restored || !segment || segment != m_segment || original <= m_previous ||
        original - m_previous != 1)
      m_prior = 0;
    else if (m_prior < 4)
      ++m_prior;
    m_segment = segment;
    m_previous = original;
  }

  constexpr bool Hold(std::uint64_t gap_ticks) const
  {
    return gap_ticks == ThreeFieldPoseTicks && m_prior < 4;
  }

private:
  std::uint32_t m_segment = 0;
  std::uint32_t m_previous = 0;
  unsigned m_prior = 0;
};

// After room and aspect checks, only retry the later pose in an exact
// three-field interval with known camera continuity. Require at least two
// spare slots before the original. LatePoseRetryDeadline checks the clock.
constexpr bool CanRetryThreeFieldPose(std::uint64_t gap_ticks, const PoseFramePlan& plan,
                                     unsigned lane, std::uint64_t pose_slot,
                                     std::optional<std::uint64_t> first_camera_cut)
{
  return gap_ticks == ThreeFieldPoseTicks && first_camera_cut == 0 && lane == 2 &&
         !plan.Excludes(lane) && !plan.UnderPressure() && !plan.HoldsRepeatedOriginal() &&
         !plan.HoldsLateInterval() && !plan.UsesMidpoint() && pose_slot < plan.slot &&
         plan.slot - pose_slot >= 3;
}

// A single worker aims halfway through a six-refresh interval. If the
// midpoint misses, allow only the next slot, keeping two refreshes for the
// original. The caller checks room continuity and remaining wall time.
constexpr bool CanRetryMidpoint(std::uint64_t gap_ticks, const PoseFramePlan& plan,
                                unsigned active_lanes, unsigned lane, std::uint64_t grid_slots,
                                std::optional<std::uint64_t> first_camera_cut)
{
  return active_lanes == 2 && lane == 1 && grid_slots == 6 && plan.slot >= grid_slots &&
         gap_ticks == ThreeFieldPoseTicks && first_camera_cut == 0 && !plan.flags;
}

// When one field spans six refreshes, the two pose slots are 2 and 4.
// Only slot 3 is free for the first pose. Never move the second deadline.
constexpr bool CanRetryFirstPose(std::uint64_t gap_ticks, const PoseFramePlan& plan,
                                 unsigned active_lanes, unsigned lane, std::uint64_t grid_slots,
                                 std::optional<std::uint64_t> first_camera_cut)
{
  return active_lanes == 3 && lane == 1 && grid_slots == 6 && plan.slot >= grid_slots &&
         gap_ticks == ThreeFieldPoseTicks / 3 && first_camera_cut == 0 && !plan.flags;
}

// Host jitter can spread one guest field across five or more display slots.
// After the room check, retry only the later pose, one slot later, with a
// full refresh still reserved for the original. Never extend a guest step.
constexpr bool CanRetrySingleFieldPose(std::uint64_t gap_ticks, const PoseFramePlan& plan,
                                      unsigned lane, std::uint64_t pose_slot,
                                      std::optional<std::uint64_t> first_camera_cut)
{
  return gap_ticks == ThreeFieldPoseTicks / 3 && first_camera_cut == 0 && lane == 2 &&
         plan.flags == 0 && pose_slot < plan.slot && plan.slot - pose_slot == 2;
}

// Limit the first 16 originals of a replacement stream. Taper the final
// allowance so a stall at the boundary cannot leave two slots to repay.
constexpr unsigned RestartAdvanceSlots(unsigned segment, unsigned packet, bool continuous_camera,
                                       bool deep_restart = false)
{
  if (segment <= 1 || packet >= 16 || !continuous_camera)
    return 0;
  if (deep_restart && packet < 14)
    return 3;
  return packet == 15 ? 1 : 2;
}

// One producer plans successive original frames. Workers and the presenter can use the same plan.
class PoseFrameSchedule
{
public:
  struct Config
  {
    std::uint64_t refresh_millihertz;
    std::uint64_t reserve_us;
    bool single_pose;
    bool prefer_doubled;
    bool protect_guest_speed;
    bool smooth_single_field_gaps = false;
    bool trim_steady_reserve = false;
  };

  constexpr explicit PoseFrameSchedule(Config config) : m_config(config) {}

  constexpr bool EnteredSevereHold() const { return m_guest_speed.EnteredSevereHold(); }

  constexpr PoseFramePlan Plan(std::uint64_t source_us, std::uint64_t tick, bool restored_clock,
                               std::optional<std::uint64_t> repeated_field = std::nullopt,
                               bool smooth_repeated_cut = false,
                               unsigned restart_slots = 0)
  {
    if (!m_config.refresh_millihertz)
      return {0, PoseFramePlan::ExtraLanes};

    constexpr std::uint64_t guest_ticks_per_us = 486;
    const auto rate = m_config.refresh_millihertz;
    const auto advance_us = std::min(m_config.reserve_us / 2, (RefreshUnits + rate - 1) / rate);
    const auto published_us = source_us + m_config.reserve_us;
    // Keep original deadlines on the established grid. A long pause invalidates
    // optional pose history without changing when the next original is due.
    const bool reset_deadline = restored_clock || (m_started && tick < m_previous_tick);
    const bool discontinuity =
        restored_clock ||
        (m_started && FrameClockDiscontinuity(source_us, tick, m_previous_source_us, m_previous_tick));
    const bool stationary = m_started && !discontinuity && tick == m_previous_tick;
    constexpr std::uint64_t cadence_tolerance_ticks = guest_ticks_per_us * 500;
    const auto elapsed_ticks = m_started && !reset_deadline ? tick - m_previous_tick : 0;
    const auto wall_gap_us = m_started && source_us > m_previous_source_us ?
                                 source_us - m_previous_source_us : 0;
    const auto guest_gap_us = elapsed_ticks / guest_ticks_per_us;
    // An isolated host stall can consume the reserve without passing the sustained speed guard.
    const bool late_interval = m_config.protect_guest_speed && m_config.reserve_us && !reset_deadline &&
                               wall_gap_us > guest_gap_us &&
                               wall_gap_us - guest_gap_us > m_config.reserve_us;
    // Duplicate video fields are ordinary at lower source cadences. Hold only a
    // repeat at or beyond the next update predicted by two matching intervals.
    const bool missed_original = !discontinuity && m_expected_gap > cadence_tolerance_ticks &&
                                 repeated_field && *repeated_field > m_previous_tick &&
                                 *repeated_field < tick &&
                                 *repeated_field - m_previous_tick >=
                                     m_expected_gap - cadence_tolerance_ticks;
    std::uint64_t projected_us = published_us;
    std::uint64_t slot = 0;
    std::uint8_t flags = 0;

    if (m_started)
    {
      const auto guest_us = tick / guest_ticks_per_us;
      const auto previous_guest_us = m_previous_tick / guest_ticks_per_us;
      projected_us = ProjectOriginalDeadline(published_us, advance_us, m_previous_projected_us,
                                             guest_us, previous_guest_us, reset_deadline);
      if (m_config.single_pose && m_config.prefer_doubled)
      {
        slot = NextDoubledOriginalSlot(projected_us, published_us, advance_us, m_origin_us, rate,
                                       m_previous_slot,
                                       reset_deadline ? 0 : guest_us - previous_guest_us);
      }
      else
      {
        slot = NextOriginalSlot(projected_us, m_origin_us, rate, m_previous_slot);
      }

      // After sustained single-field delivery, spend one refresh of the
      // reserve. Always work from the unshifted projection, never from the
      // previous adjusted deadline. Recompute lane eligibility below.
      if (m_config.trim_steady_reserve && !m_config.single_pose &&
          m_config.protect_guest_speed && !m_config.smooth_single_field_gaps &&
          rate >= 144'000 && rate <= 180'000 && m_config.reserve_us == 40'000)
      {
        if (discontinuity || elapsed_ticks != ThreeFieldPoseTicks / 3 || repeated_field ||
            smooth_repeated_cut || restart_slots || late_interval || m_guest_speed.IsApproachingHold())
          m_steady_fields = 0;
        else if (m_steady_fields < 32)
          ++m_steady_fields;
        if (m_steady_fields == 32 && slot - m_previous_slot >= 3)
        {
          const auto earlier = RefreshSlotDeadline(m_origin_us, rate, slot - 1);
          if (earlier >= source_us && earlier - source_us >= 25'000)
            --slot;
        }
      }

      const auto slots = slot - m_previous_slot;
      if (slots == 1)
        flags = PoseFramePlan::ExtraLanes;
      else if (slots == 2 && !m_config.single_pose)
        flags = (1u << 1) | PoseFramePlan::Midpoint;
    }
    else
    {
      m_origin_us = published_us;
      m_started = true;
    }

    // Supplemental poses require an advancing guest interval.
    if (discontinuity || stationary)
      flags = PoseFramePlan::ExtraLanes;
    const auto stall_excess_us = late_interval ? wall_gap_us - guest_gap_us : 0;
    if (m_config.protect_guest_speed &&
        m_guest_speed.Observe(source_us, tick, discontinuity, stall_excess_us))
    {
      m_steady_fields = 0;
      flags = PoseFramePlan::ExtraLanes | PoseFramePlan::SlowGuest;
    }
    if (missed_original)
      flags = (flags & PoseFramePlan::SlowGuest) | PoseFramePlan::ExtraLanes |
              PoseFramePlan::RepeatedOriginal;
    else if (late_interval)
      flags = (flags & PoseFramePlan::SlowGuest) | PoseFramePlan::ExtraLanes |
              PoseFramePlan::LateInterval;

    // Two workers can fill only two slots between originals. For a regular
    // NTSC field, absorb one refresh of host jitter in the existing reserve.
    // Leave the continuous projection untouched so this cannot accumulate
    // clock drift. Longer guest intervals and pressure holds keep their slots.
    constexpr std::uint64_t field_ticks = ThreeFieldPoseTicks / 3;
    constexpr std::uint64_t min_reserve_us = 30'000;
    // Do not start borrowing on consecutive late frames. A second delay
    // could otherwise turn two four-slot intervals into three then five.
    // Borrow at most one refresh and only for jitter that it can
    // absorb. Larger stalls may be the start of a sustained slowdown.
    const bool can_smooth = (m_smoothed || m_previous_on_time) &&
                            wall_gap_us <= guest_gap_us + advance_us;
    m_previous_on_time = !discontinuity && elapsed_ticks == field_ticks &&
                         guest_gap_us * 100 >= wall_gap_us * GuestSpeedGuard::slow_percent;
    m_smoothed = false;
    const bool approaching_hold = m_guest_speed.IsApproachingHold();
    const bool two_poses = !m_config.single_pose && !flags;
    const bool smooth_field = m_config.smooth_single_field_gaps && two_poses &&
                              elapsed_ticks == field_ticks && slot - m_previous_slot == 4;
    // A camera cut can repeat one field before the new view. If the projected
    // cadence is six slots then two, use five then three. Keep both pose lanes
    // blocked across the cut and leave the next projected deadline untouched.
    const auto next_field_us = (tick % guest_ticks_per_us + field_ticks) / guest_ticks_per_us;
    const bool smooth_cut = smooth_repeated_cut && missed_original && !m_config.single_pose &&
                            !late_interval && !(flags & PoseFramePlan::SlowGuest) &&
                            m_previous_gap == field_ticks && elapsed_ticks == 2 * field_ticks &&
                            *repeated_field - m_previous_tick == field_ticks &&
                            slot - m_previous_slot == 6 &&
                            NextOriginalSlot(projected_us + next_field_us, m_origin_us, rate,
                                             slot) == slot + 2;
    if (can_smooth && (smooth_field || smooth_cut) && !approaching_hold &&
        m_expected_gap == field_ticks && rate <= 3 * RefreshUnits * guest_ticks_per_us / field_ticks &&
        m_config.reserve_us >= min_reserve_us)
    {
      const auto earlier = RefreshSlotDeadline(m_origin_us, rate, slot - 1);
      if (earlier >= source_us && earlier - source_us >= min_reserve_us)
      {
        --slot;
        m_smoothed = true;
      }
    }

    // During a replacement burst a single delayed field can consume
    // several display slots. Keep the continuous deadline unchanged and
    // retain enough lead for the original, even when both poses are late.
    if (restart_slots && two_poses && !approaching_hold && !repeated_field &&
        !smooth_repeated_cut && elapsed_ticks == field_ticks && m_expected_gap == field_ticks &&
        rate >= 120'000 && rate <= 180'000 && m_config.reserve_us >= 40'000 &&
        wall_gap_us <= guest_gap_us + m_config.reserve_us)
    {
      // The opt-in third slot is confined to the early restart window.
      // Leave at least two refresh periods for late images. The projection
      // stays unchanged and the final two packets taper the advance.
      const bool deep = restart_slots == 3 && rate >= 144'000;
      const auto limit = deep ? 3u : std::min(2u, restart_slots);
      const auto minimum = deep ? 2 * advance_us : 20'000;
      for (unsigned i = 0; i < limit && slot - m_previous_slot > 4; ++i)
      {
        const auto earlier = RefreshSlotDeadline(m_origin_us, rate, slot - 1);
        if (earlier < source_us || earlier - source_us < minimum)
          break;
        --slot;
      }
    }

    // Apply the early reduction after smoothing so it cannot move originals.
    if (two_poses && m_guest_speed.ShouldShedEarlierPose())
      flags = (1u << 1) | PoseFramePlan::ReducedPoseBudget;

    // Keep the known cadence through missed updates until two intervals establish a new one.
    const auto gap = discontinuity ? 0 : elapsed_ticks;
    const auto cadence_change = std::max(gap, m_previous_gap) - std::min(gap, m_previous_gap);
    if (gap && m_previous_gap && cadence_change <= cadence_tolerance_ticks)
    {
      m_expected_gap = gap;
    }
    else if (!missed_original)
    {
      const auto expected_change = std::max(gap, m_expected_gap) - std::min(gap, m_expected_gap);
      if (!gap || expected_change > cadence_tolerance_ticks)
        m_expected_gap = 0;
    }
    m_previous_gap = gap;

    m_previous_projected_us = projected_us;
    m_previous_source_us = source_us;
    m_previous_tick = tick;
    m_previous_slot = slot;
    return {slot, flags};
  }

private:
  Config m_config;
  unsigned m_steady_fields = 0;
  bool m_previous_on_time = false;
  bool m_smoothed = false;
  GuestSpeedGuard m_guest_speed;
  std::uint64_t m_origin_us = 0;
  std::uint64_t m_previous_projected_us = 0;
  std::uint64_t m_previous_source_us = 0;
  std::uint64_t m_previous_tick = 0;
  std::uint64_t m_previous_slot = 0;
  std::uint64_t m_previous_gap = 0;
  std::uint64_t m_expected_gap = 0;
  bool m_started = false;
};
}  // namespace twin_snakes
