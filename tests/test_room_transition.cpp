#include "../src/room_transition.h"
#include "../src/pose_capture_transition.h"

#include <cstdio>
#include <utility>

static_assert(twin_snakes::PoseSnapshotQueueLimit(0, false) == 8);
static_assert(twin_snakes::PoseSnapshotQueueLimit(0, true) == 32);
static_assert(twin_snakes::PoseSnapshotQueueLimit(63, true) == 32);
static_assert(twin_snakes::PoseSnapshotQueueLimit(64, true) == 8);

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

int main()
{
  if (TestRoomTransition() && TestPoseCaptureTransition() && TestDirectRoomReturn())
    return 0;
  std::fputs("Room transition or pose capture readiness failed\n", stderr);
  return 1;
}
