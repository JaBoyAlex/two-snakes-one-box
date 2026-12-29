#pragma once

#include "guest_speed_guard.h"
#include "room_transition.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace twin_snakes
{
// The big-endian health field can go negative on a lethal hit one frame
// before the game clamps it to zero. Only positive values allow extra poses.
constexpr bool PositivePlayerHealth(std::uint8_t high, std::uint8_t low)
{
  return high < 0x80 && (high != 0 || low != 0);
}

// Workers derive each original from a fixed offset plus the packet number.
// Loading can publish a new original without recording a graphics packet.
constexpr bool PosePacketDiscontinuity(std::uint32_t packet, std::uint32_t previous,
                                       std::uint32_t current)
{
  return packet != 0 && (current <= previous || current - previous != 1);
}

constexpr std::uint64_t PoseGapLimitTicks(bool camera_guard, bool count_ntsc_fields,
                                          bool extend_combat_limit)
{
  constexpr std::uint64_t ticks_per_second = 486'000'000;
  constexpr std::uint64_t ticks_per_ms = ticks_per_second / 1'000;
  constexpr std::uint64_t ntsc_field_ticks = ticks_per_second * 1'001 / 60'000;
  if (camera_guard && extend_combat_limit)
    return 60 * ticks_per_ms;
  // The NTSC preview can add poses across three fields when camera checks are active.
  if (camera_guard && count_ntsc_fields)
    return 3 * ntsc_field_ticks;
  return 50 * ticks_per_ms;
}

// Check the camera history for both initial and replacement cutscene streams.
// A repeated field, missing camera history or a cut breaks the run of
// consecutive geometry samples. The startup speed check remains separate.
constexpr bool StableCutsceneField(std::uint64_t previous_tick, std::uint64_t tick,
                                    std::optional<std::uint64_t> first_cut, bool repeated)
{
  constexpr auto field = PoseGapLimitTicks(true, true, false) / 3;
  return previous_tick && tick > previous_tick && tick - previous_tick == field &&
         first_cut == 0 && !repeated;
}

// At 30 Hz the same image is scanned for a second field. Only count that
// repeat when it is exactly halfway between two originals with no camera cut.
constexpr bool DoubleFieldInterval(std::uint64_t previous_tick, std::uint64_t tick,
                                   std::optional<std::uint64_t> first_cut,
                                   std::optional<std::uint64_t> repeated)
{
  constexpr auto field = PoseGapLimitTicks(true, true, false) / 3;
  return previous_tick && tick > previous_tick && tick - previous_tick == 2 * field &&
         first_cut == 0 && repeated == previous_tick + field;
}

// A restart needs a new graphics snapshot. Avoid charging that work to an
// already slow three-field cutscene interval. Apply only to optional restarts,
// never to initial recording, active streams or the original frame itself.
constexpr bool DeferCutsceneRestart(bool eligible_cutscene, std::uint64_t previous_tick,
                                    std::uint64_t guest_tick)
{
  constexpr auto three_fields = PoseGapLimitTicks(true, true, false);
  return eligible_cutscene && previous_tick && guest_tick > previous_tick &&
         guest_tick - previous_tick >= three_fields;
}

// Poll for a replacement stream as soon as a short, eligible cutscene
// interval arrives. Measure the four-frame cooldown from actual attempts,
// so a deferred check cannot miss the return to normal cadence.
class CutsceneRestartPoll
{
public:
  constexpr bool Due(std::uint32_t sequence, bool eligible, std::uint64_t previous_tick,
                     std::uint64_t tick)
  {
    if (!previous_tick || tick < previous_tick || (m_polled && sequence < m_last))
    {
      m_polled = false;
      return false;
    }
    if (!eligible || tick == previous_tick || DeferCutsceneRestart(true, previous_tick, tick) ||
        (m_polled && sequence - m_last < 4))
      return false;
    m_last = sequence;
    m_polled = true;
    return true;
  }

private:
  std::uint32_t m_last = 0;
  bool m_polled = false;
};

// The command ring can fill while a worker loads a scene's first snapshot.
// The caller enables startup buffering only with a separate committed-page limit.
constexpr std::size_t PoseSnapshotQueueLimit(std::uint32_t sequence, bool buffer_startup)
{
  constexpr std::uint32_t startup_frames = 64;
  return buffer_startup && sequence < startup_frames ? 32 : 8;
}

// A bounded capture trial runs once. Continuous play may enter another
// supported scene after returning to gameplay, including a repeat visit.
class CutsceneCaptureWindow
{
public:
  static constexpr bool CanStartDirect(std::string_view stage, bool play_session, bool diagnostic,
                                       bool started = false, bool restored = false)
  {
    // A repeated restore must use the replacement stream, never the initial recorder.
    return (!started && diagnostic) ||
           (play_session && stage == "demo02a" && (!started || restored));
  }

  constexpr void Enter(bool supported, bool full_scene, bool direct = false)
  {
    m_active = supported && (full_scene || !m_completed);
    m_direct = m_active && full_scene && direct;
    m_missing_pose = 0;
    m_double_fields = 0;
    m_output = false;
  }

  constexpr bool Active() const { return m_active; }
  constexpr bool Direct() const { return m_active && m_direct; }

  // A movie can keep the same stage and publish a fresh display copy every
  // field without supplying any geometry for the replay workers.
  constexpr bool RetireIdleStream(bool recording, bool indexed)
  {
    if (!Direct() || !recording || indexed)
      m_missing_pose = 0;
    else if (m_missing_pose < 60)
      return ++m_missing_pose == 60;
    return false;
  }

  // Require a sustained run before sampling geometry. A lone two-field
  // interval during a 60 Hz sequence can instead be a missing original.
  constexpr bool ObserveDoubleField(bool continuous)
  {
    if (!Direct() || !continuous)
      m_double_fields = 0;
    else if (m_double_fields < 3)
      ++m_double_fields;
    return m_double_fields == 3;
  }

  constexpr bool BeginOutput()
  {
    if (!m_active || m_output)
      return false;
    m_output = true;
    return true;
  }

  constexpr void Close()
  {
    m_completed = m_completed || m_active;
    m_active = false;
  }

private:
  bool m_active = false;
  bool m_output = false;
  bool m_completed = false;
  bool m_direct = false;
  unsigned m_missing_pose = 0;
  unsigned m_double_fields = 0;
};

// Tracks the published originals that a new pose stream may use after a transition.
// The recorder owns the streams and applies these decisions on its video thread.
class PoseCaptureTransition
{
public:
  enum class Phase
  {
    Waiting,
    InitialGameplay,
    Cutscene,
    GameplayAfterTransition,
  };

  struct Readiness
  {
    bool actor;
    bool geometry;
    bool cutscene;
    bool retire_idle = false;
  };

  using Event = RoomTransition::Event;

  bool AwaitingRestoredStage() const { return m_restoring; }

  Event ObserveStage(std::string_view stage, std::uint32_t original,
                     bool supported_cutscene = true)
  {
    const auto event = m_room.Observe(stage);
    if (event == Event::None)
      return event;

    m_entry_original = original;
    m_pressure_hold = 0;
    m_slow_start = false;
    m_require_recovery = false;
    m_hold_start_us = m_stable_start_us = 0;
    m_stable_fields = 0;
    m_capture_restart.reset();
    m_active_actor = 0;
    m_cutscene_poll = {};
    m_gameplay_poll.reset();
    ResetReadiness();
    if (event == Event::EnteredCutscene)
      m_phase = Phase::Cutscene;
    else if (event == Event::EnteredGameplay && !m_restoring)
      m_phase = Phase::InitialGameplay;
    else
      m_phase = Phase::GameplayAfterTransition;
    // A queued original can carry the old, unsupported cutscene name after
    // loading begins. Keep the restore pending until a supported scene or
    // gameplay arrives.
    if (event != Event::EnteredCutscene || supported_cutscene)
      m_restoring = false;
    return event;
  }

  void Restore()
  {
    m_room.Reset();
    m_phase = Phase::Waiting;
    m_restoring = true;
    m_pressure_hold = 0;
    m_slow_start = false;
    m_require_recovery = false;
    m_hold_start_us = m_stable_start_us = 0;
    m_stable_fields = 0;
    m_capture_restart.reset();
    m_active_actor = 0;
    m_cutscene_poll = {};
    m_gameplay_poll.reset();
    ResetReadiness();
  }

  Phase CurrentPhase() const { return m_phase; }

  // The USA story swap writes a short, terminated stage name. It has no
  // playable poses. Keep the previous room for normal arrival detection.
  bool LeavingForDiscSwap(std::string_view stage) const
  {
    return (m_phase == Phase::InitialGameplay || m_phase == Phase::GameplayAfterTransition) &&
           stage.substr(0, 6) == std::string_view("disk2\0", 6);
  }

  void CutsceneCaptureStarted(std::uint64_t guest_tick)
  {
    if (m_phase == Phase::Cutscene)
      m_capture_restart = guest_tick;
  }

  void HoldCutsceneAfterPressure(std::uint64_t guest_tick, std::uint64_t startup_us = 0)
  {
    if (m_phase == Phase::Cutscene)
    {
      const bool first = !m_pressure_hold;
      HoldAfterPressure(guest_tick, cutscene_hold);
      m_capture_restart.reset();
      // Only the first cold stream may retry on measured recovery. Repeated
      // pressure still doubles the full delay even after an early retry.
      m_stable_start_us = first ? startup_us : 0;
      m_stable_fields = 0;
      m_last_sample_us = startup_us;
      m_last_sample_tick = guest_tick;
    }
  }

  // Record actual rearming, not eligibility. A missing stream or a late
  // snapshot must not count as time spent successfully recording.
  void GameplayCaptureStarted(std::uint64_t guest_tick)
  {
    if (m_phase == Phase::GameplayAfterTransition)
    {
      m_capture_restart = guest_tick;
      m_require_recovery = false;
      m_stable_start_us = 0;
      m_stable_fields = 0;
    }
  }

  // Direct checkpoint loads can enter gameplay without a cutscene. A
  // measured stream qualifies for pressure probing in its own room only.
  // Keep the retry gate active after retirement consumes the start time.
  bool HasGameplayCaptureHistory(std::string_view stage, std::uint32_t original) const
  {
    return AfterTransition(stage, original) && (m_capture_restart || m_pressure_hold);
  }

  // The combat gate already suppresses extras at nonpositive health. Once the same
  // actor stays down for half a guest second, its unused stream can drain.
  // Missing actor or camera data alone never authorizes retirement.
  bool RetireInactiveGameplay(std::uint32_t actor, bool alive, std::uint64_t tick)
  {
    if (m_phase != Phase::GameplayAfterTransition || !actor)
    {
      m_active_actor = 0;
      return false;
    }
    if (alive)
    {
      m_active_actor = actor;
      m_inactive_since = 0;
      m_actor_tick = tick;
      return false;
    }
    if (actor != m_active_actor || tick <= m_actor_tick ||
        tick - m_actor_tick > PoseGapLimitTicks(true, true, false))
    {
      m_active_actor = 0;
      return false;
    }
    m_actor_tick = tick;
    if (!m_inactive_since)
      m_inactive_since = tick;
    if (tick - m_inactive_since < ticks_per_second / 2)
      return false;
    m_active_actor = 0;
    return true;
  }

  void HoldGameplayAfterPressure(std::uint64_t guest_tick, std::uint64_t source_us = 0,
                                 bool slow_start = false)
  {
    if (m_phase == Phase::GameplayAfterTransition)
    {
      HoldAfterPressure(guest_tick, 2 * cutscene_hold);
      // A repeat failure within one guest second keeps the full backoff.
      // Longer runs can retry after twice the initial steady-clock window.
      const bool sustained = m_capture_restart && guest_tick >= *m_capture_restart &&
                             guest_tick - *m_capture_restart >= ticks_per_second;
      // Only a measured run beyond the repeat-failure window may take the
      // shorter path. Missing start times and repeat failures keep their delay.
      const bool long_run = sustained && guest_tick - *m_capture_restart > 2 * ticks_per_second;
      m_stable_start_us = long_run && m_pressure_hold == 2 * cutscene_hold ? source_us : 0;
      m_stable_fields = 0;
      const bool early = source_us && m_capture_restart && guest_tick >= *m_capture_restart &&
                         !sustained;
      const bool repeated_failure = early && m_pressure_hold == 4 * cutscene_hold;
      // A slow snapshot startup can make the first quiet period misleading.
      // Wait out the full delay and require a fresh window of steady game speed.
      m_require_recovery = repeated_failure || (early && slow_start);
      // Only back off further after two independently measured slow starts.
      // A normal pressure stop or a stage change ends the streak.
      if (repeated_failure && slow_start && m_slow_start)
        m_pressure_hold *= 2;
      m_slow_start = slow_start && early;
      m_capture_restart.reset();
      m_hold_start_us = m_last_sample_us =
          m_pressure_hold == 2 * cutscene_hold || sustained || m_require_recovery ? source_us : 0;
      m_measurement_tick = m_last_sample_tick = guest_tick;
    }
  }

  bool CanResumeCutsceneAt(std::uint64_t guest_tick) const
  {
    return m_phase == Phase::Cutscene && RestartDelayElapsed(guest_tick);
  }

  // Check backoff before consuming a poll. Geometry and stream readiness
  // alone cannot establish that a new snapshot fits the current budget.
  bool PollCutsceneRestart(std::uint32_t original, bool ready, std::uint64_t previous_tick,
                           std::uint64_t tick, std::uint64_t source_us = 0)
  {
    bool recovered = CanResumeCutsceneAt(tick);
    if (!recovered && m_phase == Phase::Cutscene && m_stable_start_us && !m_capture_restart)
    {
      // Catch-up after a cold start is not recovery. Require a consecutive
      // 16-field window within 2 ms of NTSC and at least 400 ms of backoff.
      if (tick != m_pressure_tick || source_us != m_last_sample_us)
      {
        if (source_us <= m_last_sample_us || source_us - m_last_sample_us > 50'000 ||
            tick <= m_last_sample_tick || tick - m_last_sample_tick != field_ticks)
          m_stable_start_us = 0;
        else
          ObserveStableField(tick, source_us, 2'000);
        m_last_sample_us = source_us;
        m_last_sample_tick = tick;
      }
      recovered = m_stable_start_us && m_stable_fields >= 16 &&
                  tick - m_pressure_tick >= cutscene_hold / 2;
    }
    return m_cutscene_poll.Due(original, ready && recovered, previous_tick, tick);
  }

  // Probe each eligible original during the first four fields. The supervisor
  // can publish readiness just after our first attempt. Keep every regular
  // fourth-frame probe even when the early checks miss.
  bool PollGameplayRestart(std::uint32_t original)
  {
    if (m_phase != Phase::GameplayAfterTransition || original <= m_entry_original)
      return false;
    if (!m_gameplay_poll)
      m_gameplay_poll = original;
    return original >= *m_gameplay_poll &&
           (original - *m_gameplay_poll < 4 || original % 4 == 0);
  }

  bool CanResumeGameplayAt(std::uint64_t guest_tick) const
  {
    return m_phase == Phase::GameplayAfterTransition && RestartDelayElapsed(guest_tick);
  }

  // A retry requires a continuous run of originals after capture stops.
  // The output speed guard and stream readiness checks still apply independently.
  bool ObserveGameplayRecovery(std::uint64_t guest_tick, std::uint64_t source_us)
  {
    const bool elapsed_delay = CanResumeGameplayAt(guest_tick);
    if (elapsed_delay && !m_require_recovery)
      return true;
    if (m_phase != Phase::GameplayAfterTransition || (!m_hold_start_us && !m_require_recovery))
      return false;

    // The recorder evaluates restart eligibility on the retirement frame too.
    if (source_us == m_hold_start_us && guest_tick == m_pressure_tick &&
        m_last_sample_us == m_hold_start_us)
      return false;
    constexpr auto max_gap = PoseGapLimitTicks(true, true, false);
    if (!m_hold_start_us || source_us <= m_last_sample_us ||
        source_us - m_last_sample_us > max_gap / 486 ||
        guest_tick <= m_last_sample_tick || guest_tick - m_last_sample_tick > max_gap)
    {
      // A loading gap, stale sample or clock jump cannot prove recovery.
      m_hold_start_us = m_last_sample_us = m_require_recovery ? source_us : 0;
      m_measurement_tick = m_last_sample_tick = guest_tick;
      return false;
    }
    if (m_stable_start_us)
      ObserveStableField(guest_tick, source_us, 1'000);
    m_last_sample_us = source_us;
    m_last_sample_tick = guest_tick;
    const auto ticks = guest_tick - m_measurement_tick;
    const auto elapsed = source_us - m_hold_start_us;
    const auto guest_us = ticks / 486;
    // The game can catch up immediately after recording stops. Require a fresh
    // steady window if the clocks drift apart by more than one NTSC field.
    constexpr auto field_us = max_gap / (3 * 486);
    if (std::max(guest_us, elapsed) - std::min(guest_us, elapsed) > field_us)
    {
      m_measurement_tick = guest_tick;
      m_hold_start_us = source_us;
      return false;
    }
    // Two steady 16-field speed windows can qualify a long-running stream.
    // Retain the wider clock comparison even when the recent fields agree.
    if (m_require_recovery && !elapsed_delay)
      return false;
    const auto steady_ticks = m_require_recovery ? cutscene_hold : m_pressure_hold / 2;
    if (m_stable_fields < 32 && (ticks < steady_ticks || elapsed < steady_ticks / 486))
      return false;
    return guest_us * 100 >= elapsed * GuestSpeedGuard::recovery_percent &&
           elapsed * 100 >= guest_us * GuestSpeedGuard::recovery_percent;
  }

  bool IsGameplay(std::string_view stage) const
  {
    return (m_phase == Phase::InitialGameplay || m_phase == Phase::GameplayAfterTransition) &&
           m_room.IsCurrent(stage);
  }

  bool AfterTransition(std::string_view stage, std::uint32_t original) const
  {
    return m_phase == Phase::GameplayAfterTransition && m_room.IsCurrent(stage) &&
           original > m_entry_original;
  }

  // A replacement snapshot needs the same clean camera history as the
  // first one. Pass false through ObserveReadiness to discard stale geometry.
  bool CanSampleCutscene(bool eligible, bool stable_field, bool first_capture,
                         bool replacement_available) const
  {
    return m_phase == Phase::Cutscene && eligible && stable_field &&
           (first_capture || replacement_available);
  }

  Readiness ObserveReadiness(std::string_view stage, std::uint32_t original, std::uint32_t actor,
                             bool require_geometry, bool indexed_geometry,
                             bool accept_first_actor_after_absence = false,
                             bool eligible_cutscene = false, bool recording_gameplay = false)
  {
    const bool gameplay = AfterTransition(stage, original);
    const bool cutscene = eligible_cutscene && m_phase == Phase::Cutscene &&
                          m_room.IsCurrent(stage) && original > m_entry_original;
    if (!gameplay && !cutscene)
    {
      ResetReadiness();
      return {false, !require_geometry, false};
    }

    if (original - 1 != m_previous_original)
      ResetReadiness();
    const bool actor_ready = gameplay && actor &&
                             (actor == m_previous_actor ||
                              (accept_first_actor_after_absence && m_observed_absent_actor));
    const bool geometry_stable = indexed_geometry && m_previous_geometry;
    // Stop recording a sustained non-world screen. A single indexed frame
    // cancels retirement even before geometry is stable enough to display.
    if (recording_gameplay && require_geometry && gameplay && actor &&
        actor == m_previous_actor && !indexed_geometry)
      ++m_missing_world;
    else
      m_missing_world = 0;
    m_previous_original = original;
    m_previous_actor = gameplay ? actor : 0;
    m_previous_geometry = indexed_geometry;
    m_observed_absent_actor = gameplay && !actor;
    return {actor_ready, !require_geometry || geometry_stable, cutscene && geometry_stable,
            m_missing_world == 60};
  }

private:
  static constexpr std::uint64_t ticks_per_second = 486'000'000;
  static constexpr std::uint64_t cutscene_hold = 4 * ticks_per_second / 5;

  static constexpr auto field_ticks = PoseGapLimitTicks(true, true, false) / 3;

  void ObserveStableField(std::uint64_t guest_tick, std::uint64_t source_us,
                          std::uint64_t tolerance_us)
  {
    // Use a fixed anchor so a sequence of small errors cannot hide drift.
    const auto expected_us = (m_stable_fields + 1) * field_ticks / 486;
    const auto actual_us = source_us - m_stable_start_us;
    if (guest_tick - m_last_sample_tick != field_ticks ||
        std::max(expected_us, actual_us) - std::min(expected_us, actual_us) > tolerance_us)
    {
      m_stable_start_us = source_us;
      m_stable_fields = 0;
    }
    else
    {
      ++m_stable_fields;
    }
  }

  void HoldAfterPressure(std::uint64_t guest_tick, std::uint64_t initial_hold)
  {
    // Waiting for a stream or a ready scene is not successful capture time.
    // Keep the deadline estimate for callers without a restart timestamp.
    const bool measured = m_capture_restart && *m_capture_restart >= m_pressure_tick &&
                          *m_capture_restart <= guest_tick;
    const bool repeated =
        m_pressure_hold && guest_tick >= m_pressure_tick &&
        (measured ? guest_tick - *m_capture_restart <= 2 * ticks_per_second :
                    guest_tick - m_pressure_tick <= m_pressure_hold + 2 * ticks_per_second);
    // Reopening a stream requires a fresh snapshot. Space retries when pressure
    // returns soon after capture resumes.
    m_pressure_hold = repeated ? std::min(2 * m_pressure_hold, 4 * cutscene_hold) : initial_hold;
    m_pressure_tick = guest_tick;
  }

  bool RestartDelayElapsed(std::uint64_t guest_tick) const
  {
    return !m_pressure_hold || (guest_tick >= m_pressure_tick &&
                               guest_tick - m_pressure_tick >= m_pressure_hold);
  }

  void ResetReadiness()
  {
    m_previous_actor = 0;
    m_previous_original = 0;
    m_missing_world = 0;
    m_previous_geometry = false;
    m_observed_absent_actor = false;
  }

  CutsceneRestartPoll m_cutscene_poll;
  std::optional<std::uint32_t> m_gameplay_poll;
  RoomTransition m_room;
  Phase m_phase = Phase::Waiting;
  std::uint32_t m_entry_original = 0;
  std::uint32_t m_previous_original = 0;
  std::uint32_t m_previous_actor = 0;
  std::uint32_t m_missing_world = 0;
  std::uint32_t m_active_actor = 0;
  std::uint64_t m_actor_tick = 0;
  std::uint64_t m_inactive_since = 0;
  std::optional<std::uint64_t> m_capture_restart;
  bool m_require_recovery = false;
  bool m_slow_start = false;
  std::uint64_t m_stable_start_us = 0;
  unsigned m_stable_fields = 0;
  std::uint64_t m_measurement_tick = 0;
  std::uint64_t m_hold_start_us = 0;
  std::uint64_t m_last_sample_us = 0;
  std::uint64_t m_last_sample_tick = 0;
  std::uint64_t m_pressure_tick = 0;
  std::uint64_t m_pressure_hold = 0;
  bool m_previous_geometry = false;
  bool m_observed_absent_actor = false;
  bool m_restoring = false;
};
}  // namespace twin_snakes
