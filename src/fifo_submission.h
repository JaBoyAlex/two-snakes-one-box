#pragma once

namespace twin_snakes
{
class ReplaySubmissionWindow
{
public:
  // Call on the video thread with the last published original. Multiple
  // drains during one original share the window but not their gather counts.
  constexpr bool Active(unsigned segment, unsigned original, bool recording)
  {
    if (segment != m_segment)
    {
      m_segment = segment;
      m_first = original;
    }
    return recording && segment > 1 && original >= m_first && original - m_first < 16;
  }

private:
  unsigned m_segment = 0;
  unsigned m_first = 0;
};

// One counter per uninterrupted graphics FIFO drain. Count 32-byte gathers
// before decoding them. Submission only flushes queued host commands, never
// waits for completion or changes guest FIFO pointers or cycle accounting.
class FifoSubmission
{
public:
  constexpr FifoSubmission(bool vulkan, bool enabled, bool restarting = false)
      : m_enabled(vulkan && enabled), m_interval(restarting ? 512u : 1024u)
  {
  }

  constexpr bool BeforeGather()
  {
    if (!m_enabled || ++m_gathers < m_interval)
      return false;
    m_gathers = 0;
    return true;
  }

private:
  const bool m_enabled;
  const unsigned m_interval;
  unsigned m_gathers = 0;
};
}  // namespace twin_snakes
