#include "../src/room_transition.h"

#include <cstdio>
#include <utility>

using twin_snakes::RoomTransition;
using Event = RoomTransition::Event;

int main()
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
      return 1;
    }
  }
  transition.Reset();
  if (transition.Observe("area03b") != Event::EnteredGameplay)
    return 1;
  transition.Reset();
  if (transition.Observe("demo02a") != Event::EnteredCutscene ||
      transition.Observe("area02a") != Event::ReturnedToGameplay)
    return 1;
  return 0;
}
