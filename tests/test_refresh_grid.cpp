#include "../src/refresh_grid.h"

#include <cstdint>

using twin_snakes::NextDoubledOriginalSlot;
using twin_snakes::NextOriginalSlot;
using twin_snakes::ProjectOriginalDeadline;
using twin_snakes::RefreshSlotDeadline;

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

int main()
{
  return 0;
}
