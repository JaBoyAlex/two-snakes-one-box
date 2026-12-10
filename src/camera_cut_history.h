#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>
#include <optional>

namespace twin_snakes
{
// The camera hook publishes cuts on the CPU thread. The video thread classifies
// an interval once and sends that decision along with the original frame.
class CameraCutHistory
{
public:
  static constexpr std::size_t Capacity = 256;
  using Tick = std::uint64_t;

  bool Ready() const
  {
    const std::lock_guard lock(m_mutex);
    return m_ready;
  }

  void Reset(Tick first_tick)
  {
    const std::lock_guard lock(m_mutex);
    m_begin = m_size = 0;
    m_coverage_start = first_tick;
    m_ready = true;
  }

  void Invalidate()
  {
    const std::lock_guard lock(m_mutex);
    m_ready = false;
  }

  bool Record(Tick tick)
  {
    const std::lock_guard lock(m_mutex);
    if (!m_ready)
      return false;
    const Tick last = m_size ? m_cuts[(m_begin + m_size - 1) % Capacity] : m_coverage_start;
    if (tick < last)
    {
      m_ready = false;
      return false;
    }
    if (tick == last)
      return true;
    if (m_size == Capacity)
    {
      m_coverage_start = m_cuts[m_begin];
      m_cuts[m_begin] = tick;
      m_begin = (m_begin + 1) % Capacity;
    }
    else
    {
      m_cuts[(m_begin + m_size) % Capacity] = tick;
      ++m_size;
    }
    return true;
  }

  // Null means the interval is outside the reliable history. Zero means no cut.
  std::optional<Tick> FirstBetween(Tick previous, Tick next) const
  {
    const std::lock_guard lock(m_mutex);
    if (!m_ready || previous < m_coverage_start || next < previous)
      return std::nullopt;

    const auto begin = m_cuts.begin() + m_begin;
    const auto first_size = std::min(m_size, Capacity - m_begin);
    const auto first_end = begin + first_size;
    const auto first = std::upper_bound(begin, first_end, previous);
    if (first != first_end)
      return *first <= next ? *first : 0;

    const auto second_end = m_cuts.begin() + (m_size - first_size);
    const auto second = std::upper_bound(m_cuts.begin(), second_end, previous);
    return second != second_end && *second <= next ? *second : 0;
  }

private:
  mutable std::mutex m_mutex;
  std::array<Tick, Capacity> m_cuts{};
  std::size_t m_begin{};
  std::size_t m_size{};
  Tick m_coverage_start{};
  bool m_ready{};
};
}  // namespace twin_snakes
