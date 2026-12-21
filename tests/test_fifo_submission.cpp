#include "../src/fifo_submission.h"

using twin_snakes::FifoSubmission;

constexpr bool CheckSubmission()
{
  FifoSubmission active(true, true);
  FifoSubmission burst(true, true, true);
  FifoSubmission disabled(true, false, true);
  FifoSubmission other_backend(false, true, true);
  FifoSubmission disabled_normal(true, false);
  FifoSubmission other_normal(false, true);
  for (unsigned gather = 1; gather <= 5000; ++gather)
  {
    if (active.BeforeGather() != (gather % 1024 == 0) ||
        burst.BeforeGather() != (gather % 512 == 0) ||
        disabled.BeforeGather() || other_backend.BeforeGather() ||
        disabled_normal.BeforeGather() || other_normal.BeforeGather())
      return false;
  }

  // The tail of one drain must not shorten the next one.
  FifoSubmission next(true, true);
  for (unsigned gather = 1; gather < 1024; ++gather)
  {
    if (next.BeforeGather())
      return false;
  }
  return next.BeforeGather();
}

constexpr bool CheckReplacementWindow()
{
  twin_snakes::ReplaySubmissionWindow window;
  if (window.Active(0, 0, false) || window.Active(1, 301, true) ||
      window.Active(1, 302, true))
    return false;

  for (unsigned original = 469; original < 485; ++original)
  {
    if (!window.Active(2, original, true) || !window.Active(2, original, true))
      return false;
  }
  return !window.Active(2, 485, true) && !window.Active(2, 1480, true) &&
         window.Active(3, 1484, true) && !window.Active(3, 1485, false) &&
         !window.Active(3, 1483, true) && window.Active(4, 1, true);
}

int main()
{
  return CheckSubmission() && CheckReplacementWindow() ? 0 : 1;
}
