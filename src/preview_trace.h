#pragma once

#include <cstdint>

namespace twin_snakes
{
// State checksums read guest memory on every input poll and frame.
// Keep explicit validation available without doing that work during play.
constexpr bool PreviewStateTrace(bool quiet, bool validation)
{
  return validation || !quiet;
}

// Per reporting stream. Sample successful publications, never failures or
// lifecycle events. Count actual offers because workers can skip frame IDs.
class PreviewTraceSampler
{
public:
  constexpr explicit PreviewTraceSampler(bool quiet) : m_quiet(quiet) {}

  constexpr bool ShouldTrace()
  {
    return !m_quiet || m_count++ % 256 == 0;
  }

private:
  bool m_quiet;
  std::uint32_t m_count = 0;
};
}  // namespace twin_snakes
