#pragma once

#include <cstdint>
#include <optional>

namespace twin_snakes
{
// The compositor calls Poll from both the presentation and message loops.
// Use the most recent complete second, including seconds with no new frames.
class PreviewFrameRate
{
public:
  struct Sample
  {
    unsigned originals{};
    unsigned supplemental{};

    constexpr unsigned Total() const { return originals + supplemental; }
  };

  constexpr std::optional<Sample> Poll(std::uint64_t now_us)
  {
    if (!m_start || now_us < *m_start)
    {
      m_start = now_us;
      m_current = {};
      return std::nullopt;
    }

    constexpr std::uint64_t second = 1'000'000;
    const auto elapsed = now_us - *m_start;
    if (elapsed < second)
      return std::nullopt;

    const auto result = elapsed < 2 * second ? m_current : Sample{};
    *m_start = now_us - elapsed % second;
    m_current = {};
    return result;
  }

  // Count successful presentations only, after closing any elapsed interval.
  constexpr std::optional<Sample> Presented(std::uint64_t now_us, bool original)
  {
    const auto sample = Poll(now_us);
    if (original)
      ++m_current.originals;
    else
      ++m_current.supplemental;
    return sample;
  }

private:
  std::optional<std::uint64_t> m_start;
  Sample m_current{};
};
}  // namespace twin_snakes
