#pragma once

#include <cstdint>
#include <optional>

namespace twin_snakes
{
// Call only for a decoded GX quad with four eight-byte direct vertices.
// Match the white overlay using live TEV state, never bytes inside a FIFO payload.
constexpr std::optional<std::uint8_t> WhiteFadeOpacity(
    unsigned vat, const std::uint8_t* vertices, unsigned bytes, std::uint32_t gen_mode,
    std::uint32_t color, std::uint32_t alpha, std::uint32_t ra, std::uint32_t bg,
    std::uint32_t write_mask)
{
  if (vat != 4 || !vertices || bytes != 32 || gen_mode != 0x11 || color != 0x08fff2 ||
      alpha != 0x08ff90 || (ra & ~0xff000u) != 0xff || bg != 0x0ff0ff || write_mask != 0xffffff)
    return std::nullopt;

  for (unsigned i = 0; i < 4; ++i)
  {
    const auto* vertex = vertices + i * 8;
    if (vertex[0] != ((i == 1 || i == 2) ? 32 : 0) || vertex[2] != (i >= 2 ? 28 : 0) ||
        vertex[1] || vertex[3] || vertex[4] || vertex[5] || vertex[6] || vertex[7])
      return std::nullopt;
  }
  return static_cast<std::uint8_t>(ra >> 12);
}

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

// Replay workers can be reused after a recording restarts. Keep history local
// to one stream, even when the next original has a consecutive sequence number.
class DecodedPoseFade
{
public:
  constexpr void Begin(std::uint64_t stream, std::uint64_t sequence, unsigned lane,
                       unsigned copies, bool midpoint, bool held)
  {
    if (stream != m_stream || lane != m_lane || copies != 1)
      m_history = {};
    m_stream = stream;
    m_sequence = sequence;
    m_lane = lane;
    m_midpoint = midpoint;
    m_held = held;
    m_active = copies == 1 && (lane == 1 || lane == 2);
    m_seen = false;
  }

  constexpr bool Active() const { return m_active; }
  constexpr void End() { m_active = false; }

  // Called only after a white overlay matches. A second match cannot
  // retroactively change a submitted draw, but invalidates the next interval.
  constexpr std::optional<std::uint8_t> Observe(std::uint8_t source)
  {
    if (!m_active)
      return std::nullopt;
    if (m_seen)
    {
      m_history = {};
      End();
      return std::nullopt;
    }
    m_seen = true;
    const auto value = m_history.Observe(m_sequence, source, m_lane, m_midpoint);
    return m_held ? std::nullopt : value;
  }

private:
  PoseFade m_history;
  std::uint64_t m_stream = 0;
  std::uint64_t m_sequence = 0;
  unsigned m_lane = 0;
  bool m_midpoint = false;
  bool m_held = false;
  bool m_active = false;
  bool m_seen = false;
};
}  // namespace twin_snakes
