#include "../src/preview_trace.h"
#include "../src/pose_frame_schedule.h"
#include "../src/preview_frame_rate.h"
#include "../src/pose_copy_boundary.h"
#include "../src/pose_fade.h"
#include "../src/preview_pose_pacing.h"

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <optional>

static_assert(!twin_snakes::PreviewStateTrace(true, false));
static_assert(twin_snakes::PreviewStateTrace(true, true));
static_assert(twin_snakes::PreviewStateTrace(false, true));
static_assert(twin_snakes::PreviewStateTrace(false, false));

constexpr bool CheckPreviewFrameRate()
{
  twin_snakes::PreviewFrameRate rate;
  for (unsigned i = 0; i < 165; ++i)
    if (rate.Presented(i * 6'060, i < 60))
      return false;
  const auto full = rate.Presented(1'000'000, true);
  if (!full || full->Total() != 165 || full->originals != 60 || full->supplemental != 105)
    return false;
  const auto last = rate.Poll(2'003'000);
  const auto hold = rate.Poll(3'000'000);
  if (!last || last->originals != 1 || !hold || hold->Total() != 0)
    return false;
  rate.Presented(3'010'000, true);
  const auto skipped = rate.Presented(6'100'000, false);
  if (!skipped || skipped->Total() || rate.Poll(6'999'999))
    return false;
  const auto resumed = rate.Poll(7'000'000);
  return resumed && resumed->supplemental == 1 && !rate.Poll(100);
}
static_assert(CheckPreviewFrameRate());

constexpr bool CheckWhiteFadeQuad()
{
  std::uint8_t vertices[32]{};
  vertices[8] = vertices[16] = 32;
  vertices[18] = vertices[26] = 28;
  const auto check = [&](unsigned vat, unsigned length, unsigned ra, unsigned bg,
                         unsigned mask = 0xffffff) {
    return twin_snakes::WhiteFadeOpacity(vat, vertices, length, 0x11, 0x08fff2,
                                        0x08ff90, ra, bg, mask);
  };
  if (check(4, 32, 0x0f00ff, 0x0ff0ff) != 240 || check(4, 32, 0xff, 0x0ff0ff) != 0 ||
      check(4, 32, 0x0ff0ff, 0x0ff0ff) != 255 || check(4, 31, 0xff, 0x0ff0ff) ||
      check(3, 32, 0xff, 0x0ff0ff) || check(4, 32, 0x8000ff, 0x0ff0ff) ||
      check(4, 32, 0x1000ff, 0x0ff0ff) || check(4, 32, 0xff, 0x0ff0fe) ||
      check(4, 32, 0xff, 0x0ff0ff, 0xff))
    return false;
  // A second draw in the same frame uses a different TEV color input.
  if (twin_snakes::WhiteFadeOpacity(4, vertices, 32, 0x11, 0x08fff8, 0x08ff90,
                                    0x0a00ff, 0x0ff0ff, 0xffffff))
    return false;
  for (auto& v : vertices)
  {
    v ^= 1;
    if (check(4, 32, 0xff, 0x0ff0ff))
      return false;
    v ^= 1;
  }
  return true;
}

static_assert(CheckWhiteFadeQuad());

constexpr bool CheckDecodedPoseFade()
{
  twin_snakes::DecodedPoseFade fade;
  fade.Begin(1, 1, 2, 1, false, false);
  fade.Observe(10);
  fade.Begin(1, 2, 2, 1, false, false);
  fade.Observe(24);
  fade.Begin(2, 3, 2, 1, false, false);
  if (fade.Observe(38))
    return false;
  fade.Begin(2, 4, 2, 1, false, true);
  if (fade.Observe(52))
    return false;
  fade.Begin(2, 5, 2, 1, true, false);
  if (fade.Observe(66) != 59 || fade.Observe(67) || fade.Active())
    return false;
  fade.Begin(2, 6, 2, 1, false, false);
  if (fade.Observe(80))
    return false;
  fade.Begin(2, 7, 2, 2, false, false);
  if (fade.Active() || fade.Observe(94))
    return false;
  fade.Begin(2, 8, 1, 1, false, false);
  fade.End();
  return !fade.Active() && !fade.Observe(108);
}

static_assert(CheckDecodedPoseFade());

constexpr auto FadeSample(unsigned lane, bool midpoint, unsigned sequence = 12)
{
  twin_snakes::PoseFade fade;
  fade.Observe(10, 226, lane, false);
  fade.Observe(11, 240, lane, false);
  return fade.Observe(sequence, 255, lane, midpoint);
}

static_assert(FadeSample(1, false) == 245);
static_assert(FadeSample(2, false) == 250);
static_assert(FadeSample(2, true) == 248);
static_assert(!FadeSample(0, false));
static_assert(!FadeSample(1, true));
static_assert(!FadeSample(3, false));
static_assert(!FadeSample(2, false, 10));
static_assert(!FadeSample(2, false, 11));
static_assert(!FadeSample(2, false, 13));

constexpr bool FadeContinuity()
{
  twin_snakes::PoseFade fade;
  return !fade.Observe(0, 0, 1, false) && !fade.Observe(1, 14, 1, false) &&
         fade.Observe(2, 28, 1, false) == 19 && fade.Observe(3, 42, 1, false) == 33 &&
         !fade.Observe(4, std::nullopt, 1, false) && !fade.Observe(5, 56, 1, false) &&
         !fade.Observe(6, 70, 1, false) && !fade.Observe(7, 87, 1, false) &&
         !fade.Observe(8, 103, 1, false) && !fade.Observe(9, 117, 1, false) &&
         !fade.Observe(10, 117, 1, false) && !fade.Observe(11, 100, 1, false) &&
         !fade.Observe(12, 255, 1, false);
}

static_assert(FadeContinuity());

using twin_snakes::HoldUnpairedPose;
static_assert(!HoldUnpairedPose(0, true, true, false));
static_assert(HoldUnpairedPose(1, true, true, false));
static_assert(HoldUnpairedPose(2, true, true, false));
static_assert(!HoldUnpairedPose(1, false, true, false));
static_assert(!HoldUnpairedPose(2, true, false, false));
static_assert(!HoldUnpairedPose(2, true, true, true));

static_assert(twin_snakes::KeepPoseHistory(9, 9, 0, false, false));
static_assert(!twin_snakes::KeepPoseHistory(8, 9, 0, false, false));
static_assert(twin_snakes::KeepPoseHistory(8, 9, 0, false, true));
static_assert(!twin_snakes::KeepPoseHistory(0, 9, 0, false, true));
static_assert(!twin_snakes::KeepPoseHistory(10, 9, 0, false, true));
static_assert(!twin_snakes::KeepPoseHistory(8, 9, 1, false, true));
static_assert(!twin_snakes::KeepPoseHistory(8, 9, 0, true, true));

constexpr bool CheckCutsceneMotionWarmup()
{
  twin_snakes::CutsceneMotionWarmup entry;
  entry.BeginStream(1);
  for (unsigned i = 518; i < 558; ++i)
    if (entry.CanShow(i, 1))
      return false;
  for (unsigned i = 558; i < 563; ++i)
    if (entry.CanShow(i, 2) || entry.CanShow(i, 2))
      return false;
  if (!entry.CanShow(563, 2) || entry.CanShow(564, 0) || !entry.CanShow(565, 1))
    return false;

  // The next cutscene may be a replacement after several gameplay streams.
  for (unsigned i = 566; i <= 571; ++i)
  {
    entry.BeginStream(4);
    if (entry.CanShow(i, 2) != (i == 571))
      return false;
  }
  entry.BeginStream(1);
  if (entry.CanShow(1, 2))
    return false;

  twin_snakes::CutsceneMotionWarmup interrupted;
  for (unsigned i : {0u, 1u, 2u, 3u, 4u, 6u, 7u, 8u, 9u, 10u, 3u, 4u, 5u, 6u, 7u})
    if (interrupted.CanShow(i, 3))
      return false;
  if (interrupted.CanShow(8, 1))
    return false;
  for (unsigned i = 9; i <= 14; ++i)
    if (interrupted.CanShow(i, 2) != (i == 14))
      return false;
  return true;
}
static_assert(CheckCutsceneMotionWarmup());

#ifdef _WIN32
#include "../src/windows_monitor_refresh.h"
#include "../src/windows_present_mode.h"

static_assert(twin_snakes::RefreshMillihertz({60'000, 1001}) == 59'940);
static_assert(twin_snakes::RefreshMillihertz({120'000, 1001}) == 119'880);
static_assert(twin_snakes::RefreshMillihertz({165'003, 1000}) == 165'003);
static_assert(twin_snakes::RefreshMillihertz({165, 0}) == 0);
using twin_snakes::FixedDisplaySlots;
static_assert(FixedDisplaySlots(3, 165003, 0, 0, 8108100) == 3);
static_assert(FixedDisplaySlots(3, 165003, 165003, 0, 8108100) == 3);
static_assert(FixedDisplaySlots(3, 165003, 59978, 0, 8108100) == 1);
static_assert(FixedDisplaySlots(3, 165003, 59978, 0, 16216200) == 2);
static_assert(FixedDisplaySlots(3, 165003, 120000, 0, 8108100) == 2);
static_assert(FixedDisplaySlots(3, 165003, 60000, 8108100, 0) == 1);
static_assert(FixedDisplaySlots(3, 165003, 60000, 486000000000000ull,
                                486000008108100ull) == 1);

using twin_snakes::FixedDisplayExclusions;
static_assert(FixedDisplayExclusions(165003, 0, 1, 8108101, false) == 0);
static_assert(FixedDisplayExclusions(165003, 165003, 1, 8108101, false) == 0);
static_assert(FixedDisplayExclusions(165003, 74889, 0, 8108100, false) == 0);
static_assert(FixedDisplayExclusions(165003, 74889, 8108100, 1, false) == 0);

// For every target slot count, the producer must leave every lane that the
// fixed display compositor could use available to its worker.
constexpr bool CheckDisplayExclusions()
{
  for (const auto display : {59978u, 74889u, 120000u, 144000u})
  {
    for (unsigned i = 1; i < 120; ++i)
    {
      const auto tick = i * 8108100ull;
      for (const auto lanes : {2u, 3u})
      {
        const auto mask = FixedDisplayExclusions(165003, display, tick, tick + 8108100, lanes == 2);
        const auto allowed = FixedDisplaySlots(lanes, 165003, display, tick, tick + 8108100);
        if (mask & 1)
          return false;
        for (unsigned lane = 1; lane < lanes; ++lane)
          if (bool(mask & (1u << lane)) != (lane <= lanes - allowed))
            return false;
      }
    }
  }
  return true;
}
static_assert(CheckDisplayExclusions());

// Updating the display budget must preserve fractional refreshes over time.
constexpr bool CheckFixedDisplayCadence()
{
  std::uint64_t frames = 0;
  for (std::uint64_t i = 1; i <= 1000; ++i)
    frames += FixedDisplaySlots(3, 165003, 144000, (i - 1) * 8108100, i * 8108100);
  return frames == 2402;
}
static_assert(CheckFixedDisplayCadence());

constexpr auto variable_mode = twin_snakes::PreviewPresentMode(true, true, true, true);
static_assert(variable_mode.swap_chain_flags == DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING);
static_assert(variable_mode.sync_interval == 0);
static_assert(variable_mode.present_flags == DXGI_PRESENT_ALLOW_TEARING);
using twin_snakes::PreviewPresentFlags;
using twin_snakes::BusyPreviewPose;
static_assert(PreviewPresentFlags({}, 0) == 0);
static_assert(PreviewPresentFlags(variable_mode, 0) == DXGI_PRESENT_ALLOW_TEARING);
static_assert(PreviewPresentFlags({}, 1) == DXGI_PRESENT_DO_NOT_WAIT);
static_assert(PreviewPresentFlags(variable_mode, 2) ==
              (DXGI_PRESENT_ALLOW_TEARING | DXGI_PRESENT_DO_NOT_WAIT));
static_assert(BusyPreviewPose(DXGI_ERROR_WAS_STILL_DRAWING, 1, PreviewPresentFlags({}, 1)));
static_assert(!BusyPreviewPose(DXGI_ERROR_WAS_STILL_DRAWING, 0, DXGI_PRESENT_DO_NOT_WAIT));
static_assert(!BusyPreviewPose(DXGI_ERROR_WAS_STILL_DRAWING, 2, 0));
static_assert(!BusyPreviewPose(DXGI_ERROR_DEVICE_REMOVED, 1, DXGI_PRESENT_DO_NOT_WAIT));
constexpr bool IsSynchronized(twin_snakes::WindowsPresentMode mode)
{
  return mode.swap_chain_flags == 0 && mode.sync_interval == 1 && mode.present_flags == 0;
}
using twin_snakes::RefreshPreviewPresentMode;
constexpr auto waiting = twin_snakes::PreviewPresentMode(true, true, true, false);
static_assert(waiting.swap_chain_flags == variable_mode.swap_chain_flags);
static_assert(waiting.sync_interval == 1 && waiting.present_flags == 0);
constexpr auto activated = RefreshPreviewPresentMode(waiting, true, true);
static_assert(activated.sync_interval == 0 && activated.present_flags == variable_mode.present_flags);
constexpr auto withdrawn = RefreshPreviewPresentMode(activated, true, false);
static_assert(withdrawn.sync_interval == 1 && withdrawn.present_flags == 0);
static_assert(RefreshPreviewPresentMode(withdrawn, true, true).present_flags == variable_mode.present_flags);
static_assert(RefreshPreviewPresentMode(activated, false, true).sync_interval == 1);
// An unsupported or rejected chain cannot be upgraded by a later probe.
static_assert(IsSynchronized(RefreshPreviewPresentMode({}, true, true)));
static_assert(IsSynchronized(twin_snakes::PreviewPresentMode(true, false, true, true)));
constexpr auto fixed_output = twin_snakes::PreviewPresentMode(true, true, false, true);
static_assert(fixed_output.sync_interval == 1 && fixed_output.present_flags == 0);
static_assert(RefreshPreviewPresentMode(fixed_output, true, true).present_flags ==
              DXGI_PRESENT_ALLOW_TEARING);
constexpr auto unknown_output = twin_snakes::PreviewPresentMode(true, true, false, false);
static_assert(unknown_output.sync_interval == 1 && unknown_output.present_flags == 0);
static_assert(RefreshPreviewPresentMode(unknown_output, true, false).sync_interval == 1);
static_assert(RefreshPreviewPresentMode(unknown_output, true, true).sync_interval == 0);
// A stale display query temporarily synchronizes the DXGI-only diagnostic.
// Only a matching probe can restore it, and only on a capable chain.
constexpr auto dxgi_test = twin_snakes::PreviewPresentMode(true, true, false, false, true);
constexpr auto stale_test = RefreshPreviewPresentMode(dxgi_test, false, false);
static_assert(dxgi_test.present_flags == DXGI_PRESENT_ALLOW_TEARING);
static_assert(stale_test.sync_interval == 1);
static_assert(RefreshPreviewPresentMode(stale_test, false, false, true).present_flags ==
              DXGI_PRESENT_ALLOW_TEARING);
static_assert(IsSynchronized(RefreshPreviewPresentMode({}, false, false, true)));
static_assert(IsSynchronized(twin_snakes::PreviewPresentMode(true, false, false, false, true)));
static_assert(IsSynchronized(twin_snakes::PreviewPresentMode(false, true, true, true)));
constexpr auto fixed_no_vsync = twin_snakes::PreviewPresentMode(true, true, false, false, false, false);
static_assert(fixed_no_vsync.sync_interval == 0 && fixed_no_vsync.present_flags == 0);
constexpr auto vrr_no_vsync = RefreshPreviewPresentMode(fixed_no_vsync, true, true);
static_assert(vrr_no_vsync.present_flags == DXGI_PRESENT_ALLOW_TEARING);
constexpr auto fixed_again = RefreshPreviewPresentMode(vrr_no_vsync, false, false);
static_assert(fixed_again.sync_interval == 0 && fixed_again.present_flags == 0);
static_assert(PreviewPresentFlags(fixed_again, 1) == DXGI_PRESENT_DO_NOT_WAIT);

#endif

using twin_snakes::CanExtendThreeFieldGap;
using twin_snakes::LatePoseRetryDeadline;
using twin_snakes::NextDoubledOriginalSlot;
using twin_snakes::NextOriginalSlot;
using twin_snakes::PoseFitsBeforeOriginal;
using twin_snakes::PoseFramePlan;
using twin_snakes::PoseFrameSchedule;
using twin_snakes::PoseGapExceedsLimit;
using twin_snakes::ProjectOriginalDeadline;
using twin_snakes::RefreshSlotDeadline;

using twin_snakes::CanSkipHeldPalette;
constexpr PoseFramePlan midpoint_only{100, (1u << 1) | PoseFramePlan::Midpoint};
static_assert(CanSkipHeldPalette("area13a", 1, midpoint_only));
static_assert(CanSkipHeldPalette("area19a", 1, {100, PoseFramePlan::ExtraLanes}));
static_assert(!CanSkipHeldPalette("demo02a", 1, midpoint_only));
static_assert(!CanSkipHeldPalette("area", 1, midpoint_only));
static_assert(!CanSkipHeldPalette("area??a", 1, midpoint_only));
static_assert(!CanSkipHeldPalette("area13a", 2, {100, PoseFramePlan::ExtraLanes}));
static_assert(!CanSkipHeldPalette("area13a", 1, {}));
static_assert(!CanSkipHeldPalette("area13a", 1, {100, 2 | PoseFramePlan::SlowGuest}));
static_assert(!CanSkipHeldPalette("area13a", 1, {100, 2 | PoseFramePlan::RepeatedOriginal}));
static_assert(!CanSkipHeldPalette("area13a", 1, {100, 2 | PoseFramePlan::LateInterval}));
static_assert(!CanSkipHeldPalette("area13a", 1, {100, 2 | PoseFramePlan::ReducedPoseBudget}));

static_assert(CanExtendThreeFieldGap(24'324'300, true, 0));
static_assert(!CanExtendThreeFieldGap(24'324'299, true, 0));
static_assert(!CanExtendThreeFieldGap(24'324'301, true, 0));
static_assert(!CanExtendThreeFieldGap(24'324'300, false, 0));
static_assert(!CanExtendThreeFieldGap(24'324'300, true, std::nullopt));
static_assert(!CanExtendThreeFieldGap(24'324'300, true, 1));

// Original frames arrive just short of every second refresh at 119.88 Hz.
// They should still get two slots apiece, including one for an extra pose.
constexpr bool DoubledCadence()
{
  constexpr std::uint64_t origin = 1'000'000;
  std::uint64_t previous = 0;
  for (std::uint64_t original = 1; original <= 720; ++original)
  {
    const auto projected = origin + original * 1001 * 1'000'000 / 60'000 - 50;
    const auto slot = NextOriginalSlot(projected, origin, 119'880, previous);
    if (slot != original * 2)
      return false;
    previous = slot;
  }
  return true;
}

static_assert(DoubledCadence());
static_assert(NextOriginalSlot(20'833, 0, 120'000, 0) == 2);
static_assert(NextOriginalSlot(20'834, 0, 120'000, 0) == 3);
static_assert(NextOriginalSlot(50'000, 0, 165'000, 5) == 8);
// A burst or backward clock change must not reuse an original's slot.
static_assert(NextOriginalSlot(33'300, 0, 120'000, 4) == 5);
static_assert(NextOriginalSlot(10, 20, 165'000, 8) == 9);

static_assert(PoseFitsBeforeOriginal(10'000, 16'683, 4'167));
static_assert(!PoseFitsBeforeOriginal(12'516, 16'683, 4'167));
static_assert(!PoseFitsBeforeOriginal(17'000, 16'683, 4'167));
static_assert(!PoseFitsBeforeOriginal(UINT64_MAX - 4, UINT64_MAX, 4));

// The same long original interval is safe to extend only with confirmed camera continuity.
static_assert(!PoseGapExceedsLimit(24'300'000, false, std::nullopt));
static_assert(PoseGapExceedsLimit(24'300'001, false, 0));
static_assert(PoseGapExceedsLimit(27'567'572, true, std::nullopt));
static_assert(PoseGapExceedsLimit(27'567'572, true, 1));
static_assert(!PoseGapExceedsLimit(27'567'572, true, 0));
static_assert(!PoseGapExceedsLimit(29'160'000, true, 0));
static_assert(PoseGapExceedsLimit(29'160'001, true, 0));

constexpr bool RetryOnlySingleWorkerMidpoints()
{
  using twin_snakes::CanRetryMidpoint;
  constexpr auto gap = twin_snakes::ThreeFieldPoseTicks;
  constexpr PoseFramePlan plan{100, 0};
  if (!CanRetryMidpoint(gap, plan, 2, 1, 6, 0) ||
      CanRetryMidpoint(gap, plan, 3, 1, 6, 0) ||
      CanRetryMidpoint(gap, plan, 2, 2, 6, 0) ||
      CanRetryMidpoint(gap, plan, 2, 1, 6, std::nullopt) ||
      CanRetryMidpoint(gap, plan, 2, 1, 6, 1) ||
      CanRetryMidpoint(gap, {5, 0}, 2, 1, 6, 0) ||
      CanRetryMidpoint(gap - 1, plan, 2, 1, 6, 0) ||
      CanRetryMidpoint(gap + 1, plan, 2, 1, 6, 0))
    return false;
  for (auto slots : {0u, 2u, 4u, 5u, 7u, 8u})
    if (CanRetryMidpoint(gap, plan, 2, 1, slots, 0))
      return false;
  for (unsigned flag = 1; flag <= 128; flag *= 2)
    if (CanRetryMidpoint(gap, {100, static_cast<std::uint8_t>(flag)}, 2, 1, 6, 0))
      return false;
  return true;
}
static_assert(RetryOnlySingleWorkerMidpoints());

constexpr bool RetryOnlyStretchedSingleFields()
{
  using twin_snakes::CanRetrySingleFieldPose;
  constexpr auto field = 8'108'100ull;
  constexpr PoseFramePlan plan{100, 0};
  if (!CanRetrySingleFieldPose(field, plan, 2, 98, 0) ||
      CanRetrySingleFieldPose(field, plan, 1, 98, 0) ||
      CanRetrySingleFieldPose(field, plan, 2, 98, std::nullopt) ||
      CanRetrySingleFieldPose(field, plan, 2, 98, field) ||
      CanRetrySingleFieldPose(field - 1, plan, 2, 98, 0) ||
      CanRetrySingleFieldPose(field + 1, plan, 2, 98, 0))
    return false;
  for (auto slot : {97u, 99u, 100u, 101u})
    if (CanRetrySingleFieldPose(field, plan, 2, slot, 0))
      return false;
  for (auto flag : {PoseFramePlan::ExtraLanes, PoseFramePlan::SlowGuest,
                    PoseFramePlan::RepeatedOriginal, PoseFramePlan::LateInterval,
                    PoseFramePlan::Midpoint, PoseFramePlan::ReducedPoseBudget})
    if (CanRetrySingleFieldPose(field, {100, flag}, 2, 98, 0))
      return false;
  return true;
}

static_assert(RetryOnlyStretchedSingleFields());

// A missed first third can use slot 3 only while slot 4 remains available.
constexpr bool RetryBeforeSecondPose()
{
  using twin_snakes::CanRetryFirstPose;
  constexpr auto field = 8'108'100u;
  constexpr auto rate = 165'003u;
  constexpr auto first = twin_snakes::RefreshSlotDeadline(0, rate, 2);
  constexpr auto middle = twin_snakes::RefreshSlotDeadline(0, rate, 3);
  constexpr auto second = twin_snakes::RefreshSlotDeadline(0, rate, 4);
  if (!CanRetryFirstPose(field, {6, 0}, 3, 1, 6, 0) ||
      CanRetryFirstPose(field, {6, 0}, 3, 2, 6, 0) ||
      CanRetryFirstPose(field, {6, 0}, 2, 1, 6, 0) ||
      CanRetryFirstPose(field, {6, 0}, 3, 1, 5, 0) ||
      CanRetryFirstPose(field, {5, 0}, 3, 1, 6, 0) ||
      CanRetryFirstPose(field, {6, 0}, 3, 1, 6, std::nullopt) ||
      CanRetryFirstPose(field, {6, 0}, 3, 1, 6, 1) ||
      CanRetryFirstPose(field, {6, 2}, 3, 1, 6, 0) ||
      CanRetryFirstPose(field + 1, {6, 0}, 3, 1, 6, 0))
    return false;
  return twin_snakes::LatePoseRetryDeadline(0, rate, 2, 4, first, 3'030) == middle &&
         !twin_snakes::LatePoseRetryDeadline(0, rate, 2, 4, middle, 3'030) &&
         !twin_snakes::LatePoseRetryDeadline(0, rate, 2, 4, first, second - middle);
}

static_assert(RetryBeforeSecondPose());

// Replay a six-slot gap with a worker publication 6,641 us before the
// original. Publication is only a lower bound on texture readiness.
constexpr bool RetryWithinOriginalReserve()
{
  constexpr auto rate = 165'003u;
  constexpr auto original = twin_snakes::RefreshSlotDeadline(0, rate, 6);
  constexpr auto ready = original - 6'641;
  constexpr auto target = twin_snakes::RefreshSlotDeadline(0, rate, 4);
  constexpr auto retry = twin_snakes::LatePoseRetryDeadline(0, rate, 4, 6, target, 3'030);
  return twin_snakes::CanRetrySingleFieldPose(8'108'100, {6, 0}, 2, 4, 0) &&
         retry && target < ready && ready <= *retry &&
         twin_snakes::PoseFitsBeforeOriginal(*retry, original, 3'030) &&
         !twin_snakes::LatePoseRetryDeadline(0, rate, 4, 6, *retry, 3'030) &&
         !twin_snakes::PoseFitsBeforeOriginal(original - 3'030, original, 3'030);
}

static_assert(RetryWithinOriginalReserve());

constexpr bool RetryOnlyContinuousThreeFieldPoses()
{
  constexpr auto gap = 24'324'300ull;
  using twin_snakes::CanRetryThreeFieldPose;
  constexpr PoseFramePlan plan{100, 0};
  if (!CanRetryThreeFieldPose(gap, plan, 2, 97, 0) ||
      CanRetryThreeFieldPose(gap, plan, 2, 98, 0) ||
      CanRetryThreeFieldPose(gap, plan, 2, 101, 0) ||
      CanRetryThreeFieldPose(gap, plan, 1, 97, 0) ||
      CanRetryThreeFieldPose(gap, plan, 2, 97, std::nullopt) ||
      CanRetryThreeFieldPose(gap, plan, 2, 97, gap) ||
      CanRetryThreeFieldPose(gap - 1, plan, 2, 97, 0) ||
      CanRetryThreeFieldPose(gap + 1, plan, 2, 97, 0))
    return false;
  for (auto flag : {PoseFramePlan::ExtraLanes, PoseFramePlan::SlowGuest,
                    PoseFramePlan::RepeatedOriginal, PoseFramePlan::LateInterval,
                    PoseFramePlan::Midpoint})
    if (CanRetryThreeFieldPose(gap, {100, flag}, 2, 97, 0))
      return false;
  return CanRetryThreeFieldPose(gap, {100, PoseFramePlan::ReducedPoseBudget}, 2, 97, 0);
}

static_assert(RetryOnlyContinuousThreeFieldPoses());

constexpr bool ColdStreamHoldsOnlyThreeFieldImages()
{
  twin_snakes::PoseStreamHistory history;
  constexpr auto gap = twin_snakes::ThreeFieldPoseTicks;
  for (unsigned segment : {1u, 2u})
  {
    for (unsigned offset = 0; offset <= 5; ++offset)
    {
      history.Observe(segment, segment * 6 + offset, false);
      if (history.Hold(gap) != (offset < 4) || history.Hold(gap / 3) ||
          history.Hold(2 * gap / 3) || history.Hold(gap - 1) || history.Hold(gap + 1))
        return false;
    }
  }
  history.Observe(2, 18, true);
  if (!history.Hold(gap))
    return false;
  for (unsigned i = 19; i <= 22; ++i)
    history.Observe(2, i, false);
  if (history.Hold(gap))
    return false;
  history.Observe(2, 24, false);
  if (!history.Hold(gap))
    return false;
  for (unsigned restart : {28u, 10u})
  {
    for (unsigned i = 24; i <= 28; ++i)
      history.Observe(2, i, false);
    if (history.Hold(gap))
      return false;
    history.Observe(2, restart, false);
    if (!history.Hold(gap))
      return false;
  }
  for (unsigned i = 25; i <= 30; ++i)
    history.Observe(0, i, false);
  return history.Hold(gap);
}

static_assert(ColdStreamHoldsOnlyThreeFieldImages());

static_assert(ProjectOriginalDeadline(60'000, 6'061, 39'000, 16'683, 0, false) == 55'683);
static_assert(ProjectOriginalDeadline(60'000, 6'061, 39'000, 2'000, 0, false) == 53'939);
// A short forward load or a reload at the same tick starts a fresh projection.
static_assert(ProjectOriginalDeadline(60'000, 6'061, 39'000, 2'000, 0, true) == 60'000);
static_assert(ProjectOriginalDeadline(60'000, 6'061, 39'000, 0, 0, true) == 60'000);
static_assert(ProjectOriginalDeadline(60'000, 6'061, 39'000, 0, 2'000, false) == 60'000);
static_assert(ProjectOriginalDeadline(60'000, 6'061, 39'000, 90'000, 0, false) == 60'000);
constexpr auto after_load = ProjectOriginalDeadline(99'000, 6'061, 40'000, 20'000, 0, true);
static_assert(NextOriginalSlot(after_load, 0, 165'000, 14) == 16);

static_assert(RefreshSlotDeadline(0, 120'000, 2) == 16'667);
static_assert(LatePoseRetryDeadline(1'000'000, 165'003, 26, 29, 1'160'000, 3'030) ==
              RefreshSlotDeadline(1'000'000, 165'003, 28));
static_assert(!LatePoseRetryDeadline(0, 165'003, 28, 29, 150'000, 3'030));
static_assert(!LatePoseRetryDeadline(0, 165'003, 26, 29, 169'694, 3'030));
static_assert(!LatePoseRetryDeadline(0, 165'003, 26, 29, 150'000, 6'061));
static_assert(!LatePoseRetryDeadline(0, 165'003, 0, 0, 0, 0));
static_assert(!LatePoseRetryDeadline(0, 0, 26, 29, 150'000, 0));

// At 119.88 Hz a three-field interval allows a retry after the midpoint.
static_assert(LatePoseRetryDeadline(0, 119'880, 3, 6, 25'026, 4'171) == 41'708);
static_assert(!LatePoseRetryDeadline(0, 119'880, 3, 6, 41'708, 4'171));
// The midpoint in a two-refresh interval already occupies the final free slot.
static_assert(!LatePoseRetryDeadline(0, 119'880, 1, 2, 8'342, 4'171));
static_assert(LatePoseRetryDeadline(0, 143'856, 5, 7, 34'759, 3'475) ==
              RefreshSlotDeadline(0, 143'856, 6));

// Publication jitter can move a pair of nominal intervals to three slots and one slot.
static_assert(NextDoubledOriginalSlot(23'500, 24'000, 8'000, 0, 120'000, 0, 16'683) == 2);
static_assert(NextDoubledOriginalSlot(17'000, 23'000, 8'000, 0, 119'880, 1, 16'683) == 3);
// Keep the normal projection if two slots would exceed the lead or delay bounds.
static_assert(NextDoubledOriginalSlot(23'500, 27'000, 8'000, 0, 120'000, 0, 16'683) == 3);
static_assert(NextDoubledOriginalSlot(17'000, 20'000, 8'000, 0, 120'000, 1, 16'683) == 2);
// Loads and rates that are not near double cadence use normal slot rounding.
static_assert(NextDoubledOriginalSlot(23'500, 24'000, 8'000, 0, 120'000, 0, 0) == 3);
static_assert(NextDoubledOriginalSlot(23'500, 24'000, 8'000, 0, 120'000, 0, 16'250) == 2);
static_assert(NextDoubledOriginalSlot(23'500, 24'000, 8'000, 0, 120'000, 0, 16'249) == 3);
static_assert(NextDoubledOriginalSlot(18'500, 18'500, 6'061, 0, 165'000, 0, 16'683) == 3);

constexpr bool ShorterPresentationReserveKeepsRelativeSlots()
{
  PoseFrameSchedule standard({165'003, 40'000, false, false, true});
  PoseFrameSchedule shorter({165'003, 30'000, false, false, true});
  constexpr std::uint64_t field_us = 16'683;
  constexpr std::uint64_t field_ticks = field_us * 486;
  constexpr std::uint64_t source_origin = 1'000'000;
  const auto baseline_origin = source_origin + 40'000;
  const auto shorter_origin = source_origin + 30'000;
  for (unsigned original = 0; original < 240; ++original)
  {
    const auto source = source_origin + original * field_us + (original % 3) * 1'400;
    const auto tick = (original < 150 ? original : original - 145) * field_ticks;
    const bool restored = original == 150;
    const auto baseline = standard.Plan(source, tick, restored);
    const auto candidate = shorter.Plan(source, tick, restored);
    const auto baseline_deadline = RefreshSlotDeadline(baseline_origin, 165'003, baseline.slot);
    const auto shorter_deadline = RefreshSlotDeadline(shorter_origin, 165'003, candidate.slot);
    if (baseline.slot != candidate.slot || baseline.flags != candidate.flags ||
        baseline_deadline != shorter_deadline + 10'000)
      return false;
  }
  return true;
}

static_assert(ShorterPresentationReserveKeepsRelativeSlots());

constexpr bool PlansExtraLanesAndStartsFreshAfterLoad()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, false});
  constexpr std::uint64_t frame_ticks = 16'683 * 486;
  const auto first = schedule.Plan(0, 0, false);
  const auto second = schedule.Plan(16'683, frame_ticks, false);
  const auto third = schedule.Plan(33'366, 2 * frame_ticks, false);
  const auto loaded = schedule.Plan(51'000, 2 * frame_ticks + 486'000, true);
  const auto resumed = schedule.Plan(67'683, 3 * frame_ticks + 486'000, false);
  const auto rewound = schedule.Plan(84'366, frame_ticks, false);
  return first.slot == 0 && second.slot == 3 && !second.Excludes(1) && !second.Excludes(2) &&
         !second.UsesMidpoint() && third.slot == 6 && loaded.slot > third.slot &&
         loaded.Excludes(1) && loaded.Excludes(2) && !loaded.UsesMidpoint() &&
         resumed.slot > loaded.slot && !resumed.Excludes(2) && rewound.slot > resumed.slot &&
         rewound.Excludes(1) && rewound.Excludes(2) && !rewound.Excludes(0) &&
         !rewound.UsesMidpoint();
}

constexpr bool HoldsWorkerLanesUnderPressure()
{
  PoseFrameSchedule schedule({110'000, 40'000, false, false, true});
  PoseFrameSchedule control({110'000, 40'000, false, false, false});
  schedule.Plan(0, 0, false);
  control.Plan(0, 0, false);
  twin_snakes::PoseFramePlan current{};
  twin_snakes::PoseFramePlan unrestricted{};
  for (std::uint64_t original = 1; original <= 32; ++original)
  {
    current = schedule.Plan(original * 20'000, original * 16'683 * 486, false);
    unrestricted = control.Plan(original * 20'000, original * 16'683 * 486, false);
  }
  return unrestricted.UsesMidpoint() && current.UnderPressure() && current.Excludes(1) &&
         current.Excludes(2) && !current.Excludes(32) && !current.UsesMidpoint();
}

constexpr bool SeverePressurePreservesOriginalSlots()
{
  PoseFrameSchedule guarded({165'003, 40'000, false, false, true});
  PoseFrameSchedule original({165'003, 40'000, false, false, false});
  for (std::uint64_t i = 0; i <= 24; ++i)
  {
    const auto wall = i * 26'000;
    const auto guest = i * 8'108'100;
    const auto plan = guarded.Plan(wall, guest, false);
    if (plan.slot != original.Plan(wall, guest, false).slot ||
        plan.UnderPressure() != (i == 24) ||
        plan.ShedsEarlierPose() != (i >= 8 && i < 24) ||
        (plan.ShedsEarlierPose() && (!plan.Excludes(1) || plan.Excludes(2))) ||
        (i == 24 && (!plan.Excludes(1) || !plan.Excludes(2))))
      return false;
  }
  return true;
}

static_assert(SeverePressurePreservesOriginalSlots());

constexpr bool EarlyReductionPreservesSmoothing()
{
  for (std::uint64_t delay = 24'000; delay <= 30'000; delay += 500)
  {
    PoseFrameSchedule guarded({165'003, 40'000, false, false, true, true});
    PoseFrameSchedule original({165'003, 40'000, false, false, false, true});
    std::uint64_t wall = 0;
    for (unsigned i = 0; i <= 12; ++i)
    {
      if (i)
        wall += i <= 6 ? delay : (i % 2 ? 16'000 : 21'000);
      const auto tick = i * 8'108'100ull;
      const auto plan = guarded.Plan(wall, tick, false);
      if (plan.slot != original.Plan(wall, tick, false).slot || plan.UnderPressure())
        return false;
    }
  }
  return true;
}
static_assert(EarlyReductionPreservesSmoothing());

constexpr bool ReducesTwoPoseIntervalsBeforeAFullHold()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, true});
  PoseFrameSchedule single_pose({165'000, 40'000, true, false, true});
  PoseFrameSchedule unguarded({165'000, 40'000, false, false, false});
  schedule.Plan(0, 0, false);
  single_pose.Plan(0, 0, false);
  unguarded.Plan(0, 0, false);
  for (std::uint64_t original = 1; original <= 32; ++original)
  {
    const auto wall = original * 20'000;
    const auto guest = original * 16'667 * 486;
    const auto plan = schedule.Plan(wall, guest, false);
    const auto single = single_pose.Plan(wall, guest, false);
    const auto control = unguarded.Plan(wall, guest, false);
    const bool reduce = original >= 16 && original < 32;
    if (plan.slot != control.slot || plan.ShedsEarlierPose() != reduce ||
        single.ShedsEarlierPose() || control.ShedsEarlierPose() ||
        plan.UnderPressure() != (original == 32) ||
        (reduce && (!plan.Excludes(1) || plan.Excludes(2) || plan.UsesMidpoint())))
      return false;
  }
  return true;
}

constexpr bool RestoresEarlierPoseWithoutMovingOriginals()
{
  PoseFrameSchedule guarded({165'003, 40'000, false, true, true});
  PoseFrameSchedule control({165'003, 40'000, false, true, false});
  bool reduced = false;
  bool resumed = false;
  for (unsigned i = 0; i <= 31; ++i)
  {
    // Accumulate 32 ms of debt and then recover 2 ms per field.
    const auto tick = i * 16'683ull * 486;
    const auto wall = tick / 486 + (i <= 16 ? i : 32 - i) * 2'000;
    const auto plan = guarded.Plan(wall, tick, false);
    const auto normal = control.Plan(wall, tick, false);
    if (plan.slot != normal.slot || plan.UnderPressure())
      return false;
    if (plan.ShedsEarlierPose())
    {
      if (i < 16 || i >= 24 || normal.Excludes(1) || !plan.Excludes(1) || plan.Excludes(2))
        return false;
      reduced = true;
    }
    else if (i >= 24 && !normal.Excludes(1) && !plan.Excludes(1))
      resumed = true;
  }
  return reduced && resumed;
}
static_assert(RestoresEarlierPoseWithoutMovingOriginals());

constexpr bool RestoringTheGuestClearsPendingPoseReduction()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, true});
  for (std::uint64_t original = 0; original < 17; ++original)
    schedule.Plan(original * 20'000, original * 16'667 * 486, false);
  const auto restored = schedule.Plan(340'000, 100 * 486, true);
  const auto following = schedule.Plan(360'000, 16'767 * 486, false);
  return restored.Excludes(1) && restored.Excludes(2) && !restored.ShedsEarlierPose() &&
         !following.ShedsEarlierPose() && !following.UnderPressure();
}

static_assert(ReducesTwoPoseIntervalsBeforeAFullHold());
static_assert(RestoringTheGuestClearsPendingPoseReduction());

constexpr bool HoldsLatePosesWithoutMovingTheOriginal(std::uint64_t refresh_millihertz,
                                                       bool single_pose)
{
  PoseFrameSchedule schedule({refresh_millihertz, 40'000, single_pose, single_pose, true});
  PoseFrameSchedule control({refresh_millihertz, 40'000, single_pose, single_pose, false});
  constexpr auto frame_us = 16'683;
  constexpr auto frame_ticks = frame_us * 486;
  schedule.Plan(0, 0, false);
  control.Plan(0, 0, false);
  const auto normal = schedule.Plan(frame_us, frame_ticks, false);
  control.Plan(frame_us, frame_ticks, false);
  const auto late = schedule.Plan(frame_us + 235'414, 2 * frame_ticks, false);
  const auto baseline = control.Plan(frame_us + 235'414, 2 * frame_ticks, false);
  const auto caught_up = schedule.Plan(2 * frame_us + 235'414, 3 * frame_ticks, false);
  const auto baseline_next = control.Plan(2 * frame_us + 235'414, 3 * frame_ticks, false);
  return !normal.Excludes(2) && !baseline.Excludes(2) && late.slot == baseline.slot &&
         !late.Excludes(0) && late.Excludes(1) && late.Excludes(2) && !late.UnderPressure() &&
         late.HoldsLateInterval() && !late.HoldsRepeatedOriginal() &&
         caught_up.slot == baseline_next.slot &&
         caught_up.flags == baseline_next.flags && !caught_up.Excludes(2);
}

constexpr bool KeepsPosesAtLowerGuestCadence()
{
  PoseFrameSchedule schedule({165'003, 40'000, false, false, true});
  schedule.Plan(0, 0, false);
  const auto long_guest_interval = schedule.Plan(83'417, 83'417 * 486, false);
  return !long_guest_interval.Excludes(1) && !long_guest_interval.Excludes(2);
}

static_assert(HoldsLatePosesWithoutMovingTheOriginal(119'880, true));
static_assert(HoldsLatePosesWithoutMovingTheOriginal(165'003, false));
static_assert(KeepsPosesAtLowerGuestCadence());

constexpr bool RestoresFullPoseBudgetAfterAnIsolatedStall()
{
  PoseFrameSchedule schedule({165'003, 40'000, false, false, true});
  PoseFrameSchedule control({165'003, 40'000, false, false, false});
  for (std::uint64_t original = 0; original <= 36; ++original)
  {
    const auto guest_us = original * 16'683;
    const auto wall_us = guest_us + (original >= 12 ? 150'000 : 0);
    const auto plan = schedule.Plan(wall_us, guest_us * 486, false);
    const auto baseline = control.Plan(wall_us, guest_us * 486, false);
    if (plan.slot != baseline.slot || plan.HoldsLateInterval() != (original == 12) ||
        (original != 12 && plan.flags != baseline.flags))
    {
      return false;
    }
  }
  return true;
}

static_assert(RestoresFullPoseBudgetAfterAnIsolatedStall());

constexpr bool ReservesOnePoseForTwoAvailableSlots()
{
  PoseFrameSchedule two_poses({120'000, 40'000, false, false, false});
  two_poses.Plan(0, 0, false);
  const auto later_pose = two_poses.Plan(16'683, 16'683 * 486, false);
  PoseFrameSchedule one_pose({120'000, 40'000, true, true, false});
  one_pose.Plan(0, 0, false);
  const auto midpoint = one_pose.Plan(16'683, 16'683 * 486, false);
  return later_pose.slot == 2 && later_pose.Excludes(1) && !later_pose.Excludes(2) &&
         later_pose.UsesMidpoint() &&
         midpoint.slot == 2 && !midpoint.Excludes(1);
}

constexpr bool UsesMidpointsAtMixedRefreshRate(std::uint64_t refresh_millihertz)
{
  PoseFrameSchedule schedule({refresh_millihertz, 40'000, false, false, false});
  auto previous = schedule.Plan(0, 0, false);
  bool saw_midpoint = false;
  bool saw_two_poses = false;
  for (std::uint64_t frame = 1; frame <= 120; ++frame)
  {
    const auto source_us = frame * 16'683;
    const auto current = schedule.Plan(source_us, source_us * 486, false);
    switch (current.slot - previous.slot)
    {
    case 2:
      if (!current.UsesMidpoint() || !current.Excludes(1) || current.Excludes(2))
        return false;
      saw_midpoint = true;
      break;
    case 3:
      if (current.UsesMidpoint() || current.Excludes(1) || current.Excludes(2))
        return false;
      saw_two_poses = true;
      break;
    default:
      return false;
    }
    previous = current;
  }
  return saw_midpoint && saw_two_poses;
}

constexpr bool HoldsAnOriginalRepeatedAtTheExpectedCadence()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, false});
  PoseFrameSchedule control({165'000, 40'000, false, false, false});
  constexpr std::uint64_t field_us = 16'683;
  constexpr auto field_ticks = field_us * 486;
  for (unsigned index = 0; index < 3; ++index)
  {
    schedule.Plan(index * field_us, index * field_ticks, false);
    control.Plan(index * field_us, index * field_ticks, false);
  }

  const auto held = schedule.Plan(4 * field_us, 4 * field_ticks, false, 3 * field_ticks);
  const auto unchanged = control.Plan(4 * field_us, 4 * field_ticks, false);
  const auto resumed = schedule.Plan(5 * field_us, 5 * field_ticks, false);
  const auto loaded = schedule.Plan(7 * field_us, 7 * field_ticks, true, 6 * field_ticks);
  return held.HoldsRepeatedOriginal() && held.Excludes(1) && held.Excludes(2) &&
         !held.UsesMidpoint() && held.slot == unchanged.slot && !unchanged.Excludes(2) &&
         !resumed.HoldsRepeatedOriginal() && !resumed.Excludes(2) &&
         !loaded.HoldsRepeatedOriginal() && loaded.Excludes(2);
}

constexpr bool SuppressesExtraPosesWhenGuestTimeDoesNotAdvance()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, true});
  constexpr std::uint64_t field_us = 16'683;
  constexpr auto field_ticks = field_us * 486;
  schedule.Plan(0, 0, false);
  const auto first = schedule.Plan(field_us, field_ticks, false);
  const auto stationary = schedule.Plan(2 * field_us, field_ticks, false);
  const auto resumed = schedule.Plan(3 * field_us, 2 * field_ticks, false);
  return !first.Excludes(2) && stationary.slot > first.slot && !stationary.HoldsRepeatedOriginal() &&
         stationary.Excludes(1) && stationary.Excludes(2) && !stationary.UsesMidpoint() &&
         !stationary.UnderPressure() && resumed.slot > stationary.slot &&
         !resumed.HoldsRepeatedOriginal() && !resumed.Excludes(2);
}

static_assert(SuppressesExtraPosesWhenGuestTimeDoesNotAdvance());

constexpr bool PreservesLowerCadencesWithOrdinaryRepeatedFields()
{
  constexpr std::uint64_t field_us = 16'683;
  constexpr auto field_ticks = field_us * 486;
  for (const auto cadence : {2u, 4u})
  {
    PoseFrameSchedule schedule({144'000, 40'000, false, false, false});
    schedule.Plan(0, 0, false);
    for (unsigned index = 1; index <= 4; ++index)
    {
      const auto field = index * cadence;
      const auto plan = schedule.Plan(field * field_us, field * field_ticks, false,
                                      (field - 1) * field_ticks);
      if (plan.HoldsRepeatedOriginal() || plan.Excludes(2))
        return false;
    }
    const auto missed = schedule.Plan((5 * cadence + 1) * field_us,
                                      (5 * cadence + 1) * field_ticks, false,
                                      5 * cadence * field_ticks);
    if (!missed.HoldsRepeatedOriginal() || !missed.Excludes(1) || !missed.Excludes(2))
      return false;
  }
  return true;
}

constexpr bool HoldsBurstsOfMissedOriginalsWithoutChangingOriginalSlots()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, false});
  PoseFrameSchedule control({165'000, 40'000, false, false, false});
  constexpr std::uint64_t field_us = 16'683;
  constexpr auto field_ticks = field_us * 486;
  for (const unsigned field : {0u, 1u, 2u, 4u, 7u, 8u, 10u})
  {
    const bool missed_update = field == 4 || field == 7 || field == 10;
    const auto repeated = missed_update ? std::optional{(field - 1) * field_ticks} : std::nullopt;
    const auto plan = schedule.Plan(field * field_us, field * field_ticks, false, repeated);
    const auto original = control.Plan(field * field_us, field * field_ticks, false);
    if (plan.slot != original.slot || plan.HoldsRepeatedOriginal() != missed_update ||
        (missed_update && (!plan.Excludes(1) || !plan.Excludes(2))))
      return false;
  }
  return true;
}

constexpr bool LearnsALowerCadenceAfterConsecutiveRepeatedFields()
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, false});
  constexpr std::uint64_t field_us = 16'683;
  constexpr auto field_ticks = field_us * 486;
  for (const unsigned field : {0u, 1u, 2u})
    schedule.Plan(field * field_us, field * field_ticks, false);

  for (const unsigned field : {4u, 6u, 8u, 10u})
  {
    const auto plan = schedule.Plan(field * field_us, field * field_ticks, false,
                                    (field - 1) * field_ticks);
    if (plan.HoldsRepeatedOriginal() != (field <= 6) || plan.Excludes(2) != (field <= 6))
      return false;
  }
  const auto missed = schedule.Plan(13 * field_us, 13 * field_ticks, false, 12 * field_ticks);
  return missed.HoldsRepeatedOriginal() && missed.Excludes(1) && missed.Excludes(2);
}

static_assert(PlansExtraLanesAndStartsFreshAfterLoad());
static_assert(HoldsWorkerLanesUnderPressure());
static_assert(ReservesOnePoseForTwoAvailableSlots());
static_assert(UsesMidpointsAtMixedRefreshRate(144'000));
static_assert(UsesMidpointsAtMixedRefreshRate(165'000));
static_assert(HoldsAnOriginalRepeatedAtTheExpectedCadence());
static_assert(PreservesLowerCadencesWithOrdinaryRepeatedFields());
static_assert(HoldsBurstsOfMissedOriginalsWithoutChangingOriginalSlots());
static_assert(LearnsALowerCadenceAfterConsecutiveRepeatedFields());

constexpr bool SevereGameplayRetirement()
{
  using Decision = twin_snakes::RecordingPressureProbe::Decision;
  twin_snakes::RecordingPressureProbe probe;
  twin_snakes::PoseFrameSchedule schedule({165'003, 40'000, false, false, true});
  constexpr auto field = twin_snakes::ThreeFieldPoseTicks / 3;
  // Consecutive publication gaps from the pursuit slowdown, rounded to 100 us.
  constexpr unsigned gaps[] = {28'500, 60'300, 25'500, 43'200, 36'000, 36'900, 23'400, 21'800};
  std::uint64_t wall = 0;
  schedule.Plan(0, 0, false);
  for (unsigned i = 0; i < 8; ++i)
  {
    wall += gaps[i];
    const auto tick = (i + 1) * field;
    const auto plan = schedule.Plan(wall, tick, false);
    if (schedule.EnteredSevereHold() != (i == 7) ||
        probe.Observe(plan.UnderPressure(), wall, tick, schedule.EnteredSevereHold()) !=
            (i == 7 ? Decision::Retire : Decision::Inactive))
      return false;
  }
  auto restored = schedule;
  restored.Plan(1, 1, true);
  const auto next = schedule.Plan(wall + 16'683, 9 * field, false);
  return !restored.EnteredSevereHold() && !schedule.EnteredSevereHold() && next.UnderPressure() &&
         probe.Observe(true, wall + 16'683, 9 * field, false) == Decision::Measuring &&
         probe.Observe(false, wall, 0, true) == Decision::Inactive;
}
static_assert(SevereGameplayRetirement());

constexpr bool GameplayHoldWithPriorEvidence()
{
  using Decision = twin_snakes::RecordingPressureProbe::Decision;
  constexpr auto field = twin_snakes::ThreeFieldPoseTicks / 3;
  // Disc 2 escape, fields ending at original 1,544.
  constexpr unsigned gaps[] = {24'288, 21'623, 21'782, 34'344, 55'881, 29'596, 23'986, 32'725};
  for (unsigned trial = 0; trial < 3; ++trial)
  {
    twin_snakes::RecordingPressureProbe probe;
    twin_snakes::PoseFrameSchedule schedule({165'003, 40'000, false, false, true});
    std::uint64_t wall = 0;
    schedule.Plan(0, 0, false);
    // A previous slow window is necessary for the regular hold.
    for (unsigned i = 1; i <= 16; ++i)
      if (schedule.Plan(wall += trial == 1 ? 16'683 : 19'000, i * field, false).UnderPressure())
        return false;
    for (unsigned i = 0; i < 8; ++i)
    {
      // One timely field interrupts the run even when the window is slow.
      wall += trial == 2 && i == 1 ? 16'683 : gaps[i];
      const auto tick = (17 + i) * field;
      const auto plan = schedule.Plan(wall, tick, false);
      const auto decision = probe.Observe(plan.UnderPressure(), wall, tick, schedule.EnteredSevereHold());
      const bool held = trial != 1 && i == 7;
      if (plan.UnderPressure() != held || schedule.EnteredSevereHold() != (held && trial == 0))
        return false;
      if (decision != (!held ? Decision::Inactive : trial == 0 ? Decision::Retire : Decision::Measuring))
        return false;
    }
  }
  return true;
}
static_assert(GameplayHoldWithPriorEvidence());

constexpr bool DirectCutsceneStartupPressure()
{
  twin_snakes::CutsceneCapturePressure guarded, normal, hitch;
  constexpr std::uint64_t field = 8'108'100;
  for (unsigned i = 0; i <= 8; ++i)
  {
    if (guarded.Observe(true, i * 26'000, i * field, true) != (i == 8) ||
        normal.Observe(true, i * 26'000, i * field) ||
        hitch.Observe(true, i * 16'683 + (i >= 3 ? 60'000 : 0), i * field, true))
      return false;
  }
  // Recovery for regular fields uses the existing stream retry delay.
  if (guarded.WaitingForRecovery() || guarded.Observe(false, 260'000, 9 * field, true))
    return false;
  for (unsigned i = 0; i <= 8; ++i)
    if (guarded.Observe(true, 300'000 + i * 26'000, (10 + i) * field, true) != (i == 8))
      return false;
  return true;
}
static_assert(DirectCutsceneStartupPressure());

constexpr bool CutsceneFieldPressure()
{
  constexpr auto field = twin_snakes::ThreeFieldPoseTicks / 3;
  twin_snakes::CutsceneCapturePressure guard;
  std::uint64_t us = 0, tick = 0;
  const auto step = [&](unsigned elapsed, unsigned fields = 1, bool recording = true) {
    us += elapsed;
    tick += fields * field;
    return guard.Observe(recording, us, tick);
  };

  // Disc 2 escape, originals 1,135 through 1,146. Include healthy fields
  // first so the decision must slide across a window boundary.
  for (unsigned i = 0; i < 19; ++i)
    if (step(16'683))
      return false;
  for (const auto delay : {24'390, 16'398, 19'433, 17'558, 20'616, 23'311,
                           24'163, 17'484, 20'227, 22'364, 20'192})
    if (step(delay))
      return false;
  if (!step(25'380) || guard.WaitingForRecovery())
    return false;

  // Disc 1 elevator, originals 748–753. Check that one large stall
  // cannot cause the early decision when the remaining fields are mild.
  guard.BeginScene();
  step(16'683);
  step(50'050, 3);
  for (const auto delay : {19'500, 39'300, 17'100, 21'400, 22'800})
    if (step(delay))
      return false;
  if (!step(21'500) || guard.WaitingForRecovery())
    return false;
  guard.BeginScene();
  step(16'683);
  step(50'050, 3);
  for (unsigned i = 0; i < 11; ++i)
    if (step(i == 1 ? 90'000 : 18'100))
      return false;

  // Invalidate an earlier change of cadence on a pause, stream break,
  // two-field interval or scene boundary, even if pressure follows it.
  for (unsigned boundary = 0; boundary < 4; ++boundary)
  {
    guard.BeginScene();
    step(16'683);
    step(50'050, 3);
    if (boundary == 0)
      step(100'001);
    else if (boundary == 1)
      step(16'683, 1, false);
    else if (boundary == 2)
      step(33'367, 2);
    else
      guard.BeginScene();
    for (unsigned i = 0; i < 11; ++i)
      if (step(26'000))
        return false;
  }

  // At 19.5 ms per field the 12-sample test never spends 40 ms
  // after dropping a hitch. Sixteen uninterrupted samples do.
  guard.BeginScene();
  step(16'683);
  for (unsigned i = 0; i < 15; ++i)
    if (step(19'500))
      return false;
  if (!step(19'500) || guard.WaitingForRecovery())
    return false;

  // Each 16-field window with a catch-up interval stays below reserve.
  guard.BeginScene();
  for (unsigned i = 0; i < 64; ++i)
    if (step(i % 16 == 0 ? 12'000 : 19'500))
      return false;

  // Two hitches can exceed the reserve without sustained pressure.
  guard.BeginScene();
  for (unsigned i = 0; i < 32; ++i)
    if (step(i == 13 || i == 16 ? 85'000 : 16'683))
      return false;
  for (unsigned boundary = 0; boundary < 4; ++boundary)
  {
    guard.BeginScene();
    for (unsigned i = 0; i < 12; ++i)
      if (step(23'000))
        return false;
    if (boundary == 0 && step(33'367, 2))
      return false;
    if (boundary == 1 && step(100'001))
      return false;
    if (boundary == 2 && step(16'683, 1, false))
      return false;
    if (boundary == 3)
      guard.BeginScene();
    for (unsigned i = 0; i < 11; ++i)
      if (step(23'000))
        return false;
  }
  return true;
}
static_assert(CutsceneFieldPressure());

constexpr bool CutsceneRestartClock()
{
  twin_snakes::CutsceneCapturePressure guard;
  constexpr auto field = twin_snakes::ThreeFieldPoseTicks / 3;
  std::uint64_t us = 1, tick = field;
  const auto step = [&](unsigned elapsed, unsigned fields = 1) {
    us += elapsed;
    tick += field * fields;
    guard.Observe(false, us, tick);
    return guard.RestartReady();
  };
  if (!guard.RestartReady())
    return false;
  guard.Observe(true, us, tick);
  guard.HoldRestart();
  if (guard.RestartReady())
    return false;

  // Elevator originals 1165-1174 crossed the tolerance once during
  // catch-up, then lost another 91 ms over the following eight originals.
  constexpr unsigned gaps[] = {27'350, 46'243, 12'160, 27'077, 50'327,
                               13'971, 41'886, 26'432, 30'369, 44'683};
  constexpr unsigned lengths[] = {2, 3, 1, 2, 3, 1, 2, 2, 2, 2};
  for (unsigned i = 0; i < 10; ++i)
    if (step(gaps[i], lengths[i]))
      return false;

  guard.HoldRestart();
  // Three-field steps give exact microseconds at the tolerance boundary.
  for (unsigned i = 0; i < 7; ++i)
    if (step(50'050, 3))
      return false;
  if (step(54'050, 3) || step(50'050, 3) || !step(50'050, 3) ||
      step(50'051, 3) || step(50'049, 3) || step(50'050, 3) || !step(50'050, 3))
    return false;
  guard.HoldRestart();
  for (unsigned i = 0; i < 16; ++i)
    if (step(15'000))
      return false;

  for (unsigned boundary = 0; boundary < 3; ++boundary)
  {
    if (step(boundary == 0 ? 100'001 : 16'683, boundary == 0 ? 1 : (boundary == 1 ? 0 : 4)))
      return false;
    for (unsigned i = 0; i < 7; ++i)
      if (step(i % 2 ? 33'367 : 16'683, i % 2 ? 2 : 1))
        return false;
    if (step(33'367, 2) || step(16'683) || !step(33'367, 2))
      return false;
  }
  if (step(0) || step(16'683))
    return false;
  guard.Observe(true, us + 16'683, tick + field);
  if (!guard.RestartReady())
    return false;
  guard.HoldRestart();
  guard.BeginScene();
  return guard.RestartReady();
}
static_assert(CutsceneRestartClock());

constexpr bool MixedCutscenePressure()
{
  twin_snakes::CutsceneCapturePressure guard;
  std::uint64_t us = 0, tick = 0;
  const auto step = [&](unsigned elapsed, unsigned fields, bool recording = true) {
    us += elapsed;
    tick += fields * (twin_snakes::ThreeFieldPoseTicks / 3);
    return guard.Observe(recording, us, tick);
  };
  // Disc 1 elevator, originals 1160–1167.
  step(1, 1);
  for (const auto elapsed : {35'315, 32'765, 37'562, 42'612, 40'660, 43'559})
    if (step(elapsed, 2))
      return false;
  if (step(61'187, 3) || !step(27'068, 1) || guard.WaitingForRecovery())
    return false;

  // Disc 1 elevator, originals 1134–1149. Small late intervals span
  // several cadence changes without filling the short window.
  constexpr unsigned elapsed_us[] = {18'688, 36'108, 47'486, 40'919, 39'715, 28'788,
                                     29'840, 53'446, 17'076, 37'388, 55'327, 17'546,
                                     43'755, 32'768, 35'162, 41'694};
  constexpr unsigned fields[] = {1, 2, 2, 2, 2, 2, 2, 3, 1, 2, 3, 1, 2, 2, 2, 2};
  for (unsigned variant = 0; variant < 5; ++variant)
  {
    guard.BeginScene();
    step(1, 1);
    for (unsigned i = 0; i < 16; ++i)
    {
      if (i == 8 && variant == 1)
        guard.BeginScene();
      const auto elapsed = i == 8 && variant == 2 ? 100'001 :
                           i == 15 && variant == 3 ? 28'000 : elapsed_us[i];
      const bool recording = !(i == 8 && variant == 4);
      if (step(elapsed, fields[i], recording) != (variant == 0 && i == 15))
        return false;
    }
  }

  // Slide out an on-time sample. Seven intervals at 39,080 us are
  // just below the 40 ms reserve after discarding the largest delay.
  guard.BeginScene();
  step(1, 1);
  if (step(33'367, 2))
    return false;
  for (unsigned i = 0; i < 7; ++i)
    if (step(39'080, 2))
      return false;
  if (step(40'000, 2) || !step(39'100, 2))
    return false;

  // A catch-up field cancels debt, and isolated stalls do not qualify.
  guard.BeginScene();
  step(1, 1);
  for (unsigned i = 0; i < 6; ++i)
    if (step(40'000, 2))
      return false;
  if (step(58'000, 3) || step(1'000, 1))
    return false;
  for (unsigned boundary = 0; boundary < 5; ++boundary)
  {
    guard.BeginScene();
    step(1, 1);
    for (unsigned i = 0; i < 7; ++i)
      if (step(43'000, 2))
        return false;
    if (boundary == 0)
      step(100'001, 2);
    else if (boundary == 1)
      step(33'367, 2, false);
    else if (boundary == 2)
      step(33'367, 0);
    else if (boundary == 3)
      step(66'733, 4);
    else
      guard.BeginScene();
    for (unsigned i = 0; i < 7; ++i)
      if (step(43'000, 2))
        return false;
  }
  guard.BeginScene();
  for (unsigned i = 0; i < 32; ++i)
    if (step(i % 5 == 0 ? 95'000 : 33'367, 2))
      return false;
  return true;
}
static_assert(MixedCutscenePressure());

constexpr bool LimitsOnlySustainedCutscenePressure()
{
  using twin_snakes::ThreeFieldPoseTicks;
  twin_snakes::CutsceneCapturePressure guard;
  std::uint64_t host = 0;
  std::uint64_t tick = 0;
  const auto record = [&](unsigned elapsed, unsigned fields = 3, bool active = true) {
    host += elapsed;
    tick += fields * (ThreeFieldPoseTicks / 3);
    return guard.Observe(active, host, tick);
  };
  if (record(1) || record(50'050) || record(180'000) || record(50'050) || record(50'050))
    return false;

  const auto slow_start = [&] { return record(60'000) || record(60'000) || record(60'000); };
  if (slow_start() || record(60'000, 3, false) || record(60'000) || slow_start())
    return false;
  if (record(60'000, 4) || slow_start())
    return false;
  tick = 0;
  if (record(60'000) || slow_start() || !record(60'000) || !guard.WaitingForRecovery())
    return false;

  // A pair of short intervals separated by a long one cannot reopen the recorder.
  const auto waiting = [&](unsigned fields) {
    return !record(fields * 16'683, fields, false) && guard.WaitingForRecovery();
  };
  return waiting(4) && waiting(2) && waiting(4) && waiting(2) && waiting(3) && waiting(1) &&
         !record(16'683, 1, false) && !guard.WaitingForRecovery();
}
static_assert(LimitsOnlySustainedCutscenePressure());

constexpr bool CutscenePressureIsSceneLocal()
{
  twin_snakes::CutsceneCapturePressure guard;
  unsigned frame = 0;
  const auto sample = [&](bool recording) {
    ++frame;
    return guard.Observe(recording, frame * 60'000, frame * twin_snakes::ThreeFieldPoseTicks);
  };
  for (unsigned i = 0; i < 5; ++i)
    if (sample(true) != (i == 4))
      return false;
  // Retirement alone must preserve the hold while the same long cadence persists.
  if (sample(false) || !guard.WaitingForRecovery())
    return false;
  guard.BeginScene();
  if (sample(false) || guard.WaitingForRecovery())
    return false;
  // A second boundary during a partial window must discard those samples too.
  if (sample(true) || sample(true) || sample(true))
    return false;
  guard.BeginScene();
  for (unsigned i = 0; i < 5; ++i)
    if (sample(true) != (i == 4))
      return false;
  return guard.WaitingForRecovery();
}
static_assert(CutscenePressureIsSceneLocal());

constexpr bool CutsceneThresholdMatchesSpeedGuard(std::uint64_t interval_us)
{
  twin_snakes::CutsceneCapturePressure guard;
  for (unsigned i = 0; i <= 4; ++i)
  {
    const bool retire = guard.Observe(true, i * interval_us, i * twin_snakes::ThreeFieldPoseTicks);
    const bool slow = 50'050 * 100 < interval_us * twin_snakes::GuestSpeedGuard::slow_percent;
    if (retire != (i == 4 && slow))
      return false;
  }
  return true;
}
static_assert(CutsceneThresholdMatchesSpeedGuard(53'817));
static_assert(CutsceneThresholdMatchesSpeedGuard(53'818));

constexpr bool RejectsUnpreparedMidpoints()
{
  using twin_snakes::PoseFramePlan;
  twin_snakes::PreparedPosePhase phase;
  constexpr PoseFramePlan half{2, PoseFramePlan::Midpoint};
  constexpr PoseFramePlan normal{3, 0};
  constexpr PoseFramePlan held{4, PoseFramePlan::ExtraLanes};
  phase.Prepare(8, true);
  if (phase.Consume(8, false, half) != true || phase.Consume(9, false, half))
    return false;
  phase.Prepare(10, true);
  if (phase.Consume(10, true, half) || phase.Consume(11, false, normal) != false)
    return false;
  phase.Prepare(12, true);
  if (phase.Consume(12, false, normal) || phase.Consume(13, false, held))
    return false;
  phase.Prepare(14, true);
  return !phase.Consume(15, false, half) && !phase.Consume(16, false, std::nullopt);
}
static_assert(RejectsUnpreparedMidpoints());

constexpr bool PublishesOnlyTheLastCopyForOneFramebuffer()
{
  using twin_snakes::PoseCopyBoundary;
  PoseCopyBoundary absent;
  PoseCopyBoundary single{1};
  PoseCopyBoundary repeated{2};
  PoseCopyBoundary separate{3};
  PoseCopyBoundary resized{2};
  constexpr PoseCopyBoundary::Target target{0x1000, 512, 448, 1024};
  const auto first = repeated.Observe(target);
  const auto last = repeated.Observe(target);
  separate.Observe(target);
  separate.Observe({0x2000, 512, 448, 1024});
  const auto split = separate.Observe(target);
  resized.Observe(target);
  const auto changed = resized.Observe({0x1000, 512, 224, 1024});
  return !absent.Observe(target).can_publish && single.Observe(target).can_publish &&
         !first.final && !first.can_publish && last.final && last.can_publish &&
         !repeated.Observe(target).can_publish && split.final && !split.can_publish &&
         changed.final && !changed.can_publish;
}

static_assert(PublishesOnlyTheLastCopyForOneFramebuffer());

constexpr bool PublishesTheSelectedCopyBeforeThePhaseEnds()
{
  using twin_snakes::PoseCopyBoundary;
  constexpr PoseCopyBoundary::Target selected{0x1000, 512, 448, 1024};
  constexpr PoseCopyBoundary::Target other{0x2000, 512, 448, 1024};
  PoseCopyBoundary first_selected{2, PoseCopyBoundary::Selection{1, selected}};
  PoseCopyBoundary last_selected{2, PoseCopyBoundary::Selection{2, selected}};
  PoseCopyBoundary wrong_order{2, PoseCopyBoundary::Selection{1, selected}};
  PoseCopyBoundary wrong_layout{2, PoseCopyBoundary::Selection{2, selected}};
  const auto first = first_selected.Observe(selected);
  const auto last = first_selected.Observe(other);
  const auto before_selected = last_selected.Observe(other);
  const auto last_selected_copy = last_selected.Observe(selected);
  const auto different = wrong_order.Observe(other);
  const auto late = wrong_order.Observe(selected);
  wrong_layout.Observe(other);
  const auto resized = wrong_layout.Observe({0x1000, 512, 224, 1024});
  return first.can_publish && !first.final && last.final && !last.can_publish &&
         !before_selected.can_publish && !before_selected.final && last_selected_copy.final &&
         last_selected_copy.can_publish &&
         !different.can_publish && late.final && !late.can_publish && resized.final &&
         !resized.can_publish;
}

static_assert(PublishesTheSelectedCopyBeforeThePhaseEnds());

constexpr bool SkipPosesAcrossClockJumps(bool protect, bool guest_jump)
{
  PoseFrameSchedule schedule({165'000, 40'000, false, false, protect});
  constexpr auto field = 16'667ull;
  schedule.Plan(0, 0, false);
  const auto last = schedule.Plan(field, field * 486, false);
  const auto host = field + (guest_jump ? field : 2'000'001);
  const auto tick = field * 486 + (guest_jump ? 2'000'000 * 486ull + 1 : field * 486);
  const auto jump = schedule.Plan(host, tick, false);
  const auto next = schedule.Plan(host + field, tick + field * 486, false);
  const auto deadline = ProjectOriginalDeadline(host + 40'000, 6'061, field + 40'000,
                                                tick / 486, field, false);
  return jump.slot == NextOriginalSlot(deadline, 40'000, 165'000, last.slot) &&
         jump.Excludes(1) && jump.Excludes(2) &&
         jump.HoldsLateInterval() == (protect && !guest_jump) &&
         next.slot > jump.slot && !next.Excludes(2);
}

static_assert(SkipPosesAcrossClockJumps(false, true));
static_assert(SkipPosesAcrossClockJumps(true, true));
static_assert(SkipPosesAcrossClockJumps(false, false));
static_assert(SkipPosesAcrossClockJumps(true, false));

constexpr bool CheckRepeatedCut(unsigned prior_fields, bool adjust, bool single, bool restore,
                                unsigned reserve, unsigned rate, bool repeat, bool expect_shift)
{
  constexpr std::uint64_t ticks = 8'108'100;
  PoseFrameSchedule control({rate, reserve, single, false, true});
  auto trial = control;
  for (unsigned i = 0; i <= prior_fields; ++i)
  {
    control.Plan(i * ticks / 486, i * ticks, false);
    trial.Plan(i * ticks / 486, i * ticks, false);
  }
  const auto tick = (prior_fields + 2) * ticks;
  const auto held = repeat ? std::optional{tick - ticks} : std::nullopt;
  const auto baseline = control.Plan(tick / 486, tick, restore, held);
  const auto cut = trial.Plan(tick / 486, tick, restore, held, adjust);
  if (cut.flags != baseline.flags || cut.slot + expect_shift != baseline.slot)
    return false;
  if (expect_shift && (!cut.HoldsRepeatedOriginal() || !cut.Excludes(1) || !cut.Excludes(2)))
    return false;
  const auto next = tick + ticks;
  const auto normal = control.Plan(next / 486, next, false);
  const auto resumed = trial.Plan(next / 486, next, false);
  return normal.slot == resumed.slot &&
         (!expect_shift || (normal.slot == baseline.slot + 2 && resumed.slot == cut.slot + 3 &&
                            !resumed.Excludes(1) && !resumed.Excludes(2)));
}

static_assert(CheckRepeatedCut(4, true, false, false, 40'000, 165'003, true, true));
static_assert(CheckRepeatedCut(3, true, false, false, 40'000, 165'003, true, false));
static_assert(CheckRepeatedCut(4, false, false, false, 40'000, 165'003, true, false));
static_assert(CheckRepeatedCut(4, true, false, false, 40'000, 165'003, false, false));
static_assert(CheckRepeatedCut(4, true, true, false, 40'000, 165'003, true, false));
static_assert(CheckRepeatedCut(4, true, false, true, 40'000, 165'003, true, false));
static_assert(CheckRepeatedCut(4, true, false, false, 30'000, 165'003, true, false));
static_assert(CheckRepeatedCut(4, true, false, false, 40'000, 119'880, true, false));

constexpr auto JitteredField(bool enabled, bool single, std::uint64_t host,
                             unsigned fields = 1, bool restored = false)
{
  PoseFrameSchedule schedule({165'003, 40'000, single, false, true, enabled});
  schedule.Plan(0, 0, false);
  schedule.Plan(16'683, 8'108'100, false);
  schedule.Plan(33'367, 16'216'200, false);
  return schedule.Plan(host, (2 + fields) * 8'108'100, restored);
}

static_assert(JitteredField(false, false, 64'044).slot == 10);
// A 30.677 ms host interval exceeds the one-refresh jitter budget.
static_assert(JitteredField(true, false, 64'044).slot == 10);
static_assert(JitteredField(true, false, 64'044).flags == 0);
static_assert(JitteredField(true, true, 64'044).slot == 10);
static_assert(JitteredField(true, false, 64'545).slot == 10);
static_assert(JitteredField(true, false, 64'044, 2).slot == 11);
static_assert(JitteredField(true, false, 64'044, 1, true).slot == 11);

using twin_snakes::RestartAdvanceSlots;
static_assert(RestartAdvanceSlots(0, 0, true) == 0);
static_assert(RestartAdvanceSlots(1, 0, true) == 0);
static_assert(RestartAdvanceSlots(2, 0, false) == 0);
static_assert(RestartAdvanceSlots(2, 14, true) == 2);
static_assert(RestartAdvanceSlots(3, 15, true) == 1);
static_assert(RestartAdvanceSlots(3, 16, true) == 0);

constexpr auto RestartField(bool restart, std::uint64_t rate = 165'003,
                            std::uint64_t reserve = 40'000, bool single = false,
                            unsigned fields = 1, bool restore = false, bool cut = false,
                            bool repeated = false, std::uint64_t source = 84'000,
                            unsigned allowance = 2)
{
  constexpr std::uint64_t field = 8'108'100;
  PoseFrameSchedule schedule({rate, reserve, single, false, true});
  schedule.Plan(0, 0, false);
  schedule.Plan(16'683, field, false);
  schedule.Plan(33'367, field * 2, false);
  return schedule.Plan(source, (2 + fields) * field, restore,
                       repeated ? std::optional{field * 2 + 1} : std::nullopt, cut, restart ? allowance : 0u);
}

static_assert(RestartField(false).slot == 13);
static_assert(RestartField(true).slot == 11);
static_assert(RestartField(true, 165'003, 39'999).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, true).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, false, 2).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, false, 0).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, false, 1, true).slot == 14);
static_assert(RestartField(true, 165'003, 40'000, false, 1, false, true).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, false, 1, false, false, true).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, false, 1, false, false, false, 95'000)
                  .HoldsLateInterval());

// Same delayed field, with one additional refresh available before the taper.
static_assert(RestartField(true, 165'003, 40'000, false, 1, false, false, false, 84'000, 3).slot == 10);
static_assert(RestartField(true, 165'003, 40'000, false, 1, false, true, false, 84'000, 3).slot == 13);
static_assert(RestartField(true, 165'003, 40'000, false, 1, false, false, true, 84'000, 3).slot == 13);

// A half-rate 240 Hz preview uses a 120 Hz schedule. Every planned
// original and midpoint must still land on an actual refresh boundary.
bool CheckHalfRateGrid()
{
  for (const auto rate : {119'880u, 120'000u, 120'003u})
  {
    PoseFrameSchedule schedule({rate, 40'000, true, true, true});
    std::uint64_t last = 0;
    unsigned doubled = 0;
    for (std::uint64_t i = 0; i <= 36'000; ++i)
    {
      const auto ticks = i * 8'108'100;
      const auto source = ticks / 486;
      const auto plan = schedule.Plan(source, ticks, false);
      const auto deadline = RefreshSlotDeadline(40'000, rate, plan.slot);
      if (deadline != RefreshSlotDeadline(40'000, rate * 2, plan.slot * 2) ||
          deadline < source + 31'000 || deadline > source + 45'000 ||
          (i && plan.slot <= last))
        return false;
      if (i && plan.slot == last + 2)
      {
        ++doubled;
        if (plan.Excludes(1) || RefreshSlotDeadline(40'000, rate, last + 1) !=
                                    RefreshSlotDeadline(40'000, rate * 2, 2 * (last + 1)))
          return false;
      }
      last = plan.slot;
    }
    if (doubled < 35'900)
      return false;
  }
  return true;
}

constexpr bool SteadyReserveOptIn()
{
  constexpr std::uint64_t field = 8'108'100;
  for (auto config : {PoseFrameSchedule::Config{165'003, 40'000, true, true, true},
                      PoseFrameSchedule::Config{165'003, 40'000, false, false, false},
                      PoseFrameSchedule::Config{165'003, 40'000, false, false, true, true},
                      PoseFrameSchedule::Config{165'003, 32'000, false, false, true}})
  {
    PoseFrameSchedule control(config);
    config.trim_steady_reserve = true;
    PoseFrameSchedule trial(config);
    for (unsigned i = 0; i < 100; ++i)
    {
      const auto tick = i * field;
      const auto original = control.Plan(tick / 486, tick, false);
      const auto adjusted = trial.Plan(tick / 486, tick, false);
      if (adjusted.slot != original.slot || adjusted.flags != original.flags)
        return false;
    }
  }
  return true;
}
static_assert(SteadyReserveOptIn());

bool CheckSteadyReserve()
{
  constexpr std::uint64_t field = 8'108'100;
  for (const auto rate : {120'000u, 144'000u, 165'003u, 180'000u, 240'000u})
  {
    PoseFrameSchedule control({rate, 40'000, false, false, true});
    PoseFrameSchedule trial({rate, 40'000, false, false, true, false, true});
    const bool enabled = rate >= 144'000 && rate <= 180'000;
    std::uint64_t previous = 0;
    unsigned advanced = 0;
    for (unsigned i = 0; i < 3600; ++i)
    {
      const auto tick = (i + (i >= 120 ? 2ull : 0ull)) * field;
      const auto source = tick / 486;
      const auto repeated = i == 480 ? std::optional<std::uint64_t>{tick - 1} : std::nullopt;
      const unsigned restart = i == 600 ? 2 : 0;
      const auto plan = control.Plan(source, tick, i == 240, repeated, i == 360, restart);
      const auto adjusted = trial.Plan(source, tick, i == 240, repeated, i == 360, restart);
      if ((i && adjusted.slot <= previous) || adjusted.slot > plan.slot ||
          plan.slot - adjusted.slot > 1)
        return false;
      if (adjusted.slot != plan.slot)
      {
        if (!enabled || i < 32 || (i >= 120 && i < 152) || (i >= 240 && i < 272) ||
            (i >= 360 && i < 392) ||
            (i >= 480 && i < 512) || (i >= 600 && i < 632) || adjusted.slot - previous < 2 ||
            RefreshSlotDeadline(40'000, rate, adjusted.slot) < source + 25'000)
          return false;
        if (adjusted.slot - previous == 2 && !adjusted.Excludes(1))
          return false;
        ++advanced;
      }
      previous = adjusted.slot;
    }
    if (enabled && advanced < 3390)
      return false;
  }
  return true;
}

static_assert(RestartAdvanceSlots(1, 0, true, true) == 0);
static_assert(RestartAdvanceSlots(2, 0, false, true) == 0);
static_assert(RestartAdvanceSlots(2, 13, true, true) == 3);
static_assert(RestartAdvanceSlots(2, 14, true, true) == 2);
static_assert(RestartAdvanceSlots(2, 15, true, true) == 1);
static_assert(RestartAdvanceSlots(2, 16, true, true) == 0);

bool CheckRestartReserve(bool deep)
{
  constexpr std::uint64_t field = 8'108'100;
  bool used_third = false;
  for (const auto rate : {119'880u, 120'000u, 144'000u, 165'003u, 180'000u, 240'000u})
  {
    for (unsigned delayed = 3; delayed <= 16; ++delayed)
    {
      PoseFrameSchedule baseline({rate, 40'000, false, false, true});
      auto trial = baseline;
      std::uint64_t previous = 0, previous_baseline = 0;
      for (unsigned i = 0; i < 48; ++i)
      {
        const auto tick = i * field;
        const auto source = tick / 486 + (i >= delayed ? 30'000 : 0) + (i > delayed ? 13'000 : 0);
        const auto original = baseline.Plan(source, tick, false);
        const auto budget = RestartAdvanceSlots(2, i, true, deep);
        const bool extended = budget == 3 && rate >= 144'000 && rate <= 180'000;
        const auto minimum = extended ? 2 * ((1'000'000'000ull + rate - 1) / rate) : 20'000;
        const auto adjusted = trial.Plan(source, tick, false, {}, false, budget);
        if ((i && adjusted.slot <= previous) || adjusted.slot > original.slot ||
            original.slot - adjusted.slot > budget ||
            RefreshSlotDeadline(40'000, rate, adjusted.slot) < source + minimum)
          return false;
        if (original.slot - adjusted.slot == 3)
        {
          if (!extended)
            return false;
          used_third = true;
        }
        if ((rate < 120'000 || rate > 180'000 || i >= 16) && adjusted.slot != original.slot)
          return false;
        if (i == 16 && adjusted.slot - previous > original.slot - previous_baseline + 1)
          return false;
        previous_baseline = original.slot;
        previous = adjusted.slot;
      }
    }
  }
  return used_third == deep;
}

constexpr auto SmallPublicationDelay(bool enabled, std::uint64_t host)
{
  PoseFrameSchedule schedule({165'003, 40'000, false, false, true, enabled});
  for (std::uint64_t field = 0; field < 12; ++field)
  {
    const auto tick = field * 8'108'100;
    const auto offset = field < 2 ? field * 3'000 : 6'000;
    schedule.Plan((tick + 243) / 486 + offset, tick, false);
  }
  return schedule.Plan(host, 12 * 8'108'100, false);
}

static_assert(SmallPublicationDelay(false, 209'117).slot == 34);
static_assert(SmallPublicationDelay(true, 209'117).slot == 33);
static_assert(SmallPublicationDelay(true, 209'117).flags == 0);
// Advancing here would leave less than 30 ms for the workers.
static_assert(SmallPublicationDelay(true, 210'100).slot == 34);

constexpr bool ConsecutiveDelaysKeepOriginalSlots(std::uint64_t previous_us)
{
  PoseFrameSchedule schedule({165'003, 40'000, false, false, true, true});
  schedule.Plan(0, 0, false);
  schedule.Plan(16'683, 8'108'100, false);
  const auto previous = schedule.Plan(previous_us, 16'216'200, false);
  const auto first = schedule.Plan(64'044, 24'324'300, false);
  const auto second = schedule.Plan(88'841, 32'432'400, false);
  return previous.slot == 6 && first.slot == 10 && second.slot == 14;
}

static_assert(ConsecutiveDelaysKeepOriginalSlots(36'390));
// A 17.76 ms field still passes the speed guard. Borrowing after it
// turned the next two four-slot intervals into three and five.
static_assert(ConsecutiveDelaysKeepOriginalSlots(34'443));

constexpr bool SamplePreviewTrace()
{
  twin_snakes::PreviewTraceSampler quiet(true), audit(false);
  for (unsigned i = 0; i < 514; ++i)
  {
    if (!audit.ShouldTrace() || quiet.ShouldTrace() != (i == 0 || i == 256 || i == 512))
      return false;
  }
  return true;
}

static_assert(SamplePreviewTrace());

using twin_snakes::CanCombineEfbRows;
static_assert(!twin_snakes::CanStartPoseCapture(3, 1, 0));
static_assert(twin_snakes::CanStartPoseCapture(3, 3, 0));
static_assert(twin_snakes::CanStartPoseCapture(3, 1, 2));
static_assert(twin_snakes::CanStartPoseCapture(3, 2, 1));
static_assert(!twin_snakes::CanStartPoseCapture(3, 3, 3));
static_assert(!twin_snakes::CanStartPoseCapture(3, 1, 1));
static_assert(twin_snakes::CanStartPoseCapture(1, 1, 0));
static_assert(!twin_snakes::CanStartPoseCapture(1, 1, 1));
static_assert(CanCombineEfbRows(0x146660, 1024, 1024, 448, 0x01800000));
static_assert(CanCombineEfbRows(16, 8, 8, 2, 32));
static_assert(!CanCombineEfbRows(17, 8, 8, 2, 32));
static_assert(!CanCombineEfbRows(0, 8, 9, 2, 32));
static_assert(!CanCombineEfbRows(0, 8, 7, 2, 32));
static_assert(!CanCombineEfbRows(0, 0, 0, 2, 32));
static_assert(!CanCombineEfbRows(0, 8, 8, 0, 32));
static_assert(!CanCombineEfbRows(0, 8, 8, 1, 32));
static_assert(!CanCombineEfbRows(0x80000000, 8, 8, 2, 0x01800000));
static_assert(!CanCombineEfbRows(0, 65536, 65536, 65536, 0x01800000));
static_assert(!CanCombineEfbRows(0xfffffff0, 8, 8, 3, 0xffffffff));

using twin_snakes::CanTransferFirstCapture;
static_assert(CanTransferFirstCapture(nullptr, "stream", true, true, true));
static_assert(!CanTransferFirstCapture("file", "stream", true, true, true));
static_assert(!CanTransferFirstCapture(nullptr, nullptr, true, true, true));
static_assert(!CanTransferFirstCapture(nullptr, "", true, true, true));
static_assert(!CanTransferFirstCapture(nullptr, "stream", false, true, true));
static_assert(!CanTransferFirstCapture(nullptr, "stream", true, false, true));
static_assert(!CanTransferFirstCapture(nullptr, "stream", true, true, false));

using twin_snakes::ShouldDrainPresentedPacket;
static_assert(ShouldDrainPresentedPacket(42, 42, true, true, false));
static_assert(!ShouldDrainPresentedPacket(std::nullopt, 42, true, true, false));
static_assert(!ShouldDrainPresentedPacket(41, 42, true, true, false));
static_assert(!ShouldDrainPresentedPacket(42, 42, false, true, false));
static_assert(!ShouldDrainPresentedPacket(42, 42, true, false, false));
static_assert(!ShouldDrainPresentedPacket(42, 42, true, true, true));

constexpr bool CheckPoseCopySources()
{
  using Source = twin_snakes::PoseCopySource;
  using twin_snakes::SelectPoseCopySource;
  for (const bool deferred : {false, true})
  {
    if (SelectPoseCopySource(true, true, deferred) != Source::SharedTexture ||
        SelectPoseCopySource(true, false, deferred) != Source::SharedTexture ||
        SelectPoseCopySource(false, false, deferred) != Source::GuestMemory)
      return false;
  }
  return SelectPoseCopySource(false, true, false) == Source::Readback &&
         SelectPoseCopySource(false, true, true) == Source::Omit;
}
static_assert(CheckPoseCopySources());

constexpr bool CheckEmptyPosePackets()
{
  struct Record
  {
    std::uint64_t value, flags;
  };
  using twin_snakes::EmptyPosePacket;
  using twin_snakes::PoseCopyCount;
  const auto empty = PoseCopyCount(42, std::optional{Record{42, 0}});
  return EmptyPosePacket(empty, false, 0, 0, 0) &&
         !EmptyPosePacket(std::nullopt, false, 0, 0, 0) &&
         !EmptyPosePacket(1, false, 0, 0, 0) &&
         !EmptyPosePacket(empty, true, 0, 0, 0) &&
         !EmptyPosePacket(empty, false, 0, 0, 4) &&
         !PoseCopyCount(42, std::optional<Record>{}) &&
         !PoseCopyCount(42, std::optional{Record{41, 0}}) &&
         !PoseCopyCount(42, std::optional{Record{42, 256}}) &&
         PoseCopyCount(42, std::optional{Record{42, 255}}) == 255u;
}

static_assert(CheckEmptyPosePackets());

constexpr bool MatchPresentedCopy()
{
  using Target = twin_snakes::PoseCopyBoundary::Target;
  constexpr Target a{0x1000, 512, 448, 1024};
  constexpr Target b{0x2000, 512, 448, 1024};
  constexpr Target other_stride{0x1000, 512, 448, 2048};
  twin_snakes::PresentedPoseCopies copies;
  if (copies.SingleCopy())
    return false;
  copies.Add(a);
  if (!copies.SingleCopy() || !copies.SingleCopy()->Matches(a) || copies.Select(a, 1))
    return false;
  copies.Add(b);
  if (copies.SingleCopy() || copies.Select(a, 2)->ordinal != 1 || copies.Select(b, 2)->ordinal != 2 ||
      copies.Select(other_stride, 2) || copies.Select(a, 3) ||
      copies.Select({0x3000, 512, 448, 1024}, 2))
    return false;
  using History = twin_snakes::PresentedPoseCopies;
  History repeated;
  repeated.Add(a);
  if (repeated.RepeatedDisplay(a, 1))
    return false;
  repeated.Add(a);
  const auto marker = repeated.RepeatedDisplay(a, 2);
  if (!History::IsRepeatedDisplay(marker, 2) || History::IsRepeatedDisplay(marker, 3) ||
      History::Decode(marker, 2) || repeated.RepeatedDisplay(b, 2) ||
      repeated.RepeatedDisplay(other_stride, 2) || repeated.RepeatedDisplay(a, 3) ||
      copies.RepeatedDisplay(a, 2) || History::IsRepeatedDisplay(0, 2))
    return false;
  for (unsigned i = 2; i < 8; ++i)
    repeated.Add(a);
  if (!History::IsRepeatedDisplay(repeated.RepeatedDisplay(a, 8), 8))
    return false;
  repeated.Add(a);
  if (repeated.RepeatedDisplay(a, 8) || repeated.RepeatedDisplay(a, 9))
    return false;
  const auto ab = History::DisplayPair(a, b);
  const auto ba = History::DisplayPair(b, a);
  if (!History::Alternates(ab, ba) || !History::Alternates(ba, ab) ||
      History::Alternates(ab, ab) || History::Alternates(ab, 0) ||
      History::DisplayPair(a, a) || History::DisplayPair(b, other_stride) ||
      History::DisplayPair({0x02000000, 512, 448, 1024}, b) || History::Decode(ab, 2))
    return false;
  const auto encoded = History::Encode(copies.Select(b, 2));
  const auto decoded = History::Decode(encoded, 2);
  if (!decoded || decoded->ordinal != 2 || !decoded->target.Matches(b) ||
      History::Decode(encoded, 1) || History::Decode(encoded, 9) || History::Decode(0, 2) ||
      History::Encode(std::nullopt) || History::Encode(History::Selection{1, other_stride}))
    return false;
  copies.Add(other_stride);
  if (copies.Select(a, 3) || copies.Select(other_stride, 3) || !copies.Select(b, 3))
    return false;
  copies.Add(b);
  if (copies.Select(b, 4))
    return false;
  copies = {};
  copies.Add(a);
  for (unsigned i = 1; i < 8; ++i)
    copies.Add(b);
  if (!copies.Select(a, 8))
    return false;
  copies.Add(b);
  return !copies.Select(a, 8) && !copies.Select(a, 9);
}

static_assert(MatchPresentedCopy());

using twin_snakes::PublishedCommands;
static_assert(PublishedCommands::ReserveSize(0) == 0);
static_assert(PublishedCommands::ReserveSize(65536) == 65536);
static_assert(PublishedCommands::ReserveSize(65537) == 131072);
static_assert(PublishedCommands::ReserveSize(1'505'464) == 23 * 65536);
static_assert(PublishedCommands::ReserveSize(PublishedCommands::limit) == PublishedCommands::limit);
static_assert(PublishedCommands::ReserveSize(SIZE_MAX) == SIZE_MAX);

static_assert(PublishedCommands::NextFrameSize(0) == 0);
static_assert(PublishedCommands::NextFrameSize(1) == 4096);
static_assert(PublishedCommands::NextFrameSize(65536) == 65536 + 4096);
static_assert(PublishedCommands::NextFrameSize(1'441'792) == 1'441'792 + 32768);
static_assert(PublishedCommands::NextFrameSize(PublishedCommands::limit - 1) ==
              PublishedCommands::limit);
static_assert(PublishedCommands::NextFrameSize(PublishedCommands::limit + 1) ==
              PublishedCommands::limit + 1);
static_assert(PublishedCommands::NextFrameSize(SIZE_MAX) == SIZE_MAX);

bool CheckPublishedCommands()
{
  PublishedCommands pool;
  PublishedCommands::Buffer next, smaller(128, 1), large(4096, 2);
  if (pool.Take(next))
    return false;

  const auto* storage = large.data();
  pool.Return(large);
  pool.Return(smaller);
  if (!large.empty() || smaller.size() != 128 || pool.Take(smaller))
    return false;
  if (!pool.Take(next) || !next.empty() || pool.Take(large))
    return false;
  next.push_back(3);
  if (next.data() != storage || next.front() != 3)
    return false;

  // A drained backlog cannot grow the spare queue. The smaller allocation
  // returns to the publisher, which can free it after releasing the lock.
  const auto small_capacity = smaller.capacity();
  pool.Return(smaller);
  pool.Return(next);
  if (next.capacity() != small_capacity || !next.empty())
    return false;
  PublishedCommands::Buffer oversized(PublishedCommands::limit + 1);
  pool.Return(oversized);
  if (oversized.empty() || !pool.Take(large) || !large.empty())
    return false;
  large.push_back(4);
  if (large.data() != storage || pool.Take(smaller))
    return false;

  // A failed stream relinquishes its spare under the writer lock. A new
  // capture must never see it, even before the discarded pool is destroyed.
  pool.Return(large);
  PublishedCommands discarded;
  std::swap(discarded, pool);
  if (pool.Take(large) || !discarded.Take(large) || large.data() != storage)
    return false;
  large.push_back(5);
  pool.Return(large);
  if (!pool.Take(large) || !large.empty())
    return false;
  large.push_back(6);
  return large.data() == storage && large.front() == 6;
}

bool CheckShadowWarmup()
{
  using Warmup = twin_snakes::CaptureShadowWarmup;
  constexpr auto size = Warmup::capacity;
  for (unsigned frames : {1u, 32u, 48u})
  {
    Warmup warmup;
    for (unsigned i = 0; i < frames; ++i)
      warmup.Advance();
    std::vector<std::uint8_t> ram;
    if (warmup.Take(ram, size) != (frames == 1 ? Warmup::chunk : size) || ram.size() != size)
      return false;
    for (auto byte : ram)
      if (byte)
        return false;
    std::vector<std::uint8_t> second;
    warmup.Advance();
    if (warmup.Take(second, size) || !second.empty())
      return false;
  }

  Warmup mismatch, retained, cold;
  mismatch.Advance();
  retained.Advance();
  std::vector<std::uint8_t> empty, existing(16, 42);
  return !cold.Take(empty, size) && !mismatch.Take(empty, size / 2) && empty.empty() &&
         !retained.Take(existing, size) && existing == std::vector<std::uint8_t>(16, 42);
}

bool CheckCaptureShadow()
{
  using twin_snakes::ResetCaptureShadow;
  std::vector<std::uint8_t> ram, other(64);
  unsigned visits = 0;
  const auto clear_written = [&] {
    ++visits;
    if (!ram.empty())
      ram.back() = 0;
  };
  if (ResetCaptureShadow(ram, 64, nullptr, 0, clear_written) || ram != other)
    return false;
  ram.back() = 42;
  if (!ResetCaptureShadow(ram, 64, ram.data(), 64, clear_written) || ram != other || visits != 1)
    return false;

  // Missing tracking, a different allocation and stale sizes require full
  // initialization, even for changes that fit the reserved storage.
  ram.reserve(128);
  const auto full_reset = [&](std::size_t size, const std::uint8_t* base, std::size_t tracked) {
    ram.front() = 42;
    return !ResetCaptureShadow(ram, size, base, tracked, clear_written) &&
           ram == std::vector<std::uint8_t>(size) && visits == 1;
  };
  return full_reset(64, nullptr, 64) && full_reset(64, other.data(), 64) &&
         full_reset(64, ram.data(), 32) && full_reset(32, ram.data(), 32) &&
         full_reset(128, ram.data(), 32) && full_reset(0, ram.data(), 0);
}

static_assert(!twin_snakes::PacePoseReplay(0, 0));
static_assert(!twin_snakes::PacePoseReplay(1, 0));
static_assert(twin_snakes::PacePoseReplay(2, 0));
static_assert(twin_snakes::PacePoseReplay(4, 11));
static_assert(!twin_snakes::PacePoseReplay(4, 12));

bool CheckReplayPolling()
{
  using namespace std::chrono_literals;
  auto elapsed = 0us;
  const auto now = [&] { return elapsed; };
  const auto sleep = [&](auto delay) { elapsed += delay; };
  twin_snakes::PollPoseReplay([] { return false; }, now, sleep);
  if (elapsed != 0us)
    return false;
  twin_snakes::PollPoseReplay([&] { return elapsed < 750us; }, now, sleep);
  if (elapsed != 750us)
    return false;
  // Account for time inside the query and truncate the last sleep.
  elapsed = 0us;
  twin_snakes::PollPoseReplay([&] {
    if (elapsed == 0us)
      elapsed += 99us;
    return true;
  }, now, sleep);
  return elapsed == 16ms;
}

#ifdef _WIN32
static bool CheckPreviewFallback()
{
  struct Chain
  {
    HRESULT first;
    unsigned calls = 0;
    UINT interval = 0;
    UINT flags = 0;
    HRESULT Present(UINT sync, UINT options)
    {
      interval = sync;
      flags = options;
      return ++calls == 1 ? first : DXGI_ERROR_DEVICE_REMOVED;
    }
  };
  for (const auto error : {DXGI_ERROR_INVALID_CALL, DXGI_ERROR_UNSUPPORTED})
  {
    DXGI_SWAP_CHAIN_DESC1 desc{};
    desc.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
    auto mode = waiting;
    unsigned calls = 0;
    const HRESULT result = twin_snakes::CreatePreviewChain(mode, desc,
        [&](const DXGI_SWAP_CHAIN_DESC1& config) -> HRESULT {
          const UINT expected = desc.Flags | (calls == 0 ? waiting.swap_chain_flags : 0u);
          if (config.Flags != expected)
            return E_FAIL;
          return ++calls == 1 ? error : S_OK;
        });
    if (result != S_OK || calls != 2 || !IsSynchronized(mode) || mode.swap_chain_flags)
      return false;
    for (unsigned lane = 0; lane < 3; ++lane)
    {
      mode = variable_mode;
      Chain chain{error};
      if (twin_snakes::PresentPreviewFrame(chain, mode, lane) != DXGI_ERROR_DEVICE_REMOVED ||
          chain.calls != 2 || chain.interval != 1 || !IsSynchronized(mode) ||
          chain.flags != (lane ? DXGI_PRESENT_DO_NOT_WAIT : 0u) || mode.swap_chain_flags)
        return false;
      Chain fixed{error};
      if (twin_snakes::PresentPreviewFrame(fixed, mode, lane) != error || fixed.calls != 1)
        return false;
    }
  }
  DXGI_SWAP_CHAIN_DESC1 triple{};
  triple.BufferCount = 3;
  triple.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
  for (const HRESULT error : {DXGI_ERROR_INVALID_CALL, DXGI_ERROR_UNSUPPORTED, E_OUTOFMEMORY})
  {
    auto mode = variable_mode;
    unsigned calls = 0;
    const HRESULT result = twin_snakes::CreatePreviewChain(mode, triple,
        [&](const DXGI_SWAP_CHAIN_DESC1& config) -> HRESULT {
          if (config.BufferCount != (calls ? 2u : 3u) ||
              config.Flags != (triple.Flags | variable_mode.swap_chain_flags))
            return E_FAIL;
          return ++calls == 1 ? error : S_OK;
        });
    if (result != S_OK || calls != 2 || mode.swap_chain_flags != variable_mode.swap_chain_flags)
      return false;
  }
  auto active = variable_mode;
  unsigned attempts = 0;
  const HRESULT lost = twin_snakes::CreatePreviewChain(active, triple, [&](const auto&) {
    ++attempts;
    return DXGI_ERROR_DEVICE_REMOVED;
  });
  if (lost != DXGI_ERROR_DEVICE_REMOVED || attempts != 1 ||
      active.present_flags != variable_mode.present_flags)
    return false;
  for (const HRESULT status : {S_OK, DXGI_STATUS_OCCLUDED, DXGI_ERROR_WAS_STILL_DRAWING,
                               DXGI_ERROR_DEVICE_REMOVED, DXGI_ERROR_DEVICE_RESET})
  {
    auto mode = variable_mode;
    Chain chain{status};
    if (twin_snakes::PresentPreviewFrame(chain, mode, 1) != status || chain.calls != 1 ||
        chain.interval != 0 || chain.flags != PreviewPresentFlags(variable_mode, 1) ||
        mode.present_flags != variable_mode.present_flags)
      return false;
  }
  return true;
}

static bool CheckDisplayProbe()
{
  using Probe = twin_snakes::PreviewDisplayProbe<DWORD>;
  Probe probe([](const char* name) noexcept -> DWORD {
    return name[0] == 'A' ? GetCurrentThreadId() : 0;
  });
  MONITORINFOEXA output{};
  if (probe.Request(output) || probe.Poll())
    return false;
  output.szDevice[0] = 'A';
  const auto limit = std::chrono::steady_clock::now() + std::chrono::seconds(3);
  for (unsigned i = 0; i < 4; ++i)
  {
    while (!probe.Request(output))
    {
      if (std::chrono::steady_clock::now() >= limit)
        return false;
      std::this_thread::yield();
    }
    output.szDevice[0] = 'B';
    if (probe.Request(output))
      return false;
    std::optional<Probe::Sample> sample;
    while (!(sample = probe.Poll()))
    {
      if (std::chrono::steady_clock::now() >= limit)
        return false;
      std::this_thread::yield();
    }
    if (!sample->result || sample->result == GetCurrentThreadId() ||
        sample->Matches(output) || sample->Matches({}) || probe.Poll())
      return false;
    output.szDevice[0] = 'A';
    if (!sample->Matches(output))
      return false;
    auto changed = output;
    changed.rcMonitor.right += 640;
    if (sample->Matches(changed))
      return false;
    changed = output;
    changed.dwFlags ^= MONITORINFOF_PRIMARY;
    if (sample->Matches(changed))
      return false;
    // Taskbar changes do not change the presentation target.
    changed = output;
    changed.rcWork.bottom -= 40;
    if (!sample->Matches(changed))
      return false;
  }
  return true;
}

// Opt in on a desktop with physical displays. Keep headless CI independent of window creation.
static BOOL CALLBACK CheckPreviewOutput(HMONITOR monitor, HDC, LPRECT bounds, LPARAM data)
{
  const auto window = reinterpret_cast<HWND>(data);
  MONITORINFOEXA expected{};
  expected.cbSize = sizeof(expected);
  if (!GetMonitorInfoA(monitor, &expected) ||
      !SetWindowPos(window, nullptr, bounds->left, bounds->top, 32, 32,
                    SWP_NOACTIVATE | SWP_NOZORDER))
    return FALSE;
  return std::strcmp(expected.szDevice, twin_snakes::PreviewMonitor(window).szDevice) == 0;
}

static bool CheckPreviewDisplays()
{
  const HWND window = CreateWindowExW(WS_EX_NOACTIVATE, L"STATIC", L"", WS_POPUP, 0, 0, 32, 32,
                                     nullptr, nullptr, nullptr, nullptr);
  if (!window)
    return false;
  const BOOL ok = EnumDisplayMonitors(nullptr, nullptr, CheckPreviewOutput,
                                      reinterpret_cast<LPARAM>(window));
  const bool found = twin_snakes::PreviewMonitor(window).szDevice[0] != 0;
  DestroyWindow(window);
  return ok && found && !twin_snakes::PreviewMonitor(window).szDevice[0];
}
#endif

bool CheckRestartStorage()
{
  using Pool = twin_snakes::RestartStorage;
  struct Update
  {
    std::vector<std::uint8_t> data;
  };
  std::vector<Update> updates(2);
  updates[0].data.resize(64);
  if (Pool::Collect(updates) || updates[0].data.size() != 64)
    return false;
  updates[1].data.resize(1024 * 1024);
  const auto capacity = updates[1].data.capacity();
  const auto* original = updates[1].data.data();
  auto pool = Pool::Collect(updates);
  std::vector<std::uint8_t> target;
  if (!pool || pool->Take(target, capacity - 1) || !pool->Take(target, capacity) ||
      target.data() != original || pool->Take(target, 64))
    return false;
  target.clear();
  if (pool->Take(target, capacity) || pool->hits != 1 || pool->reused != capacity)
    return false;
  updates[0].data.resize(Pool::limit);
  updates[1].data.resize(1);
  if (Pool::Collect(updates) || updates[0].data.size() != Pool::limit)
    return false;

  // The next restart can use a different payload order and new bytes.
  // Take only published storage and overwrite the entire requested range.
  updates.clear();
  updates.resize(3);
  updates[0].data.assign(1024 * 1024, 0x11);
  updates[1].data.assign(128, 0x22);
  updates[2].data.assign(128, 0x33);
  const auto small_capacity = updates[2].data.capacity();
  const auto large_capacity = updates[0].data.capacity();
  pool = Pool::Collect(updates);
  if (!pool)
    return false;
  std::vector<Update> next(3);
  for (std::size_t i = 0; i < next.size(); ++i)
  {
    const auto size = i == 1 ? large_capacity : small_capacity;
    auto& data = next[i].data;
    if (!pool->Take(data, size))
      return false;
    data.resize(size);
    std::fill(data.begin(), data.end(), static_cast<std::uint8_t>(i + 1));
  }
  std::vector<std::uint8_t> extra;
  if (pool->Take(extra, small_capacity) || pool->hits != 3 || pool->reused != large_capacity + 2 * small_capacity)
    return false;
  for (std::size_t i = 0; i < next.size(); ++i)
    for (auto byte : next[i].data)
      if (byte != i + 1)
        return false;
  next.resize(16'385);
  return !Pool::Collect(next) && next[1].data.size() == large_capacity;
}

static bool CheckPreviewReadback()
{
  struct Texture
  {
    unsigned width, height;
    unsigned GetWidth() const { return width; }
    unsigned GetHeight() const { return height; }
  };
  using Ptr = std::unique_ptr<Texture>;
  unsigned compact_calls = 0, normal_calls = 0;
  bool fail = false;
  std::vector<Ptr> pool;
  auto take = [&](unsigned width, unsigned height, bool vulkan = true) {
    return twin_snakes::AcquirePreviewReadback(
        width, height, 2560, 1024, vulkan && pool.empty(),
        [&]() -> Ptr {
          ++compact_calls;
          return fail ? nullptr : std::make_unique<Texture>(Texture{width, height});
        },
        [&]() -> Ptr {
          ++normal_calls;
          if (pool.empty())
            return nullptr;
          auto result = std::move(pool.back());
          pool.pop_back();
          return result;
        });
  };
  if (take(0, 448) || take(256, 0) || take(2561, 448) || take(256, 1025) ||
      compact_calls || normal_calls)
    return false;
  auto compact_texture = take(256, 448);
  if (!compact_texture || compact_calls != 1 || normal_calls)
    return false;
  auto* original = compact_texture.get();
  pool.push_back(std::move(compact_texture));
  compact_texture = take(256, 448);
  if (compact_texture.get() != original || compact_calls != 1 || normal_calls != 1)
    return false;

  // A failed normal allocation can drain more than one pending compact copy.
  pool.push_back(std::make_unique<Texture>(Texture{2560, 1024}));
  pool.push_back(std::make_unique<Texture>(Texture{256, 449}));
  pool.push_back(std::make_unique<Texture>(Texture{257, 448}));
  auto full_texture = take(257, 449);
  if (!full_texture || full_texture->width != 2560 || !pool.empty() || normal_calls != 4)
    return false;
  pool.push_back(std::move(compact_texture));
  if (take(256, 449) || !pool.empty() || normal_calls != 6)
    return false;
  if (take(256, 448, false) || take(128, 224) || compact_calls != 1)
    return false;
  fail = true;
  if (take(256, 448) || compact_calls != 2 || normal_calls != 9)
    return false;
  auto fallback = twin_snakes::AcquirePreviewReadback(
      256, 448, 2560, 1024, true, [] { return Ptr{}; },
      [&] { return std::move(full_texture); });
  return fallback && fallback->width == 2560 && !full_texture;
}

int main(int argc, char** argv)
{
  if (!CheckPreviewReadback())
    return 1;
  if (!CheckRestartStorage())
    return 1;
#ifdef _WIN32
  if (!CheckPreviewFallback() || !CheckDisplayProbe() || twin_snakes::PreviewMonitor(nullptr).szDevice[0])
    return 1;
  if (argc == 2 && std::strcmp(argv[1], "--monitors") == 0)
    return CheckPreviewDisplays() ? 0 : 1;
#endif
  if (!CheckHalfRateGrid() || !CheckRestartReserve(false) || !CheckRestartReserve(true) ||
      !CheckSteadyReserve())
    return 1;
  if (!CheckShadowWarmup())
    return 1;
  return CheckReplayPolling() && CheckPublishedCommands() && CheckCaptureShadow() ? 0 : 1;
}
