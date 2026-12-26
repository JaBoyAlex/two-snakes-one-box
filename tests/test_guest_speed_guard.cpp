#include "../src/guest_speed_guard.h"

using twin_snakes::GuestSpeedGuard;

constexpr bool SevereFieldRun()
{
  constexpr std::uint64_t field = 8'108'100;
  GuestSpeedGuard guard;
  std::uint64_t wall = 0;
  // The following eight late fields straddle the 16-field speed window.
  for (unsigned i = 0; i <= 12; ++i)
    if (guard.Observe(wall = i * 16'683, i * field, false))
      return false;
  for (unsigned i = 13; i <= 19; ++i)
    if (guard.Observe(wall += 32'000, i * field, false))
      return false;
  auto restore = guard, repeated = guard, gap = guard, catchup = guard;
  if (restore.Observe(wall + 32'000, 20 * field, true) ||
      repeated.Observe(wall + 32'000, 19 * field, false) ||
      gap.Observe(wall + 100'001, 20 * field, false) ||
      catchup.Observe(wall + 16'683, 20 * field, false))
    return false;
  if (restore.EnteredSevereHold() || repeated.EnteredSevereHold() || gap.EnteredSevereHold() ||
      catchup.EnteredSevereHold())
    return false;
  if (!guard.Observe(wall += 32'000, 20 * field, false) || !guard.EnteredSevereHold())
    return false;
  for (unsigned i = 1; i <= 48; ++i)
    if (guard.Observe(wall += 16'683, (20 + i) * field, false) != (i < 48))
      return false;
  return true;
}
static_assert(SevereFieldRun());

constexpr bool FieldRunThreshold(unsigned interval)
{
  GuestSpeedGuard guard;
  guard.Observe(0, 0, false);
  for (unsigned i = 1; i <= 7; ++i)
    guard.Observe(i * interval, i * 8'108'100ull, false);
  return guard.Observe(7 * interval + 90'000, 8 * 8'108'100ull, false);
}
static_assert(!FieldRunThreshold(30'333));
static_assert(FieldRunThreshold(30'334));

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

constexpr bool RecoversAtTheSameGameTimeAcrossCadences(std::uint64_t frame_us)
{
  GuestSpeedGuard guard{true};
  if (!guard.Observe(0, 0, false))
    return false;
  for (std::uint64_t time = frame_us; time < 800'000; time += frame_us)
  {
    if (!guard.Observe(time, time * 486, false))
      return false;
  }
  const auto first_at_recovery = (800'000 + frame_us - 1) / frame_us * frame_us;
  return !guard.Observe(first_at_recovery, first_at_recovery * 486, false);
}

constexpr bool StationaryWallClockGapDoesNotCountAsSlowdown()
{
  GuestSpeedGuard guard;
  guard.Observe(0, 0, false);
  for (std::uint64_t frame = 1; frame <= 16; ++frame)
    guard.Observe(frame * 20'000, frame * 16'667 * 486, false);
  if (guard.Observe(3'000'000, 16 * 16'667 * 486, false))
    return false;
  for (std::uint64_t frame = 1; frame <= 16; ++frame)
  {
    if (guard.Observe(3'000'000 + frame * 20'000, (16 + frame) * 16'667 * 486, false))
      return false;
  }
  return true;
}

constexpr bool SlowGuestEntersHoldEvenAtLowImageCadence()
{
  GuestSpeedGuard guard;
  guard.Observe(0, 0, false);
  for (std::uint64_t frame = 1; frame <= 22; ++frame)
  {
    if (guard.Observe(frame * 140'000, frame * 12'500 * 486, false) != (frame >= 8))
      return false;
  }
  return true;
}

constexpr bool StationaryGuestEntersHoldAfterTwoWindows()
{
  GuestSpeedGuard guard;
  guard.Observe(0, 486, false);
  constexpr std::uint64_t interval_us = 134'000;
  for (unsigned sample = 1; sample <= 8; ++sample)
  {
    if (guard.Observe(sample * interval_us, 486, false) != (sample == 8))
      return false;
  }

  for (unsigned sample = 1; sample <= 48; ++sample)
  {
    const auto elapsed = sample * 16'667ull;
    if (guard.Observe(8 * interval_us + elapsed, (elapsed + 1) * 486, false) != (sample < 48))
      return false;
  }
  return true;
}

static_assert(RecoversAtTheSameGameTimeAcrossCadences(16'667));
static_assert(RecoversAtTheSameGameTimeAcrossCadences(33'334));
static_assert(RecoversAtTheSameGameTimeAcrossCadences(66'667));
static_assert(StationaryWallClockGapDoesNotCountAsSlowdown());
static_assert(SlowGuestEntersHoldEvenAtLowImageCadence());
static_assert(StationaryGuestEntersHoldAfterTwoWindows());

constexpr bool LateIntervalsStillCountTowardSustainedHold(std::uint64_t normal_wall_us,
                                                         bool expect_early_reduction)
{
  GuestSpeedGuard guard;
  guard.Observe(0, 0, false);
  std::uint64_t source_us = 0;
  for (std::uint64_t frame = 1; frame <= 32; ++frame)
  {
    const std::uint64_t stall = frame == 10 || frame == 27 ? 100'000 : 0;
    source_us += normal_wall_us + stall;
    const auto stall_excess = stall ? stall + normal_wall_us - 16'667 : 0;
    const bool held = guard.Observe(source_us, frame * 16'667 * 486, false, stall_excess);
    if (held != (frame == 32) ||
        guard.IsApproachingHold() != (expect_early_reduction && frame >= 16 && frame < 32))
    {
      return false;
    }
  }
  return true;
}

static_assert(LateIntervalsStillCountTowardSustainedHold(16'667, false));
static_assert(LateIntervalsStillCountTowardSustainedHold(20'000, true));

constexpr bool CatchUpBudget(std::uint64_t deficit, std::uint64_t recovered, bool shed)
{
  GuestSpeedGuard guard;
  constexpr std::uint64_t field = 16'667;
  constexpr std::uint64_t ticks = field * 486;
  for (unsigned i = 0; i <= 16; ++i)
    guard.Observe(i * field + i * deficit / 16, i * ticks, false);
  if (!guard.IsApproachingHold() || !guard.ShouldShedEarlierPose())
    return false;

  // Recovery must last six samples even if the first five repay the delay.
  for (unsigned i = 1; i <= 6; ++i)
  {
    const auto paid = i < 5 ? i * recovered / 5 : recovered;
    const auto wall = (16 + i) * field + deficit - paid;
    if (guard.Observe(wall, (16 + i) * ticks, false) ||
        guard.ShouldShedEarlierPose() != (i < 6 || shed) || !guard.IsApproachingHold())
      return false;
  }

  auto restored = guard;
  if (restored.Observe(500'000, 23 * ticks, true) || restored.ShouldShedEarlierPose())
    return false;
  // A renewed slowdown immediately cuts optional work and still reaches the
  // original full-hold deadline at the second window boundary.
  for (unsigned i = 1; i <= 10; ++i)
  {
    const auto wall = 22 * field + deficit - recovered + i * (field + 5'000);
    if (guard.Observe(wall, (22 + i) * ticks, false) != (i == 10) ||
        (i < 10 && !guard.ShouldShedEarlierPose()))
      return false;
  }
  return true;
}

static_assert(CatchUpBudget(30'000, 14'999, true));
static_assert(CatchUpBudget(30'000, 15'000, false));
static_assert(CatchUpBudget(40'000, 23'316, true));
static_assert(CatchUpBudget(40'000, 23'317, false));

constexpr bool EarlyReductionIgnoresSingleStall()
{
  GuestSpeedGuard guard;
  for (unsigned i = 0; i <= 15; ++i)
  {
    guard.Observe(i * 16'667 + (i >= 4 ? 110'000 : 0), i * 16'667ull * 486, false);
    if (guard.HasSevereFirstWindow())
      return false;
  }
  return true;
}
static_assert(EarlyReductionIgnoresSingleStall());

constexpr bool EarlyReductionClearsOnCatchupOrRestore()
{
  GuestSpeedGuard guard;
  for (unsigned i = 0; i <= 8; ++i)
    guard.Observe(i * 25'000, i * 8'108'100ull, false);
  if (!guard.HasSevereFirstWindow() || guard.IsApproachingHold())
    return false;
  auto restored = guard;
  restored.Observe(201'000, 0, true);
  guard.Observe(201'000, 9 * 8'108'100ull, false);
  return !guard.HasSevereFirstWindow() && !restored.HasSevereFirstWindow();
}
static_assert(EarlyReductionClearsOnCatchupOrRestore());

constexpr bool SevereSecondWindow(std::uint64_t field_us, unsigned fields)
{
  GuestSpeedGuard guard;
  guard.Observe(0, 0, false);
  for (unsigned i = 1; i <= fields; ++i)
    if (guard.Observe(i * field_us * 6 / 5, i * field_us * 486, false))
      return false;
  if (!guard.IsApproachingHold())
    return false;

  auto hitch = guard;
  auto moderate = guard;
  const auto start = fields * field_us * 6 / 5;
  for (unsigned i = 1; i <= fields / 2; ++i)
  {
    const auto tick = (fields + i) * field_us * 486;
    if (guard.Observe(start + i * field_us * 8 / 5, tick, false) != (i == fields / 2) ||
        hitch.Observe(start + i * field_us + 120'000, tick, false, i == 1 ? 120'000 : 0) ||
        moderate.Observe(start + i * field_us * 5 / 4, tick, false))
      return false;
  }
  return !guard.IsApproachingHold() && hitch.IsApproachingHold() && moderate.IsApproachingHold();
}

static_assert(SevereSecondWindow(16'667, 16));
static_assert(SevereSecondWindow(33'334, 8));

constexpr bool SevereWindowBoundary()
{
  GuestSpeedGuard guard;
  guard.Observe(0, 0, false);
  for (unsigned i = 1; i <= 16; ++i)
    if (guard.Observe(20'000ull * i, 16'667ull * i * 486, false))
      return false;

  // Eight 18 ms fields advance 144 ms. Ignore the first 20 ms excess
  // so that 212 ms of host time is exactly 75% and does not enter hold.
  constexpr auto start = 16 * 16'667ull;
  for (unsigned i = 1; i < 8; ++i)
  {
    const auto elapsed = i == 1 ? 38'000 : 38'000 + (i - 1) * 25'000;
    if (guard.Observe(320'000 + elapsed, (start + i * 18'000) * 486, false))
      return false;
  }
  auto slower = guard;
  auto restored = guard;
  constexpr auto end = (start + 144'000) * 486;
  return !guard.Observe(532'000, end, false) && slower.Observe(532'001, end, false) &&
         !restored.Observe(532'001, end, true) && !restored.IsApproachingHold();
}

static_assert(SevereWindowBoundary());

using twin_snakes::RecordingPressureProbe;
using ProbeDecision = RecordingPressureProbe::Decision;

constexpr bool RecordingSurvivesARecoveredHoldAtEitherCadence(std::uint64_t frame_us)
{
  RecordingPressureProbe probe;
  if (probe.Observe(true, 0, 0) != ProbeDecision::Measuring)
    return false;
  for (std::uint64_t time = frame_us; time < 266'666; time += frame_us)
  {
    if (probe.Observe(true, time, time * 486) != ProbeDecision::Measuring)
      return false;
  }
  const auto window_end = (266'666 + frame_us - 1) / frame_us * frame_us;
  return probe.Observe(true, window_end, window_end * 486) == ProbeDecision::KeepRecording &&
         probe.Observe(true, window_end + frame_us, (window_end + frame_us) * 486) ==
             ProbeDecision::Measuring &&
         probe.Observe(false, window_end + 2 * frame_us, (window_end + 2 * frame_us) * 486) ==
             ProbeDecision::Inactive;
}

constexpr bool RecordingRetiresOnAnotherSlowWindow()
{
  RecordingPressureProbe probe;
  return probe.Observe(true, 0, 0) == ProbeDecision::Measuring &&
         probe.Observe(true, 266'667, 266'667 * 486ull) == ProbeDecision::KeepRecording &&
         probe.Observe(true, 566'667, 533'334 * 486ull) == ProbeDecision::Retire;
}

constexpr bool RecordingRetirementHasAHostDeadline()
{
  RecordingPressureProbe probe;
  return probe.Observe(true, 0, 0) == ProbeDecision::Measuring &&
         probe.Observe(true, 399'999, 0) == ProbeDecision::Measuring &&
         probe.Observe(true, 400'000, 0) == ProbeDecision::Retire;
}

constexpr ProbeDecision RecordingDecisionAtSpeed(std::uint64_t guest_us)
{
  RecordingPressureProbe probe;
  probe.Observe(true, 0, 0);
  return probe.Observe(true, 300'000, guest_us * 486);
}

constexpr bool RecordingRetirementHandlesAClockDiscontinuity()
{
  RecordingPressureProbe probe;
  return probe.Observe(true, 10, 20) == ProbeDecision::Measuring &&
         probe.Observe(true, 11, 19) == ProbeDecision::Retire &&
         probe.Observe(false, 1, 1) == ProbeDecision::Inactive &&
         probe.Observe(true, 2, 2) == ProbeDecision::Measuring &&
         probe.Observe(true, 2, 3) == ProbeDecision::Retire;
}

static_assert(RecordingSurvivesARecoveredHoldAtEitherCadence(16'667));
static_assert(RecordingSurvivesARecoveredHoldAtEitherCadence(33'334));
static_assert(RecordingRetiresOnAnotherSlowWindow());
static_assert(RecordingRetirementHasAHostDeadline());
static_assert(RecordingDecisionAtSpeed(294'000) == ProbeDecision::KeepRecording);
static_assert(RecordingDecisionAtSpeed(293'999) == ProbeDecision::Measuring);
static_assert(RecordingDecisionAtSpeed(279'000) == ProbeDecision::Measuring);
static_assert(RecordingDecisionAtSpeed(278'999) == ProbeDecision::Retire);

constexpr bool SevereRecordingPressure(std::uint64_t field_us, unsigned intervals)
{
  RecordingPressureProbe probe;
  for (unsigned i = 0; i <= intervals; ++i)
  {
    const auto guest_us = i * field_us;
    const auto decision = probe.Observe(true, guest_us * 8 / 5, guest_us * 486);
    if (decision != (i == intervals ? ProbeDecision::Retire : ProbeDecision::Measuring))
      return false;
  }
  return true;
}

static_assert(SevereRecordingPressure(16'683, 8));
static_assert(SevereRecordingPressure(33'367, 4));

constexpr ProbeDecision SustainedDrop(std::uint64_t extra_us)
{
  RecordingPressureProbe probe;
  probe.Observe(true, 0, 0);
  // Six 17 ms fields. Discount the first field's 20 ms delay, leaving
  // exactly 102 ms of game time over 170 ms of host time at the boundary.
  for (unsigned i = 1; i < 6; ++i)
  {
    if (probe.Observe(true, 37'000 + (i - 1) * 30'600, i * 17'000 * 486ull) !=
        ProbeDecision::Measuring)
      return ProbeDecision::Inactive;
  }
  return probe.Observe(true, 190'000 + extra_us, 102'000 * 486ull);
}

static_assert(SustainedDrop(0) == ProbeDecision::Measuring);
static_assert(SustainedDrop(1) == ProbeDecision::Retire);

constexpr bool DropRequiresEnoughHistory()
{
  RecordingPressureProbe short_span, few_samples, hitch;
  for (unsigned i = 0; i <= 6; ++i)
  {
    if (short_span.Observe(true, i * 40'000, i * 16'666 * 486ull) != ProbeDecision::Measuring ||
        hitch.Observe(true, i * 17'000 + (i ? 200'000 : 0), i * 17'000 * 486ull) !=
            ProbeDecision::Measuring)
      return false;
    if (i < 6 && few_samples.Observe(true, i * 50'000, i * 21'000 * 486ull) !=
                     ProbeDecision::Measuring)
      return false;
  }
  return short_span.Observe(false, 241'000, 100'000 * 486ull) == ProbeDecision::Inactive &&
         short_span.Observe(true, 242'000, 101'000 * 486ull) == ProbeDecision::Measuring;
}
static_assert(DropRequiresEnoughHistory());

constexpr ProbeDecision EarlyPressureBoundary(std::uint64_t extra_us)
{
  RecordingPressureProbe probe;
  probe.Observe(true, 0, 0);
  // After discounting the first 30 ms excess, 160 ms of guest time
  // over 200 ms of host time is exactly at the 80% boundary.
  for (unsigned i = 1; i < 4; ++i)
    probe.Observe(true, 20'000 + i * 50'000, i * 40'000 * 486ull);
  return probe.Observe(true, 230'000 + extra_us, 160'000 * 486ull);
}

static_assert(EarlyPressureBoundary(0) == ProbeDecision::Measuring);
static_assert(EarlyPressureBoundary(1) == ProbeDecision::Retire);

constexpr bool IsolatedStallDoesNotEndRecordingEarly()
{
  RecordingPressureProbe probe;
  for (unsigned i = 0; i <= 12; ++i)
  {
    const auto us = i * 16'683ull;
    if (probe.Observe(true, us + (i >= 4 ? 70'000 : 0), us * 486) != ProbeDecision::Measuring)
      return false;
  }
  return probe.Observe(false, 0, 0) == ProbeDecision::Inactive &&
         probe.Observe(true, 0, 0) == ProbeDecision::Measuring &&
         probe.Observe(true, 240'000, 150'000 * 486ull) == ProbeDecision::Measuring;
}

static_assert(IsolatedStallDoesNotEndRecordingEarly());

constexpr bool BorderlineRecordingWindow()
{
  RecordingPressureProbe probe;
  probe.Observe(true, 0, 0);
  if (probe.Observe(true, 300'000, 285'000 * 486ull) != ProbeDecision::Measuring ||
      probe.Observe(true, 350'000, 343'000 * 486ull) != ProbeDecision::KeepRecording)
    return false;

  // A successful recovery starts a fresh window. Marginal speed cannot keep
  // extending it, even if the guest continues making progress.
  return probe.Observe(true, 650'000, (343'000 + 285'000) * 486ull) == ProbeDecision::Measuring &&
         probe.Observe(true, 749'999, (343'000 + 380'000) * 486ull) == ProbeDecision::Measuring &&
         probe.Observe(true, 750'000, (343'000 + 380'001) * 486ull) == ProbeDecision::Retire;
}

static_assert(BorderlineRecordingWindow());

constexpr bool RecordingCatchesUpWithoutResumingDraws()
{
  // Model the pursuit replay at 59.94 Hz. After sixteen slow fields the
  // recorder has seven faster fields to recover before the wall deadline.
  RecordingPressureProbe probe;
  twin_snakes::GuestSpeedGuard guard(true);
  for (std::uint64_t field = 0; field <= 23; ++field)
  {
    const auto tick = field * 8'108'100;
    const auto host = field <= 16 ? field * 17'544 : 16 * 17'544 + (field - 16) * 15'700;
    if (!guard.Observe(host, tick, false))
      return false;
    const auto expected = field == 23 ? ProbeDecision::KeepRecording : ProbeDecision::Measuring;
    if (probe.Observe(true, host, tick) != expected)
      return false;
  }
  return true;
}

static_assert(RecordingCatchesUpWithoutResumingDraws());
static_assert(RecordingRetirementHandlesAClockDiscontinuity());

constexpr bool RecordingRejectsForwardClockJumps()
{
  RecordingPressureProbe probe;
  return probe.Observe(true, 0, 0) == ProbeDecision::Measuring &&
         probe.Observe(true, 2'000'000, 2'000'000ull * 486) == ProbeDecision::KeepRecording &&
         probe.Observe(true, 2'016'667, 4'000'000ull * 486 + 1) == ProbeDecision::Retire &&
         probe.Observe(true, 3'000'000, 0) == ProbeDecision::Measuring &&
         probe.Observe(true, 5'000'001, 2'000'000ull * 486) == ProbeDecision::Retire;
}

static_assert(RecordingRejectsForwardClockJumps());

constexpr bool MeasuredCatchUp()
{
  GuestSpeedGuard guard;
  std::uint64_t host = 0;
  std::uint64_t guest = 0;
  guard.Observe(host, guest, false);
  // Lose 48 ms over two slow windows.
  for (unsigned i = 1; i <= 32; ++i)
    if (guard.Observe(host += 18'167, guest += 16'667 * 486, false) != (i == 32))
      return false;

  auto normal = guard;
  auto overshoot = guard;
  auto jitter = guard;
  auto paused = guard;
  if (!paused.Observe(host + 1, guest, false))
    return false;
  for (unsigned i = 1; i <= 32; ++i)
  {
    const auto tick = guest + i * 16'667ull * 486;
    const auto now = host + i * 16'667;
    const auto gained = (i < 24 ? i : 24) * 2'000;
    if (guard.Observe(now - gained, tick, false) != (i < 32) ||
        !normal.Observe(now, tick, false) ||
        !overshoot.Observe(now - gained - 2'000, tick, false) ||
        !jitter.Observe(now - gained + (i == 29 ? 1'001 : 0), tick, false) ||
        !paused.Observe(now - gained, tick, false))
      return false;
  }
  // The outlier on frame 29 requires four new settled observations.
  return !guard.IsApproachingHold() &&
         !jitter.Observe(host + 33 * 16'667 - 48'000, guest + 33 * 16'667 * 486, false);
}

static_assert(MeasuredCatchUp());

constexpr bool StartupPressure()
{
  using twin_snakes::RecordingStartupGuard;
  constexpr auto field = 8'108'100ull;
  RecordingStartupGuard guard;
  auto hitch = guard;
  auto recovery = guard;
  auto paused = guard;
  auto late = guard;
  auto gap = guard;
  for (unsigned i = 0; i <= 24; ++i)
  {
    const auto ticks = i * field;
    const auto slow = i * 21'000ull;
    const auto normal = i * 16'683ull;
    if (guard.Observe(true, slow, ticks) != (i == 16) ||
        hitch.Observe(true, normal + (i >= 3 ? 60'000 : 0) + (i >= 12 ? 70'000 : 0), ticks) ||
        recovery.Observe(true, i <= 8 ? slow : 8 * 21'000 + (i - 8) * 16'683, ticks) ||
        late.Observe(true, i <= 8 ? normal : 8 * 16'683 + (i - 8) * 21'000, ticks) ||
        paused.Observe(true, slow, i == 9 ? 8 * field : ticks) ||
        gap.Observe(true, slow + (i >= 12 ? 100'000 : 0), ticks))
      return false;
  }
  // Clear a completed probe and a half-finished one on stream retirement.
  for (unsigned i = 0; i < 2; ++i)
  {
    if (guard.Observe(false, 0, 0))
      return false;
    for (unsigned j = 0; j <= (i ? 8 : 4); ++j)
      if (guard.Observe(true, j * 45'000ull, j * 2 * field) != (j == 8))
        return false;
  }
  return true;
}

static_assert(StartupPressure());

constexpr bool OverloadedRecordingStart()
{
  constexpr auto field = 8'108'100ull;
  using twin_snakes::RecordingStartupGuard;
  RecordingStartupGuard severe, seven, six, borderline, hitch, mixed, restarted;
  for (unsigned i = 0; i <= 10; ++i)
  {
    const auto tick = i * field;
    const auto slow = i * 27'000ull;
    // A single fast interval is allowed, but a burst of six slow fields,
    // mixed guest cadence and an isolated hitch retain the longer probe.
    if (severe.Observe(true, slow, tick) != (i == 8) ||
        seven.Observe(true, slow - (i >= 4 ? 10'000 : 0), tick) != (i == 8) ||
        six.Observe(true, slow - (i >= 4 ? 10'000 : 0) - (i >= 7 ? 10'000 : 0), tick) ||
        borderline.Observe(true, i * 23'000ull, tick) ||
        hitch.Observe(true, i * 16'683ull + (i >= 2 ? 70'000 : 0), tick) ||
        mixed.Observe(true, slow, tick + (i == 4 ? field / 2 : 0)) ||
        restarted.Observe(i != 5, slow, tick))
      return false;
  }
  // A retired stream must rearm the guard with a fresh window.
  if (severe.Observe(false, 0, 0))
    return false;
  for (unsigned i = 0; i <= 8; ++i)
    if (severe.Observe(true, i * 27'000ull, i * field) != (i == 8))
      return false;
  return true;
}

static_assert(OverloadedRecordingStart());

constexpr bool PartialStartupRecovery()
{
  constexpr auto field = 8'108'100ull;
  twin_snakes::RecordingStartupGuard sustained, recovered, hitch, paused, mild, marginal, reset;
  for (unsigned i = 0; i <= 32; ++i)
  {
    const auto ticks = i * field;
    const auto host = i <= 8 ? i * 23'000ull : 8 * 23'000ull + (i - 8) * 19'000ull;
    const auto normal_tail = i <= 16 ? host : 336'000ull + (i - 16) * 16'683ull;
    // The first eight fields are severe. Subsequent 19 ms fields remain
    // below 93% speed even after discounting the worst delay in each half.
    if (sustained.Observe(true, host, ticks) != (i == 24) ||
        recovered.Observe(true, normal_tail, ticks) ||
        hitch.Observe(true, normal_tail + (i >= 21 ? 55'000 : 0), ticks) ||
        paused.Observe(true, host, i == 18 ? 17 * field : ticks) ||
        mild.Observe(true, i * 19'000ull, ticks) != (i == 24) ||
        marginal.Observe(true, i * 18'000ull, ticks) ||
        reset.Observe(i != 17, host, ticks))
      return false;
  }
  return true;
}

static_assert(PartialStartupRecovery());

int main()
{
  return 0;
}
