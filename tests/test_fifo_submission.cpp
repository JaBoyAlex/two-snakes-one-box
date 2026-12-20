#include "../src/fifo_submission.h"

using twin_snakes::FifoSubmission;

constexpr bool CheckSubmission()
{
  FifoSubmission active(true, true);
  FifoSubmission disabled(true, false);
  FifoSubmission other_backend(false, true);
  for (unsigned gather = 1; gather <= 5000; ++gather)
  {
    if (active.BeforeGather() != (gather % 1024 == 0) ||
        disabled.BeforeGather() || other_backend.BeforeGather())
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

int main()
{
  return CheckSubmission() ? 0 : 1;
}
