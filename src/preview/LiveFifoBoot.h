#pragma once

#include <string_view>

namespace twin_snakes
{
// A live request identifies the game configuration without a recording file.
inline constexpr std::string_view LiveFifoGameId = "GGSEA4";

constexpr bool IsLiveFifoBoot(std::string_view request)
{
  constexpr std::string_view prefix = "twin-snakes-live-fifo:";
  return request.substr(0, prefix.size()) == prefix && request.substr(prefix.size()) == LiveFifoGameId;
}

constexpr bool HasLiveFifoStream(const char* stream, const char* mapping)
{
  return stream && *stream && mapping && *mapping;
}

constexpr unsigned ReplayLane(std::string_view lane)
{
  return lane == "1" ? 1 : lane == "2" ? 2 : 0;
}
} // namespace twin_snakes
