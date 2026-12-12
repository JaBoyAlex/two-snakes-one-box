#pragma once

#include <cstdint>

namespace twin_snakes
{
// The recorder supplies the number of display copies in the packet. A pose can
// use its last copy when all of those copies updated the same framebuffer.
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

  constexpr explicit PoseCopyBoundary(unsigned expected = 0) : m_expected(expected) {}

  constexpr Copy Observe(Target target)
  {
    if (m_seen == m_expected)
      return {};
    if (m_seen == 0)
      m_target = target;
    m_matching = m_matching && m_target.Matches(target);

    const bool final = ++m_seen == m_expected;
    return {final, final && m_matching};
  }

private:
  unsigned m_expected;
  unsigned m_seen = 0;
  Target m_target{};
  bool m_matching = true;
};
}  // namespace twin_snakes
