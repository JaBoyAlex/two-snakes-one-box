#pragma once

namespace twin_snakes
{
// One counter per uninterrupted graphics FIFO drain. Count 32-byte gathers
// before decoding them. Submission only flushes queued host commands, never
// waits for completion or changes guest FIFO pointers or cycle accounting.
class FifoSubmission
{
public:
  constexpr FifoSubmission(bool vulkan, bool enabled)
      : m_enabled(vulkan && enabled)
  {
  }

  constexpr bool BeforeGather()
  {
    if (!m_enabled || ++m_gathers < gathers_per_submission)
      return false;
    m_gathers = 0;
    return true;
  }

private:
  static constexpr unsigned gathers_per_submission = 1024;
  const bool m_enabled;
  unsigned m_gathers = 0;
};
}  // namespace twin_snakes
