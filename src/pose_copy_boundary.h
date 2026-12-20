#pragma once

#include <cstdint>
#include <optional>

namespace twin_snakes
{
// The history slot is tagged by packet number. Check the original as well
// because workers reuse slots after a stream restart. Unknown counts must
// never be interpreted as confirmation that no image was requested.
template <typename Record>
constexpr std::optional<unsigned> PoseCopyCount(std::uint32_t original,
                                                const std::optional<Record>& record)
{
  if (!record || record->value != original || record->flags > 255)
    return std::nullopt;
  return static_cast<unsigned>(record->flags);
}

// Check after deferred readback. A real image always follows normal validation.
constexpr bool EmptyPosePacket(std::optional<unsigned> count, bool has_pixels,
                               std::uint32_t width, std::uint32_t height, std::uint32_t stride)
{
  return count == 0u && !has_pixels && !width && !height && !stride;
}

// The recorder supplies the number of display copies and, when known, the copy
// selected by the presenter. Only the final copy ends the packet's pose phase.
class PoseCopyBoundary
{
public:
  struct Target
  {
    std::uint32_t address;
    std::uint32_t width;
    std::uint32_t height;
    std::uint32_t stride;

    constexpr bool Matches(Target other) const
    {
      return address == other.address && width == other.width && height == other.height &&
             stride == other.stride;
    }
  };

  struct Copy
  {
    bool final = false;
    bool can_publish = false;
  };

  struct Selection
  {
    unsigned ordinal;
    Target target;
  };

  constexpr explicit PoseCopyBoundary(unsigned expected = 0,
                                      std::optional<Selection> selection = std::nullopt)
      : m_expected(expected), m_selection(selection)
  {
  }

  constexpr Copy Observe(Target target)
  {
    if (m_seen == m_expected)
      return {};
    if (m_seen == 0)
      m_target = target;
    m_matching = m_matching && m_target.Matches(target);

    const bool final = ++m_seen == m_expected;
    if (m_selection)
      return {final, m_seen == m_selection->ordinal && m_selection->target.Matches(target)};
    return {final, final && m_matching};
  }

private:
  unsigned m_expected;
  std::optional<Selection> m_selection;
  unsigned m_seen = 0;
  Target m_target{};
  bool m_matching = true;
};
}  // namespace twin_snakes
