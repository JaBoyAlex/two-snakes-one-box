#include "../src/room_transition.h"
#include "../src/pose_capture_transition.h"
#include "../src/pose_segment_start.h"

#include <chrono>
#include <cstdio>
#include <string>
#include <utility>

static_assert(twin_snakes::PoseSnapshotQueueLimit(0, false) == 8);
static_assert(twin_snakes::PoseSnapshotQueueLimit(0, true) == 32);
static_assert(twin_snakes::PoseSnapshotQueueLimit(63, true) == 32);
static_assert(twin_snakes::PoseSnapshotQueueLimit(64, true) == 8);

using twin_snakes::DeferCutsceneRestart;
constexpr std::uint64_t field = 8'108'100;
using twin_snakes::PosePacketDiscontinuity;
static_assert(!PosePacketDiscontinuity(0, 0, 750));
static_assert(!PosePacketDiscontinuity(36, 785, 786));
static_assert(PosePacketDiscontinuity(37, 786, 788));
static_assert(PosePacketDiscontinuity(37, 786, 786));
static_assert(PosePacketDiscontinuity(37, 786, 785));
static_assert(PosePacketDiscontinuity(37, UINT32_MAX, 0));
static_assert(!PosePacketDiscontinuity(0, 786, 788));
static_assert(!DeferCutsceneRestart(false, field, 4 * field));
static_assert(!DeferCutsceneRestart(true, 0, 4 * field));
static_assert(!DeferCutsceneRestart(true, 4 * field, field));
static_assert(!DeferCutsceneRestart(true, field, field));
static_assert(!DeferCutsceneRestart(true, field, 4 * field - 1));
static_assert(DeferCutsceneRestart(true, field, 4 * field));
static_assert(DeferCutsceneRestart(true, 4 * field, 8 * field));
static_assert(!DeferCutsceneRestart(true, 8 * field, 9 * field));

using twin_snakes::StableCutsceneField;
static_assert(StableCutsceneField(field, 2 * field, 0, false));
static_assert(!StableCutsceneField(0, field, 0, false));
static_assert(!StableCutsceneField(2 * field, field, 0, false));
static_assert(!StableCutsceneField(field, field, 0, false));
static_assert(!StableCutsceneField(field, 7 * field, 0, true));
static_assert(!StableCutsceneField(field, 2 * field + 1, 0, false));
static_assert(!StableCutsceneField(field, 2 * field, std::nullopt, false));
static_assert(!StableCutsceneField(field, 2 * field, field + 1, false));
static_assert(!StableCutsceneField(field, 2 * field, 0, true));

constexpr bool TestCutsceneRestartPoll()
{
  twin_snakes::CutsceneRestartPoll poll;
  // Pressure clears during a run of three-field frames. Resume at the first short gap.
  for (unsigned i = 1209; i <= 1228; ++i)
    if (poll.Due(i, true, (i - 1) * 3 * field, i * 3 * field))
      return false;
  constexpr auto start = 1228 * 3 * field;
  if (!poll.Due(1229, true, start, start + field) ||
      poll.Due(1230, false, start + field, start + 2 * field) ||
      poll.Due(1231, true, start + 2 * field, start + 3 * field) ||
      poll.Due(1232, true, start + 3 * field, start + 4 * field) ||
      !poll.Due(1233, true, start + 4 * field, start + 6 * field))
    return false;
  // A restore clears the old cooldown without authorizing a snapshot on the reset itself.
  if (poll.Due(1234, true, start + 6 * field, field) || !poll.Due(1235, true, field, 2 * field))
    return false;
  return !poll.Due(1, true, 2 * field, 3 * field) && !poll.Due(2, true, 0, field) &&
         !poll.Due(3, true, field, field) && !poll.Due(4, false, field, 2 * field) &&
         poll.Due(5, true, 2 * field, 3 * field);
}
static_assert(TestCutsceneRestartPoll());

using twin_snakes::RoomTransition;
using twin_snakes::PoseCaptureTransition;
using Event = RoomTransition::Event;

bool TestRoomTransition()
{
  using namespace std::literals;
  RoomTransition transition;
  constexpr std::pair<std::string_view, Event> observations[] = {
      {""sv, Event::None},
      {"area01a"sv, Event::EnteredGameplay},
      {"area01a"sv, Event::None},
      {"demo02\0"sv, Event::None},
      {"demo02a"sv, Event::EnteredCutscene},
      {"demo02a"sv, Event::None},
      {"area02a"sv, Event::ReturnedToGameplay},
      {"demo02a"sv, Event::EnteredCutscene},
      {"area02a"sv, Event::ReturnedToGameplay},
      {"area03b"sv, Event::ChangedRoom},
      {"movie01"sv, Event::None},
      {"area03A"sv, Event::None},
      {"area03bc"sv, Event::None},
      {"area03b"sv, Event::None},
      {"demo03b"sv, Event::EnteredCutscene},
      {"demo03c"sv, Event::EnteredCutscene},
      {"area03b"sv, Event::ReturnedToGameplay},
  };
  for (const auto& [name, expected] : observations)
  {
    if (transition.Observe(name) != expected)
    {
      std::fprintf(stderr, "Unexpected transition at %.*s\n", static_cast<int>(name.size()), name.data());
      return false;
    }
  }
  transition.Reset();
  if (transition.Observe("area03b") != Event::EnteredGameplay)
    return false;
  transition.Reset();
  if (transition.Observe("demo02a") != Event::EnteredCutscene ||
      transition.Observe("area02a") != Event::ReturnedToGameplay)
    return false;
  return true;
}

bool TestPoseCaptureTransition()
{
  using Phase = PoseCaptureTransition::Phase;
  PoseCaptureTransition capture;
  constexpr std::uint32_t actor = 42;
  capture.ObserveStage("area01a", 100);
  if (capture.CurrentPhase() != Phase::InitialGameplay || !capture.IsGameplay("area01a") ||
      capture.AfterTransition("area01a", 101))
    return false;

  capture.ObserveStage("demo02a", 103);
  if (capture.CurrentPhase() != Phase::Cutscene || capture.IsGameplay("area01a"))
    return false;

  capture.ObserveStage("area02a", 115);
  const auto first = capture.ObserveReadiness("area02a", 115, actor, true, true);
  const auto next = capture.ObserveReadiness("area02a", 116, actor, true, true);
  const auto ready = capture.ObserveReadiness("area02a", 117, actor, true, true);
  if (first.actor || first.geometry || next.actor || next.geometry || !ready.actor || !ready.geometry)
    return false;

  // A later cutscene can reuse the stage name from the previous cut.
  capture.ObserveStage("demo02a", 200);
  capture.ObserveStage("area02a", 210);
  const auto returned = capture.ObserveReadiness("area02a", 211, actor, true, true);
  const auto skipped = capture.ObserveReadiness("area02a", 213, actor, true, true);
  const auto different_actor = capture.ObserveReadiness("area02a", 214, actor + 1, true, true);
  if (returned.actor || returned.geometry || skipped.actor || skipped.geometry ||
      different_actor.actor || !different_actor.geometry)
    return false;

  capture.Restore();
  capture.ObserveStage("area03a", 300);
  if (capture.CurrentPhase() != Phase::GameplayAfterTransition || capture.IsGameplay("area02a"))
    return false;
  const auto restored = capture.ObserveReadiness("area03a", 301, actor, true, true, true);
  const auto no_actor = capture.ObserveReadiness("area03a", 302, 0, true, false, true);
  const auto first_actor = capture.ObserveReadiness("area03a", 303, actor, false, false, true);
  const auto replaced_actor = capture.ObserveReadiness("area03a", 304, actor + 1, false, false, true);
  if (restored.actor || restored.geometry || no_actor.actor || no_actor.geometry ||
      !first_actor.actor || !first_actor.geometry || replaced_actor.actor)
    return false;

  capture.ObserveStage("area04a", 305);
  return capture.CurrentPhase() == Phase::GameplayAfterTransition &&
         !capture.AfterTransition("area04a", 305) && capture.AfterTransition("area04a", 306);
}

using twin_snakes::PositivePlayerHealth;
static_assert(PositivePlayerHealth(0x00, 0x01));
static_assert(PositivePlayerHealth(0x01, 0x00));
static_assert(PositivePlayerHealth(0x7f, 0xff));
static_assert(!PositivePlayerHealth(0x00, 0x00));
static_assert(!PositivePlayerHealth(0x80, 0x00));
static_assert(!PositivePlayerHealth(0xff, 0xf9));  // Ocelot
static_assert(!PositivePlayerHealth(0xff, 0xff));  // Mantis

bool TestDiscSwap()
{
  using namespace std::literals;
  constexpr auto swap = "disk2\0\0\0"sv;
  PoseCaptureTransition state;
  if (state.LeavingForDiscSwap(swap))
    return false;
  state.ObserveStage("area15a", 1);
  if (!state.LeavingForDiscSwap(swap) || state.LeavingForDiscSwap("disk2") ||
      state.LeavingForDiscSwap("disk20a") || state.LeavingForDiscSwap("disk\0\0\0"sv))
    return false;
  state.Restore();
  state.ObserveStage("area15a", 250);
  if (state.ObserveStage(swap.substr(0, 7), 353) != Event::None ||
      !state.LeavingForDiscSwap(swap) || state.IsGameplay(swap.substr(0, 7)) ||
      state.ObserveStage("area17a", 849) != Event::ChangedRoom ||
      !state.AfterTransition("area17a", 850))
    return false;
  state.ObserveStage("demo02a", 900);
  return !state.LeavingForDiscSwap(swap);
}

bool TestIdleGameplayRetirement()
{
  PoseCaptureTransition capture;
  capture.Restore();
  capture.ObserveStage("area27b", 0);
  const auto idle = [](PoseCaptureTransition& state, unsigned i, unsigned actor = 7,
                       bool indexed = false, bool recording = true) {
    return state.ObserveReadiness("area27b", i, actor, true, indexed, false, false, recording)
        .retire_idle;
  };
  if (idle(capture, 1, 7, true))
    return false;
  for (unsigned i = 2; i <= 60; ++i)
    if (idle(capture, i))
      return false;
  auto resumed = capture;
  auto stopped = capture;
  auto changed = capture;
  auto absent = capture;
  auto skipped = capture;
  if (idle(resumed, 61, 7, true) || idle(stopped, 61, 7, false, false) ||
      idle(changed, 61, 8) || idle(absent, 61, 0) || idle(skipped, 62))
    return false;
  return idle(capture, 61) && !idle(resumed, 62) && !idle(stopped, 62) &&
         !idle(changed, 62) && !idle(absent, 62) && !idle(skipped, 63);
}

bool TestInactiveGameplayRetirement()
{
  PoseCaptureTransition capture;
  constexpr unsigned actor = 7;
  capture.Restore();
  capture.ObserveStage("area27b", 0);
  // An actor already down at load time is not evidence of a defeat.
  for (unsigned i = 0; i <= 40; ++i)
    if (capture.RetireInactiveGameplay(actor, false, i * field))
      return false;
  if (capture.RetireInactiveGameplay(actor, true, 41 * field))
    return false;
  for (unsigned i = 42; i <= 71; ++i)
    if (capture.RetireInactiveGameplay(actor, false, i * field))
      return false;

  auto expect_reset = [actor](PoseCaptureTransition state) {
    for (unsigned i = 73; i <= 110; ++i)
      if (state.RetireInactiveGameplay(actor, false, i * field))
        return false;
    return true;
  };
  auto restored = capture;
  restored.Restore();
  restored.ObserveStage("area27b", 72);
  auto departed = capture;
  departed.ObserveStage("area27c", 72);
  if (!expect_reset(restored) || !expect_reset(departed))
    return false;

  for (unsigned other : {0u, actor + 1})
  {
    auto changed = capture;
    if (changed.RetireInactiveGameplay(other, false, 72 * field) || !expect_reset(changed))
      return false;
  }
  for (unsigned bad_tick : {70u, 71u, 75u})
  {
    auto stale = capture;
    if (stale.RetireInactiveGameplay(actor, false, bad_tick * field) || !expect_reset(stale))
      return false;
  }
  auto revived = capture;
  if (revived.RetireInactiveGameplay(actor, true, 72 * field) ||
      revived.RetireInactiveGameplay(actor, false, 73 * field))
    return false;
  return capture.RetireInactiveGameplay(actor, false, 72 * field) && expect_reset(capture);
}

bool TestDirectGameplayCaptureHistory()
{
  PoseCaptureTransition capture;
  capture.ObserveStage("area01a", 1);
  capture.GameplayCaptureStarted(field);
  if (capture.HasGameplayCaptureHistory("area01a", 2))
    return false;

  capture.Restore();
  capture.ObserveStage("area27b", 250);
  if (capture.HasGameplayCaptureHistory("area27b", 251))
    return false;
  capture.GameplayCaptureStarted(300 * field);
  if (!capture.HasGameplayCaptureHistory("area27b", 301) ||
      capture.HasGameplayCaptureHistory("area27b", 250) ||
      capture.HasGameplayCaptureHistory("area27a", 301) ||
      capture.HasGameplayCaptureHistory("", 301))
    return false;

  // Retirement consumes the start tick. The next frame must still honor
  // the hold even when no cutscene preceded this gameplay session.
  capture.HoldGameplayAfterPressure(441 * field, 1'000'000);
  if (!capture.HasGameplayCaptureHistory("area27b", 442) ||
      capture.ObserveGameplayRecovery(442 * field, 1'016'683))
    return false;
  capture.ObserveStage("area27c", 443);
  if (capture.HasGameplayCaptureHistory("area27c", 444))
    return false;
  capture.GameplayCaptureStarted(445 * field);
  capture.Restore();
  capture.ObserveStage("area27c", 446);
  if (capture.HasGameplayCaptureHistory("area27c", 447))
    return false;
  capture.GameplayCaptureStarted(448 * field);
  capture.ObserveStage("demo001", 449);
  capture.GameplayCaptureStarted(450 * field);
  capture.ObserveStage("area27c", 451);
  return !capture.HasGameplayCaptureHistory("area27c", 452);
}

bool TestDirectRoomReturn()
{
  PoseCaptureTransition capture;
  constexpr std::uint32_t actor = 42;
  capture.ObserveStage("area02a", 0);
  if (capture.ObserveStage("area04a", 585) != Event::ChangedRoom)
    return false;
  const auto first_hangar = capture.ObserveReadiness("area04a", 586, actor, true, true);
  const auto settled_hangar = capture.ObserveReadiness("area04a", 587, actor, true, true);
  if (first_hangar.actor || first_hangar.geometry || !settled_hangar.actor || !settled_hangar.geometry)
    return false;

  if (capture.ObserveStage("area02a", 1215) != Event::ChangedRoom || capture.IsGameplay("area04a"))
    return false;
  const auto first_heliport = capture.ObserveReadiness("area02a", 1216, actor, true, true);
  const auto settled_heliport = capture.ObserveReadiness("area02a", 1217, actor, true, true);
  return !first_heliport.actor && !first_heliport.geometry && settled_heliport.actor &&
         settled_heliport.geometry;
}

constexpr bool TestRepeatedCutsceneWindows()
{
  for (bool full : {false, true})
  {
    twin_snakes::CutsceneCaptureWindow window;
    window.Enter(false, full);
    if (window.Active() || window.BeginOutput())
      return false;
    window.Enter(true, full);
    if (!window.Active() || !window.BeginOutput() || window.BeginOutput())
      return false;
    window.Close();
    if (window.Active() || window.BeginOutput())
      return false;
    window.Enter(false, full);
    if (window.Active() || window.BeginOutput())
      return false;
    window.Enter(true, full);
    if (window.Active() != full || window.BeginOutput() != full || window.BeginOutput())
      return false;
    window = {};
    window.Enter(true, full);
    if (!window.BeginOutput())
      return false;
  }
  return true;
}
static_assert(TestRepeatedCutsceneWindows());

bool TestCutsceneCaptureReadinessAfterRestore()
{
  PoseCaptureTransition capture;
  capture.Restore();
  if (capture.ObserveStage("area27b", 250) != Event::EnteredGameplay ||
      capture.ObserveStage("demo27b", 462) != Event::EnteredCutscene)
    return false;

  const auto observe_cutscene = [&capture](std::uint32_t frame, bool geometry = true,
                                          bool eligible = true, std::string_view stage = "demo27b") {
    return capture.ObserveReadiness(stage, frame, 0, true, geometry, false, eligible);
  };
  if (observe_cutscene(462).cutscene || observe_cutscene(552, true, false).cutscene ||
      observe_cutscene(553).cutscene || observe_cutscene(555).cutscene ||
      observe_cutscene(556, false).cutscene || observe_cutscene(557).cutscene)
    return false;
  const auto ready = observe_cutscene(558);
  if (ready.actor || !ready.geometry || !ready.cutscene ||
      observe_cutscene(559, true, true, "demo27c").cutscene ||
      observe_cutscene(560).cutscene || !observe_cutscene(561).cutscene)
    return false;

  if (capture.ObserveStage("area27b", 1480) != Event::ReturnedToGameplay)
    return false;
  const auto resumed = capture.ObserveReadiness("area27b", 1481, 42, true, true, false, true);
  const auto playable = capture.ObserveReadiness("area27b", 1482, 42, true, true);
  if (resumed.actor || resumed.geometry || resumed.cutscene ||
      !playable.actor || !playable.geometry || playable.cutscene)
    return false;

  capture.Restore();
  return capture.ObserveStage("demo27b", 2000) == Event::EnteredCutscene &&
         !observe_cutscene(2001).cutscene && observe_cutscene(2002).cutscene;
}

bool TestCutsceneEntryAfterRepeatedField(bool replacement)
{
  PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 462);
  if (capture.CanSampleCutscene(true, true, true, true))
    return false;
  capture.ObserveStage("demo27b", 463);
  if (capture.CanSampleCutscene(true, true, false, false) ||
      capture.CanSampleCutscene(false, true, true, true))
    return false;
  const auto sample = [&capture, replacement](unsigned original, unsigned before, unsigned after,
                                             bool repeated = false,
                                             std::optional<std::uint64_t> cut = 0) {
    const bool stable = StableCutsceneField(before * field, after * field, cut, repeated);
    const bool eligible = capture.CanSampleCutscene(true, stable, !replacement, replacement);
    return capture.ObserveReadiness("demo27b", original, 0, true, true, false, eligible).cutscene;
  };
  // Entry contains a clock jump, one normal field and a six-field hold.
  // Never reuse the sample before the hold as the first frame after it.
  return !sample(465, 1, 147, true) && !sample(466, 147, 148) && !sample(467, 148, 154, true) &&
         !sample(468, 154, 155) && sample(469, 155, 156) &&
         !sample(470, 156, 157, false, std::nullopt) && !sample(471, 157, 158) &&
         !sample(472, 158, 159, false, 159 * field) && !sample(473, 159, 160) &&
         sample(474, 160, 161);
}

constexpr bool TestSteadyDoubleField()
{
  using twin_snakes::DoubleFieldInterval;
  if (!DoubleFieldInterval(field, 3 * field, 0, 2 * field) ||
      DoubleFieldInterval(field, 3 * field, 0, std::nullopt) ||
      DoubleFieldInterval(field, 3 * field, 0, 2 * field + 1) ||
      DoubleFieldInterval(field, 2 * field, 0, 2 * field) ||
      DoubleFieldInterval(field, 4 * field, 0, 2 * field) ||
      DoubleFieldInterval(field, 3 * field, std::nullopt, 2 * field) ||
      DoubleFieldInterval(field, 3 * field, 2 * field, 2 * field))
    return false;

  twin_snakes::CutsceneCaptureWindow window;
  window.Enter(true, true, true);
  const auto sample = [&] { return window.ObserveDoubleField(true); };
  if (sample() || sample() || window.ObserveDoubleField(false) ||
      sample() || sample() || !sample() || !sample())
    return false;
  window.Enter(true, true, true);
  if (sample() || sample())
    return false;
  window.Close();
  if (sample())
    return false;
  window.Enter(true, true);
  return !sample() && !sample() && !sample();
}
static_assert(TestSteadyDoubleField());

constexpr bool TestDirectSceneScope()
{
  using Window = twin_snakes::CutsceneCaptureWindow;
  if (!Window::CanStartDirect("demo02a", true, false) ||
      Window::CanStartDirect("demo02a", false, false) ||
      !Window::CanStartDirect("demo02a", true, false, true, true) ||
      Window::CanStartDirect("demo02a", true, false, true, false) ||
      Window::CanStartDirect("demo02a", false, true, true, true) ||
      Window::CanStartDirect("demo06b", true, true, true, true) ||
      Window::CanStartDirect("demo02b", true, false) ||
      Window::CanStartDirect("area02a", true, false) ||
      Window::CanStartDirect("demo06b", true, false) ||
      !Window::CanStartDirect("demo06b", false, true))
    return false;

  Window window;
  window.Enter(false, true, true);
  if (window.Direct() || window.BeginOutput())
    return false;
  window.Enter(true, false, true);
  if (window.Direct())
    return false;
  window.Enter(true, true, true);
  if (!window.Direct() || !window.BeginOutput() || !window.Direct())
    return false;
  window.Close();
  if (window.Direct())
    return false;
  window.Enter(true, true);
  return window.BeginOutput() && !window.Direct();
}
static_assert(TestDirectSceneScope());

constexpr bool TestIdleDirectScene()
{
  twin_snakes::CutsceneCaptureWindow window;
  window.Enter(true, true, true);
  const auto short_gap = [&]() {
    for (unsigned i = 0; i < 59; ++i)
      if (window.RetireIdleStream(true, false))
        return false;
    return true;
  };
  if (!short_gap() || window.RetireIdleStream(true, true) || !short_gap() ||
      window.RetireIdleStream(false, false) || !short_gap())
    return false;
  window.Enter(true, true, true);
  if (!short_gap() || !window.RetireIdleStream(true, false) ||
      window.RetireIdleStream(true, false) || !window.Direct())
    return false;
  window.Enter(true, true);
  return short_gap() && !window.RetireIdleStream(true, false);
}
static_assert(TestIdleDirectScene());

bool TestDirectHeliportCutscene()
{
  PoseCaptureTransition capture;
  capture.Restore();
  if (capture.ObserveStage("demo02a", 250) != Event::EnteredCutscene ||
      capture.CanSampleCutscene(false, true, true, false) ||
      capture.CanSampleCutscene(true, false, true, false) ||
      capture.CanSampleCutscene(true, true, false, false) ||
      !capture.CanSampleCutscene(true, true, true, false))
    return false;
  const auto ready = [&](std::uint32_t i, bool indexed) {
    return capture.ObserveReadiness("demo02a", i, 0, true, indexed, false, true).cutscene;
  };
  if (ready(250, true) || ready(251, true) || ready(252, false) || ready(253, true) ||
      !ready(254, true))
    return false;
  capture.Restore();
  capture.ObserveStage("demo02a", 255);
  if (ready(256, true) || !ready(257, true))
    return false;

  // An idle stream retires without changing the scene or restoring the clock.
  // A single indexed copy must not restart it, even with a ready worker.
  capture.CutsceneCaptureStarted(257 * field);
  for (unsigned i = 258; i <= 317; ++i)
    if (ready(i, false))
      return false;
  const auto replacement = [&](unsigned i, bool available) {
    const bool sample = capture.CanSampleCutscene(true, true, false, available);
    const bool eligible =
        capture.ObserveReadiness("demo02a", i, 0, true, true, false, sample).cutscene;
    return capture.PollCutsceneRestart(i, eligible, (i - 1) * field, i * field);
  };
  return !replacement(318, false) && !replacement(319, true) && replacement(320, true);
}

bool TestGameplayRestartPolling()
{
  PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 1);
  if (capture.PollGameplayRestart(2))
    return false;
  capture.ObserveStage("demo27b", 3);
  if (capture.PollGameplayRestart(4))
    return false;
  capture.ObserveStage("area27b", 1480);
  if (capture.PollGameplayRestart(1480) || !capture.PollGameplayRestart(1482) ||
      capture.PollGameplayRestart(1481) || !capture.PollGameplayRestart(1483) ||
      !capture.PollGameplayRestart(1484) || !capture.PollGameplayRestart(1485) ||
      capture.PollGameplayRestart(1486) || capture.PollGameplayRestart(1487) ||
      !capture.PollGameplayRestart(1488))
    return false;
  capture.ObserveStage("area02a", 1489);
  if (!capture.PollGameplayRestart(1490))
    return false;
  capture.Restore();
  capture.ObserveStage("area01a", 1);
  return capture.PollGameplayRestart(3);
}

bool TestCutscenePollAfterPressure()
{
  PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 1);
  if (capture.PollCutsceneRestart(2, true, field, 2 * field))
    return false;
  capture.ObserveStage("demo27b", 3);
  capture.HoldCutsceneAfterPressure(3 * field);
  // The last field before the delay expires must not consume the next poll.
  if (capture.PollCutsceneRestart(50, true, 49 * field, 50 * field) ||
      !capture.PollCutsceneRestart(51, true, 50 * field, 51 * field) ||
      capture.PollCutsceneRestart(52, true, 51 * field, 52 * field))
    return false;
  capture.HoldCutsceneAfterPressure(53 * field);
  if (capture.PollCutsceneRestart(101, true, 100 * field, 101 * field) ||
      capture.PollCutsceneRestart(148, true, 147 * field, 148 * field) ||
      capture.PollCutsceneRestart(149, false, 148 * field, 149 * field) ||
      !capture.PollCutsceneRestart(150, true, 149 * field, 150 * field))
    return false;
  capture.Restore();
  if (capture.PollCutsceneRestart(151, true, 150 * field, 151 * field))
    return false;
  capture.ObserveStage("demo27b", 151);
  return capture.PollCutsceneRestart(152, true, 151 * field, 152 * field);
}

bool TestHeliportRetryTimeline()
{
  // NTSC fields relative to the first pressure stop on the Disc 1 elevator
  // trace. The third restart waited 305 fields but lasted only 64 fields.
  PoseCaptureTransition capture;
  capture.ObserveStage("demo02a", 250);
  capture.HoldCutsceneAfterPressure(0);
  for (const auto& [start, stop] : {std::pair{62u, 79u}, {175u, 192u}, {497u, 561u}})
  {
    if (!capture.CanResumeCutsceneAt(start * field))
      return false;
    capture.CutsceneCaptureStarted(start * field);
    capture.HoldCutsceneAfterPressure(stop * field);
  }
  // The old deadline permitted an expensive new snapshot at 609.
  if (capture.PollCutsceneRestart(1379, true, 608 * field, 609 * field) ||
      capture.CanResumeCutsceneAt(752 * field) || !capture.CanResumeCutsceneAt(753 * field))
    return false;
  capture.ObserveStage("area02a", 1500);
  return capture.CanResumeGameplayAt(754 * field) &&
         !capture.HasGameplayCaptureHistory("area02a", 1501);
}

bool TestCutsceneRetryAfterLateGeometry()
{
  constexpr std::uint64_t ms = 486'000;
  PoseCaptureTransition capture;
  capture.ObserveStage("demo02a", 1);
  capture.HoldCutsceneAfterPressure(100 * ms);
  // The scene spent four seconds waiting for a usable snapshot, then ran
  // for only 100 ms. Count it as another short failure.
  capture.CutsceneCaptureStarted(4100 * ms);
  capture.HoldCutsceneAfterPressure(4200 * ms);
  if (capture.CanResumeCutsceneAt(5799 * ms) || !capture.CanResumeCutsceneAt(5800 * ms))
    return false;
  capture.CutsceneCaptureStarted(5900 * ms);
  capture.HoldCutsceneAfterPressure(7900 * ms);
  if (capture.CanResumeCutsceneAt(11099 * ms) || !capture.CanResumeCutsceneAt(11100 * ms))
    return false;
  // Sustained rendering resets the delay. Do not reuse the start on the next stop.
  capture.CutsceneCaptureStarted(11200 * ms);
  capture.HoldCutsceneAfterPressure(13201 * ms);
  if (!capture.CanResumeCutsceneAt(14001 * ms))
    return false;
  capture.HoldCutsceneAfterPressure(14101 * ms);
  return !capture.CanResumeCutsceneAt(15700 * ms) && capture.CanResumeCutsceneAt(15701 * ms);
}

bool TestColdCutsceneRecovery()
{
  constexpr std::uint64_t field = 8'108'100;
  constexpr std::uint64_t start = 486'000'000;
  PoseCaptureTransition cold, ordinary, stale, slow, waiting, catchup, drift, jitter;
  // The ordinary path has no cold-start timing evidence.
  for (auto* capture : {&cold, &ordinary, &stale, &slow, &waiting, &catchup, &drift, &jitter})
  {
    capture->ObserveStage("demo02a", 10);
    capture->HoldCutsceneAfterPressure(start, capture == &ordinary ? 0 : 1'000'000);
  }
  for (unsigned i = 0; i <= 48; ++i)
  {
    const auto tick = start + i * field;
    const auto poll = [&](PoseCaptureTransition& capture, std::uint64_t us, bool ready = true) {
      return capture.PollCutsceneRestart(20 + i, ready, tick - field, tick, us);
    };
    const auto us = tick / 486;
    if (poll(ordinary, us) != (i == 48) ||
        poll(jitter, us + (i % 8 == 4 ? 1'850 : 0), i <= 24) != (i == 24) ||
        poll(stale, i == 3 ? start / 486 : us) != (i == 48) ||
        poll(slow, 1'000'000 + i * 20'000) != (i == 48) ||
        poll(drift, us + i * 150) != (i == 48) ||
        poll(catchup, us - (i < 18 ? i : 18) * 4'000, i <= 34) != (i == 34) ||
        poll(waiting, us, i == 26) != (i == 26))
      return false;
    if (poll(cold, us) != (i == 24))
      return false;
    if (i == 24)
    {
      cold.CutsceneCaptureStarted(tick);
      cold.HoldCutsceneAfterPressure(tick + field, us + field / 486);
    }
  }
  const auto retry = start + 25 * field + 1'600 * 486'000;
  return !cold.CanResumeCutsceneAt(retry - 1) && cold.CanResumeCutsceneAt(retry);
}

bool TestCutscenePressureBackoff()
{
  constexpr std::uint64_t ticks_per_ms = 486'000;
  PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 10);
  capture.HoldCutsceneAfterPressure(100 * ticks_per_ms);
  if (capture.CanResumeCutsceneAt(100 * ticks_per_ms))
    return false;

  capture.ObserveStage("demo27b", 20);
  if (!capture.CanResumeCutsceneAt(150 * ticks_per_ms))
    return false;
  capture.HoldCutsceneAfterPressure(200 * ticks_per_ms);
  if (capture.ObserveStage("demo27b", 21) != Event::None ||
      capture.CanResumeCutsceneAt(199 * ticks_per_ms) ||
      capture.CanResumeCutsceneAt(999 * ticks_per_ms) ||
      !capture.CanResumeCutsceneAt(1000 * ticks_per_ms))
    return false;

  capture.HoldCutsceneAfterPressure(1100 * ticks_per_ms);
  if (capture.CanResumeCutsceneAt(2699 * ticks_per_ms) ||
      !capture.CanResumeCutsceneAt(2700 * ticks_per_ms))
    return false;
  capture.HoldCutsceneAfterPressure(2800 * ticks_per_ms);
  if (capture.CanResumeCutsceneAt(5999 * ticks_per_ms) ||
      !capture.CanResumeCutsceneAt(6000 * ticks_per_ms))
    return false;
  capture.HoldCutsceneAfterPressure(6100 * ticks_per_ms);
  if (!capture.CanResumeCutsceneAt(9300 * ticks_per_ms))
    return false;

  capture.HoldCutsceneAfterPressure(12000 * ticks_per_ms);
  if (!capture.CanResumeCutsceneAt(12800 * ticks_per_ms))
    return false;
  capture.HoldCutsceneAfterPressure(12900 * ticks_per_ms);
  capture.ObserveStage("demo27c", 30);
  if (!capture.CanResumeCutsceneAt(12901 * ticks_per_ms))
    return false;
  capture.HoldCutsceneAfterPressure(13000 * ticks_per_ms);
  capture.Restore();
  capture.ObserveStage("demo27c", 2);
  return capture.CanResumeCutsceneAt(500 * ticks_per_ms);
}

bool TestGameplayPressureBackoff()
{
  constexpr std::uint64_t ticks_per_ms = 486'000;
  PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 10);
  capture.HoldGameplayAfterPressure(100 * ticks_per_ms);
  if (capture.CanResumeGameplayAt(100 * ticks_per_ms))
    return false;
  capture.ObserveStage("demo27b", 20);
  capture.HoldCutsceneAfterPressure(200 * ticks_per_ms);
  capture.ObserveStage("area27b", 30);
  if (!capture.CanResumeGameplayAt(400 * ticks_per_ms))
    return false;

  capture.HoldGameplayAfterPressure(500 * ticks_per_ms);
  if (capture.CanResumeGameplayAt(499 * ticks_per_ms) ||
      capture.CanResumeGameplayAt(2099 * ticks_per_ms) ||
      !capture.CanResumeGameplayAt(2100 * ticks_per_ms))
    return false;

  capture.HoldGameplayAfterPressure(2200 * ticks_per_ms);
  if (capture.CanResumeGameplayAt(5399 * ticks_per_ms) ||
      !capture.CanResumeGameplayAt(5400 * ticks_per_ms))
    return false;
  capture.HoldGameplayAfterPressure(5500 * ticks_per_ms);
  if (!capture.CanResumeGameplayAt(8700 * ticks_per_ms))
    return false;

  capture.HoldGameplayAfterPressure(11000 * ticks_per_ms);
  if (!capture.CanResumeGameplayAt(12600 * ticks_per_ms))
    return false;
  capture.HoldGameplayAfterPressure(12700 * ticks_per_ms);
  capture.Restore();
  capture.ObserveStage("area27b", 1);
  if (!capture.CanResumeGameplayAt(100 * ticks_per_ms))
    return false;

  capture.HoldGameplayAfterPressure(200 * ticks_per_ms);
  capture.ObserveStage("demo27b", 2);
  return capture.CanResumeCutsceneAt(300 * ticks_per_ms);
}

constexpr std::uint64_t ntsc_field_ticks = 8'108'100;
static_assert(3 * ntsc_field_ticks <= twin_snakes::PoseGapLimitTicks(true, true, false));
static_assert(3 * ntsc_field_ticks + 1 > twin_snakes::PoseGapLimitTicks(true, true, false));
static_assert(4 * ntsc_field_ticks > twin_snakes::PoseGapLimitTicks(true, true, true));
static_assert(twin_snakes::PoseGapLimitTicks(false, true, true) == 24'300'000);
static_assert(twin_snakes::PoseGapLimitTicks(true, false, false) == 24'300'000);
static_assert(twin_snakes::PoseGapLimitTicks(true, true, true) == 29'160'000);

bool TestMeasuredRecovery()
{
  constexpr std::uint64_t ms = 486'000;
  twin_snakes::PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 10);
  capture.ObserveStage("demo27b", 20);
  capture.ObserveStage("area27b", 30);
  capture.HoldGameplayAfterPressure(100 * ms, 10'000);
  if (capture.ObserveGameplayRecovery(100 * ms, 10'000))
    return false;
  auto catch_up = capture;
  if (catch_up.ObserveGameplayRecovery(140 * ms, 30'000))
    return false;
  for (unsigned i = 1; i <= 40; ++i)
    if (catch_up.ObserveGameplayRecovery((140 + i * 20) * ms, 30'000 + i * 20'000) != (i == 40))
      return false;
  auto slow = capture;
  auto fast = capture;
  auto gap = capture;
  if (gap.ObserveGameplayRecovery(160 * ms, 70'000))
    return false;
  for (unsigned i = 1; i <= 40; ++i)
  {
    const auto tick = (100 + i * 20) * ms;
    if (capture.ObserveGameplayRecovery(tick, 10'000 + i * 20'000) != (i == 40) ||
        slow.ObserveGameplayRecovery(tick, 10'000 + i * 21'000) ||
        fast.ObserveGameplayRecovery(tick, 10'000 + i * 19'000) ||
        gap.ObserveGameplayRecovery(tick, 10'000 + i * 20'000))
      return false;
  }
  capture.HoldGameplayAfterPressure(1000 * ms, 910'000);
  for (unsigned i = 1; i < 160; ++i)
    if (capture.ObserveGameplayRecovery((1000 + i * 20) * ms, 910'000 + i * 20'000))
      return false;
  return capture.CanResumeGameplayAt(4200 * ms) && gap.CanResumeGameplayAt(1700 * ms);
}

bool TestSteadyFieldRetry()
{
  constexpr std::uint64_t second = 486'000'000;
  constexpr auto field = twin_snakes::PoseGapLimitTicks(true, true, false) / 3;
  constexpr auto stopped = 4 * second;
  constexpr auto source = 10'000'000ull;
  twin_snakes::PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 10);
  capture.ObserveStage("demo27b", 20);
  capture.ObserveStage("area27b", 30);
  auto unknown = capture;
  auto short_run = capture;
  short_run.GameplayCaptureStarted(stopped - 2 * second);
  capture.GameplayCaptureStarted(stopped - 2 * second - 1);
  capture.HoldGameplayAfterPressure(stopped, source);
  short_run.HoldGameplayAfterPressure(stopped, source);
  unknown.HoldGameplayAfterPressure(stopped, source);
  auto drift = capture;
  auto jitter = capture;
  auto interrupted = capture;
  auto changed_cadence = capture;
  auto catchup = capture;
  // A stable tail cannot mask a 15 ms catch-up inside the wider window.
  if (catchup.ObserveGameplayRecovery(stopped + field, source + field / 486 - 15'000))
    return false;
  auto stale = capture;
  for (unsigned i = 1; i <= 32; ++i)
  {
    const auto tick = stopped + i * field;
    const auto host = source + i * field / 486;
    if (capture.ObserveGameplayRecovery(tick, host) != (i == 32) ||
        unknown.ObserveGameplayRecovery(tick, host) ||
        short_run.ObserveGameplayRecovery(tick, host) ||
        drift.ObserveGameplayRecovery(tick, host + 100 * i) ||
        jitter.ObserveGameplayRecovery(tick, host + (i == 12 ? 1001 : 0)) ||
        interrupted.ObserveGameplayRecovery(tick, host + 60'000) ||
        stale.ObserveGameplayRecovery(tick, i == 1 ? source : host) ||
        catchup.ObserveGameplayRecovery(tick + field, host + field / 486 - 15'000) ||
        changed_cadence.ObserveGameplayRecovery(tick + (i == 3 ? 1 : 0), host))
      return false;
  }
  // A one-tick cadence error resets the count on both sides of the error.
  for (unsigned i = 33; i <= 36; ++i)
    if (changed_cadence.ObserveGameplayRecovery(stopped + i * field, source + i * field / 486) !=
        (i == 36))
      return false;
  // A quick second failure must discard the previously earned retry.
  const auto restart = stopped + 32 * field;
  capture.GameplayCaptureStarted(restart);
  capture.HoldGameplayAfterPressure(restart + field, source + 600'000);
  for (unsigned i = 1; i <= 100; ++i)
    if (capture.ObserveGameplayRecovery(restart + (i + 1) * field,
                                        source + 600'000 + i * field / 486))
      return false;
  return capture.CanResumeGameplayAt(restart + field + 32 * second / 10);
}

bool TestRepeatedRecovery()
{
  constexpr std::uint64_t ms = 486'000;
  twin_snakes::PoseCaptureTransition capture;
  capture.ObserveStage("area27b", 10);
  capture.ObserveStage("demo27b", 20);
  capture.ObserveStage("area27b", 30);
  capture.HoldGameplayAfterPressure(100 * ms, 10'000);
  auto short_run = capture;
  capture.GameplayCaptureStarted(1000 * ms);
  short_run.GameplayCaptureStarted(1001 * ms);
  capture.HoldGameplayAfterPressure(2000 * ms, 2'000'000);
  short_run.HoldGameplayAfterPressure(2000 * ms, 2'000'000);
  auto repeated_slow = short_run;
  auto interrupted = capture;
  auto slow = capture;
  auto stale = capture;
  auto catch_up = capture;
  if (stale.ObserveGameplayRecovery(2020 * ms, 2'000'000) ||
      catch_up.ObserveGameplayRecovery(2040 * ms, 2'020'000))
    return false;
  if (interrupted.ObserveGameplayRecovery(2060 * ms, 2'060'000))
    return false;
  for (unsigned i = 1; i < 160; ++i)
  {
    const auto tick = (2000 + i * 20) * ms;
    const auto host = 2'000'000 + i * 20'000;
    if (capture.ObserveGameplayRecovery(tick, host) != (i >= 80) ||
        repeated_slow.ObserveGameplayRecovery(tick, 2'000'000 + i * 21'000) ||
        short_run.ObserveGameplayRecovery(tick, host) ||
        interrupted.ObserveGameplayRecovery(tick, host) ||
        slow.ObserveGameplayRecovery(tick, 2'000'000 + i * 21'000) ||
        stale.ObserveGameplayRecovery(tick, host) ||
        catch_up.ObserveGameplayRecovery(tick + 40 * ms, host + 20'000) != (i >= 80))
      return false;
  }
  // The same deadline opens for both runs, but the slower one still
  // cannot afford a new snapshot. A gap must restart its measurement.
  if (!short_run.ObserveGameplayRecovery(5200 * ms, 5'200'000) ||
      !interrupted.CanResumeGameplayAt(5200 * ms) ||
      !repeated_slow.CanResumeGameplayAt(5200 * ms) ||
      repeated_slow.ObserveGameplayRecovery(5200 * ms, 5'360'000) ||
      repeated_slow.ObserveGameplayRecovery(5220 * ms, 0) ||
      repeated_slow.ObserveGameplayRecovery(5300 * ms, 5'460'000))
    return false;
  for (unsigned i = 1; i <= 40; ++i)
  {
    if (repeated_slow.ObserveGameplayRecovery((5300 + i * 20) * ms, 5'460'000 + i * 20'000) !=
        (i == 40))
      return false;
  }
  return true;
}

bool TestRestartTimingAfterWait()
{
  constexpr std::uint64_t ms = 486'000;
  twin_snakes::PoseCaptureTransition capture;
  capture.Restore();
  capture.ObserveStage("area27b", 1);
  capture.HoldGameplayAfterPressure(100 * ms);
  auto late = capture;
  auto early = capture;
  auto boundary = capture;

  // The stream was unavailable long after the 1.6 s timer expired.
  late.GameplayCaptureStarted(8000 * ms);
  late.HoldGameplayAfterPressure(8400 * ms, 9'000'000);
  if (late.CanResumeGameplayAt(11599 * ms) || !late.CanResumeGameplayAt(11600 * ms))
    return false;

  // A measured early retry can also leave the repeat window sooner.
  early.GameplayCaptureStarted(900 * ms);
  early.HoldGameplayAfterPressure(2901 * ms);
  boundary.GameplayCaptureStarted(900 * ms);
  boundary.HoldGameplayAfterPressure(2900 * ms);
  if (!early.CanResumeGameplayAt(4501 * ms) || boundary.CanResumeGameplayAt(4501 * ms))
    return false;

  // Reproduce pursuit originals 1462, 1816 and 1854 at the NTSC field cadence.
  // The prior delay was already at its cap when the worker finally returned.
  capture.HoldGameplayAfterPressure(1800 * ms);
  const auto restart = 1800 * ms + 354 * ntsc_field_ticks;
  const auto stopped = restart + 38 * ntsc_field_ticks;
  capture.GameplayCaptureStarted(restart);
  capture.HoldGameplayAfterPressure(stopped, 9'000'000);
  if (capture.CanResumeGameplayAt(stopped + 3199 * ms) ||
      !capture.CanResumeGameplayAt(stopped + 3200 * ms))
    return false;

  // Rewinding through the previous stop cannot inherit its retry penalty.
  capture.GameplayCaptureStarted(stopped + 3300 * ms);
  capture.HoldGameplayAfterPressure(50 * ms);
  return capture.CanResumeGameplayAt(1650 * ms);
}

bool TestSlowStartupRetry()
{
  constexpr std::uint64_t ms = 486'000;
  twin_snakes::PoseCaptureTransition capture;
  capture.Restore();
  capture.ObserveStage("area13a", 1);
  capture.GameplayCaptureStarted(100 * ms);
  capture.HoldGameplayAfterPressure(370 * ms, 500'000, true);
  if (!capture.CanResumeGameplayAt(1970 * ms))
    return false;
  auto interrupted = capture;
  for (unsigned i = 1; i <= 80; ++i)
  {
    const auto tick = (370 + i * 20) * ms;
    const auto host = 500'000 + i * 20'000;
    if (capture.ObserveGameplayRecovery(tick, host) != (i == 80) ||
        interrupted.ObserveGameplayRecovery(tick, host + (i >= 78 ? 60'000 : 0)))
      return false;
  }
  for (unsigned i = 81; i <= 118; ++i)
  {
    const auto tick = (370 + i * 20) * ms;
    const auto host = 560'000 + i * 20'000;
    if (interrupted.ObserveGameplayRecovery(tick, host) != (i == 118))
      return false;
  }

  capture.GameplayCaptureStarted(2000 * ms);
  capture.HoldGameplayAfterPressure(2270 * ms, 2'500'000, true);
  auto changed = capture;
  auto normal = capture;
  for (unsigned i = 1; i <= 320; ++i)
  {
    if (capture.ObserveGameplayRecovery((2270 + i * 20) * ms, 2'500'000 + i * 20'000) !=
        (i == 320))
      return false;
  }
  // Repeated slow starts cannot double the delay indefinitely.
  capture.GameplayCaptureStarted(8670 * ms);
  capture.HoldGameplayAfterPressure(8940 * ms, 9'250'000, true);
  if (capture.CanResumeGameplayAt(15339 * ms) || !capture.CanResumeGameplayAt(15340 * ms))
    return false;

  normal.GameplayCaptureStarted(8670 * ms);
  normal.HoldGameplayAfterPressure(8940 * ms, 9'250'000);
  if (!normal.CanResumeGameplayAt(12140 * ms))
    return false;
  changed.ObserveStage("area02a", 20);
  changed.GameplayCaptureStarted(2300 * ms);
  changed.HoldGameplayAfterPressure(2570 * ms, 2'850'000, true);
  return changed.CanResumeGameplayAt(4170 * ms);
}

bool TestSegmentOffset()
{
  namespace fs = std::filesystem;
  const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
  const auto root = fs::temp_directory_path() / ("tsob-offset-" + std::to_string(stamp));
  if (!fs::create_directory(root))
    return false;

  twin_snakes::PoseSegmentStart live{1485, 150142645224};
  const auto queued = live;
  ++live.original;
  int attempts = 0;
  const auto publish = [&](const fs::path& pending, const fs::path& ready) {
    ++attempts;
    if (pending != root / "segment-offset.tmp" || ready != root / "segment-offset" ||
        fs::exists(ready))
      return false;
    fs::rename(pending, ready);
    return true;
  };
  const bool ok = !queued.PublishOffset(root / "missing", publish) && attempts == 0 &&
                  !queued.PublishOffset(root, [](const auto&, const auto&) { return false; }) &&
                  queued.PublishOffset(root, publish) && attempts == 1;
  std::ifstream file(root / "segment-offset");
  std::string line;
  const bool exact = std::getline(file, line) && line == "1485" && !file.eof() &&
                     file.peek() == EOF;
  file.close();
  fs::remove(root / "segment-offset");
  fs::remove(root / "segment-offset.tmp");
  fs::remove(root);
  return ok && exact;
}

bool TestRestoreThroughQueuedCutscene()
{
  using Phase = PoseCaptureTransition::Phase;
  PoseCaptureTransition capture;
  capture.Restore();
  if (capture.ObserveStage("demo50a", 998, false) != Event::EnteredCutscene ||
      capture.ObserveStage("demo50a", 999, false) != Event::None ||
      !capture.AwaitingRestoredStage() || capture.CurrentPhase() != Phase::Cutscene)
    return false;
  if (capture.ObserveStage("demo02a", 1000, true) != Event::EnteredCutscene ||
      capture.AwaitingRestoredStage())
    return false;

  capture.Restore();
  capture.ObserveStage("demo50a", 1001, false);
  return capture.ObserveStage("area02a", 1002, false) == Event::ReturnedToGameplay &&
         capture.CurrentPhase() == Phase::GameplayAfterTransition &&
         !capture.AwaitingRestoredStage();
}

int main()
{
  if (TestSegmentOffset() && TestSlowStartupRetry() && TestSteadyFieldRetry() &&
      TestRestartTimingAfterWait() && TestRepeatedRecovery() && TestMeasuredRecovery() &&
      TestRoomTransition() && TestPoseCaptureTransition() && TestDirectGameplayCaptureHistory() &&
      TestDiscSwap() && TestInactiveGameplayRetirement() && TestIdleGameplayRetirement() &&
      TestDirectRoomReturn() &&
      TestCutsceneCaptureReadinessAfterRestore() && TestDirectHeliportCutscene() &&
      TestCutsceneEntryAfterRepeatedField(false) && TestCutsceneEntryAfterRepeatedField(true) &&
      TestGameplayRestartPolling() && TestCutscenePollAfterPressure() &&
      TestHeliportRetryTimeline() && TestCutsceneRetryAfterLateGeometry() &&
      TestColdCutsceneRecovery() && TestCutscenePressureBackoff() &&
      TestGameplayPressureBackoff() && TestRestoreThroughQueuedCutscene())
    return 0;
  std::fputs("Room transition or pose capture readiness failed\n", stderr);
  return 1;
}
