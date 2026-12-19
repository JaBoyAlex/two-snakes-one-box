#pragma once

#include <cstdint>
#include <optional>

namespace twin_snakes
{
// One history per replay worker. Observe the source opacity before drawing
// the supplemental quad. Missing or ambiguous draws break continuity.
class PoseFade
{
public:
  constexpr std::optional<std::uint8_t> Observe(std::uint64_t sequence,
                                                std::optional<std::uint8_t> opacity,
                                                unsigned lane, bool midpoint)
  {
    const auto previous = m_opacity;
    const bool consecutive = sequence > m_sequence && sequence - m_sequence == 1;
    const int previous_step = m_step;
    m_sequence = sequence;
    m_opacity = opacity;
    m_step = consecutive && previous && opacity ? int(*opacity) - int(*previous) : 0;
    // Require two successive small, consistent increases. Do not smooth
    // flashes, cuts, constant overlays or a reversal of the fade.
    if (lane < 1 || lane > 2 || (midpoint && lane != 2) || m_step <= 0 || m_step > 16 ||
        previous_step <= 0 || previous_step > 16 || m_step > previous_step + 1 ||
        previous_step > m_step + 1)
      return std::nullopt;

    const int advance = midpoint ? (m_step + 1) / 2 : (m_step * int(lane) + 1) / 3;
    if (advance == 0 || advance == m_step)
      return std::nullopt;
    return static_cast<std::uint8_t>(*previous + advance);
  }

private:
  std::uint64_t m_sequence = 0;
  std::optional<std::uint8_t> m_opacity;
  int m_step = 0;
};
}  // namespace twin_snakes
